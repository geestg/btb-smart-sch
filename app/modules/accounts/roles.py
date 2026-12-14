from django.contrib.auth.models import Group, Permission
from django.db.models import Q

ROLES = {
    "platform_admin": "Admin Platform",
    "operator": "Operator akun",
    "teacher": "Guru",
    "student": "Siswa",
    "librarian": "Pustakawan",
    "curriculum": "Kurikulum",
    "proctor": "Pengawas",
    "bk_reporter": "Pelapor BK",
    "bk_staff": "Guru BK",
    "leadership": "Pimpinan berwenang",
    "guardian": "Orang Tua",
}
MANAGEABLE_ROLES = ("teacher", "student")
PLATFORM_MANAGEABLE_ROLES = (*MANAGEABLE_ROLES, "operator", "librarian")


def is_platform_admin(user):
    return user.is_authenticated and user.is_active and user.is_staff and "platform_admin" in role_names(user)


def can_administer(user):
    return user.is_active and (user.is_superuser or is_operator(user) or is_platform_admin(user))


def role_names(user):
    if not user.is_authenticated or not user.is_active:
        return set()
    return set(user.groups.values_list("name", flat=True))


def is_operator(user):
    return user.is_authenticated and user.is_active and user.is_staff and "operator" in role_names(user)


def setup_roles():
    """Create known roles; only the operator role needs model permissions in stage 1."""
    for name in ROLES:
        Group.objects.get_or_create(name=name)
    operator = Group.objects.get(name="operator")
    permitted = Permission.objects.filter(Q(content_type__app_label="accounts",content_type__model="user") |
                                          Q(content_type__app_label="academics"), codename__regex=r"^(add|view|change)_")
    operator.permissions.set(permitted)
    Group.objects.get(name="platform_admin").permissions.set(permitted)
