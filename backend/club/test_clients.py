from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Athlete, AuditEvent, ClientProfile, Club, ClubApplication, Coach, FamilyAthlete, Group, Membership, Training


@override_settings(PUBLIC_CLIENT_SIGNUP_ENABLED=True, POLICY_VERSION="client-test",
                   PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ClientRegistrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.clubs = [
            Club.objects.create(name="Клуб А",city="Москва",public_signup=True),
            Club.objects.create(name="Клуб Б",city="Тверь",public_signup=True),
            Club.objects.create(name="Внутренний клуб",public_signup=False),
        ]
        cls.admins, cls.athletes, cls.trainings = [], [], []
        for index, club in enumerate(cls.clubs):
            admin = get_user_model().objects.create_user(username=f"operator-{index}", password="DemoOnlyOperator2026!")
            Membership.objects.create(user=admin,club=club,role=Membership.Role.ADMIN)
            coach = Coach.objects.create(club=club,name=f"Тренер {index}",specialty="Акробатика")
            group = Group.objects.create(club=club,name=f"Группа {index}",coach=coach,capacity=10)
            athlete = Athlete.objects.create(club=club,name="Учебный спортсмен",group=group,joined_on=timezone.localdate())
            training = Training.objects.create(club=club,group=group,starts_at=timezone.now()+timedelta(days=2),duration=60,room="Главный зал")
            cls.admins.append(admin)
            cls.athletes.append(athlete)
            cls.trainings.append(training)

    def request(self,client,route,method,data):
        return getattr(client,method)(route,data,content_type="application/json")

    def register(self,client,**updates):
        data = {"name":"Учебный клиент","username":"registered-client","password":"SampleApplicantStrong2026!",
                "club":self.clubs[0].pk,"consent":True}
        return self.request(client,"/api/client/register","post",{**data,**updates})

    def operator(self,index):
        staff = Client()
        staff.force_login(self.admins[index])
        return staff

    def approve(self,index):
        application = ClubApplication.objects.get(club=self.clubs[index])
        return self.request(self.operator(index),f"/api/club/applications/{application.pk}","patch",
                            {"action":"approve","athlete":self.athletes[index].pk,"verified":True})

    def test_pending_registration_and_scoped_review(self):
        customer = Client()
        clubs = customer.get("/api/clubs/directory").json()["items"]
        self.assertEqual({item["id"] for item in clubs},{c.pk for c in self.clubs[:2]})
        self.assertEqual(self.register(customer,consent=False).status_code,400)
        self.assertEqual(self.register(customer,club=self.clubs[2].pk).status_code,404)
        self.assertEqual(self.register(customer).status_code,201)
        self.assertTrue(ClientProfile.objects.filter(user__username="registered-client").exists())
        self.assertEqual(customer.get("/api/session").json()["user"]["role"],"client")
        self.assertEqual(customer.get("/api/bookings").status_code,403)
        application = ClubApplication.objects.get()
        self.assertEqual(application.status,"pending")
        self.assertEqual(application.consent_version,"client-test")
        self.assertEqual(self.request(self.operator(1),f"/api/club/applications/{application.pk}","patch",{"action":"reject"}).status_code,404)
        self.assertEqual(self.request(self.operator(0),f"/api/club/applications/{application.pk}","patch",
                                      {"action":"approve","athlete":self.athletes[1].pk}).status_code,404)
        self.assertEqual(self.request(self.operator(0),f"/api/club/applications/{application.pk}","patch",
                                      {"action":"approve","athlete":self.athletes[0].pk}).status_code,400)
        self.assertEqual(self.approve(0).status_code,200)
        self.assertTrue(AuditEvent.objects.filter(action="client.link", object_id=self.athletes[0].pk).exists())
        self.assertEqual(customer.get("/api/bookings").json()["items"][0]["id"],self.trainings[0].pk)

    def test_switch_between_approved_clubs_and_revoke_one_membership(self):
        customer=Client()
        self.assertEqual(self.register(customer).status_code,201)
        self.assertEqual(self.approve(0).status_code,200)
        self.assertEqual(self.request(customer,"/api/client/clubs","post",{"action":"switch","club":self.clubs[1].pk}).status_code,404)
        self.assertEqual(self.request(customer,"/api/client/clubs","post",{"action":"apply","club":self.clubs[1].pk,"consent":True}).status_code,201)
        self.assertEqual(self.approve(1).status_code,200)
        self.assertEqual(self.request(customer,"/api/client/clubs","post",{"action":"switch","club":self.clubs[1].pk}).status_code,200)
        self.assertEqual(customer.get("/api/session").json()["user"]["club_id"],self.clubs[1].pk)
        self.assertEqual({item["id"] for item in customer.get("/api/bookings").json()["items"]},{self.trainings[1].pk})
        self.assertEqual(customer.post(f"/api/bookings/{self.trainings[0].pk}").status_code,404)
        self.assertEqual(customer.post(f"/api/bookings/{self.trainings[1].pk}").status_code,201)
        self.assertEqual(self.operator(1).delete(f"/api/athletes/{self.athletes[1].pk}/client-access").status_code,200)
        self.assertEqual(customer.get("/api/session").json()["user"]["club_id"],self.clubs[0].pk)
        self.assertEqual(customer.get("/api/bookings").json()["items"][0]["id"],self.trainings[0].pk)

    def test_invite_attaches_to_existing_profile_without_changing_password(self):
        customer=Client()
        self.assertEqual(self.register(customer).status_code,201)
        self.assertEqual(self.approve(0).status_code,200)
        user = get_user_model().objects.get(username="registered-client")
        path = f"/api/athletes/{self.athletes[1].pk}/client-access"
        token = self.operator(1).post(path).json()["token"]
        result = self.request(customer,"/api/client/activate","post",{"token":token,"password":"new-password-is-ignored"})
        self.assertEqual(result.status_code,201,result.content)
        self.assertEqual(Membership.objects.filter(user=user,role="client",active=True).count(),2)
        user.refresh_from_db()
        self.assertTrue(user.check_password("SampleApplicantStrong2026!"))
        second_try = self.request(customer,"/api/client/activate","post",{"token":token})
        self.assertEqual(second_try.status_code,404)

    def test_family_child_selection_and_primary_revocation(self):
        customer = Client()
        self.assertEqual(self.register(customer).status_code, 201)
        self.assertEqual(self.approve(0).status_code, 200)
        primary = self.athletes[0]
        sibling_group = Group.objects.create(club=primary.club, coach=primary.group.coach, name="Другая группа", capacity=10)
        sibling = Athlete.objects.create(club=primary.club, group=sibling_group, name=primary.name, joined_on=timezone.localdate())
        other_training = Training.objects.create(
            club=primary.club, group=sibling_group, starts_at=timezone.now()+timedelta(days=2), duration=60, room="Малый зал"
        )
        admin = self.operator(0)
        path = f"/api/athletes/{sibling.pk}/client-access"
        token = admin.post(path).json()["token"]
        self.assertEqual(self.request(customer, "/api/client/activate", "post", {"token":token}).status_code, 201)
        self.assertTrue(FamilyAthlete.objects.filter(athlete=sibling, membership__athlete=primary).exists())
        main_schedule = customer.get("/api/bookings").json()
        self.assertEqual({item["id"] for item in main_schedule["athletes"]}, {primary.pk,sibling.pk})
        training_path = f"/api/bookings/{other_training.pk}?athlete={sibling.pk}"
        self.assertEqual(customer.post(f"/api/bookings/{other_training.pk}?athlete={primary.pk}").status_code, 404)
        self.assertEqual(customer.post(f"/api/bookings/{other_training.pk}?athlete={self.athletes[1].pk}").status_code, 404)
        self.assertEqual(customer.post(training_path).status_code, 201)
        self.assertEqual(customer.get(f"/api/bookings?athlete={sibling.pk}").json()["items"][0]["booked"], True)
        self.assertEqual(admin.delete(f"/api/athletes/{primary.pk}/client-access").status_code, 200)
        self.assertEqual(customer.get(f"/api/bookings?athlete={primary.pk}").status_code, 404)
        self.assertEqual(customer.get("/api/bookings").json()["athlete"], sibling.pk)
        self.assertEqual(customer.delete(training_path).status_code, 200)

    def test_deleting_primary_athlete_keeps_access_to_sibling(self):
        customer = Client()
        self.assertEqual(self.register(customer).status_code, 201)
        self.assertEqual(self.approve(0).status_code, 200)
        primary = self.athletes[0]
        sibling = Athlete.objects.create(club=primary.club, group=primary.group, name="Другой ребёнок", joined_on=timezone.localdate())
        admin = self.operator(0)
        token = admin.post(f"/api/athletes/{sibling.pk}/client-access").json()["token"]
        self.assertEqual(self.request(customer, "/api/client/activate", "post", {"token":token}).status_code, 201)
        self.assertEqual(admin.delete(f"/api/athletes/{primary.pk}").status_code, 200)
        self.assertEqual(customer.get("/api/bookings").json()["athlete"], sibling.pk)
