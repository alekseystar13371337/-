import csv
import hashlib
import io
import json
import math
import random
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.cache import cache
from django.db import connections, transaction
from django.http import JsonResponse
from django.utils import timezone

from .files import cipher, decrypt
from .http import ApiError, api, body
from .models import Integration, ReportSnapshot
from .views import local_funnel, owner

METRIKA = "https://api-metrika.yandex.net"
DIRECT = "https://api.direct.yandex.com/json/v501"
M_KEYS = ["visits", "users", "pageviews", "avgVisitDurationSeconds", "bounceRate", "pageDepth"]
MAX_RESPONSE = 8 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class ReportError(Exception):
    pass


def yandex(url, headers, data=None):
    encoded = json.dumps(data).encode() if data is not None else None
    req = Request(url, data=encoded, headers=headers)
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            if response.status in (201, 202):
                wait = response.headers.get("retryIn", "несколько")
                if not wait.isascii() or not wait.isdigit() or len(wait) > 4:
                    wait = "несколько"
                raise ReportError(f"Директ готовит отчёт. Повторите через {wait} сек.")
            content = response.read(MAX_RESPONSE + 1)
            if len(content) > MAX_RESPONSE:
                raise ReportError("Отчёт слишком велик. Выберите меньший период.")
            return content.decode("utf-8-sig")
    except HTTPError as exc:
        messages = {400: "Проверьте параметры подключения и идентификатор цели.",
                    401: "Яндекс отклонил OAuth-токен.",
                    403: "Яндекс не предоставил доступ к счётчику или аккаунту.",
                    404: "Счётчик или отчёт недоступен.",
                    429: "Яндекс ограничил частоту запросов. Повторите позже."}
        if url.startswith(DIRECT):
            try:
                raw = json.loads(exc.read(8192))
                code = raw.get("error", {}).get("error_code")
                if code in (91, 92, 93):
                    raise ReportError("Доступ к API Директа не подтверждён.") from None
            except (ValueError, AttributeError):
                pass
        raise ReportError(messages.get(exc.code, f"Запрос к Яндексу завершился с кодом {exc.code}.")) from None
    except (URLError, TimeoutError, UnicodeError, OSError):
        raise ReportError("Сервис Яндекса временно недоступен.") from None


def integration_config(request, club_scope):
    if not club_scope:
        owner(request)
    config, _ = Integration.objects.get_or_create(club_id=request.member.club_id if club_scope else None)
    return config


def environment_token(config, source):
    if config.club_id is not None:
        return ""
    return settings.METRIKA_TOKEN if source == "metrika" else settings.DIRECT_TOKEN


def token(config, source):
    encrypted = getattr(config, source + "_token")
    if encrypted:
        return decrypt(encrypted).decode("ascii")
    return environment_token(config, source)


def state(config):
    return {
        "mode": config.mode, "counter_id": config.counter_id, "direct_login": config.direct_login, "metrika_goal": config.metrika_goal,
        **{f"{source}_{key}": getattr(config, f"{source}_{key}") for source in ("metrika", "direct") for key in ("status", "synced_at")},
        "metrika_connected": bool(config.metrika_token or environment_token(config, "metrika")),
        "direct_connected": bool(config.direct_token or environment_token(config, "direct")),
    }


@api("GET", "POST", access="admin")
def integrations(request, club_scope=False):
    config = integration_config(request, club_scope)
    if request.method == "GET":
        return JsonResponse(state(config))
    data = body(request)
    limits = {"mode": r"DEMO|LIVE", "counter_id": r"[0-9]{0,16}",
              "metrika_goal": r"[0-9]{0,16}", "direct_login": r"[A-Za-z0-9_.@+-]{0,64}"}
    tokens = {}
    for source in ("metrika", "direct"):
        secret = data.get(source + "_token", "")
        if not isinstance(secret, str) or (secret and not re.fullmatch(r"[!-~]{10,2048}", secret)):
            raise ApiError("Проверьте формат OAuth-токена.")
        if secret:
            tokens[source] = cipher().encrypt(secret.encode("ascii"))
        elif data.get("clear_" + source) is True:
            tokens[source] = None
    for field, pattern in limits.items():
        value = data.get(field)
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ApiError("Проверьте режим, номер счётчика, ID цели и логин.")
    with transaction.atomic():
        config = Integration.objects.select_for_update().get(pk=config.pk)
        connected = {
            source: bool(tokens.get(source, getattr(config, source + "_token")) or environment_token(config, source))
            for source in ("metrika", "direct")
        }
        if data["mode"] == "LIVE" and not (connected["direct"] or (data["counter_id"] and connected["metrika"])):
            raise ApiError("Для LIVE укажите токен Директа либо номер счётчика и токен Метрики.")
        changed = bool(tokens) or any(getattr(config, field) != data[field] for field in limits)
        if changed:
            for field in limits:
                setattr(config, field, data[field])
            for source in ("metrika", "direct"):
                if source in tokens:
                    setattr(config, source + "_token", tokens[source])
                setattr(config, source + "_status", "Подключение не проверено")
                setattr(config, source + "_synced_at", None)
            config.revision += 1
            config.save()
            config.reports.all().delete()
    return JsonResponse(state(config))


def metrika_request(config, path, params=None):
    secret = token(config, "metrika")
    if not config.counter_id or not secret:
        raise ReportError("Укажите ID счётчика и OAuth-токен Метрики.")
    url = METRIKA + path
    if params:
        url += "?" + urlencode(params)
    return json.loads(yandex(url, {"Authorization": "OAuth " + secret}))


def platform_metrika(config, start, end):
    base = {"ids": config.counter_id, "date1": start, "date2": end, "lang": "ru",
            "accuracy": "medium", "limit": 1000}

    def report(metrics, dims=None, limit=1000, period=None, sort=None):
        params = {**base, "metrics": ",".join(metrics), "limit": limit}
        if dims:
            params["dimensions"] = dims
        if period:
            params["group"] = period
        if sort:
            params["sort"] = sort
        return metrika_request(config, "/stat/v1/data", params)

    metrics = ["ym:s:" + name for name in M_KEYS]
    if config.metrika_goal:
        metrics += [f"ym:s:goal{config.metrika_goal}visits"]
    tasks = {
        "total": (metrics,),
        "timeline": (["ym:s:visits"], "ym:s:date", 366, None, "ym:s:date"),
        "sources": (["ym:s:visits"], "ym:s:lastTrafficSource", 12, None, "-ym:s:visits"),
        "geo": (["ym:s:visits"], "ym:s:regionCityName", 12, None, "-ym:s:visits"),
        "devices": (["ym:s:visits"], "ym:s:deviceCategory", 10, None, "-ym:s:visits"),
        "pages": (["ym:pv:pageviews"], "ym:pv:URLPathLevel1Hash", 20, None, "-ym:pv:pageviews"),
    }
    with ThreadPoolExecutor(max_workers=6) as pool:
        pending = {name: pool.submit(report, *args) for name, args in tasks.items()}
        result = {name: future.result() for name, future in pending.items()}

    def rows(report, name="name"):
        return [{name: str(row["dimensions"][0].get("name") or "Не определено")[:150], "count": row["metrics"][0]}
                for row in report.get("data", [])]

    totals = result["total"].get("totals", [])
    kpis = dict(zip(M_KEYS, totals))
    conversions = totals[6] if len(totals) > 6 else None
    kpis["conversions"] = conversions
    kpis["conversionRate"] = ratio(conversions, kpis.get("visits"), 100)
    public_paths = {"/", "/login", "/privacy", "/register", "/registration"}
    if config.club_id is not None:
        public_paths.update({"/schedule", "/trainings", "/groups", "/contacts", "/prices", "/about", "/book", "/services"})
    pages = [item for item in rows(result["pages"]) if item["name"] in public_paths]
    return {"kpis": kpis, "timeline": rows(result["timeline"], "date"),
            **{name: rows(result[name]) for name in ("sources", "geo", "devices")}, "pages": pages,
            "sampled": any(item.get("sampled", False) for item in result.values())}


def direct_headers(config):
    secret = token(config, "direct")
    if not secret:
        raise ReportError("Укажите OAuth-токен Директа.")
    result = {"Authorization": "Bearer " + secret, "Content-Type": "application/json; charset=utf-8", "Accept-Language": "ru"}
    if config.direct_login:
        result["Client-Login"] = config.direct_login
    return result


def campaigns(config, ids=None, limit=1000, offset=0):
    params = {"SelectionCriteria": {"Ids": ids} if ids else {},
              "FieldNames": ["Id", "Name", "DailyBudget"], "Page": {"Limit": limit, "Offset": offset}}
    response = json.loads(yandex(DIRECT + "/campaigns", direct_headers(config), {"method": "get", "params": params}))
    if "error" in response:
        raise ReportError("Директ отклонил запрос. Проверьте доступ и логин.")
    return response.get("result", {})


def ratio(value, total, scale=1):
    return round(value * scale / total, 2) if value is not None and total else None


def ad_rates(row):
    spent, views, clicks, leads = (row[k] for k in ("cost", "impressions", "clicks", "leads"))
    clients, revenue, margin = (row.get(k) for k in ("clients", "revenue", "margin"))
    return {
        **row, "ctr": ratio(clicks, views, 100), "cpc": ratio(spent, clicks), "cpm": ratio(spent, views, 1000),
        "cpa": ratio(spent, leads), "cr": ratio(leads, clicks, 100), "cac": ratio(spent, clients),
        "roas": ratio(revenue, spent, 100), "romi": ratio(margin - spent, spent, 100) if margin is not None else None,
    }


def summarize_ad(campaign_rows, timeline):
    totals = {}
    for key in ("cost", "impressions", "clicks", "leads", "clients", "revenue", "margin", "daily_budget"):
        vals = [item.get(key) for item in campaign_rows]
        totals[key] = round(sum(v for v in vals if v is not None), 2) if any(v is not None for v in vals) else None
    return {"campaigns": [ad_rates(row) for row in campaign_rows], "totals": ad_rates(totals), "timeline": timeline}


def platform_direct(config, start, end):
    headers = {**direct_headers(config), "processingMode": "auto", "returnMoneyInMicros": "false",
               "skipReportHeader": "true", "skipReportSummary": "true"}
    fields = ["CampaignId", "CampaignName", "Date", "Impressions", "Clicks", "Cost"]
    params = {"SelectionCriteria": {"DateFrom": str(start), "DateTo": str(end)},
              "FieldNames": fields, "ReportName": f"SportAdmin-{config.pk or 0}-{config.revision}-{start}-{end}",
              "ReportType": "CAMPAIGN_PERFORMANCE_REPORT", "DateRangeType": "CUSTOM_DATE",
              "Format": "TSV", "IncludeVAT": "YES"}
    if config.metrika_goal:
        fields.append("Conversions")
        params["Goals"] = [config.metrika_goal]
        params["AttributionModels"] = ["AUTO"]
    report = csv.DictReader(io.StringIO(yandex(DIRECT + "/reports", headers, {"params": params})), delimiter="\t")
    metadata = {}
    offset = 0
    for _ in range(10):
        page = campaigns(config, offset=offset)
        metadata.update({str(i["Id"]): i for i in page.get("Campaigns", [])})
        offset = page.get("LimitedBy")
        if not offset:
            break
    grouped, timeline = {}, {}
    leads_column = f"Conversions_{config.metrika_goal}_AUTO"
    if config.metrika_goal and leads_column not in (report.fieldnames or []):
        raise ReportError("В отчёте Директа нет столбца выбранной цели с атрибуцией AUTO.")
    for item in report:
        key = item["CampaignId"]
        day = item["Date"]
        info = metadata.pop(key, None)
        budget = (info or {}).get("DailyBudget")
        row = grouped.setdefault(key, {"id": key, "name": str(item["CampaignName"])[:200], "cost": 0,
                                       "impressions": 0, "clicks": 0, "leads": None,
                                       "daily_budget": budget["Amount"] / 1_000_000 if budget else None})
        at = timeline.setdefault(day, {"date": day, "cost": 0, "clicks": 0})
        casts = {"Cost": ("cost", float), "Clicks": ("clicks", int), "Impressions": ("impressions", int)}
        for column, (normalized, cast) in casts.items():
            amount = cast(item.get(column) or 0) if item.get(column) != "--" else 0
            row[normalized] += amount
            if normalized in at:
                at[normalized] += amount
        if config.metrika_goal and item.get(leads_column) not in (None, "", "--"):
            row["leads"] = (row["leads"] or 0) + float(item[leads_column])
    for key, item in metadata.items():
        budget = item.get("DailyBudget")
        grouped[key] = {"id": key, "name": str(item["Name"])[:200], "cost": 0, "impressions": 0,
                        "clicks": 0, "leads": None, "daily_budget": budget["Amount"] / 1_000_000 if budget else None}
    rows = sorted(grouped.values(), key=lambda item: item["cost"], reverse=True)
    for row in rows:
        row["cost"] = round(row["cost"], 2)
    return summarize_ad(rows, [timeline[day] for day in sorted(timeline)])


def period(data):
    today = timezone.localdate()
    try:
        end = date.fromisoformat(data.get("end") or str(today))
        start = date.fromisoformat(data.get("start") or str(end - timedelta(days=29)))
        if not date(2020, 1, 1) <= start <= end <= today or (end - start).days > 365:
            raise ValueError
    except (ValueError, TypeError):
        raise ApiError("Укажите прошедший период длительностью до 366 дней.") from None
    return start, end


def demo_reports(start, end, club=None):
    dates = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    trend = []
    for day in dates:
        rng = random.Random((day.toordinal() << 32) + club.pk if club else day.toordinal())
        count = round(95 + 24 * math.sin(day.toordinal() / 2.8) + rng.randrange(50))
        trend.append({"date": str(day), "count": count})
    total = sum(item["count"] for item in trend)
    visits = total
    web = {
        "kpis": {"visits": visits, "users": int(visits * .77), "pageviews": int(visits * 2.65),
                 "avgVisitDurationSeconds": 117, "bounceRate": 27.4, "pageDepth": 2.65,
                 "conversions": round(visits * .035), "conversionRate": 3.5},
        "timeline": trend,
    }
    splits = {
        "sources": [("Органический поиск", .36), ("Яндекс Директ", .29), ("Прямые заходы", .22), ("Социальные сети", .13)],
        "geo": [("Москва", .46), ("Санкт-Петербург", .25), ("Казань", .17), ("Другие города", .12)],
        "devices": [("Смартфоны", .58), ("Компьютеры", .37), ("Планшеты", .05)],
        "pages": [("/", 1.05), ("/login", .38), ("/privacy", .18)],
    }
    for name, entries in splits.items():
        web[name] = [{"name": label, "count": round(visits * share)} for label, share in entries]
    names = [f"Поиск · {club.name}", "РСЯ · Пробная тренировка", "Ретаргетинг · Сайт клуба"] if club else [
        "Поиск · CRM для спортклубов", "РСЯ · Спортивные секции", "Ретаргетинг · Посетители",
    ]
    rows = []
    for number, (name, weight, price) in enumerate(zip(names, (.44, .36, .20), (36, 28, 22)), 1):
        clicks = max(1, round(visits * weight * .28))
        leads = round(clicks * (.05 + number * .009))
        clients = leads // 4
        rows.append({"id": number, "name": name, "cost": clicks * price, "impressions": clicks * (14 + number * 7),
                     "clicks": clicks, "leads": leads, "clients": clients, "revenue": clients * 7200,
                     "margin": clients * 5700, "daily_budget": 1200 - 200 * number})
    ad_trend = [{"date": item["date"], "cost": round(sum(row["cost"] for row in rows) * item["count"] / total, 2),
                 "clicks": round(sum(row["clicks"] for row in rows) * item["count"] / total)} for item in trend]
    return web, summarize_ad(rows, ad_trend)


def source_check(config, source):
    if source == "metrika":
        metrika_request(config, f"/management/v1/counter/{config.counter_id}")
    else:
        campaigns(config, limit=1)


def safe_external(work):
    try:
        return work(), None
    except (ReportError, ApiError) as exc:
        return None, getattr(exc, "message", str(exc))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None, "Ответ Яндекса отличается от ожидаемого формата."


@api("POST", access="admin")
def check(request, club_scope=False):
    config = integration_config(request, club_scope)
    selected = body(request).get("source")
    if selected not in ("metrika", "direct"):
        raise ApiError("Выберите интеграцию.")
    if not cache.add(f"check:{config.pk}:{selected}", True, 5):
        raise ApiError("Подождите несколько секунд перед новой проверкой.", 429)
    _, error = safe_external(lambda: source_check(config, selected))
    Integration.objects.filter(pk=config.pk, revision=config.revision).update(**{selected + "_status": error or "Соединение подтверждено"})
    return JsonResponse({"ok": not error, "status": error or "Соединение подтверждено"})


def refresh_report(config, start, end, source, work):
    try:
        return store_report(config, start, end, source, work)
    finally:
        connections.close_all()


def store_report(config, start, end, source, work):
    data, error = safe_external(work)
    now = timezone.now()
    with transaction.atomic():
        current = Integration.objects.select_for_update().get(pk=config.pk)
        if current.revision != config.revision:
            return "Настройки изменились. Повторите синхронизацию."
        changes = {source + "_status": error or "Данные получены"}
        if not error:
            changes[source + "_synced_at"] = now
            ReportSnapshot.objects.update_or_create(
                integration=config, source=source, start=start, end=end, defaults={"payload": data, "fetched_at": now}
            )
        Integration.objects.filter(pk=config.pk).update(**changes)
    return error


@api("GET", "POST", access="admin")
def analytics(request, club_scope=False):
    config = integration_config(request, club_scope)
    params = request.GET if request.method == "GET" else body(request)
    start, end = period(params)
    errors = {}
    if config.mode == "DEMO":
        web, direct = demo_reports(start, end, request.member.club if club_scope else None)
    else:
        if request.method == "POST":
            key = hashlib.sha256(f"{config.pk}:{config.revision}:{start}:{end}".encode()).hexdigest()
            if not cache.add("refresh:" + key, True, 12):
                raise ApiError("Обновление уже запрошено. Подождите несколько секунд.", 429)
            connections_state = state(config)
            works = {}
            if config.counter_id and connections_state["metrika_connected"]:
                works["metrika"] = lambda: platform_metrika(config, start, end)
            if connections_state["direct_connected"]:
                works["direct"] = lambda: platform_direct(config, start, end)
            if works:
                with ThreadPoolExecutor(max_workers=len(works)) as pool:
                    pending = {source: pool.submit(refresh_report, config, start, end, source, work) for source, work in works.items()}
                    errors = {source: future.result() for source, future in pending.items()}
            config.refresh_from_db()
        snapshots = {r.source: r for r in config.reports.filter(start=start, end=end)}
        web = snapshots["metrika"].payload if "metrika" in snapshots else None
        direct = snapshots["direct"].payload if "direct" in snapshots else None
    return JsonResponse({"mode": config.mode, "start": start, "end": end, "metrika": web,
                         "direct": direct, "funnel": None if club_scope else local_funnel(start, end),
                         "integration": state(config), "errors": errors})
