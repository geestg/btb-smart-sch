from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db import transaction

from .forms import (ReasonForm, AccountChangeForm, AccountCreationForm, OperatorAccountChangeForm,
                    OperatorAccountCreationForm, ReasonPasswordChangeForm, PlatformAccountChangeForm, PlatformAccountCreationForm)
from .models import User
from .roles import MANAGEABLE_ROLES, PLATFORM_MANAGEABLE_ROLES, is_operator, is_platform_admin


class ReasonedAdminMixin:
    def construct_change_message(self, request, form, formsets, add=False):
        message = super().construct_change_message(request, form, formsets, add)
        # Only field names plus an explicit reason are recorded; never password values.
        reason = form.cleaned_data.get("change_reason")
        if reason:
            message.append({"changed": {"fields": [f"Alasan: {reason}"]}})
        return message


@admin.register(User)
class AccountAdmin(ReasonedAdminMixin, UserAdmin):
    form = AccountChangeForm
    add_form = AccountCreationForm
    change_password_form = ReasonPasswordChangeForm
    list_display = ("username", "first_name", "last_name", "is_active", "is_demo")
    list_filter = ("is_active", "is_demo")
    search_fields = ("username", "first_name", "last_name")
    ordering = ("username",)
    add_fieldsets = (("Akun baru", {"fields": ("username", "password1", "password2", "first_name", "last_name", "is_active", "groups", "change_reason")}),)
    fieldsets = (
        ("Identitas akun", {"fields": ("username", "password", "first_name", "last_name")}),
        ("Akses", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Jejak", {"fields": ("is_demo", "last_login", "date_joined", "change_reason")}),
    )
    readonly_fields = ("is_demo", "last_login", "date_joined")

    def changeform_view(self, request, object_id=None, form_url="", extra_context=None):
        # Serialize administrative changes, including last-manager validation.
        with transaction.atomic():
            if request.method == "POST":
                list(Group.objects.select_for_update().filter(name__in=["operator", "platform_admin"]).order_by("pk"))
            return super().changeform_view(request, object_id, form_url, extra_context)

    def allowed_roles(self, request):
        return PLATFORM_MANAGEABLE_ROLES if is_platform_admin(request.user) else MANAGEABLE_ROLES

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser:
            return queryset
        queryset = queryset.filter(is_superuser=False, user_permissions__isnull=True).exclude(pk=request.user.pk).exclude(
            groups__in=Group.objects.exclude(name__in=self.allowed_roles(request))).distinct()
        return queryset if is_platform_admin(request.user) else queryset.filter(is_staff=False)

    def manageable(self, request, obj):
        if request.user.is_superuser:
            return True
        if not (is_operator(request.user) or is_platform_admin(request.user)):
            return False
        return obj is None or (obj.pk != request.user.pk and (is_platform_admin(request.user) or not obj.is_staff) and not obj.is_superuser and
                               not obj.user_permissions.exists() and
                               not obj.groups.exclude(name__in=self.allowed_roles(request)).exists())

    def has_view_permission(self, request, obj=None):
        return self.manageable(request, obj) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self.manageable(request, obj) and super().has_change_permission(request, obj)

    def has_add_permission(self, request):
        return (request.user.is_superuser or is_operator(request.user) or is_platform_admin(request.user)) and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_fieldsets(self, request, obj=None):
        if request.user.is_superuser or obj is None:
            return super().get_fieldsets(request, obj)
        return (
            ("Identitas akun", {"fields": ("username", "password", "first_name", "last_name")}),
            ("Akses harian", {"fields": ("is_active", "groups")}),
            ("Jejak", {"fields": ("is_demo", "change_reason")}),
        )

    def get_form(self, request, obj=None, **kwargs):
        if not request.user.is_superuser:
            if is_platform_admin(request.user):
                kwargs["form"] = PlatformAccountChangeForm if obj else PlatformAccountCreationForm
            else:
                kwargs["form"] = OperatorAccountChangeForm if obj else OperatorAccountCreationForm
        return super().get_form(request, obj, **kwargs)

    def save_model(self, request, obj, form, change):
        if change:
            old = User.objects.get(pk=obj.pk)
            request.account_before = f"Peran awal: {', '.join(old.groups.values_list('name', flat=True))}; akun aktif: {old.is_active}; staf: {old.is_staff}; superuser: {old.is_superuser}; izin langsung: {', '.join(old.user_permissions.values_list('codename', flat=True))}"
        if not request.user.is_superuser:
            obj.is_staff = any(g.name == "operator" for g in form.cleaned_data.get("groups", []))
            obj.is_superuser = False
        super().save_model(request, obj, form, change)

    def construct_change_message(self, request, form, formsets, add=False):
        message = super().construct_change_message(request, form, formsets, add)
        if hasattr(request, "account_before"):
            message.append({"changed": {"fields": [request.account_before]}})
        account = getattr(form, "instance", None)
        if account is not None:
            message.append({"changed": {"fields": ["Peran akhir: " + ", ".join(account.groups.values_list("name", flat=True)), "Akun aktif: " + str(account.is_active), "Staf: " + str(account.is_staff), "Superuser: " + str(account.is_superuser), "Izin langsung: " + ", ".join(account.user_permissions.values_list("codename", flat=True))]}})
        return message


admin.site.unregister(Group)


@admin.register(Group)
class SuperuserGroupAdmin(ReasonedAdminMixin, GroupAdmin):
    form = ReasonForm

    def get_readonly_fields(self, request, obj=None):
        from .roles import ROLES
        return ("name",) if obj and obj.name in ROLES else ()
    def has_module_permission(self, request):
        return request.user.is_active and request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        return self.has_module_permission(request)

    has_change_permission = has_view_permission
    def has_delete_permission(self, request, obj=None):
        return False
