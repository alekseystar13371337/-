from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from club.models import (
    Athlete, Attendance, ClientProfile, Club, Coach, FamilyAthlete, Group, Integration, Lead,
    Membership, Subscription, SubscriptionEntry, Training,
)


class Command(BaseCommand):
    help = "Заполняет локальную базу вымышленными данными «Спорт-Админ.РФ»."

    def add_arguments(self, parser):
        parser.add_argument("--client-only", action="store_true")
        parser.add_argument("--enable-demo-directory", action="store_true")

    def seed_client(self, club):
        user = get_user_model().objects.filter(username="demo_client").first()
        if user is None:
            athlete = Athlete.objects.filter(club=club, membership__isnull=True).order_by("pk").first()
            if athlete is None:
                return
            user = get_user_model().objects.create_user(username="demo_client", password="ClientDemo2026!")
            Membership.objects.create(user=user, club=club, role=Membership.Role.CLIENT, athlete=athlete)
        profile, _ = ClientProfile.objects.get_or_create(user=user)
        primary = Membership.objects.filter(user=profile.user, club=club, active=True, role="client", athlete__isnull=False).first()
        if not primary:
            return
        self.seed_family_and_subscriptions(primary)
        other, created = Club.objects.get_or_create(name="Клуб «Вектор»", defaults={"city":"Москва","public_signup":True})
        second_admin, admin_created = get_user_model().objects.get_or_create(username="demo_vector",defaults={"first_name":"Администратор клуба «Вектор»"})
        if admin_created:
            second_admin.set_password("VectorDemo2026!")
            second_admin.save(update_fields=["password"])
            Membership.objects.create(user=second_admin,club=other,role=Membership.Role.ADMIN)
        if not created:
            return
        coach = Coach.objects.create(club=other,name="Михаил Озеров",specialty="Общая физическая подготовка")
        group = Group.objects.create(club=other,name="Функциональная подготовка",coach=coach,capacity=12)
        athlete = Athlete.objects.create(club=other,group=group,name="Ева Крылова",joined_on=timezone.localdate())
        Membership.objects.create(user=user,club=other,role=Membership.Role.CLIENT,athlete=athlete)
        starts = timezone.localtime().replace(hour=18,minute=0,second=0,microsecond=0) + timedelta(days=2)
        Training.objects.create(club=other,group=group,starts_at=starts,duration=60,room="Основной зал")

    def seed_family_and_subscriptions(self, member):
        today = timezone.localdate()
        group = Group.objects.filter(club=member.club).exclude(pk=member.athlete.group_id).order_by("pk").first()
        if group:
            second, created = Athlete.objects.get_or_create(
                club=member.club, name="Саша Крылова · демо",
                defaults={"group":group,"joined_on":today},
            )
            if created:
                FamilyAthlete.objects.create(membership=member,athlete=second)
        if not Subscription.objects.filter(athlete=member.athlete).exists():
            plan = Subscription.objects.create(
                athlete=member.athlete, name="Демо · 8 тренировок", starts_on=today-timedelta(days=7),
                ends_on=today+timedelta(days=23), visit_limit=8, price_minor=450000,
            )
            SubscriptionEntry.objects.create(
                subscription=plan, kind="payment", amount_minor=300000,
                operation=UUID("37c8f3d0-1dcd-4d2c-9f6b-e78283b72839"),
            )

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO:
            raise CommandError("Демонстрационное заполнение запрещено в рабочем контуре.")
        if options["client_only"]:
            club = Club.objects.filter(name="Клуб «Импульс»").first()
            if club:
                if options["enable_demo_directory"]:
                    Club.objects.filter(pk=club.pk).update(city="Москва",public_signup=True)
                self.seed_client(club)
            return
        club, _ = Club.objects.get_or_create(name="Клуб «Импульс»", defaults={"city":"Москва","public_signup":True})
        names = [("Алина Ветрова", "Чирлидинг"), ("Даниил Соколов", "Акробатика"), ("Вера Никольская", "Хореография")]
        coaches = [Coach.objects.get_or_create(club=club, name=name, defaults={"specialty": skill})[0] for name, skill in names]
        users = [("demo", "SportDemo2026!", "Администратор", True, None), ("coach", "CoachDemo2026!", "Тренер", False, coaches[0])]
        for username, password, name, staff, coach in users:
            user, created = get_user_model().objects.get_or_create(username=username, defaults={"first_name": name, "is_staff": staff})
            if created:
                user.set_password(password)
                user.save(update_fields=["password"])
                Membership.objects.create(user=user, club=club, role="admin" if staff else "coach", coach=coach)
        today = timezone.localdate()
        now = timezone.localtime().replace(hour=18, minute=0, second=0, microsecond=0)
        groups = ["Чирлидинг · Юниоры", "Акробатика · Базовая", "Чир-данс · Старт"]
        sample = [
            "Ева Крылова", "Мария Белова", "София Зимина", "Дарья Волкова", "Анна Орлова", "Полина Сафина",
            "Иван Лебедев", "Артём Лисин", "Кирилл Чернов", "Фёдор Гущин", "Виктория Жукова", "Нина Рыжова",
            "Элина Голубева", "Алиса Фомина", "Милана Котова", "Елизавета Снегирёва", "Ольга Мельник", "Кира Зорина",
            "Майя Туманова", "Алёна Куликова", "Саша W. Демидова",
        ]
        for index, group_name in enumerate(groups):
            group, _ = Group.objects.get_or_create(club=club, name=group_name, defaults={"coach": coaches[index], "capacity": 10 + 2 * index})
            roster = []
            for number, name in enumerate(sample[index * 7:index * 7 + 7]):
                athlete, _ = Athlete.objects.get_or_create(club=club, name=name, defaults={"group": group, "joined_on": today - timedelta(days=(number * 4 + index * 3 + 2))})
                if athlete.group_id == group.pk:
                    roster.append(athlete)
            for offset in (-11, -8, -4, -2, 1, 3, 6):
                training, created = Training.objects.get_or_create(club=club, group=group, starts_at=now.replace(hour=16 + index) + timedelta(days=offset), defaults={"duration": 75, "room": f"Зал {index + 1}"})
                if created and offset < 0:
                    Attendance.objects.bulk_create([
                        Attendance(training=training, athlete=athlete, status="absent" if (number + offset + index) % 7 == 0 else "present")
                        for number, athlete in enumerate(roster)
                    ])
        Lead.objects.get_or_create(email="demo-club@example.invalid", defaults={"name": "Демо-заявитель", "organization": "Спортклуб «Вектор»", "consent_version": settings.POLICY_VERSION})
        Integration.objects.get_or_create(club=None)
        self.seed_client(club)
        self.stdout.write(self.style.SUCCESS("Демонстрационные данные готовы."))
