from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        EMPLOYEE = "employee", "Employee"
        MANAGER = "manager", "Manager"
        ADMIN = "admin", "Admin"

    class WorkType(models.TextChoices):
        OFFICE = "office", "Office"
        FIELD = "field", "Field"

    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.EMPLOYEE
    )
    work_type = models.CharField(
        max_length=20, choices=WorkType.choices, default=WorkType.OFFICE
    )
    phone = models.CharField(max_length=20, blank=True)
    line_manager = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="team_members",
        limit_choices_to=models.Q(role__in=["manager", "admin"])
        | models.Q(is_superuser=True),
        help_text="Expense claims from this person go to this manager for approval.",
    )

    def __str__(self):
        return self.get_full_name() or self.username


class Project(models.Model):
    name = models.CharField(max_length=200, unique=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Attendance(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attendance_records",
    )
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.SET_NULL
    )
    check_in = models.DateTimeField()
    check_in_lat = models.FloatField(null=True, blank=True)
    check_in_lng = models.FloatField(null=True, blank=True)
    check_out = models.DateTimeField(null=True, blank=True)
    check_out_lat = models.FloatField(null=True, blank=True)
    check_out_lng = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["-check_in"]

    def __str__(self):
        return f"{self.user} - {timezone.localtime(self.check_in):%Y-%m-%d %H:%M}"


class Expense(models.Model):
    class Category(models.TextChoices):
        LOCAL = "local", "Local"
        BUS = "bus", "Bus"
        TRAIN = "train", "Train"
        AUTO = "auto", "Auto"
        BIKE = "bike", "Bike"
        CAB = "cab", "Cab"
        FOOD = "food", "Food"
        METRO = "metro", "Metro"
        MATERIAL = "material", "Material Purchased"
        TOOLS = "tools", "Tools Purchased"
        LAPTOP_REPAIR = "laptop_repair", "Laptop Repair"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="expenses"
    )
    project = models.ForeignKey(
        Project, null=True, blank=True, on_delete=models.SET_NULL
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    expense_date = models.DateField()
    description = models.CharField(max_length=300, blank=True)
    receipt = models.ImageField(upload_to="receipts/%Y/%m/")
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    submitted_at = models.DateTimeField(auto_now_add=True)
    approved_amount = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_expenses",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-submitted_at"]

    @property
    def deduction(self):
        if self.approved_amount is None:
            return None
        return self.amount - self.approved_amount

    def __str__(self):
        return f"{self.user} - {self.amount} ({self.get_status_display()})"


class Notification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    message = models.CharField(max_length=300)
    link = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.message[:40]}"

class AttendancePhoto(models.Model):
    class Kind(models.TextChoices):
        IN = "in", "Check-in"
        OUT = "out", "Check-out"

    attendance = models.ForeignKey(
        Attendance, on_delete=models.CASCADE, related_name="photos"
    )
    kind = models.CharField(max_length=3, choices=Kind.choices)
    image = models.ImageField(upload_to="attendance/%Y/%m/")
    taken_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["attendance", "kind"], name="one_photo_per_kind"
            )
        ]

    def __str__(self):
        return f"{self.attendance} ({self.get_kind_display()})"
