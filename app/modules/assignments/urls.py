from django.urls import path
from . import views

app_name = "assignments"
urlpatterns = [
    path("", views.index, name="index"),
    path("tambah/", views.edit, name="new"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/ubah/", views.edit, name="edit"),
    path("<int:pk>/status/<slug:action>/", views.status_change, name="status"),
    path("<int:pk>/jawab/", views.answer, name="answer"),
    path("<int:pk>/rekap/", views.recap, name="recap"),
    path("<int:pk>/riwayat/", views.history, name="history"),
    path("<int:pk>/lampiran/", views.task_download, name="task_download"),
    path("<int:pk>/lampiran-draf/", views.draft_download, name="draft_download"),
    path("jawaban/<int:pk>/", views.version, name="version"),
    path("jawaban/<int:pk>/nilai/", views.feedback, name="feedback"),
    path("jawaban/<int:pk>/lampiran/", views.version_download, name="version_download"),
]
