import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q


class Task(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draf"
        PUBLISHED = "published", "Diterbitkan"
        ARCHIVED = "archived", "Diarsipkan"

    teaching_assignment = models.ForeignKey("academics.TeachingAssignment", on_delete=models.PROTECT)
    title = models.CharField(max_length=200)
    instructions = models.TextField(max_length=20000)
    due_at = models.DateTimeField()
    allow_text = models.BooleanField(default=True)
    allow_file = models.BooleanField(default=True)
    allow_late = models.BooleanField(default=False)
    max_score = models.DecimalField(max_digits=8, decimal_places=2)
    attachment = models.ForeignKey("materials.Attachment", null=True, blank=True, on_delete=models.PROTECT)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    revision = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.CheckConstraint(condition=Q(max_score__gt=0), name="task_positive_score"),
                       models.CheckConstraint(condition=Q(allow_text=True) | Q(allow_file=True), name="task_answer_format"),
                       models.CheckConstraint(condition=Q(status__in=["draft", "published", "archived"]), name="task_status_valid")]


class TaskChange(models.Model):
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="history")
    number = models.PositiveIntegerField()
    snapshot = models.JSONField()
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["task", "number"], name="task_change_unique")]


class Submission(models.Model):
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="submissions")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    current_version = models.PositiveIntegerField(default=0)
    draft_text = models.TextField(max_length=20000, blank=True)
    draft_attachment = models.ForeignKey("materials.Attachment", null=True, blank=True, on_delete=models.PROTECT)
    draft_revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["task", "student"], name="submission_student_task_unique")]


class SubmissionVersion(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT, related_name="versions")
    number = models.PositiveIntegerField()
    token = models.UUIDField(unique=True)
    receipt = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    text = models.TextField(max_length=20000, blank=True)
    attachment = models.ForeignKey("materials.Attachment", null=True, blank=True, on_delete=models.PROTECT)
    received_at = models.DateTimeField()
    late = models.BooleanField(default=False)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["submission", "number"], name="submission_version_unique")]


class Feedback(models.Model):
    version = models.ForeignKey(SubmissionVersion, on_delete=models.PROTECT, related_name="feedback")
    number = models.PositiveIntegerField()
    score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    comment = models.TextField(max_length=10000)
    allow_revision = models.BooleanField(default=False)
    revision_until = models.DateTimeField(null=True, blank=True)
    reason = models.CharField(max_length=200)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["version", "number"], name="feedback_number_unique"),
                       models.CheckConstraint(condition=Q(score__isnull=True) | Q(score__gte=0), name="feedback_score_nonnegative")]
