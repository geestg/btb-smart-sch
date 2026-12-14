from django.contrib import admin
from django.contrib.auth import get_user_model

from modules.accounts.admin import ReasonedAdminMixin
from modules.accounts.forms import ReasonForm
from .models import AcademicYear, Semester, ClassGroup, Subject, StudentProfile, Enrollment, TeachingAssignment


class AcademicAdmin(ReasonedAdminMixin, admin.ModelAdmin):
    form = ReasonForm
    save_on_top = False

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name in {"teacher", "user"}:
            role = "teacher" if db_field.name == "teacher" else "student"
            kwargs["queryset"] = get_user_model().objects.filter(groups__name=role, is_superuser=False, is_staff=False).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(AcademicYear)
class AcademicYearAdmin(AcademicAdmin):
    list_display = ("name", "starts_on", "ends_on")


@admin.register(Semester)
class SemesterAdmin(AcademicAdmin):
    list_display = ("name", "academic_year", "starts_on", "ends_on", "is_current")
    list_filter = ("academic_year", "is_current")


@admin.register(ClassGroup)
class ClassGroupAdmin(AcademicAdmin):
    list_display = ("name", "academic_year")
    list_filter = ("academic_year",)


@admin.register(Subject)
class SubjectAdmin(AcademicAdmin):
    list_display = ("code", "name")


@admin.register(StudentProfile)
class StudentProfileAdmin(AcademicAdmin):
    list_display = ("user",)


@admin.register(Enrollment)
class EnrollmentAdmin(AcademicAdmin):
    list_display = ("student", "class_group", "is_active")
    list_filter = ("is_active", "class_group__academic_year")


@admin.register(TeachingAssignment)
class TeachingAssignmentAdmin(AcademicAdmin):
    list_display = ("teacher", "subject", "class_group", "semester", "is_active")
    list_filter = ("semester", "is_active")
