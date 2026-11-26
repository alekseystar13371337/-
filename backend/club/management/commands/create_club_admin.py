from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from club.models import Club, Membership


class Command(BaseCommand):
    help = "Создаёт клуб и учётную запись администратора."

    def add_arguments(self, parser):
        parser.add_argument("club")
        parser.add_argument("username")
        parser.add_argument("--platform", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        user = get_user_model()(username=options["username"], is_staff=options["platform"])
        password = getpass("Новый пароль: ")
        if len(password) < 14 or password != getpass("Повторите пароль: "):
            raise CommandError("Пароли должны совпадать и содержать от 14 символов.")
        try:
            validate_password(password, user)
            user.full_clean(exclude=["password"])
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from None
        user.set_password(password)
        user.save()
        club = Club(name=options["club"])
        club.full_clean()
        club.save()
        Membership.objects.create(user=user, club=club, role="admin")
        self.stdout.write(self.style.SUCCESS("Клуб и администратор созданы."))
