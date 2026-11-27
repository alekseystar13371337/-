# -*- coding: utf-8 -*-
"""Замеры времени отклика API: один пользователь и несколько одновременных."""
import csv, json, statistics, threading, time
from datetime import timedelta
from pathlib import Path

import psycopg

import stand
stand.configure()

from django.utils import timezone
from django.contrib.sessions.models import Session
from club.models import Athlete, Booking, Training
from common import Session as Api

ROOT = Path(__file__).resolve().parent
IDS = json.loads((ROOT / "data" / "ids.json").read_text(encoding="utf-8"))
PASSWORD = IDS["password"]
LEVELS = (4, 8, 16)
BASELINE = 200
PER_LEVEL = 100
WARMUP = 20
RAW = []


def pct(values, share):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round(share * (len(ordered) - 1))))
    return round(ordered[index], 1)


def timed(client, method, path, body=None):
    status, _, elapsed, _ = client.request(method, path, body=body)
    return status, elapsed


def main():
    admin = Api(); client = Api(); platform = Api()
    assert admin.login("admin_a", PASSWORD) == 200
    assert client.login("client_a", PASSWORD) == 200
    assert platform.login("platform", PASSWORD) == 200

    bookings = [Training.objects.create(club_id=IDS["clubs"]["a"], group_id=IDS["groups"]["a1"],
                                         starts_at=timezone.now() + timedelta(days=7, minutes=index),
                                         duration=45, room="Зал нагрузочных проб") for index in range(WARMUP + BASELINE + PER_LEVEL * len(LEVELS))]
    queue = [item.pk for item in bookings]
    lock = threading.Lock()

    def next_training():
        with lock:
            return queue.pop()

    endpoints = [
        ("dashboard", admin, "GET", "/api/dashboard", None),
        ("athletes", admin, "GET", "/api/athletes", None),
        ("schedule", admin, "GET", "/api/bookings", None),
        ("booking", client, "POST", "@training", None),
        ("report", platform, "GET", "/api/marketing?start=2026-10-01&end=2026-10-02", None),
    ]

    with psycopg.connect(host="127.0.0.1", user="sportadmin", password="testpass", dbname="sportadmin_acc") as conn:
        size = conn.execute("select pg_size_pretty(pg_database_size(current_database()))").fetchone()[0]
    volume = {"database_size": size, "athletes": Athlete.objects.count(),
              "trainings": Training.objects.count(), "bookings": Booking.objects.count(), "sessions": Session.objects.count()}
    print("Объём базы перед замерами:", volume, flush=True)

    summary = []
    for name, session, method, path, body in endpoints:
        for _ in range(WARMUP):
            target = "/api/bookings/%d" % next_training() if path == "@training" else path
            timed(session, method, target, body)
        for _ in range(BASELINE):
            target = "/api/bookings/%d" % next_training() if path == "@training" else path
            status, elapsed = timed(session, method, target, body)
            RAW.append([name, 1, round(elapsed, 1), status])
        base = [row[2] for row in RAW if row[0] == name and row[1] == 1]
        summary.append({"endpoint": name, "level": 1, "requests": BASELINE, "errors": sum(1 for row in RAW if row[0] == name and row[1] == 1 and row[3] >= 500),
                        "median": pct(base, .5), "p95": pct(base, .95), "max": max(base),
                        "rps": round(BASELINE / (sum(base) / 1000), 2), "duration": round(sum(base) / 1000, 2)})
        print(name, "level 1 median", pct(base, .5), "p95", pct(base, .95), flush=True)

        for level in LEVELS:
            results = []
            errors = [0]

            def worker(count):
                local = []
                try:
                    for _ in range(count):
                        target = "/api/bookings/%d" % next_training() if path == "@training" else path
                        status, elapsed = timed(session, method, target, body)
                        local.append((elapsed, status))
                        if status >= 500:
                            errors[0] += 1
                except Exception:
                    errors[0] += 1
                with lock:
                    results.extend(local)

            started = time.perf_counter()
            workers = [threading.Thread(target=worker, args=(PER_LEVEL // level,)) for _ in range(level)]
            for thread in workers:
                thread.start()
            for thread in workers:
                thread.join()
            duration = time.perf_counter() - started
            values = [round(item[0], 1) for item in results]
            for value, (elapsed, status) in zip(values, results):
                RAW.append([name, level, value, status])
            summary.append({"endpoint": name, "level": level, "requests": len(values), "errors": errors[0],
                            "median": pct(values, .5), "p95": pct(values, .95), "max": max(values) if values else None,
                            "rps": round(len(values) / duration, 2), "duration": round(duration, 2)})
            print(name, "level", level, "median", pct(values, .5), "p95", pct(values, .95), "rps", round(len(values) / duration, 2), flush=True)

    (ROOT / "results" / "api_load.json").write_text(json.dumps({"volume": volume, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    with (ROOT / "results" / "api_requests.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["endpoint", "level", "ms", "status"])
        writer.writerows(RAW)
    print("Готово, строк:", len(RAW))


if __name__ == "__main__":
    main()