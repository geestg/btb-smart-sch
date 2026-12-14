import hashlib
from io import BytesIO
from pathlib import PurePath
import unicodedata

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from pypdf import PdfReader


class MaterialUploadLimitHandler(FileUploadHandler):
    """Stop disk/memory accumulation early; the form must reject the interrupted upload."""
    def __init__(self, request=None):
        super().__init__(request)
        self.total = 0
        self.file_count = 0
        self.scoped = request.path.startswith(("/materi/", "/tugas/", "/perpustakaan/", "/bk/"))
        self.limit = settings.TASK_MAX_UPLOAD_BYTES if request.path.startswith("/tugas/") else settings.MATERIAL_MAX_UPLOAD_BYTES
        if request.path.startswith("/perpustakaan/"):
            self.limit = settings.LIBRARY_CSV_MAX_BYTES if request.path == "/perpustakaan/impor/" else settings.LIBRARY_MAX_UPLOAD_BYTES
        if request.path.startswith("/bk/"):
            self.limit = settings.BK_MAX_UPLOAD_BYTES

    def new_file(self, *args, **kwargs):
        super().new_file(*args, **kwargs)
        self.file_count += 1
        if self.scoped:
            self.request.material_file_started = True
            if self.field_name != "attachment":
                self.request.material_upload_error = "Lampiran tidak dikenali. Muat ulang formulir lalu pilih kembali berkas."
                raise StopUpload(connection_reset=False)
            if self.file_count > 1:
                self.request.material_upload_error = "Unggah satu lampiran saja untuk setiap kiriman."
                raise StopUpload(connection_reset=False)

    def receive_data_chunk(self, raw_data, start):
        if self.scoped:
            self.total += len(raw_data)
            if self.total > self.limit:
                self.request.material_upload_error = "Ukuran lampiran melewati batas pengembangan. Pilih berkas yang lebih kecil lalu kirim kembali."
                raise StopUpload(connection_reset=False)
        return raw_data

    def file_complete(self, file_size):
        if self.scoped:
            self.request.material_file_complete = True
        return None


def upload_issue(request):
    error = getattr(request, "material_upload_error", None)
    if error:
        return error
    if getattr(request, "material_file_started", False) and not getattr(request, "material_file_complete", False):
        return "Unggahan lampiran terputus. Masukan belum disimpan; pilih ulang berkas lalu kirim kembali."
    return None


def inspect_upload(upload, *, max_bytes=None, allowed_types=None):
    max_bytes = settings.MATERIAL_MAX_UPLOAD_BYTES if max_bytes is None else max_bytes
    allowed_types = settings.MATERIAL_ALLOWED_TYPES if allowed_types is None else allowed_types
    name = unicodedata.normalize("NFC", upload.name).strip()
    stem = PurePath(name).stem.upper()
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"{prefix}{n}" for prefix in ("COM", "LPT") for n in range(1, 10)}
    if (not name or len(name) > 180 or any(ord(char) < 32 or ord(char) == 127 for char in name)
            or any(char in name for char in '/\\:<>"|?*') or name.endswith((".", " ")) or stem in reserved):
        raise ValidationError("Nama berkas tidak dapat digunakan. Gunakan nama singkat tanpa karakter kontrol atau tanda khusus.")
    suffix = PurePath(name).suffix.lower().lstrip(".")
    if suffix not in allowed_types:
        raise ValidationError("Tipe lampiran tidak diizinkan oleh konfigurasi pengembangan. Pilih tipe yang tercantum pada formulir.")
    try:
        upload.seek(0)
        content = upload.read(max_bytes + 1)
        upload.seek(0)
    except (OSError, ValueError) as exc:
        raise ValidationError("Lampiran belum dapat dibaca. Pilih ulang berkas dan kirim kembali setelah penyimpanan tersedia.") from exc
    if not content or len(content) > max_bytes:
        raise ValidationError("Lampiran kosong atau melewati batas ukuran pengembangan. Pilih berkas lain.")
    if suffix == "pdf":
        try:
            if not content.startswith(b"%PDF-"):
                raise ValueError
            reader = PdfReader(BytesIO(content), strict=True)
            if reader.is_encrypted or len(reader.pages) < 1:
                raise ValueError
        except Exception as exc:
            raise ValidationError("PDF tidak dapat diperiksa. Pilih PDF yang utuh, memiliki halaman dan tidak terenkripsi.") from exc
        content_type = "application/pdf"
    else:
        try:
            text = content.decode("utf-8-sig")
            if any(ord(char) < 32 and char not in "\t\n\r\f" for char in text):
                raise ValueError
        except (UnicodeError, ValueError) as exc:
            raise ValidationError("Isi berkas bukan teks UTF-8 yang dapat dibaca. Simpan sebagai TXT UTF-8 lalu unggah kembali.") from exc
        content_type = "text/plain; charset=utf-8"
    # Browser-provided MIME is never the authority; bytes + supported parser decide.
    return {"original_name": name, "suffix": suffix, "content_type": content_type,
            "byte_size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
