from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.conf import settings
from django.core.exceptions import ValidationError


class User(AbstractUser):
    is_demo = models.BooleanField("data sintetis", default=False, editable=False)

    class Meta:
        verbose_name = "akun"
        verbose_name_plural = "akun"


class GuardianLink(models.Model):
    guardian = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="child_links")
    student = models.ForeignKey("academics.StudentProfile", on_delete=models.PROTECT, related_name="guardian_links")
    relationship = models.CharField(max_length=12, default="parent", choices=[("parent","Orang Tua"),("mother","Ibu"),("father","Ayah"),("guardian","Hubungan historis")])
    is_active = models.BooleanField(default=True)
    # Retained only as historical metadata; no current recipient-selection workflow.
    is_primary = models.BooleanField(default=False,editable=False)
    is_fallback = models.BooleanField(default=False,editable=False)
    conflict_note = models.CharField(max_length=300,blank=True)
    conflict_detected_at = models.DateTimeField(null=True,blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="verified_guardian_links")
    verified_at = models.DateTimeField(null=True, blank=True)
    verification_reference = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["guardian"],condition=Q(is_active=True,verified_at__isnull=False,verified_by__isnull=False),name="parent_one_verified_student"),
            models.UniqueConstraint(fields=["student"],condition=Q(is_active=True,verified_at__isnull=False,verified_by__isnull=False),name="student_one_verified_parent"),
            models.CheckConstraint(condition=Q(is_active=False)|Q(conflict_note=""),name="parent_conflict_inactive"),
            models.CheckConstraint(condition=(Q(verified_at__isnull=True,verified_by__isnull=True)|Q(verified_at__isnull=False,verified_by__isnull=False)),name="guardian_verification_pair"),
        ]

    def clean(self):
        super().clean()
        if self.pk:
            old=type(self).objects.get(pk=self.pk)
            if (old.guardian_id,old.student_id,old.relationship)!=(self.guardian_id,self.student_id,self.relationship):
                raise ValidationError('Identitas relasi historis tidak ditukar. Akhiri lalu verifikasi relasi baru.')
            if not old.is_active and self.is_active: raise ValidationError('Relasi yang diakhiri tidak diaktifkan ulang; buat episode verifikasi baru.')
        if self.is_active and self.verified_at and self.verified_by_id:
            if self.conflict_note: raise ValidationError('Relasi berkonflik harus ditinjau dan diverifikasi sebagai episode baru.')
            if not self.guardian.is_active or not self.guardian.groups.filter(name='guardian').exists(): raise ValidationError('Pilih akun Orang Tua aktif.')
            if not self.student.user.is_active: raise ValidationError('Akun siswa harus aktif.')

    def save(self,*args,**kwargs):
        self.full_clean()
        return super().save(*args,**kwargs)

    def __str__(self): return f"{self.guardian} · {self.student} · {self.get_relationship_display()}"


class GuardianLinkEvent(models.Model):
    link = models.ForeignKey(GuardianLink,on_delete=models.PROTECT,related_name="events")
    token = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT)
    kind = models.CharField(max_length=16)
    reason = models.CharField(max_length=300)
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
