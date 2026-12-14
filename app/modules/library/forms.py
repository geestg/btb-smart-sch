from uuid import uuid4
from django import forms
from django.conf import settings
from modules.materials.uploads import inspect_upload
from .access import borrowers
from .models import BookTitle, BookCopy, DigitalResource


def canonical_code(value):
    return value.strip().upper()


def inspect_digital(upload):
    return inspect_upload(upload, max_bytes=settings.LIBRARY_MAX_UPLOAD_BYTES, allowed_types=settings.LIBRARY_ALLOWED_TYPES)


class ReasonForm(forms.Form):
    reason = forms.CharField(label="Alasan pencatatan / perubahan", max_length=200)


class BookForm(forms.ModelForm):
    reason = ReasonForm.base_fields["reason"]

    class Meta:
        model = BookTitle
        fields = ["catalog_code", "title", "author", "isbn", "publisher", "publication_year", "category", "description", "archived", "revision"]
        labels = {"catalog_code": "Kode katalog", "title": "Judul", "author": "Penulis", "isbn": "ISBN (opsional)", "publisher": "Penerbit", "publication_year": "Tahun terbit", "category": "Kategori", "description": "Deskripsi", "archived": "Arsipkan judul"}
        widgets = {"description": forms.Textarea(attrs={"rows": 4}), "revision": forms.HiddenInput()}
        help_texts = {"catalog_code": "Identitas judul, terpisah dari ISBN dan barcode. Huruf dinormalisasi menjadi kapital.", "isbn": "Boleh sama pada judul/eksemplar berbeda; bukan barcode."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["catalog_code"].disabled = True
        else:
            self.initial["revision"] = 1

    def clean_catalog_code(self):
        return canonical_code(self.cleaned_data["catalog_code"])


class CopyForm(forms.ModelForm):
    reason = ReasonForm.base_fields["reason"]

    class Meta:
        model = BookCopy
        fields = ["barcode", "condition", "shelf", "revision"]
        labels = {"barcode": "Barcode eksemplar", "condition": "Kondisi eksemplar", "shelf": "Lokasi rak"}
        widgets = {"revision": forms.HiddenInput()}
        help_texts = {"barcode": "Unik per eksemplar, 1–64 huruf/angka/titik/garis bawah/tanda hubung. Huruf menjadi kapital. Jangan gunakan ISBN sebagai identitas semua eksemplar."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["barcode"].disabled = True
        else:
            self.initial["revision"] = 1

    def clean_barcode(self):
        return canonical_code(self.cleaned_data["barcode"])


class DigitalForm(ReasonForm):
    label = forms.CharField(label="Nama koleksi digital", max_length=200)
    permission = forms.ChoiceField(label="Status izin", choices=DigitalResource.Permission.choices)
    rights_holder = forms.CharField(label="Pemegang hak / pemberi izin", max_length=200, required=False)
    permission_basis = forms.CharField(label="Dasar dan rujukan bukti izin", max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 4}),
        help_text="Catat jenis lisensi, rujukan dokumen/persetujuan serta cakupannya. Unggahan sendiri bukan bukti izin publikasi.")
    allow_teacher = forms.BooleanField(label="Diizinkan untuk Guru", initial=True, required=False)
    allow_student = forms.BooleanField(label="Diizinkan untuk Siswa", initial=True, required=False)
    published = forms.BooleanField(label="Terbitkan untuk pembaca yang diizinkan", required=False)
    attachment = forms.FileField(label="Berkas koleksi digital", required=False)
    remove_attachment = forms.BooleanField(label="Lepaskan berkas saat ini", required=False)
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1, initial=1)

    def __init__(self, *args, resource=None, upload_error=None, **kwargs):
        self.upload_error = upload_error
        super().__init__(*args, **kwargs)
        if resource:
            self.initial.update({f: getattr(resource, f) for f in ["label", "permission", "rights_holder", "permission_basis", "allow_teacher", "allow_student", "published", "revision"]})
        self.resource = resource
        if not resource or not resource.attachment_id:
            self.fields.pop("remove_attachment")
        self.fields["attachment"].widget.attrs["accept"] = ",".join(f".{t}" for t in settings.LIBRARY_ALLOWED_TYPES)
        self.order_fields(["label", "permission", "rights_holder", "permission_basis", "allow_teacher", "allow_student", "attachment", "remove_attachment", "published", "reason", "revision"])

    def clean(self):
        data = super().clean()
        if self.upload_error:
            self.add_error("attachment", self.upload_error)
        if data.get("attachment"):
            inspect_digital(data["attachment"])
        if data.get("attachment") and data.get("remove_attachment"):
            self.add_error("attachment", "Pilih mengganti atau melepaskan berkas.")
        if data.get("published"):
            if data.get("permission") != "granted" or not data.get("rights_holder") or not data.get("permission_basis"):
                raise forms.ValidationError("Publikasi memerlukan izin tercatat, pemegang hak dan rujukan bukti izin. Matikan publikasi bila izin belum ada/dicabut.")
            if not (data.get("attachment") or (self.resource and self.resource.attachment_id and not data.get("remove_attachment"))):
                self.add_error("attachment", "Pilih berkas sebelum menerbitkan.")
            if not data.get("allow_teacher") and not data.get("allow_student"):
                raise forms.ValidationError("Pilih setidaknya satu kelompok pembaca yang mendapat izin.")
        return data


class CheckoutForm(ReasonForm):
    borrower = forms.ModelChoiceField(label="Peminjam", queryset=None)
    barcode = forms.CharField(label="Pindai / ketik barcode eksemplar", max_length=64, widget=forms.TextInput(attrs={"autocomplete": "off"}))
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["borrower"].queryset = borrowers()
        self.order_fields(["borrower", "barcode", "reason", "token"])

    def clean_barcode(self):
        return canonical_code(self.cleaned_data["barcode"])


class ReturnForm(ReasonForm):
    condition = forms.ChoiceField(label="Kondisi setelah pengembalian", choices=BookCopy.Condition.choices)


class CSVForm(forms.Form):
    attachment = forms.FileField(label="Berkas CSV UTF-8", widget=forms.FileInput(attrs={"accept": ".csv"}))

    def __init__(self, *args, upload_error=None, **kwargs):
        self.upload_error = upload_error
        super().__init__(*args, **kwargs)

    def clean(self):
        data = super().clean()
        if self.upload_error:
            self.add_error("attachment", self.upload_error)
        return data
