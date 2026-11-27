import io
from datetime import timedelta
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from .marketing import platform_direct
from .models import Athlete, AuditEvent, Club, Coach, Document, Group, Integration, Lead, Membership, Training


def png():
    out = io.BytesIO()
    Image.new("RGB", (80, 45), "navy").save(out, "PNG")
    return out.getvalue()


@override_settings(DATA_KEYS=[Fernet.generate_key().decode()], DEMO=True, DOCUMENTS_ENABLED=True,
                   PUBLIC_LEADS_ENABLED=True, POLICY_VERSION="test-1", MEDICAL_ENABLED=False)
class ClubTests(TestCase):
    def setUp(self):
        self.club = Club.objects.create(name="Клуб А")
        self.foreign = Club.objects.create(name="Клуб Б")
        self.coach = Coach.objects.create(name="Тренер А", specialty="Акробатика", club=self.club)
        self.group = Group.objects.create(club=self.club, coach=self.coach, name="Группа А", capacity=12)
        outsider = Coach.objects.create(name="Тренер Б", specialty="Чирлидинг", club=self.foreign)
        self.foreign_group = Group.objects.create(club=self.foreign, coach=outsider, name="Группа Б", capacity=10)
        self.athlete = Athlete.objects.create(club=self.club, group=self.group, name="Спортсмен А", joined_on=timezone.localdate())
        self.admin_user = self.user("administrator", self.club, staff=True)
        self.trainer_user = self.user("trainer", self.club, coach=self.coach)
        self.other_user = self.user("foreign", self.foreign)
        self.admin = Client()
        self.admin.force_login(self.admin_user)

    def user(self, username, club, staff=False, coach=None):
        user = get_user_model().objects.create_user(username=username, password="DummyTestOnly2030!", is_staff=staff)
        Membership.objects.create(user=user, club=club, role="coach" if coach else "admin", coach=coach)
        return user

    def upload(self, upload=None, kind="agreement"):
        upload = upload or SimpleUploadedFile("test_fictional.png", png(), content_type="image/png")
        return self.admin.post("/api/documents", {"athlete": self.athlete.pk, "kind": kind, "title": "Условный договор", "file": upload})

    def test_upload_download_permissions_encryption_and_audit(self):
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.content)
        doc = Document.objects.get(pk=response.json()["id"])
        self.assertNotEqual(bytes(doc.encrypted_file), png())
        url = f"/api/documents/{doc.pk}/download"
        anonymous = Client()
        self.assertEqual(anonymous.get(url).status_code, 401)
        anonymous.force_login(self.trainer_user)
        self.assertEqual(anonymous.get(url).status_code, 403)
        anonymous.force_login(self.other_user)
        self.assertEqual(anonymous.get(url).status_code, 404)
        download = self.admin.get(url)
        self.assertEqual(download.content, png())
        self.assertTrue(download["Content-Disposition"].startswith("attachment;"))
        self.assertEqual(download["Cache-Control"], "no-store")
        self.assertEqual(self.admin.delete(f"/api/documents/{doc.pk}").status_code, 200)
        self.assertEqual(list(AuditEvent.objects.values_list("action", flat=True)), ["document.upload", "document.download", "document.delete"])

    def test_reject_fake_file_medical_and_unsigned_write(self):
        self.assertEqual(self.upload(SimpleUploadedFile("fake.pdf", b"<html>", content_type="application/pdf")).status_code, 400)
        self.assertEqual(self.upload(kind="medical").status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin_user)
        token = client.get("/api/session").json()["csrf"]
        self.assertEqual(client.post("/api/documents", {}).status_code, 403)
        self.assertEqual(client.post("/api/documents", {}, HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN="https://untrusted.example").status_code, 403)
        self.assertEqual(Document.objects.count(), 0)

    def test_club_scope_and_attendance_saved_from_trainer(self):
        invalid = {"name": "Тест", "group": self.foreign_group.pk, "joined_on": str(timezone.localdate())}
        response = self.admin.post("/api/athletes", invalid, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        training = Training.objects.create(club=self.club, group=self.group, starts_at=timezone.now() - timedelta(hours=1), duration=60, room="Зал А")
        coach = Client()
        coach.force_login(self.trainer_user)
        status = coach.post(f"/api/attendance/{training.pk}", {"marks": {self.athlete.pk: "present"}}, content_type="application/json")
        self.assertEqual(status.status_code, 200, status.content)
        self.assertEqual(self.admin.get("/api/dashboard").json()["attendance"], 100)
        self.assertEqual(coach.delete(f"/api/athletes/{self.athlete.pk}").status_code, 403)

    def test_lead_consent_and_public_funnel(self):
        client = Client()
        data = {"name": "Тест", "email": "test@example.invalid", "organization": "Тестовый клуб"}
        self.assertEqual(client.post("/api/lead", data, content_type="application/json").status_code, 400)
        self.assertEqual(client.post("/api/event", {"event": "visit"}, content_type="application/json").status_code, 403)
        client.post("/api/analytics-choice", {"enabled": True}, content_type="application/json")
        for event in ("visit", "cta"):
            self.assertEqual(client.post("/api/event", {"event": event}, content_type="application/json").status_code, 200)
        self.assertEqual(client.post("/api/lead", {**data, "consent": True}, content_type="application/json").status_code, 201)
        self.assertEqual(Lead.objects.get().consent_version, "test-1")
        result = self.admin.get("/api/marketing").json()
        self.assertEqual(result["mode"], "DEMO")
        self.assertEqual([item["visits"] for item in result["funnel"]["steps"]], [1, 1, 1])

    def test_integration_tokens_never_returned_and_live_empty(self):
        token = "fictional-test-token"
        fields = {"mode": "LIVE", "counter_id": "12345", "metrika_goal": "", "direct_login": "", "metrika_token": token}
        saved = self.admin.post("/api/integrations", fields, content_type="application/json")
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn(token.encode(), saved.content)
        self.assertNotEqual(bytes(Integration.objects.get().metrika_token), token.encode())
        report = self.admin.get("/api/marketing").json()
        self.assertEqual(report["mode"], "LIVE")
        self.assertIsNone(report["metrika"])
        self.assertIsNone(report["direct"])

    @patch("club.marketing.campaigns")
    @patch("club.marketing.yandex")
    def test_direct_report_parses_goal_and_budgets(self, yandex, campaigns):
        yandex.return_value = (
            "CampaignId\tCampaignName\tDate\tImpressions\tClicks\tCost\tConversions_42_AUTO\n"
            "17\tТестовая\t2026-11-20\t1000\t40\t800.25\t4\n"
            "17\tТестовая\t2026-11-21\t2000\t20\t600.00\t2\n"
        )
        campaigns.return_value = {"Campaigns": [{"Id": 17, "Name": "Тестовая", "DailyBudget": {"Amount": 100000000}}]}
        config = Integration(mode="LIVE", direct_token=Fernet(self.settings_key()).encrypt(b"fake-direct-test-token"), metrika_goal="42")
        report = platform_direct(config, "2026-11-20", "2026-11-21")
        self.assertEqual(report["totals"]["cost"], 1400.25)
        self.assertEqual(report["totals"]["ctr"], 2.0)
        self.assertEqual(report["totals"]["cpa"], 233.38)
        self.assertEqual(report["campaigns"][0]["daily_budget"], 100)
        self.assertEqual(yandex.call_args.args[2]["params"]["AttributionModels"], ["AUTO"])
        self.assertEqual(yandex.call_args.args[2]["params"]["Goals"], ["42"])
        for key in ("cac", "roas", "romi"):
            self.assertIsNone(report["totals"][key])
        from .marketing import ReportError
        yandex.return_value = yandex.return_value.replace("Conversions_42_AUTO", "Conversions_42_LYDC")
        with self.assertRaises(ReportError):
            platform_direct(config, "2026-11-20", "2026-11-21")

    @staticmethod
    def settings_key():
        from django.conf import settings
        return settings.DATA_KEYS[0]
