from collections import Counter
from datetime import timedelta
from ipaddress import ip_address

from django import forms
from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.utils import timezone

from .files import cipher, decrypt, validate_file
from .http import ApiError, active_membership, api, audit, body, get_record, lock_club, save_model, visit_id
from .models import Athlete, Attendance, AuditEvent, Booking, ClientProfile, Coach, Document, FunnelEvent, Group, Integration, Lead, Membership, Training

RESOURCES = {
    "athletes": (Athlete, ("name", "group", "joined_on"), "name"),
    "coaches": (Coach, ("name", "specialty"), "name"),
    "groups": (Group, ("name", "coach", "capacity"), "name"),
    "trainings": (Training, ("group", "starts_at", "duration", "room"), "-starts_at"),
}
FORMS = {key: forms.modelform_factory(model, fields=fields) for key, (model, fields, _) in RESOURCES.items()}


def throttle(request, label, maximum, seconds):
    address = request.META.get("REMOTE_ADDR", "")
    if not settings.DEMO and address in ("127.0.0.1", "::1"):
        try:
            address = str(ip_address(request.META.get("HTTP_X_REAL_IP", "")))
        except ValueError:
            pass
    key = "rate:" + label + ":" + address
    if cache.add(key, 1, seconds):
        return
    try:
        count = cache.incr(key)
    except ValueError:
        return
    if count > maximum:
        raise ApiError("Слишком много запросов. Попробуйте позже.", 429)


def owner(request):
    if not request.user.is_staff:
        raise ApiError("Раздел доступен администратору платформы.", 403)


@api("GET")
def session_view(request):
    membership = active_membership(request) if request.user.is_authenticated else None
    info = None
    if membership:
        name = request.user.get_full_name() or (membership.athlete.name if membership.athlete_id else request.user.username)
        info = {"name": name, "role": membership.role,
                "club": membership.club.name, "club_id": membership.club_id, "platform": request.user.is_staff}
    elif request.user.is_authenticated and ClientProfile.objects.filter(user=request.user).exists():
        info = {"name": request.user.get_full_name() or request.user.username, "role": "client",
                "club": None, "club_id": None, "platform": False}
    config = Integration.objects.filter(club__isnull=True).only("mode", "counter_id").first()
    return JsonResponse({
        "csrf": get_token(request), "user": info, "demo": settings.DEMO,
        "leads": settings.PUBLIC_LEADS_ENABLED,
        "signup": settings.PUBLIC_CLIENT_SIGNUP_ENABLED,
        "signup_consent": settings.CLIENT_CONSENT_URL or "/privacy#client-consent",
        "analytics": settings.PUBLIC_ANALYTICS_ENABLED,
        "counter": config.counter_id if settings.PUBLIC_ANALYTICS_ENABLED and config and config.mode == "LIVE" else "",
        "policy": settings.POLICY_URL or "/privacy", "consent": settings.CONSENT_URL or "/privacy#consent",
    })


@api("POST")
def sign_in(request):
    throttle(request, "login", 30, 300)
    data = body(request)
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or len(username) > 150 or len(password) > 256:
        raise ApiError("Введите имя пользователя и пароль.")
    user = authenticate(request, username=username.strip(), password=password)
    membership = Membership.objects.filter(user=user, active=True).order_by("pk").first() if user else None
    client = user is not None and ClientProfile.objects.filter(user=user).exists()
    if not membership and not client:
        raise ApiError("Неверное имя пользователя или пароль.", 401)
    login(request, user)
    role = membership.role if membership else Membership.Role.CLIENT
    if role != Membership.Role.CLIENT:
        record_event(request, "login")
    return JsonResponse({"ok": True, "csrf": get_token(request), "role": role, "has_club": bool(membership)})


@api("POST")
def sign_out(request):
    logout(request)
    return JsonResponse({"ok": True})


def record_event(request, event):
    FunnelEvent.objects.create(event=event, visit=visit_id(request))


@api("POST")
def public_event(request):
    throttle(request, "event", 180, 60)
    event = body(request).get("event")
    if event not in ("visit", "cta"):
        raise ApiError("Неизвестное событие.")
    if not settings.PUBLIC_ANALYTICS_ENABLED or request.session.get("analytics_consent") is not True:
        raise ApiError("Сначала подтвердите согласие на аналитику.", 403)
    record_event(request, event)
    return JsonResponse({"ok": True})


@api("POST")
def analytics_choice(request):
    enabled = body(request).get("enabled")
    if not isinstance(enabled, bool):
        raise ApiError("Не указан выбор пользователя.")
    if enabled and not settings.PUBLIC_ANALYTICS_ENABLED:
        raise ApiError("Публичная аналитика отключена.", 403)
    request.session["analytics_consent"] = enabled
    if not enabled:
        request.session.pop("visit", None)
    return JsonResponse({"ok": True})


class LeadForm(forms.ModelForm):
    class Meta:
        model = Lead
        fields = ("name", "organization", "email")


@api("POST")
def submit_lead(request):
    if not settings.PUBLIC_LEADS_ENABLED:
        raise ApiError("Приём заявок временно закрыт.", 503)
    throttle(request, "lead", 12, 600)
    data = body(request)
    if data.get("consent") is not True:
        raise ApiError("Подтвердите согласие на обработку заявки.")
    form = LeadForm(data)
    if not form.is_valid():
        raise ApiError("Укажите имя, организацию и корректный адрес почты.")
    with transaction.atomic():
        lead = form.save(commit=False)
        lead.consent_version = settings.POLICY_VERSION
        lead.save()
        if settings.PUBLIC_ANALYTICS_ENABLED and request.session.get("analytics_consent") is True:
            record_event(request, "lead")
    return JsonResponse({"ok": True}, status=201)


@api("GET", "PATCH", "DELETE", access="admin")
def leads(request, pk=None):
    owner(request)
    if request.method == "GET":
        return JsonResponse({"items": list(Lead.objects.order_by("-created_at").values("id", "name", "email", "organization", "created_at", "status")[:200])})
    lead = get_record(Lead.objects.all(), pk)
    if request.method == "PATCH":
        status = body(request).get("status")
        if status not in ("new", "contacted", "closed"):
            raise ApiError("Недопустимый статус заявки.")
        lead.status = status
        lead.save(update_fields=["status", "updated_at"])
    else:
        lead.delete()
    return JsonResponse({"ok": True})


def club_query(member, key):
    model, _, _ = RESOURCES[key]
    query = model.objects.filter(club=member.club)
    if member.role == "coach":
        if member.coach_id is None:
            return query.none()
        if key == "groups":
            return query.filter(coach_id=member.coach_id)
        if key in ("trainings", "athletes"):
            return query.filter(group__coach_id=member.coach_id)
        return query.filter(pk=member.coach_id)
    return query


@api("GET", "POST", "PATCH", "DELETE", access="staff")
def resource(request, key, pk=None):
    if key not in RESOURCES:
        raise ApiError("Раздел не найден.", 404)
    query = club_query(request.member, key)
    model, fields, sort = RESOURCES[key]
    if request.method == "GET":
        ids = [model._meta.get_field(field).attname for field in fields]
        lookups = {"groups": ("coach__name",), "athletes": ("group__name",), "trainings": ("group__name",)}
        if pk is not None:
            rows = list(query.filter(pk=pk).values("id", *ids, *lookups.get(key, ())))
            if not rows:
                raise ApiError("Запись не найдена.", 404)
            return JsonResponse({"item": rows[0]})
        return JsonResponse({"items": list(query.order_by(sort, "pk").values("id", *ids, *lookups.get(key, ()))[:500])})
    if request.member.role != "admin":
        raise ApiError("Недостаточно прав.", 403)
    with transaction.atomic():
        lock_club(request.member.club_id)
        if request.method == "DELETE":
            record = get_record(query.select_for_update(), pk)
            if key == "athletes" and Document.objects.filter(athlete=record).exists():
                raise ApiError("Сначала удалите документы спортсмена.", 409)
            try:
                if key == "athletes":
                    from .clients import revoke_athlete
                    revoke_athlete(record)
                record.delete()
            except ProtectedError:
                raise ApiError("Запись используется в других разделах.", 409) from None
            return JsonResponse({"ok": True})
        return update_resource(request, query, model, key, pk)


def update_resource(request, query, model, key, pk):
    record = get_record(query.select_for_update(), pk) if request.method == "PATCH" else model(club=request.member.club)
    previous_group = getattr(record, "group_id", None)
    form = FORMS[key](body(request), instance=record)
    for field, related in (("group", "groups"), ("coach", "coaches")):
        if field in form.fields:
            form.fields[field].queryset = club_query(request.member, related)
    if not form.is_valid():
        raise ApiError(" ".join(str(message) for errors in form.errors.values() for message in errors))
    values = form.cleaned_data
    if key == "groups":
        capacity = values["capacity"]
        if not 1 <= capacity <= 300:
            raise ApiError("Вместимость группы должна быть от 1 до 300.")
        if record.pk and Booking.objects.filter(training__group=record, training__starts_at__gt=timezone.now()).values(
            "training_id"
        ).annotate(total=Count("id")).filter(total__gt=capacity).exists():
            raise ApiError("На одну из предстоящих тренировок уже записано больше клиентов.", 409)
    if key == "trainings":
        if not 15 <= values["duration"] <= 240:
            raise ApiError("Длительность тренировки должна быть от 15 до 240 минут.")
        if previous_group and previous_group != record.group_id and Booking.objects.filter(training=record).exists():
            raise ApiError("Перед сменой группы снимите существующие записи на тренировку.", 409)
    if key == "athletes" and values["joined_on"] > timezone.localdate():
        raise ApiError("Дата вступления не может быть будущей.")
    record = form.save()
    if key == "athletes" and previous_group and previous_group != record.group_id:
        Booking.objects.filter(athlete=record, training__starts_at__gt=timezone.now()).exclude(training__group_id=record.group_id).delete()
    return JsonResponse({"id": record.pk}, status=201 if request.method == "POST" else 200)


@api("GET", "POST", access="staff")
def attendance(request, pk):
    query = club_query(request.member, "trainings")
    if request.method == "POST":
        marks = body(request).get("marks")
        if not isinstance(marks, dict) or not marks or len(marks) > 500:
            raise ApiError("Укажите хотя бы одну отметку.")
        with transaction.atomic():
            training = get_record(query.select_for_update(), pk)
            if training.starts_at > timezone.now():
                raise ApiError("Журнал можно заполнить после начала занятия.")
            roster = {str(i) for i in Athlete.objects.filter(club=request.member.club, group_id=training.group_id).values_list("id", flat=True)}
            previous = {str(i) for i in Attendance.objects.filter(training=training).values_list("athlete_id", flat=True)}
            if not marks.keys() <= roster | previous or any(value not in (*Attendance.Status.values, "") for value in marks.values()):
                raise ApiError("Журнал содержит недопустимую отметку или спортсмена.")
            for athlete, status in marks.items():
                if status:
                    Attendance.objects.update_or_create(training=training, athlete_id=athlete, defaults={"status": status})
                else:
                    Attendance.objects.filter(training=training, athlete_id=athlete).delete()
        return JsonResponse({"ok": True})
    training = get_record(query, pk)
    marks = dict(Attendance.objects.filter(training=training).values_list("athlete_id", "status"))
    roster = Athlete.objects.filter(Q(group_id=training.group_id) | Q(pk__in=marks), club=request.member.club)
    items = [{"id": a.pk, "name": a.name, "status": marks.get(a.pk, "")} for a in roster.order_by("name")]
    return JsonResponse({"items": items, "future": training.starts_at > timezone.now()})


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ("athlete", "kind", "title", "expires_on")


def document_kind_allowed(kind):
    if kind == Document.Type.MEDICAL and not settings.MEDICAL_ENABLED:
        raise ApiError("Приём медицинских документов отключён.", 403)


@api("GET", "POST", "PATCH", "DELETE", access="admin")
def documents(request, pk=None):
    athletes = club_query(request.member, "athletes")
    query = Document.objects.filter(athlete__club=request.member.club)
    if request.method == "GET":
        items = list(query.order_by("-created_at").values(
            "id", "athlete_id", "athlete__name", "kind", "title", "expires_on", "size", "created_at"
        )[:300])
        return JsonResponse({"items": items, "uploads": settings.DOCUMENTS_ENABLED, "medical": settings.MEDICAL_ENABLED})
    if request.method == "DELETE":
        with transaction.atomic():
            record = get_record(query.select_for_update().defer("encrypted_file"), pk)
            audit(request, "document.delete", record.pk)
            record.delete()
        return JsonResponse({"ok": True})
    if not settings.DOCUMENTS_ENABLED:
        raise ApiError("Загрузка документов отключена.", 403)
    if request.method == "PATCH":
        with transaction.atomic():
            record = get_record(query.select_for_update().defer("encrypted_file"), pk)
            document_kind_allowed(record.kind)
            form = DocumentForm(body(request), instance=record)
            form.fields["athlete"].queryset = athletes.filter(pk=record.athlete_id)
            form.fields["kind"].choices = [(record.kind, record.get_kind_display())]
            if not form.is_valid():
                raise ApiError("Проверьте название и срок действия. Спортсмен и тип зафиксированы.")
            record = form.save(commit=False)
            record.save(update_fields=["title", "expires_on"])
            audit(request, "document.update", record.pk)
        return JsonResponse({"ok": True})
    form = DocumentForm(request.POST)
    form.fields["athlete"].queryset = athletes
    if not form.is_valid():
        raise ApiError("Проверьте спортсмена, тип документа, название и дату.")
    record = form.save(commit=False)
    document_kind_allowed(record.kind)
    content, record.mime = validate_file(request.FILES.get("file"))
    record.size = len(content)
    record.encrypted_file = cipher().encrypt(content)
    with transaction.atomic():
        get_record(athletes.select_for_update(), record.athlete_id)
        record.save()
        audit(request, "document.upload", record.pk)
    return JsonResponse({"id": record.pk}, status=201)


@api("GET", access="admin")
def download(request, pk):
    with transaction.atomic():
        record = get_record(Document.objects.filter(athlete__club=request.member.club), pk)
        document_kind_allowed(record.kind)
        content = decrypt(record.encrypted_file)
        audit(request, "document.download", record.pk)
    extension = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}[record.mime]
    response = HttpResponse(content, content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="document-{record.pk}.{extension}"'
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return response


@api("GET", access="admin")
def document_audit(request):
    items = AuditEvent.objects.filter(club=request.member.club).order_by("-created_at").values("action", "object_id", "user__username", "created_at")[:150]
    return JsonResponse({"items": list(items)})


@api("GET", access="staff")
def dashboard(request):
    m = request.member
    athletes = club_query(m, "athletes")
    groups = club_query(m, "groups")
    trainings = club_query(m, "trainings")
    today = timezone.localdate()
    recent = trainings.filter(starts_at__date__gte=today - timedelta(days=29), starts_at__date__lte=today)
    marks = Attendance.objects.filter(training__in=recent)
    summary = dict(marks.values_list("status").annotate(total=Count("id")))
    marked = sum(summary.values())
    starts = today - timedelta(days=29)
    weeks = []
    for offset in range(0, 30, 5):
        stamp = starts + timedelta(days=offset + 4)
        weeks.append({"date": stamp.isoformat(), "count": athletes.filter(joined_on__lte=stamp).count()})
    occupancy = list(groups.annotate(count=Count("athlete")).order_by("name").values("name", "count", "capacity")[:20])
    return JsonResponse({
        "athletes": athletes.count(), "coaches": club_query(m, "coaches").count(), "groups": groups.count(),
        "attendance": round(100 * summary.get("present", 0) / marked, 1) if marked else None,
        "marked": marked, "growth": weeks, "occupancy": occupancy,
        "leads": Lead.objects.filter(status="new").count() if request.user.is_staff else None,
        "next": list(trainings.filter(starts_at__gte=timezone.now()).order_by("starts_at").values("id", "group__name", "room", "starts_at")[:6]),
    })


def local_funnel(start, end):
    rows = FunnelEvent.objects.filter(created_at__date__range=(start, end)).order_by("created_at", "pk").values_list("visit", "event")
    stages = ("visit", "cta", "lead")
    steps = Counter()
    logins = 0
    for visit, event in rows.iterator():
        if event == "login":
            logins += 1
        current = steps[visit]
        if current < len(stages) and event == stages[current]:
            steps[visit] = current + 1
    return {"steps": [{"event": stage, "visits": sum(score > index for score in steps.values())} for index, stage in enumerate(stages)], "logins": logins}
