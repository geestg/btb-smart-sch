from django.urls import path
from . import views

app_name = "library"
urlpatterns = [
    path("", views.index, name="index"),
    path("judul/tambah/", views.book_edit, name="book_new"),
    path("judul/<int:pk>/", views.detail, name="detail"),
    path("judul/<int:pk>/ubah/", views.book_edit, name="book_edit"),
    path("judul/<int:pk>/riwayat/", views.history, name="history"),
    path("judul/<int:book_pk>/eksemplar/tambah/", views.copy_edit, name="copy_new"),
    path("judul/<int:book_pk>/eksemplar/<int:pk>/ubah/", views.copy_edit, name="copy_edit"),
    path("judul/<int:book_pk>/digital/tambah/", views.digital_edit, name="digital_new"),
    path("judul/<int:book_pk>/digital/<int:pk>/ubah/", views.digital_edit, name="digital_edit"),
    path("digital/<int:pk>/unduh/", views.digital_download, name="digital_download"),
    path("pinjaman/", views.loans, name="loans"),
    path("pinjaman/<int:pk>/", views.loan_detail, name="loan"),
    path("pinjaman/<int:pk>/kembali/", views.return_view, name="return"),
    path("pinjam/", views.checkout, name="checkout"),
    path("impor/", views.import_upload, name="import"),
    path("impor/template/", views.import_template, name="import_template"),
    path("impor/<uuid:pk>/", views.import_preview, name="import_preview"),
]
