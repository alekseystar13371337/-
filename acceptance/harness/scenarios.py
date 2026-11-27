# -*- coding: utf-8 -*-
"""Сценарии разграничения прав, документов, сессий и семейного доступа."""
import io, json, os, sys, time
from datetime import timedelta
from pathlib import Path

import stand
stand.configure()

from django.contrib.sessions.models import Session
from django.utils import timezone
from club.models import Athlete, AuditEvent, Booking, Document, FamilyAthlete, Lead, Membership, Subscription, Training
from common import Session as Api, record

IDS = json.loads((Path(__file__).resolve().parent / "data" / "ids.json").read_text(encoding="utf-8"))
PASSWORD = IDS["password"]
ROWS = []


def check(name, requirement, conditions, action, expected, passed, actual, evidence=None):
    row = record(name, requirement, conditions, action, expected, actual, "Пройдено" if passed else "Провалено", evidence)
    ROWS.append(row)
    print(("OK   " if passed else "FAIL ") + name + " | " + actual)
    return passed


def png_bytes():
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", (48, 48), (40, 90, 160)).save(buffer, format="PNG")
    return buffer.getvalue()


def login(user):
    client = Api()
    status = client.login(user, PASSWORD)
    assert status == 200, (user, status)
    return client


def main():
    a = IDS["clubs"]["a"]; b = IDS["clubs"]["b"]
    child1 = IDS["athletes"]["child1"]; child2 = IDS["athletes"]["child2"]
    stranger = IDS["athletes"]["stranger"]; foreign = IDS["athletes"]["foreign"]
    t_a1 = IDS["trainings"]["a1"]
    platform = login("platform"); admin_a = login("admin_a"); admin_b = login("admin_b")
    coach = login("coach_a"); parent = login("parent_a"); client = login("client_a")

    # 1. Платформенные и клубные разделы
    status, data, _ = platform.json("GET", "/api/leads")
    check("P-01", "ФТ-8", "Администратор платформы, клуб А", "GET /api/leads",
          "200 и список заявок", status == 200 and isinstance(data.get("items"), list), "HTTP %d, заявок %d" % (status, len(data.get("items", []))))
    status, data, _ = admin_a.json("GET", "/api/leads")
    check("P-02", "ФТ-8", "Администратор клуба А", "GET /api/leads", "403", status == 403, "HTTP %d" % status)

    # 2. Чтение и изменение записей своего и чужого клуба
    status, data, _ = admin_a.json("GET", "/api/athletes")
    ids = [row["id"] for row in data.get("items", [])]
    check("P-03", "ФТ-3, НФТ-2", "Клуб А, 4 спортсмена", "GET /api/athletes",
          "видны только спортсмены клуба А", status == 200 and child1 in ids and foreign not in ids,
          "HTTP %d, ids=%s" % (status, ids))
    status, data, _ = admin_a.json("GET", "/api/athletes/%d" % foreign)
    check("P-04", "ФТ-3", "Карточка клуба Б", "GET /api/athletes/<чужой>", "404", status == 404, "HTTP %d" % status)
    status, data, _ = admin_a.json("PATCH", "/api/athletes/%d" % foreign,
                                   {"name": "Изменено чужим клубом", "group": IDS["groups"]["b1"], "joined_on": str(timezone.localdate())})
    unchanged = Athlete.objects.get(pk=foreign).name == "Кузнецов Лев"
    check("P-05", "ФТ-3", "Карточка клуба Б", "PATCH /api/athletes/<чужой>", "404, запись не изменена",
          status == 404 and unchanged, "HTTP %d, имя в БД: %s" % (status, Athlete.objects.get(pk=foreign).name))
    status, data, _ = admin_a.json("DELETE", "/api/athletes/%d" % foreign)
    check("P-06", "ФТ-3", "Карточка клуба Б", "DELETE /api/athletes/<чужой>", "404, запись сохранена",
          status == 404 and Athlete.objects.filter(pk=foreign).exists(),
          "HTTP %d, запись существует: %s" % (status, Athlete.objects.filter(pk=foreign).exists()))
    status, data, _ = admin_b.json("GET", "/api/athletes/%d" % foreign)
    check("P-07", "ФТ-3", "Владелец карточки", "GET /api/athletes/<своя> после попыток клуба А", "200", status == 200, "HTTP %d" % status)
    status, data, _ = coach.json("POST", "/api/athletes", {"name": "Создано тренером", "group": IDS["groups"]["a1"], "joined_on": str(timezone.localdate())})
    check("P-08", "ФТ-2", "Тренер клуба А", "POST /api/athletes", "403, запись не создана",
          status == 403 and not Athlete.objects.filter(name="Создано тренером").exists(), "HTTP %d" % status)
    status, data, _ = client.json("GET", "/api/athletes")
    check("P-09", "ФТ-2", "Клиент клуба А", "GET /api/athletes", "403", status == 403, "HTTP %d" % status)

    # 3. Подмена роли и клуба в теле запроса
    status, data, _ = admin_a.json("POST", "/api/athletes", {"name": "Подмена клуба", "group": IDS["groups"]["a1"],
                                  "joined_on": str(timezone.localdate()), "club": b, "role": "admin", "is_staff": True})
    created = Athlete.objects.filter(name="Подмена клуба").first()
    check("P-10", "НФТ-2", "Клуб А, в теле указан клуб Б и роль admin", "POST /api/athletes",
          "201, запись создана в клубе А, роль не меняется", status == 201 and created and created.club_id == a,
          "HTTP %d, club_id=%s" % (status, created.club_id if created else None))
    status, data, _ = client.json("PATCH", "/api/athletes/%d" % child1, {"name": "Клиент меняет имя", "group": IDS["groups"]["a1"], "joined_on": str(timezone.localdate())})
    check("P-11", "НФТ-2", "Клиент, карточка ребёнка", "PATCH /api/athletes/<ребёнок>", "403, имя не изменено",
          status == 403 and Athlete.objects.get(pk=child1).name == "Смирнов Иван", "HTTP %d" % status)

    # 4. Документы клуба
    status, data, _ = admin_a.json("POST", "/api/documents", form=[("athlete", str(child1)), ("kind", "agreement"), ("title", "Условный договор")],
                                   raw=[("file", "fictional.png", "image/png", png_bytes())])
    doc_id = (data or {}).get("id")
    saved = Document.objects.filter(pk=doc_id).first() if doc_id else None
    encrypted = bool(saved) and png_bytes()[:16] not in bytes(saved.encrypted_file)[:64]
    check("P-12", "ФТ-6", "Администратор клуба А, PNG 48x48", "POST /api/documents", "201, файл сохранён в шифротексте",
          status == 201 and saved is not None and encrypted, "HTTP %d, id=%s, шифротекст=%s" % (status, doc_id, encrypted))
    status, data, _ = admin_b.json("GET", "/api/documents")
    foreign_docs = [row["id"] for row in (data or {}).get("items", [])]
    check("P-13", "ФТ-6, НФТ-2", "Клуб Б", "GET /api/documents", "чужой документ отсутствует",
          status == 200 and doc_id not in foreign_docs, "HTTP %d, документов %d" % (status, len(foreign_docs)))
    status, _, _ = admin_b.json("GET", "/api/documents/%d/download" % doc_id)
    check("P-14", "ФТ-6", "Клуб Б", "GET /api/documents/<чужой>/download", "404", status == 404, "HTTP %d" % status)
    status, _, _ = admin_b.json("DELETE", "/api/documents/%d" % doc_id)
    still = Document.objects.filter(pk=doc_id).exists()
    check("P-15", "ФТ-6", "Клуб Б", "DELETE /api/documents/<чужой>", "404, документ сохранён",
          status == 404 and still, "HTTP %d, документ существует: %s" % (status, still))
    status, body, _, _ = admin_a.request("GET", "/api/documents/%d/download" % doc_id)
    check("P-16", "ФТ-6", "Владелец после попытки удаления", "GET /api/documents/<свой>/download", "200 и исходные байты",
          status == 200 and body == png_bytes(), "HTTP %d, совпадение байтов: %s" % (status, body == png_bytes()))

    # 5. Отзыв членства и истечение сессии
    Membership.objects.filter(user__username="admin_a", club_id=a).update(active=False)
    status, data, _ = admin_a.json("GET", "/api/athletes")
    check("P-17", "НФТ-4", "Членство отозвано при открытой сессии", "GET /api/athletes", "403", status == 403, "HTTP %d" % status)
    fresh = Api(); status = fresh.login("admin_a", PASSWORD)
    check("P-18", "НФТ-4", "Членство отозвано", "POST /api/login", "401", status == 401, "HTTP %d" % status)
    Membership.objects.filter(user__username="admin_a", club_id=a).update(active=True)
    admin_a = login("admin_a")
    key = admin_a.cookies.get("sessionid")
    Session.objects.filter(session_key=key).update(expire_date=timezone.now() - timedelta(seconds=1))
    status, data, _ = admin_a.json("GET", "/api/athletes")
    check("P-19", "НФТ-4", "Срок сессии истёк", "GET /api/athletes с прежней cookie", "401", status == 401, "HTTP %d" % status)
    admin_a = login("admin_a")

    # 6. Семья с двумя детьми и одноимённая чужая карточка
    status, data, _ = parent.json("GET", "/api/bookings")
    linked = sorted(row["id"] for row in (data or {}).get("athletes", []))
    check("P-20", "ФТ-4", "Родитель, две карточки", "GET /api/bookings", "видны два ребёнка",
          status == 200 and linked == sorted([child1, child2]), "HTTP %d, ids=%s" % (status, linked))
    status, data, _ = parent.json("GET", "/api/bookings?athlete=%d" % child1)
    check("P-21", "ФТ-4", "Выбран первый ребёнок", "GET /api/bookings?athlete=<child1>", "200", status == 200, "HTTP %d" % status)
    status, data, _ = parent.json("POST", "/api/bookings/%d" % t_a1)
    first_booking = Booking.objects.filter(training_id=t_a1, athlete_id=child1).exists()
    check("P-22", "ФТ-4", "Запись первого ребёнка", "POST /api/bookings/<тренировка>", "201, строка в БД",
          status == 201 and first_booking, "HTTP %d, запись=%s" % (status, first_booking))
    status, data, _ = parent.json("POST", "/api/bookings/%d?athlete=%d" % (t_a1, child2))
    second_booking = Booking.objects.filter(training_id=t_a1, athlete_id=child2).exists()
    check("P-23", "ФТ-4", "Переключение на второго ребёнка", "POST /api/bookings/<тренировка>?athlete=<child2>", "201, строка в БД",
          status == 201 and second_booking, "HTTP %d, запись=%s" % (status, second_booking))
    status, data, _ = parent.json("GET", "/api/bookings?athlete=%d" % stranger)
    check("P-24", "ФТ-4, НФТ-2", "Одноимённая карточка другого ребёнка", "GET /api/bookings?athlete=<чужая>", "404", status == 404, "HTTP %d" % status)
    status, data, _ = admin_a.json("DELETE", "/api/athletes/%d/client-access" % child2)
    lost = not FamilyAthlete.objects.filter(athlete_id=child2).exists()
    status2, data2, _ = parent.json("GET", "/api/bookings?athlete=%d" % child2)
    status3, data3, _ = parent.json("GET", "/api/bookings?athlete=%d" % child1)
    check("P-25", "ФТ-4", "Отзыв доступа ко второму ребёнку", "DELETE /api/athletes/<child2>/client-access",
          "200, доступ ко второму закрыт, к первому сохранён", status == 200 and lost and status2 == 404 and status3 == 200,
          "отзыв HTTP %d, второй %d, первый %d" % (status, status2, status3))

    # 7. Штатные операции: расписание, посещаемость, абонемент
    status, data, _ = coach.json("GET", "/api/bookings")
    check("P-26", "ФТ-5", "Тренер клуба А", "GET /api/bookings", "200, расписание не пустое",
          status == 200 and len(data.get("items", [])) > 0, "HTTP %d, занятий %d" % (status, len(data.get("items", []))))
    status, data, _ = coach.json("POST", "/api/attendance/%d" % IDS["past_training"], {"marks": {str(child1): "present"}})
    marked = __import__("club.models", fromlist=["Attendance"]).Attendance.objects.filter(training_id=IDS["past_training"], athlete_id=child1, status="present").exists()
    check("P-27", "ФТ-5", "Тренер, прошедшее занятие", "POST /api/attendance/<pk>", "200, отметка сохранена",
          status == 200 and marked, "HTTP %d, отметка=%s" % (status, marked))
    status, data, _ = admin_a.json("GET", "/api/subscriptions")
    plan = [row for row in (data or {}).get("items", []) if row["id"] == IDS["subscription"]]
    check("P-28", "ФТ-7", "Абонемент ребёнка", "GET /api/subscriptions", "200, оплачено 300000 из 450000",
          status == 200 and plan and plan[0].get("paid_minor") == 300000, "HTTP %d, данные=%s" % (status, plan[:1]))
    status, data, _ = admin_b.json("GET", "/api/subscriptions/%d/entries" % IDS["subscription"])
    check("P-29", "ФТ-7, НФТ-2", "Клуб Б", "GET /api/subscriptions/<чужой>/entries", "404", status == 404, "HTTP %d" % status)

    print("")
    print("Всего проверок: %d, пройдено: %d, провалено: %d" % (len(ROWS), sum(r["status"] == "Пройдено" for r in ROWS), sum(r["status"] == "Провалено" for r in ROWS)))
    out = Path(__file__).resolve().parent / "results" / "scenarios.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ROWS, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()