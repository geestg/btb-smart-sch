from urllib.parse import urlencode

from django.contrib.admin import AdminSite
from django.contrib.auth.views import LogoutView
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from .roles import can_administer


class SchoolAdminSite(AdminSite):
    site_header = "Pengelolaan BTB Smart School"
    site_title = "Pengelolaan sekolah"
    index_title = "Akun dan data induk"
    site_url = "/portal/"
    enable_nav_sidebar = False
    index_template = "admin/school_index.html"

    def index(self, request, extra_context=None):
        from .models import User
        from modules.academics.models import Enrollment, TeachingAssignment
        context = {"active_accounts": User.objects.filter(is_active=True).count(),
                   "active_enrollments": Enrollment.objects.filter(is_active=True).count(),
                   "active_assignments": TeachingAssignment.objects.filter(is_active=True).count()}
        return super().index(request, {**(extra_context or {}), **context})

    def has_permission(self, request):
        allowed = can_administer(request.user)
        if request.user.is_authenticated and not allowed:
            raise PermissionDenied
        return allowed

    def login(self, request, extra_context=None):
        if request.user.is_authenticated:
            raise PermissionDenied
        return redirect(reverse("login") + "?" + urlencode({"next": request.GET.get("next", reverse("admin:index"))}))

    def logout(self, request, extra_context=None):
        return LogoutView.as_view()(request)
