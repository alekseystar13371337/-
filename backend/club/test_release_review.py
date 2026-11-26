from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest import skipUnless
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from .files import scan
from .http import ApiError, lock_club
from .models import Athlete, AuditEvent, Booking, Club, Coach, Document, FunnelEvent, Group, Lead, Membership, Training
from .tests import png


def prepare_club(name, capacity=3):
    club = Club.objects.create(name=name)
    coach = Coach.objects.create(club=club, name="Тестовый тренер", specialty="Чир спорт")
    group = Group.objects.create(club=club, coach=coach, name="Тестовая группа", capacity=capacity)
    return club, coach, group


def add_member(username, club, role, **fields):
    user = get_user_model().objects.create_user(username=username)
    return Membership.objects.create(user=user, club=club, role=role, **fields)


def athlete(group, name="Вымышленный спортсмен"):
    return Athlete.objects.create(club=group.club, group=group, name=name, joined_on=timezone.localdate())


def signed_in(member):
    client = Client()
    client.force_login(member.user)
    return client


@override_settings(DATA_KEYS=[Fernet.generate_key().decode()], DOCUMENTS_ENABLED=True, MEDICAL_ENABLED=False, DEMO=True)
class ReleaseAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.club, cls.coach, group = prepare_club("Проверка прав А")
        other, _, foreign_group = prepare_club("Проверка прав Б")
        cls.local_athlete = athlete(group)
        cls.foreign_athlete = athlete(foreign_group)
        cls.admin_member = add_member("review-admin-a", cls.club, "admin")
        cls.foreign_member = add_member("review-admin-b", other, "admin")
        cls.coach_member = add_member("review-coach", cls.club, "coach", coach=cls.coach)
        cls.client_member = add_member("review-client", cls.club, "client", athlete=cls.local_athlete)

    def upload(self, club_client, owner, file=None):
        file = file or SimpleUploadedFile("fictional.png", png(), content_type="image/png")
        return club_client.post("/api/documents", {"athlete":owner.pk, "kind":"agreement", "title":"Условный договор", "file":file})

    def test_other_club_record_cannot_be_read_modified_or_deleted(self):
        local = signed_in(self.admin_member)
        route = f"/api/athletes/{self.foreign_athlete.pk}"
        new = {"name":"Попытка изменения", "group":self.foreign_athlete.group_id, "joined_on":str(timezone.localdate())}
        self.assertNotIn(self.foreign_athlete.pk, [row["id"] for row in local.get("/api/athletes").json()["items"]])
        self.assertEqual(local.patch(route, new, content_type="application/json").status_code, 404)
        self.assertEqual(local.delete(route).status_code, 404)
        self.foreign_athlete.refresh_from_db()
        self.assertNotEqual(self.foreign_athlete.name, new["name"])

    def test_other_club_document_cannot_be_listed_downloaded_or_deleted(self):
        other = signed_in(self.foreign_member)
        saved = self.upload(other, self.foreign_athlete)
        self.assertEqual(saved.status_code, 201, saved.content)
        doc_id = saved.json()["id"]
        local = signed_in(self.admin_member)
        self.assertNotIn(doc_id, [row["id"] for row in local.get("/api/documents").json()["items"]])
        self.assertEqual(local.get(f"/api/documents/{doc_id}/download").status_code, 404)
        self.assertEqual(local.delete(f"/api/documents/{doc_id}").status_code, 404)
        self.assertTrue(Document.objects.filter(pk=doc_id).exists())
        self.assertFalse(AuditEvent.objects.filter(club=self.club).exists())

    def test_roles_are_not_elevated_by_request_data(self):
        for member in (self.coach_member, self.client_member):
            client = signed_in(member)
            forged = {"role":"admin", "is_staff":True, "platform":True, "club":self.club.pk}
            self.assertEqual(client.post("/api/athletes", forged, content_type="application/json").status_code, 403)
            self.assertEqual(client.get("/api/club/integrations").status_code, 403)
            self.assertEqual(client.get("/api/integrations").status_code, 403)
            self.assertEqual(client.delete(f"/api/athletes/{self.local_athlete.pk}").status_code, 403)
        self.assertEqual(signed_in(self.admin_member).get("/api/integrations").status_code, 403)

    def test_revoked_membership_and_expired_session_are_enforced(self):
        client = signed_in(self.admin_member)
        self.assertEqual(client.get("/api/athletes").status_code, 200)
        Membership.objects.filter(pk=self.admin_member.pk).update(active=False)
        self.assertEqual(client.get("/api/athletes").status_code, 403)
        Membership.objects.filter(pk=self.admin_member.pk).update(active=True)
        session_id = client.cookies[settings.SESSION_COOKIE_NAME].value
        Session.objects.filter(session_key=session_id).update(expire_date=timezone.now()-timedelta(seconds=1))
        self.assertEqual(client.get("/api/athletes").status_code, 401)

    def test_damaged_files_do_not_leave_documents_or_audit_entries(self):
        local = signed_in(self.admin_member)
        for name, value, mime in [
            ("broken.pdf", b"%PDF-1.7\ntruncated", "application/pdf"),
            ("broken.png", b"\x89PNG\r\n\x1a\ninvalid", "image/png"),
        ]:
            with self.subTest(name=name):
                bad = SimpleUploadedFile(name, value, content_type=mime)
                self.assertEqual(self.upload(local, self.local_athlete, bad).status_code, 400)
        self.assertFalse(Document.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    @override_settings(DEMO=False, CLAMAV_HOST="", SECURE_SSL_REDIRECT=False)
    def test_scan_failure_rejects_document_in_working_mode(self):
        result = self.upload(signed_in(self.admin_member), self.local_athlete)
        self.assertEqual(result.status_code, 503)
        self.assertFalse(Document.objects.exists())

    @skipUnless(settings.CLAMAV_HOST, "Требуется запущенный ClamAV для интеграционного теста")
    def test_clamav_accepts_clean_document_and_rejects_test_signature(self):
        local = signed_in(self.admin_member)
        clean = self.upload(local, self.local_athlete)
        self.assertEqual(clean.status_code, 201, clean.content)
        signature = bytes.fromhex(
            "58354f2150254041505b345c505a58353428505e2937434329377d"
            "2445494341522d5354414e444152442d414e544956495255532d"
            "544553542d46494c452124482b482a"
        )
        with self.assertRaisesRegex(ApiError, "антивирусную проверку"):
            scan(signature)
        flagged = self.upload(local, self.local_athlete, SimpleUploadedFile("eicar-test.txt", signature))
        self.assertEqual(flagged.status_code, 400)
        self.assertEqual(Document.objects.count(), 1)

    def test_retention_dry_run_and_purge_only_expired_records(self):
        now = timezone.now()
        stale = FunnelEvent.objects.create(event="visit",visit="synthetic-old")
        current = FunnelEvent.objects.create(event="visit",visit="synthetic-current")
        FunnelEvent.objects.filter(pk=stale.pk).update(created_at=now-timedelta(days=60))
        closed = Lead.objects.create(name="Тест",organization="Клуб",email="closed@example.invalid",status="closed",consent_version="fixture")
        pending = Lead.objects.create(name="Тест",organization="Клуб",email="new@example.invalid",status="new",consent_version="fixture")
        Lead.objects.update(updated_at=now-timedelta(days=60))
        kwargs = {"event_days":30, "closed_lead_days":30, "report_days":30, "stdout":StringIO()}
        call_command("purge_expired", **kwargs)
        self.assertEqual((FunnelEvent.objects.count(),Lead.objects.count()),(2,2))
        call_command("purge_expired", apply=True, **kwargs)
        self.assertEqual(list(FunnelEvent.objects.values_list("pk",flat=True)),[current.pk])
        self.assertEqual(list(Lead.objects.values_list("pk",flat=True)),[pending.pk])
        self.assertFalse(Lead.objects.filter(pk=closed.pk).exists())


@skipUnless(connection.vendor == "postgresql", "Проверка параллельной записи требует PostgreSQL")
class ConcurrentBookingTests(TransactionTestCase):
    def test_two_requests_overlap_before_lock_with_one_place(self):
        club, _, group = prepare_club("Параллельная запись", capacity=1)
        training = Training.objects.create(
            club=club, group=group, starts_at=timezone.now()+timedelta(hours=1), duration=60, room="Зал"
        )
        first, second = [
            signed_in(add_member(f"race-client-{n}", club, "client", athlete=athlete(group, f"Спортсмен {n}")))
            for n in (1, 2)
        ]
        route = f"/api/bookings/{training.pk}"
        gate = Barrier(2, timeout=10)

        def wait_for_both_then_lock(club_id):
            gate.wait()
            return lock_club(club_id)

        def request(client):
            try:
                return client.post(route).status_code
            finally:
                connections.close_all()

        with patch("club.bookings.lock_club", side_effect=wait_for_both_then_lock):
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(request, (first, second)))

        self.assertCountEqual(results, [201, 409])
        self.assertEqual(Booking.objects.filter(training=training).count(), 1)
