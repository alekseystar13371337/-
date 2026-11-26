import uuid
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from .models import Attendance, FamilyAthlete, Subscription, SubscriptionEntry, Training
from .test_release_review import add_member, athlete, prepare_club, signed_in


class SubscriptionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.club, cls.coach, cls.group = prepare_club("Абонементы, клуб А")
        foreign, _, foreign_group = prepare_club("Абонементы, клуб Б")
        cls.child = athlete(cls.group,"Первый спортсмен")
        cls.sibling = athlete(cls.group,"Второй спортсмен")
        cls.foreign_child = athlete(foreign_group)
        cls.admin_member = add_member("plan-admin-a", cls.club, "admin")
        cls.foreign_member = add_member("plan-admin-b", foreign, "admin")
        cls.coach_member = add_member("plan-coach", cls.club, "coach", coach=cls.coach)
        cls.client_member = add_member("plan-parent", cls.club, "client", athlete=cls.child)
        FamilyAthlete.objects.create(membership=cls.client_member, athlete=cls.sibling)

    def setUp(self):
        self.admin = signed_in(self.admin_member)
        self.client = signed_in(self.client_member)
        self.today = timezone.localdate()

    def create(self, owner=None, operator=None, **updates):
        values = {
            "athlete":(owner or self.child).pk, "name":"Восемь занятий",
            "starts_on":str(self.today-timedelta(days=5)), "ends_on":str(self.today+timedelta(days=25)),
            "visit_limit":8,"price":"5400,90",**updates,
        }
        return (operator or self.admin).post("/api/subscriptions",values,content_type="application/json")

    def entry(self, plan, kind, amount, operation=None, actor=None):
        data = {"kind":kind,"amount":amount,"operation":str(operation or uuid.uuid4())}
        return (actor or self.admin).post(f"/api/subscriptions/{plan}/entries",data,content_type="application/json")

    def test_debt_and_refund_ledger_with_idempotency(self):
        result = self.create()
        self.assertEqual(result.status_code,201,result.content)
        plan = result.json()["id"]
        req = uuid.uuid4()
        self.assertEqual(self.entry(plan,"payment","2000.10",req).status_code,201)
        self.assertEqual(self.entry(plan,"payment","2000.10",req).status_code,200)
        self.assertEqual(self.entry(plan,"payment","100.10",req).status_code,409)
        self.assertEqual(self.entry(plan,"refund","2100").status_code,409)
        self.assertEqual(self.entry(plan,"payment","5000").status_code,409)
        self.assertEqual(self.entry(plan,"refund","1000").status_code,201)
        row = self.admin.get("/api/subscriptions").json()["items"][0]
        self.assertEqual((row["paid_minor"],row["debt_minor"]),(100010,440080))
        self.assertEqual(SubscriptionEntry.objects.count(),2)

    def test_used_visits_are_derived_from_present_attendance_within_period(self):
        self.assertEqual(self.create().status_code,201)
        for days,status in ((1,"present"),(2,"absent"),(12,"present")):
            session = Training.objects.create(
                club=self.club,group=self.group,starts_at=timezone.now()-timedelta(days=days),duration=60,room="Зал"
            )
            Attendance.objects.create(training=session,athlete=self.child,status=status)
        result = self.client.get("/api/subscriptions")
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual([(row["used"],row["remaining"]) for row in result.json()["items"]],[(1,7)])

    def test_cross_club_and_client_write_are_blocked(self):
        foreign_admin = signed_in(self.foreign_member)
        saved = self.create(self.foreign_child,operator=foreign_admin)
        self.assertEqual(saved.status_code,201)
        foreign_id = saved.json()["id"]
        self.assertEqual(self.admin.get(f"/api/subscriptions/{foreign_id}/entries").status_code,404)
        self.assertEqual(self.entry(foreign_id,"payment","1000").status_code,404)
        self.assertEqual(self.create(self.foreign_child).status_code,404)
        self.assertEqual(self.create(operator=self.client).status_code,403)
        self.assertEqual(self.client.get(f"/api/subscriptions/{foreign_id}/entries").status_code,403)
        self.assertEqual(signed_in(self.coach_member).get("/api/subscriptions").status_code,403)
        self.assertEqual(self.client.get(f"/api/subscriptions?athlete={self.foreign_child.pk}").status_code,404)

    def test_family_can_view_each_linked_subscription_and_overlaps_are_rejected(self):
        self.assertEqual(self.create().status_code,201)
        self.assertEqual(self.create().status_code,409)
        self.assertEqual(self.create(owner=self.sibling).status_code,201)
        self.assertEqual(self.create(owner=self.sibling,price="-1").status_code,400)
        self.assertEqual(self.create(owner=self.sibling,visit_limit=True).status_code,400)
        ids = {item["athlete_id"] for item in self.client.get("/api/subscriptions").json()["items"]}
        self.assertEqual(ids,{self.child.pk,self.sibling.pk})
        self.assertEqual(Subscription.objects.count(),2)
