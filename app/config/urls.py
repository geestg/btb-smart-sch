from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path
from django.views.generic import RedirectView

from modules.accounts.forms import SchoolAuthenticationForm
from modules.portal import views
from modules.portal.services import SERVICES

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="portal", permanent=False)),
    path("masuk/", LoginView.as_view(template_name="registration/login.html", authentication_form=SchoolAuthenticationForm,
                                    redirect_authenticated_user=True), name="login"),
    path("keluar/", LogoutView.as_view(), name="logout"),
    path("portal/", views.portal, name="portal"),
    path("kelola/", admin.site.urls),
    path("health/ready/", views.ready, name="ready"),
    path("materi/", include("modules.materials.urls")),
    path("tugas/", include("modules.assignments.urls")),
    path("perpustakaan/", include("modules.library.urls")),
    path("bk/", include("modules.counseling.urls")),
    path("lms/", include("modules.learning.urls")),
]
for service in SERVICES:
    if not service.available:
        urlpatterns.append(path(f"{service.slug}/", views.service_unavailable, {"slug": service.slug}, name=f"service_{service.slug}"))
handler403 = "modules.portal.views.forbidden"
handler404 = "modules.portal.views.not_found"
handler500 = "modules.portal.views.server_error"
