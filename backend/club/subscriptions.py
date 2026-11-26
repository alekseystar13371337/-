import re
import uuid
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, OuterRef, Subquery, Sum, When
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.utils import timezone

from .clients import linked_athletes
from .http import ApiError, api, audit, body, get_record, lock_club
from .models import Athlete, Attendance, Membership, Subscription, SubscriptionEntry

PAGE_SIZE = 50


def minor_units(value):
    value = str(value)
    if not re.fullmatch(r"[0-9]{1,6}(?:[.,][0-9]{1,2})?", value):
        raise ApiError("Укажите сумму в рублях с точностью до копеек.")
    return int(Decimal(value.replace(",", ".")) * 100)


def period_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ApiError("Укажите корректную дату.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ApiError("Укажите корректную дату.") from None


def visible_subscriptions(member):
    query = Subscription.objects.filter(athlete__club_id=member.club_id)
    if member.role == Membership.Role.CLIENT:
        return query.filter(athlete__in=linked_athletes(member))
    if member.role == Membership.Role.ADMIN:
        return query
    raise ApiError("Недостаточно прав.", 403)


def net_amount():
    return Sum(Case(
        When(kind=SubscriptionEntry.Kind.REFUND, then=-F("amount_minor")),
        default=F("amount_minor"), output_field=IntegerField(),
    ))


@api("GET", "POST", access="member")
def subscriptions(request):
    member = request.member
    query = visible_subscriptions(member)
    if request.method == "POST":
        if member.role != Membership.Role.ADMIN:
            raise ApiError("Недостаточно прав.", 403)
        data = body(request)
        name = data.get("name")
        limit = data.get("visit_limit")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ApiError("Укажите название абонемента.")
        if type(limit) is not int or not 1 <= limit <= 365:
            raise ApiError("Укажите от 1 до 365 занятий.")
        starts_on = period_day(data.get("starts_on"))
        ends_on = period_day(data.get("ends_on"))
        if not 0 <= (ends_on - starts_on).days <= 366:
            raise ApiError("Укажите период до одного года.")
        price = minor_units(data.get("price"))
        with transaction.atomic():
            lock_club(member.club_id)
            athlete = get_record(Athlete.objects.filter(club_id=member.club_id), data.get("athlete"))
            if query.filter(athlete=athlete, starts_on__lte=ends_on, ends_on__gte=starts_on).exists():
                raise ApiError("Период пересекается с другим абонементом спортсмена.", 409)
            sub = Subscription.objects.create(
                athlete=athlete, name=name.strip(), starts_on=starts_on, ends_on=ends_on, visit_limit=limit, price_minor=price,
            )
            audit(request, "subscription.create", sub.pk)
        return JsonResponse({"id":sub.pk}, status=201)
    filter_id = request.GET.get("athlete")
    if filter_id:
        athletes = Athlete.objects.filter(club_id=member.club_id) if member.role == Membership.Role.ADMIN else linked_athletes(member)
        query = query.filter(athlete=get_record(athletes, filter_id))
    raw_page = request.GET.get("page", "1")
    if not re.fullmatch(r"[1-9][0-9]{0,5}", raw_page):
        raise ApiError("Некорректный номер страницы.")
    page = int(raw_page)
    offset = (page - 1) * PAGE_SIZE
    entries = SubscriptionEntry.objects.filter(subscription_id=OuterRef("pk")).values("subscription_id").annotate(total=net_amount())
    visits = Attendance.objects.filter(
        athlete_id=OuterRef("athlete_id"), status=Attendance.Status.PRESENT,
        training__starts_at__date__gte=OuterRef("starts_on"),
        training__starts_at__date__lte=OuterRef("ends_on"),
    ).values("athlete_id").annotate(total=Count("id"))
    period = query.annotate(
        paid_minor=Coalesce(Subquery(entries.values("total"), output_field=IntegerField()), 0),
        used=Coalesce(Subquery(visits.values("total"), output_field=IntegerField()), 0),
    ).order_by("-starts_on","-pk").values(
        "id","athlete_id","athlete__name","name","starts_on","ends_on","visit_limit","price_minor","paid_minor","used",
    )
    rows = list(period[offset:offset+PAGE_SIZE+1])
    today = timezone.localdate()
    for row in rows:
        row["debt_minor"] = max(row["price_minor"] - row["paid_minor"], 0)
        row["remaining"] = max(row["visit_limit"] - row["used"], 0)
        row["period"] = "pending" if today < row["starts_on"] else "expired" if today > row["ends_on"] else "active"
    return JsonResponse({"items":rows[:PAGE_SIZE], "page":page, "next":len(rows) > PAGE_SIZE})


@api("GET", "POST", access="admin")
def subscription_entries(request, pk):
    query = visible_subscriptions(request.member)
    if request.method == "GET":
        account = get_record(query, pk)
        return JsonResponse({"items":list(account.entries.order_by("-created_at","-pk").values(
            "id","kind","amount_minor","created_at",
        )[:100])})
    values = body(request)
    kind = values.get("kind")
    if kind not in SubscriptionEntry.Kind.values:
        raise ApiError("Выберите тип операции.")
    amount = minor_units(values.get("amount"))
    if amount <= 0:
        raise ApiError("Сумма операции должна быть больше нуля.")
    try:
        operation = uuid.UUID(str(values.get("operation")))
    except ValueError:
        raise ApiError("Укажите идентификатор операции.") from None
    with transaction.atomic():
        lock_club(request.member.club_id)
        account = get_record(query, pk)
        existing = account.entries.filter(operation=operation).first()
        if existing:
            if (existing.amount_minor, existing.kind) != (amount, kind):
                raise ApiError("Этот идентификатор уже использован для другой операции.", 409)
            return JsonResponse({"id":existing.pk})
        paid = account.entries.aggregate(total=net_amount())["total"] or 0
        available = paid if kind == SubscriptionEntry.Kind.REFUND else account.price_minor - paid
        if amount > available:
            raise ApiError("Сумма превышает доступный остаток для этой операции.", 409)
        entry = account.entries.create(kind=kind, amount_minor=amount, operation=operation)
        audit(request, "subscription." + kind, entry.pk)
    return JsonResponse({"id":entry.pk}, status=201)
