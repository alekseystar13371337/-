from django.conf import settings
from django.db import models


class Club(models.Model):
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=100, blank=True)
    public_signup = models.BooleanField(default=False)


class Coach(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    specialty = models.CharField(max_length=100)


class Membership(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Администратор"
        COACH = "coach", "Тренер"
        CLIENT = "client", "Клиент"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=Role)
    coach = models.ForeignKey(Coach, on_delete=models.PROTECT, null=True, blank=True)
    athlete = models.OneToOneField("Athlete", on_delete=models.CASCADE, null=True, blank=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "club"], name="one_membership_per_club"),
            models.UniqueConstraint(fields=["user"], condition=models.Q(role__in=["admin", "coach"]), name="one_staff_membership"),
        ]


class ClientProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)


class ClubApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На рассмотрении"
        APPROVED = "approved", "Подтверждена"
        REJECTED = "rejected", "Отклонена"

    profile = models.ForeignKey(ClientProfile, on_delete=models.CASCADE)
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    consent_version = models.CharField(max_length=50)
    submitted_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["profile", "club"], name="one_application_per_club")]


class Group(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    coach = models.ForeignKey(Coach, on_delete=models.PROTECT)
    capacity = models.PositiveSmallIntegerField()


class Athlete(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    group = models.ForeignKey(Group, on_delete=models.PROTECT)
    joined_on = models.DateField()


class FamilyAthlete(models.Model):
    membership = models.ForeignKey(Membership, on_delete=models.CASCADE, related_name="family_athletes")
    athlete = models.OneToOneField(Athlete, on_delete=models.CASCADE)
    linked_at = models.DateTimeField(auto_now_add=True)


class Training(models.Model):
    club = models.ForeignKey(Club, on_delete=models.CASCADE)
    group = models.ForeignKey(Group, on_delete=models.PROTECT)
    starts_at = models.DateTimeField()
    duration = models.PositiveSmallIntegerField()
    room = models.CharField(max_length=100)


class Booking(models.Model):
    training = models.ForeignKey(Training, on_delete=models.CASCADE)
    athlete = models.ForeignKey(Athlete, on_delete=models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["training", "athlete"], name="one_booking_per_training")]


class ClientInvite(models.Model):
    athlete = models.OneToOneField(Athlete, on_delete=models.CASCADE)
    token_digest = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Присутствовал"
        ABSENT = "absent", "Отсутствовал"
        EXCUSED = "excused", "По уважительной причине"

    training = models.ForeignKey(Training, on_delete=models.CASCADE)
    athlete = models.ForeignKey(Athlete, on_delete=models.CASCADE)
    status = models.CharField(max_length=10, choices=Status)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["training", "athlete"], name="one_mark_per_training")]


class Document(models.Model):
    class Type(models.TextChoices):
        AGREEMENT = "agreement", "Договор"
        INSURANCE = "insurance", "Страховой полис"
        MEDICAL = "medical", "Медицинская справка"
        OTHER = "other", "Прочее"

    athlete = models.ForeignKey(Athlete, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=Type)
    title = models.CharField(max_length=120)
    expires_on = models.DateField(null=True, blank=True)
    mime = models.CharField(max_length=40)
    size = models.PositiveIntegerField()
    encrypted_file = models.BinaryField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)


class Subscription(models.Model):
    athlete = models.ForeignKey(Athlete, on_delete=models.PROTECT, related_name="subscriptions")
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()
    visit_limit = models.PositiveSmallIntegerField()
    price_minor = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(ends_on__gte=models.F("starts_on")), name="valid_subscription_period"),
            models.CheckConstraint(condition=models.Q(visit_limit__gt=0), name="positive_visit_limit"),
        ]
        indexes = [models.Index(fields=["athlete","starts_on","ends_on"])]


class SubscriptionEntry(models.Model):
    class Kind(models.TextChoices):
        PAYMENT = "payment", "Оплата"
        REFUND = "refund", "Возврат"

    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="entries")
    kind = models.CharField(max_length=8, choices=Kind)
    amount_minor = models.PositiveIntegerField()
    operation = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["subscription","operation"], name="unique_subscription_operation"),
            models.CheckConstraint(condition=models.Q(amount_minor__gt=0), name="positive_subscription_entry"),
        ]


class AuditEvent(models.Model):
    club = models.ForeignKey(Club, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=32)
    object_id = models.PositiveBigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class Lead(models.Model):
    name = models.CharField(max_length=100)
    organization = models.CharField(max_length=120)
    email = models.EmailField()
    status = models.CharField(max_length=12, choices=[("new", "Новая"), ("contacted", "В работе"), ("closed", "Закрыта")], default="new")
    consent_version = models.CharField(max_length=50)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class FunnelEvent(models.Model):
    event = models.CharField(max_length=24)
    visit = models.CharField(max_length=43)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class Integration(models.Model):
    club = models.OneToOneField(Club, null=True, on_delete=models.CASCADE)
    mode = models.CharField(max_length=4, default="DEMO")
    counter_id = models.CharField(max_length=16, blank=True)
    direct_login = models.CharField(max_length=64, blank=True)
    metrika_goal = models.CharField(max_length=16, blank=True)
    metrika_token = models.BinaryField(null=True, editable=False)
    direct_token = models.BinaryField(null=True, editable=False)
    metrika_status = models.CharField(max_length=240, default="Подключение не проверено")
    direct_status = models.CharField(max_length=240, default="Подключение не проверено")
    metrika_synced_at = models.DateTimeField(null=True, blank=True)
    direct_synced_at = models.DateTimeField(null=True, blank=True)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(models.Value(1), condition=models.Q(club__isnull=True), name="one_platform_integration"),
        ]


class ReportSnapshot(models.Model):
    integration = models.ForeignKey(Integration, on_delete=models.CASCADE, related_name="reports")
    source = models.CharField(max_length=8)
    start = models.DateField()
    end = models.DateField()
    payload = models.JSONField()
    fetched_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["integration", "source", "start", "end"], name="one_report_per_integration_period")]
