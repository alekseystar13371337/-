# -*- coding: utf-8 -*-
"""Сценарии интеграций с Яндексом на управляемом макете."""
import json, time
from pathlib import Path

import stand
stand.configure()

from datetime import date

from club.models import Integration, ReportSnapshot
from common import Session as Api, record

ROOT = Path(__file__).resolve().parent
IDS = json.loads((ROOT / "data" / "ids.json").read_text(encoding="utf-8"))
ROWS = []
BASE = "http://127.0.0.1:8014"
HOST = "127.0.0.1:8014"


def check(name, conditions, action, expected, passed, actual, evidence=None):
    row = record(name, "ФТ-9", conditions, action, expected, actual, "Пройдено" if passed else "Провалено", evidence)
    ROWS.append(row)
    print(("OK   " if passed else "FAIL ") + name + " | " + actual)


def failures(errors):
    return {key: value for key, value in (errors or {}).items() if value}


def scenario(**values):
    (ROOT / "mock_scenario.json").write_text(json.dumps(values), encoding="utf-8")
    time.sleep(0.1)


def main():
    client = Api(base=BASE)
    assert client.login("platform", IDS["password"]) == 200
    payload = {"mode": "LIVE", "counter_id": "90000001", "metrika_goal": "42", "direct_login": "sportadmin-test",
               "metrika_token": "yandex-metrika-test-token-0001", "direct_token": "yandex-direct-test-token-0002"}
    status, data, _ = client.json("POST", "/api/integrations", payload)
    check("Y-00", "Режим LIVE, макет API", "POST /api/integrations", "200, оба канала подключены",
          status == 200 and data.get("metrika_connected") and data.get("direct_connected"),
          "HTTP %d, статусы: %s / %s" % (status, data.get("metrika_status"), data.get("direct_status")))

    scenario(mode="ok")
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-01", "end": "2026-10-02"})
    web, ads, errors = data.get("metrika") or {}, data.get("direct") or {}, failures(data.get("errors"))
    snapshot = ReportSnapshot.objects.filter(source="metrika", start=date(2026, 10, 1)).exists()
    check("Y-01", "Метрика и Директ отвечают 200", "POST /api/marketing за 1–2 октября",
          "200, визитов 1234, расход 1500.50, снимок сохранён",
          status == 200 and not errors and (web.get("kpis") or {}).get("visits") == 1234
          and (ads.get("totals") or {}).get("cost") == 1500.5 and snapshot,
          "HTTP %d, визиты %s, расход %s, ошибки %s" % (status, (web.get("kpis") or {}).get("visits"),
                                                          (ads.get("totals") or {}).get("cost"), errors or "нет"),
          {"snapshot": snapshot})

    status, state, _ = client.json("GET", "/api/integrations")
    check("Y-02", "После успешной синхронизации", "GET /api/integrations",
          "статус «Данные получены» и дата последней синхронизации",
          status == 200 and state.get("metrika_status") == "Данные получены" and state.get("metrika_synced_at"),
          "статус: %s, дата: %s" % (state.get("metrika_status"), state.get("metrika_synced_at")))

    scenario(mode="empty")
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-03", "end": "2026-10-04"})
    web, errors = data.get("metrika") or {}, failures(data.get("errors"))
    check("Y-03", "Метрика вернула пустой отчёт", "POST /api/marketing за 3–4 октября",
          "200, пустые показатели, статус «Данные получены»",
          status == 200 and not errors and web is not None and not (web.get("kpis") or {}).get("visits"),
          "HTTP %d, kpis=%s, ошибки %s" % (status, web.get("kpis"), errors or "нет"))

    scenario(mode="403")
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-05", "end": "2026-10-06"})
    errors = failures(data.get("errors"))
    state = data.get("integration") or {}
    check("Y-04", "Метрика и Директ отвечают 403", "POST /api/marketing за 5–6 октября",
          "200 с текстом об отказе доступа, дата успеха не меняется, снимка нет",
          status == 200 and "доступ" in errors.get("metrika", "").lower()
          and state.get("metrika_synced_at") and not ReportSnapshot.objects.filter(start=date(2026, 10, 5)).exists(),
          "HTTP %d, ошибка: %s" % (status, errors.get("metrika")),
          {"status": state.get("metrika_status")})

    scenario(mode="500")
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-07", "end": "2026-10-08"})
    errors = data.get("errors") or {}
    check("Y-05", "Сервис отвечает 500", "POST /api/marketing за 7–8 октября",
          "200 с сообщением о коде 500", status == 200 and "500" in errors.get("metrika", ""),
          "HTTP %d, ошибка: %s" % (status, errors.get("metrika")))

    scenario(mode="preparing")
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-09", "end": "2026-10-10"})
    errors = data.get("errors") or {}
    check("Y-06", "Директ отвечает 201 и retryIn=30", "POST /api/marketing за 9–10 октября",
          "Метрика сохранена, Директ просит повторить через 30 с",
          status == 200 and not errors.get("metrika") and "30" in errors.get("direct", ""),
          "ошибки: %s" % errors, {"direct": errors.get("direct")})

    scenario(mode="ok", fail_direct=True)
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-11", "end": "2026-10-12"})
    errors = data.get("errors") or {}
    check("Y-07", "Директ недоступен, Метрика работает", "POST /api/marketing за 11–12 октября",
          "Метрика сохранена, у Директа ошибка, статусы различаются",
          status == 200 and not errors.get("metrika") and errors.get("direct")
          and ReportSnapshot.objects.filter(source="metrika", start=date(2026, 10, 11)).exists(),
          "ошибки: %s" % errors)

    scenario(mode="slow")
    started = time.perf_counter()
    status, data, _ = client.json("POST", "/api/marketing", {"start": "2026-10-13", "end": "2026-10-14"}, timeout=60)
    elapsed = (time.perf_counter() - started) * 1000
    errors = data.get("errors") or {}
    check("Y-08", "Макет отвечает через 10 с при таймауте 8 с", "POST /api/marketing за 13–14 октября",
          "оба канала сообщают о недоступности, запрос завершается около 8 с",
          status == 200 and errors.get("metrika", "").startswith("Сервис Яндекса временно недоступен") and 7000 < elapsed < 20000,
          "HTTP %d за %d мс, ошибка: %s" % (status, elapsed, errors.get("metrika")))

    scenario(mode="403")
    status, data, _ = client.json("POST", "/api/integrations/check", {"source": "metrika"})
    check("Y-09", "Проверка подключения при отказе 403", "POST /api/integrations/check",
          "ok=false и текст об отказе", status == 200 and data.get("ok") is False and "доступ" in data.get("status", "").lower(),
          "HTTP %d, ok=%s, статус: %s" % (status, data.get("ok"), data.get("status")))

    scenario(mode="ok")
    time.sleep(6)
    status, data, _ = client.json("POST", "/api/integrations/check", {"source": "metrika"})
    check("Y-10", "Проверка подключения при успехе", "POST /api/integrations/check",
          "ok=true", status == 200 and data.get("ok") is True, "HTTP %d, статус: %s" % (status, data.get("status")))

    print("")
    print("Всего проверок: %d, пройдено: %d" % (len(ROWS), sum(r["status"] == "Пройдено" for r in ROWS)))
    (ROOT / "results" / "yandex.json").write_text(json.dumps(ROWS, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()