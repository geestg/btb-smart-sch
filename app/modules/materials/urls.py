from django.urls import path
from . import views

app_name = "materials"
urlpatterns = [
    path("", views.index, name="index"),
    path("baru/", views.edit, name="new"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/ubah/", views.edit, name="edit"),
    path("<int:pk>/status/<str:action>/", views.status_change, name="status"),
    path("<int:pk>/riwayat/", views.history, name="history"),
    path("<int:pk>/lampiran/<int:revision_pk>/", views.download, name="download"),
]
