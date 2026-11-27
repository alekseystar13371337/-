import io
from unittest.mock import patch
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from .models import Club, Integration
from .management.commands import verify_yandex_report as probe


class LiveAcceptanceTests(TestCase):
    def setUp(self):
        c = Club.objects.create(name="Клуб сверки")
        self.cfg = Integration.objects.create(club=c, mode="LIVE")
        self.args = ["--club", str(c.pk), "--start", "2025-01-01", "--end", "2025-01-02"]

    def invoke(self, *args):
        stream = io.StringIO()
        call_command("verify_yandex_report", *self.args, *args, stdout=stream)
        return stream.getvalue()

    @patch.object(probe, "platform_metrika")
    def test_matching_visits_and_users(self, adapter):
        adapter.return_value = {"kpis":{"visits":10, "users":8}}
        self.assertIn("Сверка агрегатов пройдена",self.invoke("--source","metrika","--visits","10","--users","8"))

    @patch.object(probe, "platform_direct")
    def test_mismatch_and_empty_rejected(self, adapter):
        adapter.return_value={"totals":{"clicks":10,"cost":110.25}}
        with self.assertRaises(CommandError):
            self.invoke("--source","direct","--clicks","10","--cost","110.24")
        adapter.return_value={"totals":{"clicks":0,"cost":0}}
        with self.assertRaises(CommandError):
            self.invoke("--source","direct","--clicks","0","--cost","0")

    @patch.object(probe, "platform_direct")
    def test_demo_does_not_call_api(self, adapter):
        self.cfg.mode="DEMO"
        self.cfg.save()
        with self.assertRaises(CommandError):
            self.invoke("--source","direct","--clicks","10","--cost","110.25")
        adapter.assert_not_called()

