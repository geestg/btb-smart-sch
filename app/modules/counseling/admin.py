from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from modules.accounts.admin import ReasonedAdminMixin
from modules.accounts.forms import ReasonForm
from .models import Mandate


class MandateForm(ReasonForm):
    def clean(self):
        data = super().clean()
        if bool(data.get("class_group")) == bool(data.get("student")):
            raise ValidationError("Pilih satu cakupan: kelas atau siswa tertentu, bukan keduanya.")
        if self.instance.pk:
            old = Mandate.objects.get(pk=self.instance.pk)
            for field in ["user", "capability", "class_group", "student"]:
                if getattr(old, field) != data.get(field):
                    raise ValidationError("Identitas mandat tidak ditukar. Nonaktifkan mandat lama lalu buat penugasan baru dengan alasan.")
        return data


@admin.register(Mandate)
class MandateAdmin(ReasonedAdminMixin, admin.ModelAdmin):
    form = MandateForm
    list_display = ["user", "capability", "class_group", "student", "unit", "is_active", "granted_by"]
    list_filter = ["capability", "is_active"]
    readonly_fields = ["granted_by", "created_at"]

    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_change_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "user":
            kwargs["queryset"] = get_user_model().objects.filter(is_active=True, groups__name__in=["teacher", "bk_staff", "bk_reporter", "leadership"]).distinct()
        return super().formfield_for_foreignkey(db_field, request, **kwargs)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.granted_by = request.user
        super().save_model(request, obj, form, change)
