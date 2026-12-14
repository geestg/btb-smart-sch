from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class ValidatedModel(models.Model):
    immutable_fields = ()

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        if self.pk and self.immutable_fields:
            original = type(self).objects.filter(pk=self.pk).values(*self.immutable_fields).first()
            if original:
                for field, old in original.items():
                    if getattr(self, field) != old:
                        raise ValidationError("Relasi periode historis tidak dapat diganti. Buat catatan baru untuk periode berbeda.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class AcademicYear(ValidatedModel):
    name = models.CharField("tahun ajaran", max_length=60, unique=True)
    starts_on = models.DateField("tanggal mulai")
    ends_on = models.DateField("tanggal selesai")

    class Meta:
        verbose_name = "tahun ajaran"
        verbose_name_plural = "tahun ajaran"
        ordering = ["-starts_on", "name"]
        constraints = [models.CheckConstraint(condition=Q(ends_on__gt=F("starts_on")), name="year_dates_ordered")]

    def clean(self):
        super().clean()
        if self.pk and self.starts_on and self.ends_on and self.semesters.filter(Q(starts_on__lt=self.starts_on) | Q(ends_on__gt=self.ends_on)).exists():
            raise ValidationError("Rentang tahun ajaran harus tetap mencakup seluruh semester yang tersimpan.")

    def __str__(self):
        return self.name


class Semester(ValidatedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, verbose_name="tahun ajaran", related_name="semesters")
    name = models.CharField("nama semester", max_length=60)
    starts_on = models.DateField("tanggal mulai")
    ends_on = models.DateField("tanggal selesai")
    is_current = models.BooleanField("periode portal saat ini", default=False)
    immutable_fields = ("academic_year_id",)

    class Meta:
        verbose_name = "semester"
        verbose_name_plural = "semester"
        ordering = ["-starts_on", "name"]
        constraints = [
            models.UniqueConstraint(fields=["academic_year", "name"], name="semester_unique_year_name"),
            models.UniqueConstraint(fields=["is_current"], condition=Q(is_current=True), name="semester_single_current"),
            models.CheckConstraint(condition=Q(ends_on__gte=F("starts_on")), name="semester_dates_ordered"),
        ]

    def clean(self):
        super().clean()
        if self.academic_year_id and self.starts_on and self.ends_on:
            if self.starts_on < self.academic_year.starts_on or self.ends_on > self.academic_year.ends_on:
                raise ValidationError("Tanggal semester harus berada dalam rentang tahun ajaran yang dipilih.")

    def __str__(self):
        return f"{self.academic_year} · {self.name}"


class ClassGroup(ValidatedModel):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, verbose_name="tahun ajaran")
    name = models.CharField("nama kelas", max_length=60)
    immutable_fields = ("academic_year_id",)

    class Meta:
        verbose_name = "kelas"
        verbose_name_plural = "kelas"
        ordering = ["academic_year__name", "name"]
        constraints = [models.UniqueConstraint(fields=["academic_year", "name"], name="class_unique_year_name")]

    def __str__(self):
        return f"{self.name} · {self.academic_year}"


class Subject(ValidatedModel):
    code = models.CharField("kode mata pelajaran", max_length=30, unique=True)
    name = models.CharField("nama mata pelajaran", max_length=100)

    class Meta:
        verbose_name = "mata pelajaran"
        verbose_name_plural = "mata pelajaran"
        ordering = ["name"]

    def __str__(self):
        return f"{self.code} · {self.name}"


class StudentProfile(ValidatedModel):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="akun siswa", related_name="student_profile")
    immutable_fields = ("user_id",)

    class Meta:
        verbose_name = "profil siswa"
        verbose_name_plural = "profil siswa"

    def clean(self):
        super().clean()
        if self.user_id and not self.user.groups.filter(name="student").exists():
            raise ValidationError({"user": "Pilih akun yang memiliki peran Siswa."})

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class Enrollment(ValidatedModel):
    student = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, verbose_name="siswa", related_name="enrollments")
    class_group = models.ForeignKey(ClassGroup, on_delete=models.PROTECT, verbose_name="kelas")
    is_active = models.BooleanField("keanggotaan aktif", default=True)
    immutable_fields = ("student_id", "class_group_id")

    class Meta:
        verbose_name = "keanggotaan kelas"
        verbose_name_plural = "keanggotaan kelas"
        constraints = [models.UniqueConstraint(fields=["student", "class_group"], name="enrollment_unique_student_class")]

    def __str__(self):
        return f"{self.student} · {self.class_group}"


class TeachingAssignment(ValidatedModel):
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="guru", related_name="teaching_assignments")
    class_group = models.ForeignKey(ClassGroup, on_delete=models.PROTECT, verbose_name="kelas")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, verbose_name="mata pelajaran")
    semester = models.ForeignKey(Semester, on_delete=models.PROTECT, verbose_name="semester")
    is_active = models.BooleanField("penugasan aktif", default=True)
    immutable_fields = ("teacher_id", "class_group_id", "subject_id", "semester_id")

    class Meta:
        verbose_name = "penugasan mengajar"
        verbose_name_plural = "penugasan mengajar"
        constraints = [models.UniqueConstraint(fields=["teacher", "class_group", "subject", "semester"], name="teaching_assignment_unique")]

    def clean(self):
        super().clean()
        if self.teacher_id and not self.teacher.groups.filter(name="teacher").exists():
            raise ValidationError({"teacher": "Pilih akun yang memiliki peran Guru."})
        if self.class_group_id and self.semester_id and self.class_group.academic_year_id != self.semester.academic_year_id:
            raise ValidationError({"semester": "Semester dan kelas harus berasal dari tahun ajaran yang sama."})

    def __str__(self):
        return f"{self.teacher} · {self.subject.code} · {self.class_group.name} · {self.semester}"
