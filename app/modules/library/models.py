import uuid
from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import F, Q

code_validator = RegexValidator(r"^[A-Z0-9][A-Z0-9._-]{0,63}$", "Gunakan 1–64 huruf Latin, angka, titik, garis bawah atau tanda hubung; awali dengan huruf/angka.")


class BookTitle(models.Model):
    catalog_code = models.CharField(max_length=64, unique=True, validators=[code_validator])
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=200)
    isbn = models.CharField(max_length=32, blank=True)
    publisher = models.CharField(max_length=200, blank=True)
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    category = models.CharField(max_length=100, blank=True)
    description = models.TextField(max_length=10000, blank=True)
    archived = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title", "pk"]
        constraints = [models.CheckConstraint(condition=Q(catalog_code__regex=r"^[A-Z0-9][A-Z0-9._-]{0,63}$"), name="library_catalog_code_format")]

    def __str__(self):
        return f"{self.catalog_code} · {self.title}"


class BookCopy(models.Model):
    class Condition(models.TextChoices):
        GOOD = "good", "Baik"
        DAMAGED = "damaged", "Rusak / perlu perawatan"
        LOST = "lost", "Hilang"
        RETIRED = "retired", "Tidak diedarkan"

    book = models.ForeignKey(BookTitle, on_delete=models.PROTECT, related_name="copies")
    barcode = models.CharField(max_length=64, unique=True, validators=[code_validator])
    condition = models.CharField(max_length=12, choices=Condition.choices, default=Condition.GOOD)
    shelf = models.CharField(max_length=100, blank=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["barcode"]
        constraints = [models.CheckConstraint(condition=Q(barcode__regex=r"^[A-Z0-9][A-Z0-9._-]{0,63}$"), name="library_barcode_format"),
                       models.CheckConstraint(condition=Q(condition__in=["good", "damaged", "lost", "retired"]), name="library_copy_condition")]

    @property
    def availability(self):
        if self.book.archived:
            return "Judul diarsipkan"
        if self.loans.filter(returned_at__isnull=True).exists():
            return "Sedang dipinjam"
        return "Tersedia" if self.condition == self.Condition.GOOD else self.get_condition_display()


class Loan(models.Model):
    copy = models.ForeignKey(BookCopy, on_delete=models.PROTECT, related_name="loans")
    borrower = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_loans")
    lent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_checkouts")
    token = models.UUIDField(unique=True)
    receipt = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    book_title = models.CharField(max_length=200)
    catalog_code = models.CharField(max_length=64)
    barcode = models.CharField(max_length=64)
    borrowed_at = models.DateTimeField()
    due_at = models.DateTimeField()
    duration_days = models.PositiveIntegerField()
    quota = models.PositiveIntegerField()
    returned_at = models.DateTimeField(null=True, blank=True)
    returned_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="library_returns")
    return_receipt = models.UUIDField(null=True, blank=True, unique=True, editable=False)
    return_condition = models.CharField(max_length=12, choices=BookCopy.Condition.choices, blank=True)

    class Meta:
        ordering = ["-borrowed_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["copy"], condition=Q(returned_at__isnull=True), name="library_one_active_loan_per_copy"),
            models.CheckConstraint(condition=Q(due_at__gt=F("borrowed_at")), name="library_due_after_borrow"),
            models.CheckConstraint(condition=(Q(returned_at__isnull=True, returned_by__isnull=True, return_receipt__isnull=True, return_condition="") |
                Q(returned_at__isnull=False, returned_by__isnull=False, return_receipt__isnull=False, return_condition__in=["good", "damaged", "lost", "retired"])), name="library_return_complete")]

    @property
    def overdue(self):
        from django.utils import timezone
        return not self.returned_at and timezone.now() >= self.due_at


class DigitalResource(models.Model):
    class Permission(models.TextChoices):
        PENDING = "pending", "Belum diizinkan"
        GRANTED = "granted", "Izin tercatat"
        WITHDRAWN = "withdrawn", "Izin dicabut"

    book = models.ForeignKey(BookTitle, on_delete=models.PROTECT, related_name="digital_resources")
    label = models.CharField(max_length=200)
    attachment = models.ForeignKey("materials.Attachment", null=True, blank=True, on_delete=models.PROTECT)
    permission = models.CharField(max_length=12, choices=Permission.choices, default=Permission.PENDING)
    rights_holder = models.CharField(max_length=200, blank=True)
    permission_basis = models.TextField(max_length=2000, blank=True)
    allow_teacher = models.BooleanField(default=True)
    allow_student = models.BooleanField(default=True)
    published = models.BooleanField(default=False)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["label", "pk"]
        constraints = [models.CheckConstraint(condition=Q(permission__in=["pending", "granted", "withdrawn"]), name="library_digital_permission"),
            models.CheckConstraint(condition=Q(published=False) | (Q(permission="granted", attachment__isnull=False) & ~Q(rights_holder="") & ~Q(permission_basis="") & (Q(allow_teacher=True) | Q(allow_student=True))), name="library_digital_publication_authorized")]


class ImportBatch(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    rows = models.JSONField()
    preview = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    result = models.JSONField(default=dict)


class LibraryEvent(models.Model):
    book = models.ForeignKey(BookTitle, null=True, blank=True, on_delete=models.PROTECT)
    entity = models.CharField(max_length=20)
    key = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    snapshot = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
