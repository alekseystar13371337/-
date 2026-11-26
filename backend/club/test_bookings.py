from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Athlete, Booking, ClientInvite, Club, Coach, Group, Membership, Training


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.club = Club.objects.create(name="Клуб А")
        cls.coach = Coach.objects.create(club=cls.club, name="Тренер А", specialty="Чирлидинг")
        cls.second_coach = Coach.objects.create(club=cls.club, name="Тренер Б", specialty="Акробатика")
        cls.group = Group.objects.create(club=cls.club, coach=cls.coach, name="Группа А", capacity=1)
        cls.other_group = Group.objects.create(club=cls.club, coach=cls.second_coach, name="Группа Б", capacity=2)
        cls.athlete = Athlete.objects.create(club=cls.club, group=cls.group, name="Спортсмен А", joined_on=timezone.localdate())
        cls.second_athlete = Athlete.objects.create(club=cls.club, group=cls.group, name="Спортсмен Б", joined_on=timezone.localdate())
        cls.invited = Athlete.objects.create(club=cls.club, group=cls.group, name="Спортсмен В", joined_on=timezone.localdate())
        cls.training = Training.objects.create(club=cls.club, group=cls.group, room="Зал 1", duration=60, starts_at=timezone.now() + timedelta(hours=2))
        cls.other_training = Training.objects.create(club=cls.club, group=cls.other_group, room="Зал 2", duration=60, starts_at=timezone.now() + timedelta(hours=2))
        cls.first_user = cls.add_user("first-client", "client", athlete=cls.athlete)
        cls.second_user = cls.add_user("second-client", "client", athlete=cls.second_athlete)
        cls.admin = cls.add_user("club-administrator", "admin")
        cls.trainer = cls.add_user("group-coach", "coach", coach=cls.coach)
        cls.other_trainer = cls.add_user("other-coach", "coach", coach=cls.second_coach)

    @classmethod
    def add_user(cls, username, role, **kwargs):
        user = get_user_model().objects.create_user(username=username, password="TrainingFixtureOnly901!")
        Membership.objects.create(user=user, role=role, club=cls.club, **kwargs)
        return user

    def signed_in(self, user):
        client = Client()
        client.force_login(user)
        return client

    def test_only_one_spot_idempotent_booking_and_cancellation(self):
        first = self.signed_in(self.first_user)
        second = self.signed_in(self.second_user)
        route = f"/api/bookings/{self.training.pk}"
        self.assertEqual(first.post(route).status_code, 201)
        self.assertEqual(first.post(route).status_code, 200)
        self.assertEqual(second.post(route).status_code, 409)
        self.assertEqual(Booking.objects.filter(training=self.training).count(), 1)
        self.assertTrue(first.get("/api/bookings").json()["items"][0]["booked"])
        self.assertFalse(second.get("/api/bookings").json()["items"][0]["booked"])
        self.assertEqual(first.delete(route).status_code, 200)
        self.assertEqual(second.post(route).status_code, 201)
        participants = self.signed_in(self.trainer).get(route + "/participants")
        self.assertEqual(participants.json()["items"], [{"athlete_id":self.second_athlete.pk,"athlete__name":self.second_athlete.name}])

    def test_client_group_scope_and_staff_access_controls(self):
        first = self.signed_in(self.first_user)
        ids = {row["id"] for row in first.get("/api/bookings").json()["items"]}
        self.assertEqual(ids, {self.training.pk})
        self.assertEqual(first.post(f"/api/bookings/{self.other_training.pk}").status_code, 404)
        self.assertEqual(first.get(f"/api/bookings/{self.training.pk}/participants").status_code, 403)
        for url in ("/api/athletes", "/api/trainings", "/api/documents", "/api/dashboard", f"/api/attendance/{self.training.pk}"):
            self.assertEqual(first.get(url).status_code, 403, url)
        self.assertEqual(self.signed_in(self.other_trainer).get(f"/api/bookings/{self.training.pk}/participants").status_code, 404)
        self.assertEqual(Client().post(f"/api/bookings/{self.training.pk}").status_code, 401)

    def test_bookings_close_when_training_starts(self):
        first = self.signed_in(self.first_user)
        route = f"/api/bookings/{self.training.pk}"
        self.assertEqual(first.post(route).status_code, 201)
        Training.objects.filter(pk=self.training.pk).update(starts_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(first.get("/api/bookings").json()["items"], [])
        self.assertEqual(first.delete(route).status_code, 409)
        staff = self.signed_in(self.trainer)
        self.assertEqual(staff.delete(route + f"/participants/{self.athlete.pk}").status_code, 409)
        self.assertTrue(staff.get(route + "/participants").json()["started"])

    def test_transfer_releases_place_and_training_cannot_move_with_bookings(self):
        first = self.signed_in(self.first_user)
        staff = self.signed_in(self.admin)
        route = f"/api/bookings/{self.training.pk}"
        self.assertEqual(first.post(route).status_code, 201)
        move_training = {"group":self.other_group.pk,"starts_at":self.training.starts_at.isoformat(),"duration":60,"room":"Зал 2"}
        blocked = staff.patch(f"/api/trainings/{self.training.pk}",move_training,content_type="application/json")
        self.assertEqual(blocked.status_code, 409)
        move_athlete = {"group":self.other_group.pk,"name":self.athlete.name,"joined_on":self.athlete.joined_on.isoformat()}
        result = staff.patch(f"/api/athletes/{self.athlete.pk}",move_athlete,content_type="application/json")
        self.assertEqual(result.status_code, 200, result.content)
        self.assertFalse(Booking.objects.filter(training=self.training, athlete=self.athlete).exists())

    def test_invitation_rotation_expiry_activation_and_revocation(self):
        staff = self.signed_in(self.admin)
        path = f"/api/athletes/{self.invited.pk}/client-access"
        token = staff.post(path).json()["token"]
        self.assertNotEqual(ClientInvite.objects.get(athlete=self.invited).token_digest, token)
        current = staff.post(path).json()["token"]
        anonymous = Client()
        values = {"username":"activated-client","password":"InvitedFixtureOnly992!"}

        def activate(token):
            return anonymous.post("/api/client/activate",{**values,"token":token},content_type="application/json")

        self.assertEqual(activate(token).status_code, 404)
        ClientInvite.objects.filter(athlete=self.invited).update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(activate(current).status_code, 404)
        valid = staff.post(path).json()["token"]
        self.assertEqual(activate(valid).status_code, 201)
        self.assertEqual(activate(valid).status_code, 404)
        self.assertEqual(staff.post(path).status_code, 409)
        self.assertTrue(staff.get(path).json()["active"])
        login = anonymous.post("/api/login",values,content_type="application/json")
        self.assertEqual(login.json()["role"], "client")
        self.assertEqual(staff.delete(path).status_code, 200)
        self.assertEqual(anonymous.get("/api/bookings").status_code, 403)
        self.assertEqual(anonymous.get("/api/client/clubs").json()["items"], [])
        self.assertFalse(anonymous.post("/api/login",values,content_type="application/json").json()["has_club"])
