import hashlib
import re
import secrets
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef
from django.http import JsonResponse
from django.utils import timezone

from .clients import account_for_athlete, connect_profile, create_client, linked_athletes, revoke_athlete
from .http import ApiError, api, audit, body, get_record, lock_club
from .models import Booking, ClientInvite, ClientProfile, Membership
from .views import club_query, throttle


def digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


@api("GET", "POST", "DELETE", access="admin")
def client_access(request, pk):
    athletes = club_query(request.member, "athletes")
    if request.method == "GET":
        athlete = get_record(athletes, pk)
        account = account_for_athlete(athlete)
        invite = ClientInvite.objects.filter(athlete=athlete, expires_at__gt=timezone.now()).first()
        return JsonResponse({"active": bool(account and account.active), "expires_at": invite.expires_at if invite else None})
    with transaction.atomic():
        lock_club(request.member.club_id)
        athlete = get_record(athletes, pk)
        account = account_for_athlete(athlete)
        if request.method == "DELETE":
            ClientInvite.objects.filter(athlete=athlete).delete()
            revoke_athlete(athlete)
            audit(request, "client.revoke", athlete.pk)
            return JsonResponse({"ok": True})
        if account and account.active:
            raise ApiError("У спортсмена уже есть активный кабинет.", 409)
        token = secrets.token_urlsafe(32)
        invite, _ = ClientInvite.objects.update_or_create(
            athlete=athlete, defaults={"token_digest": digest(token), "expires_at": timezone.now() + timedelta(hours=48)}
        )
        audit(request, "client.invite", athlete.pk)
    return JsonResponse({"token": token, "expires_at": invite.expires_at}, status=201)


@api("POST")
def activate(request):
    throttle(request, "client-activate", 20, 300)
    signed_in = request.user.is_authenticated
    profile = ClientProfile.objects.filter(user=request.user).first() if signed_in else None
    if signed_in and profile is None:
        raise ApiError("Войдите в клиентский аккаунт или откройте ссылку в приватном окне.",409)
    data = body(request)
    token = data.get("token")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise ApiError("Ссылка недействительна или уже использована.", 404)
    token_digest = digest(token)
    invites = ClientInvite.objects.filter(token_digest=token_digest, expires_at__gt=timezone.now())
    club_id = invites.values_list("athlete__club_id", flat=True).first()
    if club_id is None:
        raise ApiError("Приглашение просрочено или уже использовано. Попросите клуб выдать новое.", 404)
    try:
        with transaction.atomic():
            lock_club(club_id)
            invite = invites.select_related("athlete").filter(expires_at__gt=timezone.now()).first()
            if invite is None:
                raise ApiError("Приглашение просрочено или уже использовано. Попросите клуб выдать новое.", 404)
            athlete = invite.athlete
            account = account_for_athlete(athlete)
            if account and account.active:
                raise ApiError("Кабинет уже активирован.", 409)
            if account and profile is None:
                raise ApiError("Войдите в свой клиентский аккаунт и снова откройте приглашение.",409)
            if profile is None:
                profile = create_client({**data,"name":athlete.name})
            connect_profile(profile,athlete)
            invite.delete()
    except IntegrityError:
        raise ApiError("Не удалось сохранить логин. Выберите другой и попробуйте ещё раз.", 409) from None
    return JsonResponse({"ok": True}, status=201)


def serialize_training(training, booked=False):
    return {
        "id": training.pk, "group": training.group.name, "coach": training.group.coach.name,
        "starts_at": training.starts_at, "duration": training.duration, "room": training.room,
        "capacity": training.group.capacity, "booked_count": training.booked_count,
        "available": max(0, training.group.capacity - training.booked_count),
        "booked": booked, "started": training.starts_at <= timezone.now(),
    }


@api("GET", access="member")
def schedule(request):
    member = request.member
    upcoming = timezone.now()
    result = {}
    if member.role == Membership.Role.CLIENT:
        athletes = linked_athletes(member)
        athlete = get_record(athletes, request.GET.get("athlete", member.athlete_id))
        result.update({
            "athlete": athlete.pk,
            "athletes": list(athletes.order_by("name","pk").values("id","name","group__name")),
        })
        queryset = club_query(member, "trainings").filter(group_id=athlete.group_id, starts_at__gt=upcoming)
        queryset = queryset.annotate(booked=Exists(Booking.objects.filter(training=OuterRef("pk"), athlete=athlete)))
    else:
        queryset = club_query(member, "trainings").filter(starts_at__gte=upcoming - timedelta(days=7))
    queryset = queryset.select_related("group__coach").annotate(booked_count=Count("booking"))
    items = [serialize_training(training, getattr(training, "booked", False))
             for training in queryset.order_by("starts_at", "pk")[:500]]
    return JsonResponse({**result, "items": items})


@api("POST", "DELETE", access="client")
def own_booking(request, pk):
    member = request.member
    with transaction.atomic():
        lock_club(member.club_id)
        # A staff member could revoke customer access while this request waited.
        member = Membership.objects.filter(pk=member.pk,active=True,user__is_active=True).first()
        if not member:
            raise ApiError("Клиентский доступ отключён.", 403)
        athlete = get_record(linked_athletes(member), request.GET.get("athlete", member.athlete_id))
        training = get_record(club_query(member, "trainings").filter(group_id=athlete.group_id).select_related("group"), pk)
        if training.starts_at <= timezone.now():
            raise ApiError("Тренировка уже началась. Запись закрыта.", 409)
        booking = Booking.objects.filter(training=training, athlete=athlete)
        if request.method == "DELETE":
            booking.delete()
            return JsonResponse({"ok": True})
        if booking.exists():
            return JsonResponse({"ok": True})
        if Booking.objects.filter(training=training).count() >= training.group.capacity:
            raise ApiError("Свободных мест больше нет.", 409)
        Booking.objects.create(training=training, athlete=athlete)
    return JsonResponse({"ok": True}, status=201)


@api("GET", access="staff")
def participants(request, pk):
    training = get_record(club_query(request.member, "trainings"), pk)
    items = Booking.objects.filter(training=training).order_by("athlete__name", "athlete_id").values("athlete_id", "athlete__name")
    return JsonResponse({"items": list(items), "started": training.starts_at <= timezone.now()})


@api("DELETE", access="staff")
def cancel_participant(request, pk, athlete_id):
    member = request.member
    with transaction.atomic():
        lock_club(member.club_id)
        training = get_record(club_query(member, "trainings"), pk)
        if training.starts_at <= timezone.now():
            raise ApiError("Тренировка уже началась. Отмена закрыта.", 409)
        Booking.objects.filter(training=training, athlete_id=athlete_id).delete()
    return JsonResponse({"ok": True})
