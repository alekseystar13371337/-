import json
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .marketing import platform_metrika, store_report, token
from .models import Club, Integration, Membership, ReportSnapshot


@override_settings(DATA_KEYS=[Fernet.generate_key().decode()], METRIKA_TOKEN="platform-metrika-fallback",
                   DIRECT_TOKEN="platform-direct-fallback", PUBLIC_ANALYTICS_ENABLED=True)
class ClubAnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.first = Club.objects.create(name="Импульс")
        cls.second = Club.objects.create(name="Вектор")
        cls.platform_admin = cls.user("central", cls.first, is_staff=True)
        cls.first_admin = cls.user("first-admin", cls.first)
        cls.second_admin = cls.user("second-admin", cls.second)
        cls.trainer = cls.user("trainer", cls.second, role="coach")

    @classmethod
    def user(cls, username, club, role="admin", **kwargs):
        user = get_user_model().objects.create(username=username, **kwargs)
        Membership.objects.create(user=user, club=club, role=role)
        return user

    def signed_in(self, user):
        client = Client()
        client.force_login(user)
        return client

    def save_settings(self, client, **changes):
        data = {"mode":"LIVE", "counter_id":"", "direct_login":"", "metrika_goal":"", **changes}
        return client.post("/api/club/integrations", data, content_type="application/json")

    def test_local_admin_sees_club_only_and_does_not_inherit_platform_tokens(self):
        second = self.signed_in(self.second_admin)
        platform = self.signed_in(self.platform_admin)
        state = second.get("/api/club/integrations").json()
        self.assertFalse(state["metrika_connected"])
        self.assertFalse(state["direct_connected"])
        self.assertTrue(platform.get("/api/integrations").json()["direct_connected"])
        self.assertEqual(second.get("/api/integrations").status_code, 403)
        self.assertEqual(second.get("/api/marketing").status_code, 403)
        self.assertEqual(self.signed_in(self.trainer).get("/api/club/marketing").status_code, 403)
        data = second.get("/api/club/marketing").json()
        self.assertEqual(data["mode"], "DEMO")
        self.assertIsNone(data["funnel"])
        self.assertIn("Поиск · Вектор", [row["name"] for row in data["direct"]["campaigns"]])
        self.assertIsNotNone(platform.get("/api/marketing").json()["funnel"])

    def test_direct_only_configuration_stays_with_club_and_does_not_change_public_counter(self):
        second = self.signed_in(self.second_admin)
        first = self.signed_in(self.first_admin)
        Integration.objects.update_or_create(club=None, defaults={"counter_id":"1000", "mode":"LIVE"})
        self.assertEqual(self.save_settings(second).status_code, 400)
        secret = "demo-vector-direct-token"
        updated = self.save_settings(second, direct_token=secret, direct_login="vector", club=self.first.pk)
        self.assertEqual(updated.status_code, 200)
        self.assertNotContains(updated, secret)
        record = Integration.objects.get(club=self.second)
        self.assertEqual(token(record, "direct"), secret)
        self.assertNotEqual(bytes(record.direct_token), secret.encode())
        self.assertFalse(first.get("/api/club/integrations").json()["direct_connected"])
        self.assertEqual(second.get("/api/session").json()["counter"], "1000")
        self.assertEqual(Integration.objects.get(club__isnull=True).direct_login, "")

    def test_stored_reports_and_invalidation_are_scoped_to_club(self):
        today = timezone.localdate()
        global_config, _ = Integration.objects.get_or_create(club=None)
        first = Integration.objects.create(club=self.first, mode="LIVE")
        second = Integration.objects.create(club=self.second, mode="LIVE")
        for config, marker in ((global_config, "platform"), (first, "first"), (second, "second")):
            self.assertIsNone(store_report(config, today, today, "direct", lambda marker=marker: {"marker":marker}))
        suffix = f"?start={today}&end={today}"
        client = self.signed_in(self.second_admin)
        self.assertEqual(client.get("/api/club/marketing" + suffix).json()["direct"], {"marker":"second"})
        platform = self.signed_in(self.platform_admin)
        Integration.objects.filter(pk=global_config.pk).update(mode="LIVE")
        self.assertEqual(platform.get("/api/marketing" + suffix).json()["direct"], {"marker":"platform"})
        self.assertEqual(self.save_settings(client, direct_token="vector-check-token").status_code, 200)
        self.assertSetEqual(set(ReportSnapshot.objects.values_list("integration_id", flat=True)), {first.pk, global_config.pk})
        self.assertIsNone(client.get("/api/club/marketing" + suffix).json()["direct"])

    @patch("club.marketing.source_check")
    def test_connection_check_uses_own_token_and_scope_specific_rate_limit(self, check):
        cache.clear()
        first = self.signed_in(self.first_admin)
        second = self.signed_in(self.second_admin)
        for client, secret in ((first, "first-club-direct-token"), (second, "second-club-direct-token")):
            self.assertEqual(self.save_settings(client, direct_token=secret).status_code, 200)
            response = client.post("/api/club/integrations/check", {"source":"direct"}, content_type="application/json")
            self.assertTrue(response.json()["ok"])
        calls = [(config.club_id, token(config, source)) for (config, source), _ in check.call_args_list]
        self.assertEqual(calls, [(self.first.pk, "first-club-direct-token"), (self.second.pk, "second-club-direct-token")])

    @patch("club.marketing.yandex")
    def test_metrika_report_queries_and_filters_private_paths(self, transport):
        client = self.signed_in(self.second_admin)
        response = self.save_settings(client, counter_id="54321", metrika_goal="17", metrika_token="club-metrika-fixture")
        self.assertEqual(response.status_code,200,response.content)
        config = Integration.objects.get(club=self.second)

        def answer(url, headers):
            request = urlsplit(url)
            query = parse_qs(request.query)
            self.assertEqual(request.path, "/stat/v1/data")
            self.assertEqual(headers["Authorization"],"OAuth club-metrika-fixture")
            self.assertEqual((query["ids"],query["date1"],query["date2"]),(["54321"],["2026-11-20"],["2026-11-26"]))
            dimension = query.get("dimensions",[None])[0]
            if dimension is None:
                self.assertIn("ym:s:goal17visits",query["metrics"][0])
                return json.dumps({"totals":[200,160,400,94.5,22,2,12]})
            if dimension == "ym:pv:URLPathLevel1Hash":
                names = ["/book","/cabinet","/private-path"]
            elif dimension == "ym:s:date":
                names = ["2026-11-20"]
            else:
                names = ["Тестовая группа отчёта"]
            return json.dumps({
                "sampled":dimension == "ym:s:deviceCategory",
                "data":[{"dimensions":[{"name":name}],"metrics":[20]} for name in names],
            })

        transport.side_effect = answer
        report = platform_metrika(config,"2026-11-20","2026-11-26")
        self.assertEqual(transport.call_count,6)
        self.assertEqual((report["kpis"]["visits"],report["kpis"]["conversions"],report["kpis"]["conversionRate"]),(200,12,6))
        self.assertEqual(report["timeline"],[{"date":"2026-11-20","count":20}])
        self.assertEqual(report["pages"],[{"name":"/book","count":20}])
        self.assertTrue(report["sampled"])
