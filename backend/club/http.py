import json
import secrets
from functools import wraps

from django.core.exceptions import ValidationError
from django.http import JsonResponse

from .models import AuditEvent, ClientProfile, Club, Membership

ROLES = {"admin": {"admin"}, "staff": {"admin", "coach"}, "client": {"client"}}


def active_membership(request):
    memberships = Membership.objects.filter(user=request.user, active=True).select_related("club", "athlete")
    staff = memberships.exclude(role=Membership.Role.CLIENT).first()
    if staff:
        return staff
    selected = request.session.get("client_club")
    clients = memberships.filter(role=Membership.Role.CLIENT, athlete__isnull=False)
    return (clients.filter(club_id=selected).first() if selected else None) or clients.order_by("club_id").first()


class ApiError(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def csrf_failed(request, reason=""):
    return JsonResponse({"error": "Проверка безопасности запроса не пройдена. Обновите страницу."}, status=403)


class PrivateApiMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "no-store"
            response["X-Robots-Tag"] = "noindex, nofollow"
        return response


def api(*methods, access=None):
    def decorate(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                response = JsonResponse({"error": "Метод не поддерживается."}, status=405)
                response["Allow"] = ", ".join(methods)
                return response
            try:
                if access:
                    if not request.user.is_authenticated:
                        raise ApiError("Войдите в систему.", 401)
                    if access == "account":
                        request.profile = ClientProfile.objects.filter(user=request.user).first()
                        if request.profile is None:
                            raise ApiError("Нужна клиентская учётная запись.", 403)
                    else:
                        request.member = active_membership(request)
                        if request.member is None or (access in ROLES and request.member.role not in ROLES[access]):
                            raise ApiError("Недостаточно прав.", 403)
                return view(request, *args, **kwargs)
            except ApiError as exc:
                return JsonResponse({"error": exc.message}, status=exc.status)
            except ValidationError as exc:
                return JsonResponse({"error": " ".join(exc.messages)}, status=400)
        return wrapper
    return decorate


def body(request):
    try:
        value = json.loads(request.body)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, UnicodeDecodeError):
        raise ApiError("Ожидается корректный объект JSON.") from None


def get_record(queryset, pk):
    if isinstance(pk, bool) or not str(pk).isascii() or not str(pk).isdigit() or len(str(pk)) > 18:
        raise ApiError("Некорректный идентификатор.")
    record = queryset.filter(pk=pk).first()
    if record is None:
        raise ApiError("Запись не найдена.", 404)
    return record


def save_model(record):
    record.full_clean()
    record.save()
    return record


def audit(request, action, pk):
    AuditEvent.objects.create(club=request.member.club, user=request.user, action=action, object_id=pk)


def lock_club(pk):
    return Club.objects.select_for_update().get(pk=pk)


def visit_id(request):
    if "visit" not in request.session:
        request.session["visit"] = secrets.token_urlsafe(24)
    return request.session["visit"]
