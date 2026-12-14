from django.conf import settings
from django.db import models
from django.db.models import Q


class Attachment(models.Model):
    file = models.FileField(max_length=200)
    original_name = models.CharField(max_length=180)
    content_type = models.CharField(max_length=100)
    byte_size = models.PositiveBigIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)


class Material(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draf"
        PUBLISHED = "published", "Diterbitkan"
        ARCHIVED = "archived", "Diarsipkan"

    teaching_assignment = models.ForeignKey("academics.TeachingAssignment", on_delete=models.PROTECT, related_name="materials")
    title = models.CharField(max_length=200)
    summary = models.TextField(max_length=10000)
    week_number = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    attachment = models.ForeignKey(Attachment, null=True, blank=True, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=Q(week_number__gt=0), name="material_week_positive"),
            models.CheckConstraint(condition=Q(revision__gt=0), name="material_revision_positive"),
            models.CheckConstraint(condition=Q(status__in=["draft", "published", "archived"]), name="material_valid_status"),
        ]

    def __str__(self):
        return self.title


class MaterialRevision(models.Model):
    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="history")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    summary = models.TextField(max_length=10000)
    week_number = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Material.Status.choices)
    attachment = models.ForeignKey(Attachment, null=True, blank=True, on_delete=models.PROTECT)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    changed_at = models.DateTimeField(auto_now_add=True)
    reason = models.CharField(max_length=200)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["material", "number"], name="material_revision_unique")]
