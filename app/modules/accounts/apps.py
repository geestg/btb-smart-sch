from django.apps import AppConfig
from django.contrib.admin.apps import AdminConfig


class SchoolAdminConfig(AdminConfig):
    default_site = "modules.accounts.admin_site.SchoolAdminSite"


class AccountsConfig(AppConfig):
    name = "modules.accounts"
    verbose_name = "Akun dan akses"
