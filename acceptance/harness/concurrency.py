# -*- coding: utf-8 -*-
"""Конкурентная запись: два одновременных POST на одно занятие с одним местом."""
import json, threading, time
from datetime import timedelta
from pathlib import Path

import psycopg

import stand
stand.configure()

from django.utils import timezone
from club.models import Booking, Training
from common import Session as Api, record

IDS = json.loads((Path(__file__).resolve().parent / "data" / "ids.json").read_text(encoding="utf-8"))
PASSWORD = IDS["password"]
GROUP = IDS["groups"]["a3"]
CLUB = IDS["clubs"]["a"]
ROWS = []


class BackendSampler(threading.Thread):
    """Считает одновременные соединения к базе во время гонки."""

    def __init__(self):
        super().__init__(daemon=True)
        self.stop = threading.Event()
        self.maximum = 0
        self.samples = 0

    def run(self):
        conn = psycopg.connect(host="127.0.0.1", port=5432, user="sportadmin", password="testpass", dbname="sportadmin_acc")
        try:
            while not self.stop.is_set():
                with conn.cursor() as cur:
                    cur.execute("select count(*) from pg_stat_activity where datname=%s and pid<>pg_backend_pid()", ("sportadmin_acc",))
                    value = cur.fetchone()[0]
                self.maximum = max(self.maximum, value)
                self.samples += 1
                time.sleep(0.001)
        finally:
            conn.close()


def race(client_a, client_b, path):
    gate = threading.Barrier(2)
    results = []

    def call(client):
        gate.wait()
        status, data, elapsed = client.json("POST", path)
        results.append((status, elapsed, (data or {}).get("error", "")))

    threads = [threading.Thread(target=call, args=(client,)) for client in (client_a, client_b)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(results, key=lambda item: item[0])


def blocked_sessions(conn):
    with conn.cursor() as cur:
        cur.execute("select count(*) from pg_stat_activity where datname=%s and wait_event_type='Lock'", ("sportadmin_acc",))
        return cur.fetchone()[0]


def witness(label, clients):
    """Держит блокировку клуба снаружи и считает ожидающие соединения приложения."""
    training = Training.objects.create(club_id=CLUB, group_id=GROUP, starts_at=timezone.now() + timedelta(days=5),
                                       duration=60, room="Зал ожидания")
    holder = psycopg.connect(host="127.0.0.1", port=5432, user="sportadmin", password="testpass", dbname="sportadmin_acc")
    holder.autocommit = False
    with holder.cursor() as cur:
        cur.execute("select id from club_club where id=%s for update", (CLUB,))
    results = []
    gate = threading.Barrier(len(clients))

    def call(client):
        gate.wait()
        status, data, elapsed = client.json("POST", "/api/bookings/%d" % training.pk)
        results.append((status, elapsed))

    threads = [threading.Thread(target=call, args=(client,)) for client in clients]
    for thread in threads:
        thread.start()
    time.sleep(0.3)
    waiting = 0
    monitor = psycopg.connect(host="127.0.0.1", port=5432, user="sportadmin", password="testpass", dbname="sportadmin_acc")
    try:
        for _ in range(60):
            waiting = max(waiting, blocked_sessions(monitor))
            if waiting >= len(clients):
                break
            time.sleep(0.02)
    finally:
        monitor.close()
    holder.commit(); holder.close()
    for thread in threads:
        thread.join()
    rows = Booking.objects.filter(training=training).count()
    statuses = sorted(status for status, _ in results)
    print("%s: ожидающих соединений %d, ответы %s, строк %d" % (label, waiting, statuses, rows))
    return {"label": label, "waiting": waiting, "statuses": statuses, "rows": rows,
            "ms": [round(elapsed, 1) for _, elapsed in results]}


def main():
    client_a = Api(); client_b = Api(); client_same = Api()
    assert client_a.login("race1", PASSWORD) == 200
    assert client_b.login("race2", PASSWORD) == 200
    assert client_same.login("race1", PASSWORD) == 200

    different = []
    for number in range(12):
        training = Training.objects.create(club_id=CLUB, group_id=GROUP, starts_at=timezone.now() + timedelta(days=3, minutes=number),
                                           duration=60, room="Зал гонок")
        sampler = BackendSampler(); sampler.start()
        results = race(client_a, client_b, "/api/bookings/%d" % training.pk)
        sampler.stop.set(); sampler.join()
        rows = Booking.objects.filter(training=training).count()
        different.append({"training": training.pk, "results": [r[0] for r in results], "rows": rows,
                          "backend_max": sampler.maximum, "ms": [round(r[1], 1) for r in results]})

    same = []
    for number in range(12):
        training = Training.objects.create(club_id=CLUB, group_id=GROUP, starts_at=timezone.now() + timedelta(days=4, minutes=number),
                                           duration=60, room="Зал гонок")
        sampler = BackendSampler(); sampler.start()
        results = race(client_a, client_same, "/api/bookings/%d" % training.pk)
        sampler.stop.set(); sampler.join()
        rows = Booking.objects.filter(training=training).count()
        same.append({"training": training.pk, "results": [r[0] for r in results], "rows": rows,
                     "backend_max": sampler.maximum, "ms": [round(r[1], 1) for r in results]})

    def summarize(name, items, expected):
        ok = sum(1 for item in items if item["results"] == expected and item["rows"] == 1)
        parallel = sum(1 for item in items if item["backend_max"] >= 2)
        total_ms = [value for item in items for value in item["ms"]]
        print("%s: %d из %d гонок с парой %s, одна строка во всех, два соединения зафиксированы в %d гонках, максимум %d" % (
            name, ok, len(items), expected, parallel, max(item["backend_max"] for item in items)))
        record(name, "ФТ-5, НФТ-3",
               "PostgreSQL 16.16, Waitress 8 потоков, занятие с одним местом, 12 гонок",
               "Два одновременных POST после барьера", "пара %s и одна строка в БД" % expected,
               "%d из %d гонок; строк всегда %d" % (ok, len(items), sum(item["rows"] for item in items) // len(items)),
               "Пройдено" if ok == len(items) else "Провалено",
               {"expected": expected, "races": items, "parallel_observed": parallel,
                "max_ms": max(total_ms), "median_ms": sorted(total_ms)[len(total_ms)//2]})
        return ok

    witnessed = [witness("C-03", [client_a, client_b]), witness("C-04", [client_a, client_same])]
    ok1 = summarize("C-01", different, [201, 409])
    ok2 = summarize("C-02", same, [200, 201])
    out = Path(__file__).resolve().parent / "results" / "concurrency.json"
    out.write_text(json.dumps({"different": different, "same": same, "witness": witnessed}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Итог: %d из 24 гонок подтвердили ожидаемое поведение" % (ok1 + ok2))


if __name__ == "__main__":
    main()