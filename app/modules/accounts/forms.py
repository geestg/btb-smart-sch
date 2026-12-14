from django import forms
from django.contrib.auth.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm, AuthenticationForm
from django.contrib.auth.models import Group

from .models import User
from .roles import MANAGEABLE_ROLES, PLATFORM_MANAGEABLE_ROLES, ROLES


class RoleChoices(forms.ModelMultipleChoiceField):
    def label_from_instance(self, obj):
        return ROLES.get(obj.name, obj.name)


class ReasonForm(forms.ModelForm):
    change_reason = forms.CharField(label="Alasan perubahan", max_length=200,
                                   help_text="Dicatat pada riwayat. Jangan tulis kata sandi atau informasi sensitif.")


class AccountCreationForm(ReasonForm, UserCreationForm):
    groups = RoleChoices(label="Peran", required=False, queryset=Group.objects.all())
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "groups", "is_active")


class AccountChangeForm(ReasonForm, UserChangeForm):
    groups = RoleChoices(label="Peran", required=False, queryset=Group.objects.all())
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if self.instance.pk:
            old = User.objects.get(pk=self.instance.pk)
            for role in ("platform_admin", "operator"):
                if old.is_active and old.is_staff and old.groups.filter(name=role).exists():
                    remains = data.get("is_active", old.is_active) and data.get("is_staff", old.is_staff) and any(g.name == role for g in data.get("groups", old.groups.all()))
                    if not remains and not User.objects.filter(is_active=True, is_staff=True, groups__name=role).exclude(pk=old.pk).exists():
                        raise forms.ValidationError("Pengelola aktif terakhir untuk peran ini harus dipertahankan. Siapkan pengganti terlebih dahulu.")
        return data


class OperatorAccountCreationForm(AccountCreationForm):
    groups = RoleChoices(label="Peran", required=False,
                                            queryset=Group.objects.filter(name__in=MANAGEABLE_ROLES))


class OperatorAccountChangeForm(AccountChangeForm):
    groups = RoleChoices(label="Peran", required=False,
                                            queryset=Group.objects.filter(name__in=MANAGEABLE_ROLES))


class PlatformAccountCreationForm(AccountCreationForm):
    groups = RoleChoices(label="Peran", required=False, queryset=Group.objects.filter(name__in=PLATFORM_MANAGEABLE_ROLES))


class PlatformAccountChangeForm(AccountChangeForm):
    groups = RoleChoices(label="Peran", required=False, queryset=Group.objects.filter(name__in=PLATFORM_MANAGEABLE_ROLES))


class ReasonPasswordChangeForm(AdminPasswordChangeForm):
    change_reason = forms.CharField(label="Alasan perubahan", max_length=200)


class SchoolAuthenticationForm(AuthenticationForm):
    error_messages = {
        "invalid_login": "Nama pengguna atau kata sandi tidak sesuai. Periksa kembali lalu coba masuk.",
        "inactive": "Nama pengguna atau kata sandi tidak sesuai. Hubungi operator bila masalah berlanjut.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Nama pengguna"
        self.fields["username"].widget.attrs.update({"autocomplete": "username", "autofocus": True})
        self.fields["password"].label = "Kata sandi"
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})
