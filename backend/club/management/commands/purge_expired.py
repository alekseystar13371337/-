from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from club.models import FunnelEvent, Lead, ReportSnapshot


class Command(BaseCommand):
    help = "Удаляет записи по утверждённым срокам. Без --apply показывает только количество."

    def add_arguments(self, parser):
        parser.add_argument("--event-days", required=True, type=int)
        parser.add_argument("--closed-lead-days", required=True, type=int)
        parser.add_argument("--report-days", required=True, type=int)
        parser.add_argument("--apply", action="store_true")

    @transaction.atomic
    def handle(self, *args, **options):
        now = timezone.now()
        if any(options[key] < 1 for key in ("event_days", "closed_lead_days", "report_days")):
            raise CommandError("Сроки указываются в днях и должны быть положительными.")
        queries = {
            "События": FunnelEvent.objects.filter(created_at__lt=now - timedelta(days=options["event_days"])),
            "Закрытые заявки": Lead.objects.filter(status="closed", updated_at__lt=now - timedelta(days=options["closed_lead_days"])),
            "Отчёты": ReportSnapshot.objects.filter(fetched_at__lt=now - timedelta(days=options["report_days"])),
        }
        for label, queryset in queries.items():
            count = queryset.delete()[0] if options["apply"] else queryset.count()
            self.stdout.write(f"{label}: {count}")
