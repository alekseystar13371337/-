from decimal import Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from club.http import ApiError
from club.marketing import period, platform_direct, platform_metrika, safe_external
from club.models import Integration


class Command(BaseCommand):
    help = "Сверяет живой отчёт клуба с агрегатами из кабинета Яндекса за закрытый период."

    def add_arguments(self, parser):
        parser.add_argument("--club", type=int, required=True, help="Внутренний номер клуба")
        parser.add_argument("--source", choices=["metrika", "direct"], required=True)
        parser.add_argument("--start", required=True, help="Дата в формате ГГГГ-ММ-ДД")
        parser.add_argument("--end", required=True)
        parser.add_argument("--visits", type=int)
        parser.add_argument("--users", type=int)
        parser.add_argument("--clicks", type=int)
        parser.add_argument("--cost", help="Расход с НДС в валюте аккаунта, десятичная точка")

    def handle(self, **opts):
        try:
            start, end = period(opts)
        except ApiError as error:
            raise CommandError(error.message) from None
        if end >= timezone.localdate():
            raise CommandError("Выберите завершённый период.")
        config = Integration.objects.filter(club_id=opts["club"], mode="LIVE").first()
        if config is None:
            raise CommandError("Клуб не подключён в режиме LIVE.")
        web = opts["source"] == "metrika"
        keys = ("visits", "users") if web else ("clicks", "cost")
        expected = {}
        for key in keys:
            try:
                value = Decimal(str(opts[key]))
                if not value.is_finite() or value < 0:
                    raise ValueError
                expected[key] = value
            except (InvalidOperation, ValueError):
                raise CommandError(f"Укажите контрольное значение --{key}.") from None
        adapter = platform_metrika if web else platform_direct
        report, error = safe_external(lambda: adapter(config, start, end))
        if error:
            raise CommandError(error)
        actual = report["kpis"] if web else report["totals"]
        if any(actual.get(key) is None for key in keys):
            raise CommandError("Поступил неполный отчёт.")
        values = {key: Decimal(str(actual[key])) for key in keys}
        self.stdout.write(f'{timezone.now().isoformat()} {opts["source"]} {start} .. {end}')
        for key in keys:
            self.stdout.write(f"{key}: API {values[key]}, кабинет {expected[key]}")
        if any(values[k] != expected[k] for k in keys):
            raise CommandError("Расхождение с кабинетом. Проверьте период, отбор, валюту и НДС.")
        if all(v == 0 for v in values.values()):
            raise CommandError("Нулевой период не подтверждает обработку непустой статистики.")
        self.stdout.write("Сверка агрегатов пройдена.")

