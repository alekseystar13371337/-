# -*- coding: utf-8 -*-
"""Заполнение отдельной базы испытаний двумя вымышленными клубами."""
import json
from datetime import timedelta
from pathlib import Path
from uuid import UUID

import stand

stand.configure()

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from club.models import (Athlete, ClientProfile, Club, Coach, Document, FamilyAthlete, Group, Integration,
                         Lead, Membership, Subscription, SubscriptionEntry, Training)

PASSWORD = "Acceptance2026!Pass"
HERE = Path(__file__).resolve().parent
OUT = HERE / "data" / "ids.json"


def user(username, first_name, staff=False):
    record, _ = get_user_model().objects.get_or_create(username=username, defaults={"first_name": first_name, "is_staff": staff})
    record.set_password(PASSWORD)
    record.is_staff = staff
    record.save()
    return record


def main():
    call_command("flush", interactive=False, verbosity=0)
    club_a = Club.objects.create(name="Клуб «Импульс»", city="Москва", public_signup=True)
    club_b = Club.objects.create(name="Клуб «Вектор»", city="Казань", public_signup=True)
    club_c = Club.objects.create(name="Сервисная организация", city="Москва", public_signup=False)

    platform = user("platform", "Администратор платформы", staff=True)
    admin_a = user("admin_a", "Администратор Импульса")
    coach_a = user("coach_a", "Тренер Импульса")
    parent_a = user("parent_a", "Родитель Смирнов")
    client_a = user("client_a", "Клиент Петров")
    admin_b = user("admin_b", "Администратор Вектора")
    race1 = user("race1", "Гонщик Первый")
    race2 = user("race2", "Гонщик Второй")

    Membership.objects.create(user=platform, club=club_c, role="admin")
    Membership.objects.create(user=admin_a, club=club_a, role="admin")
    Membership.objects.create(user=admin_b, club=club_b, role="admin")
    trainer = Coach.objects.create(club=club_a, name="Тренер Импульса", specialty="Чир спорт")
    Membership.objects.create(user=coach_a, club=club_a, role="coach", coach=trainer)
    trainer_b = Coach.objects.create(club=club_b, name="Тренер Вектора", specialty="Акробатика")

    group_a1 = Group.objects.create(club=club_a, name="Чирлидинг · Юниоры", coach=trainer, capacity=10)
    group_a2 = Group.objects.create(club=club_a, name="Акробатика · Базовая", coach=trainer, capacity=10)
    group_a3 = Group.objects.create(club=club_a, name="Группа с одним местом", coach=trainer, capacity=1)
    group_b1 = Group.objects.create(club=club_b, name="Функциональная подготовка", coach=trainer_b, capacity=5)

    today = timezone.localdate()
    child1 = Athlete.objects.create(club=club_a, group=group_a1, name="Смирнов Иван", joined_on=today)
    child2 = Athlete.objects.create(club=club_a, group=group_a1, name="Смирнова Анна", joined_on=today)
    stranger = Athlete.objects.create(club=club_a, group=group_a2, name="Смирнов Иван", joined_on=today)
    other = Athlete.objects.create(club=club_a, group=group_a1, name="Петров Олег", joined_on=today)
    foreign = Athlete.objects.create(club=club_b, group=group_b1, name="Кузнецов Лев", joined_on=today)
    race_a = Athlete.objects.create(club=club_a, group=group_a3, name="Гонщик Первый", joined_on=today)
    race_b = Athlete.objects.create(club=club_a, group=group_a3, name="Гонщик Второй", joined_on=today)

    parent_member = Membership.objects.create(user=parent_a, club=club_a, role="client", athlete=child1)
    ClientProfile.objects.create(user=parent_a)
    FamilyAthlete.objects.create(membership=parent_member, athlete=child2)
    Membership.objects.create(user=client_a, club=club_a, role="client", athlete=other)
    ClientProfile.objects.create(user=client_a)
    for racer, card in ((race1, race_a), (race2, race_b)):
        Membership.objects.create(user=racer, club=club_a, role="client", athlete=card)
        ClientProfile.objects.create(user=racer)

    now = timezone.localtime().replace(hour=18, minute=0, second=0, microsecond=0)
    trainings = {}
    for key, group in (("a1", group_a1), ("a2", group_a2), ("a3", group_a3), ("b1", group_b1)):
        trainings[key] = Training.objects.create(club=group.club, group=group, starts_at=now + timedelta(days=2), duration=60, room="Зал")
    past = Training.objects.create(club=club_a, group=group_a1, starts_at=now - timedelta(days=3), duration=60, room="Зал")

    plan = Subscription.objects.create(athlete=child1, name="Испытательный абонемент", starts_on=today - timedelta(days=7),
                                       ends_on=today + timedelta(days=23), visit_limit=8, price_minor=450000)
    SubscriptionEntry.objects.create(subscription=plan, kind="payment", amount_minor=300000,
                                     operation=UUID("11111111-1111-4111-8111-111111111111"))
    Lead.objects.create(name="Заявка стенда", organization="Клуб «Пробный»", email="lead@example.invalid",
                        consent_version="acceptance-2026")
    Integration.objects.create(club=club_a, mode="DEMO", counter_id="90000001")

    ids = {
        "clubs": {"a": club_a.pk, "b": club_b.pk, "c": club_c.pk},
        "users": {"platform": platform.pk, "admin_a": admin_a.pk, "coach_a": coach_a.pk, "parent_a": parent_a.pk,
                  "client_a": client_a.pk, "admin_b": admin_b.pk},
        "groups": {"a1": group_a1.pk, "a2": group_a2.pk, "a3": group_a3.pk, "b1": group_b1.pk},
        "athletes": {"child1": child1.pk, "child2": child2.pk, "stranger": stranger.pk, "other": other.pk,
                     "foreign": foreign.pk, "race_a": race_a.pk, "race_b": race_b.pk},
        "trainings": {key: value.pk for key, value in trainings.items()},
        "past_training": past.pk,
        "subscription": plan.pk,
        "password": PASSWORD,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(ids, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(ids, ensure_ascii=False))


if __name__ == "__main__":
    main()