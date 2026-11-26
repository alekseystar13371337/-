from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse

from .http import ApiError, active_membership, api, audit, body, get_record, lock_club
from .models import Athlete, ClientProfile, Club, ClubApplication, FamilyAthlete, Membership
from .views import throttle


def create_client(data):
    name, username, password = (data.get(key) for key in ("name", "username", "password"))
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 120:
        raise ApiError("Укажите имя и фамилию длиной от 2 до 120 символов.")
    if not isinstance(username, str) or not 3 <= len(username.strip()) <= 150:
        raise ApiError("Логин должен содержать от 3 до 150 символов.")
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        raise ApiError("Пароль должен содержать от 12 до 256 символов.")
    model = get_user_model()
    user = model(username=model.normalize_username(username.strip()), first_name=name.strip())
    user.full_clean(exclude=["password"])
    validate_password(password,user)
    user.set_password(password)
    user.save()
    return ClientProfile.objects.create(user=user)


def require_signup(data):
    if not settings.PUBLIC_CLIENT_SIGNUP_ENABLED:
        raise ApiError("Самостоятельная регистрация сейчас закрыта.", 403)
    if data.get("consent") is not True:
        raise ApiError("Подтвердите согласие на обработку заявки.")


def send_application(profile, club):
    if Membership.objects.filter(user=profile.user, club=club, active=True).exists():
        raise ApiError("Этот клуб уже подключён к вашему аккаунту.", 409)
    request, created = ClubApplication.objects.get_or_create(
        profile=profile, club=club, defaults={"consent_version":settings.POLICY_VERSION}
    )
    if not created and request.status != ClubApplication.Status.PENDING:
        request.status = ClubApplication.Status.PENDING
        request.consent_version = settings.POLICY_VERSION
        request.save(update_fields=["status", "consent_version", "submitted_at"])


@api("GET")
def directory(request):
    clubs = Club.objects.filter(public_signup=True) if settings.PUBLIC_CLIENT_SIGNUP_ENABLED else Club.objects.none()
    return JsonResponse({"items": list(clubs.order_by("name", "pk").values("id", "name", "city")[:500])})


@api("POST")
def register(request):
    throttle(request, "client-signup", 15, 600)
    if request.user.is_authenticated:
        raise ApiError("Выйдите из текущего аккаунта, чтобы создать новый.", 409)
    data = body(request)
    require_signup(data)
    club = get_record(Club.objects.filter(public_signup=True), data.get("club"))
    try:
        with transaction.atomic():
            club = lock_club(club.pk)
            if not club.public_signup:
                raise ApiError("Клуб закрыл приём заявок. Выберите другой клуб.", 409)
            profile = create_client(data)
            send_application(profile,club)
    except IntegrityError:
        raise ApiError("Не удалось создать аккаунт. Проверьте, что логин свободен.", 409) from None
    login(request,profile.user,backend="django.contrib.auth.backends.ModelBackend")
    return JsonResponse({"ok":True},status=201)


@api("GET", "POST", access="account")
def my_clubs(request):
    memberships = Membership.objects.filter(user=request.user, role=Membership.Role.CLIENT, active=True, athlete__isnull=False)
    if request.method == "GET":
        selected = active_membership(request)
        items = list(memberships.order_by("club__name", "club_id").values("club_id", "club__name", "club__city", "athlete__group__name"))
        club_ids = [item["club_id"] for item in items]
        applications = ClubApplication.objects.filter(profile=request.profile).exclude(club_id__in=club_ids)
        return JsonResponse({
            "items":items, "active":selected.club_id if selected else None,
            "applications":list(applications.order_by("-submitted_at").values("id","club_id","club__name","club__city","status")),
        })
    data = body(request)
    if data.get("action") == "switch":
        club = get_record(Club.objects.filter(pk__in=memberships.values("club_id")), data.get("club"))
        request.session["client_club"] = club.pk
        return JsonResponse({"ok":True})
    if data.get("action") != "apply":
        raise ApiError("Неизвестное действие.")
    require_signup(data)
    throttle(request, "club-application", 30, 300)
    club = get_record(Club.objects.filter(public_signup=True), data.get("club"))
    with transaction.atomic():
        club = lock_club(club.pk)
        if not club.public_signup:
            raise ApiError("Клуб закрыл приём заявок.", 409)
        send_application(request.profile,club)
    return JsonResponse({"ok":True},status=201)


@api("GET","PATCH",access="admin")
def applications(request):
    club = request.member.club
    if request.method == "PATCH":
        data = body(request)
        city, enabled = data.get("city"), data.get("enabled")
        if not isinstance(city,str) or len(city.strip()) > 100 or not isinstance(enabled,bool):
            raise ApiError("Укажите город длиной до 100 символов.")
        if enabled and not settings.PUBLIC_CLIENT_SIGNUP_ENABLED:
            raise ApiError("Публичный каталог отключён в настройках сайта.", 409)
        with transaction.atomic():
            club = lock_club(club.pk)
            club.city, club.public_signup = city.strip(), enabled
            club.save(update_fields=["city","public_signup"])
        return JsonResponse({"ok":True})
    rows = ClubApplication.objects.filter(club=club).order_by("-submitted_at").values(
        "id", "status", "submitted_at", "profile__user__first_name", "profile__user__username"
    )
    return JsonResponse({"items":list(rows[:300]),"city":club.city,"enabled":club.public_signup,"signup":settings.PUBLIC_CLIENT_SIGNUP_ENABLED})


@api("PATCH",access="admin")
def review_application(request,pk):
    data = body(request)
    action = data.get("action")
    if action not in ("approve","reject"):
        raise ApiError("Укажите решение по заявке.")
    club = request.member.club
    with transaction.atomic():
        lock_club(club.pk)
        application = get_record(ClubApplication.objects.select_related("profile__user").filter(club=club),pk)
        if application.status != ClubApplication.Status.PENDING:
            raise ApiError("Решение по заявке уже принято.",409)
        if action == "approve":
            athlete = get_record(Athlete.objects.filter(club=club),data.get("athlete"))
            if data.get("verified") is not True:
                raise ApiError("Подтвердите сверку карточки и права заявителя на доступ.")
            connect_profile(application.profile,athlete)
            audit(request, "client.link", athlete.pk)
        else:
            application.status = ClubApplication.Status.REJECTED
            application.save(update_fields=["status"])
    return JsonResponse({"ok":True})


def linked_athletes(member):
    return Athlete.objects.filter(club_id=member.club_id).filter(
        Q(pk=member.athlete_id) | Q(familyathlete__membership=member)
    )


def account_for_athlete(athlete):
    return Membership.objects.filter(club_id=athlete.club_id, role=Membership.Role.CLIENT).filter(
        Q(athlete=athlete) | Q(family_athletes__athlete=athlete)
    ).first()


def revoke_athlete(athlete):
    # Caller holds the same club lock as the linking and booking paths.
    member = account_for_athlete(athlete)
    if not member:
        return
    if member.athlete_id != athlete.pk:
        FamilyAthlete.objects.filter(membership=member, athlete=athlete).delete()
        return
    replacement = member.family_athletes.order_by("pk").first()
    if replacement:
        member.athlete_id = replacement.athlete_id
        member.save(update_fields=["athlete"])
        replacement.delete()
        return
    member.active = False
    member.save(update_fields=["active"])
    ClubApplication.objects.filter(profile__user_id=member.user_id, club_id=member.club_id).update(
        status=ClubApplication.Status.REJECTED
    )


def connect_profile(profile, athlete):
    # Call while holding the club lock so requests and invitations use the same rules.
    club = athlete.club
    membership = Membership.objects.filter(user=profile.user, club=club).first()
    if membership and membership.role != Membership.Role.CLIENT:
        raise ApiError("Используйте клиентский аккаунт для подключения спортсмена.",409)
    previous = account_for_athlete(athlete)
    if previous and previous.user_id != profile.user_id:
        raise ApiError("К этой карточке уже подключён другой аккаунт.",409)
    if membership:
        if not membership.active or not membership.athlete_id:
            membership.athlete = athlete
        elif membership.athlete_id != athlete.pk:
            FamilyAthlete.objects.get_or_create(membership=membership, athlete=athlete)
        membership.active = True
        membership.save(update_fields=["active","athlete"])
    else:
        Membership.objects.create(user=profile.user, club=club, athlete=athlete, role=Membership.Role.CLIENT)
    ClubApplication.objects.filter(profile=profile,club=club).update(status=ClubApplication.Status.APPROVED)
