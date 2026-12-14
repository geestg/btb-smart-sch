import logging
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from modules.materials.models import Attachment
from .access import borrowers, require_librarian
from .forms import canonical_code, inspect_digital
from .models import BookTitle, BookCopy, Loan, DigitalResource, LibraryEvent

logger = logging.getLogger(__name__)


class Conflict(Exception):
    pass


class SaveFailure(Exception):
    pass


@contextmanager
def library_transaction():
    files = []
    try:
        with transaction.atomic():
            yield files
    except Exception as exc:
        for name in files:
            try:
                default_storage.delete(name)
            except OSError:
                logger.error("Berkas baru koleksi digital perlu diperiksa setelah pembersihan gagal.")
        if isinstance(exc, (OSError, DatabaseError)):
            raise SaveFailure("Perubahan belum dapat disimpan. Periksa data, pilih ulang berkas bila perlu, lalu coba lagi setelah koneksi pulih.") from exc
        raise


def catalog_lock():
    # One transaction-scoped PostgreSQL lock serializes manual catalog writes and imports.
    # This also covers catalog codes/barcodes that do not exist yet.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [482041])


def record(actor, entity, key, reason, snapshot, book=None):
    if not reason or len(reason) > 200:
        raise ValidationError("Isi alasan pencatatan, maksimal 200 karakter.")
    LibraryEvent.objects.create(actor=actor, entity=entity, key=str(key), reason=reason, snapshot=snapshot, book=book)


BOOK_FIELDS = ["title", "author", "isbn", "publisher", "publication_year", "category", "description", "archived"]
DIGITAL_FIELDS = ["label", "permission", "rights_holder", "permission_basis", "allow_teacher", "allow_student", "published"]


def save_book(actor, data, pk=None):
    require_librarian(actor)
    with library_transaction():
        catalog_lock()
        book = BookTitle.objects.select_for_update().get(pk=pk) if pk else BookTitle(catalog_code=canonical_code(data["catalog_code"]))
        before = {f: getattr(book, f) for f in BOOK_FIELDS} if pk else {}
        if pk:
            if book.revision != data["revision"]:
                raise Conflict("Judul sudah berubah. Muat ulang sebelum menyimpan koreksi.")
            book.revision += 1
        for field in BOOK_FIELDS:
            setattr(book, field, data[field])
        book.full_clean()
        book.save()
        record(actor, "book", book.pk, data["reason"], {"before": before, "after": {f: getattr(book, f) for f in BOOK_FIELDS}}, book)
    return book


def save_copy(actor, book_id, data, pk=None):
    require_librarian(actor)
    with library_transaction():
        catalog_lock()
        book = BookTitle.objects.select_for_update().get(pk=book_id)
        copy = BookCopy.objects.select_for_update().get(pk=pk, book=book) if pk else BookCopy(book=book, barcode=canonical_code(data["barcode"]))
        before = {"condition": copy.condition, "shelf": copy.shelf} if pk else {}
        if pk:
            if copy.revision != data["revision"]:
                raise Conflict("Eksemplar sudah berubah. Muat ulang formulir.")
            if copy.condition != data["condition"] and copy.loans.filter(returned_at__isnull=True).exists():
                raise Conflict("Kondisi eksemplar yang sedang dipinjam dicatat saat pengembalian. Riwayat pinjaman tidak diubah dari formulir eksemplar.")
            copy.revision += 1
        copy.condition, copy.shelf = data["condition"], data["shelf"]
        copy.full_clean()
        copy.save()
        record(actor, "copy", copy.pk, data["reason"], {"barcode": copy.barcode, "before": before, "after": {"condition": copy.condition, "shelf": copy.shelf}}, book)
    return copy


def save_digital(actor, book_id, data, pk=None):
    require_librarian(actor)
    with library_transaction() as files:
        book = BookTitle.objects.select_for_update().get(pk=book_id)
        resource = DigitalResource.objects.select_for_update().get(pk=pk, book=book) if pk else DigitalResource(book=book)
        before = {f: getattr(resource, f) for f in DIGITAL_FIELDS} if pk else {}
        before["attachment_id"] = resource.attachment_id
        if pk:
            if resource.revision != data["revision"]:
                raise Conflict("Koleksi digital sudah berubah. Muat ulang untuk melihat izin terbaru.")
            resource.revision += 1
        for field in DIGITAL_FIELDS:
            setattr(resource, field, data[field])
        if resource.published and book.archived:
            raise ValidationError("Judul diarsipkan. Pulihkan judul sebelum menerbitkan koleksi digital.")
        if data.get("attachment"):
            info = inspect_digital(data["attachment"])
            name = f"library/{uuid4().hex}.{info.pop('suffix')}"
            files.append(name)
            saved = default_storage.save(name, data["attachment"])
            if saved != name:
                files.append(saved)
            resource.attachment = Attachment.objects.create(file=saved, **info)
        elif data.get("remove_attachment"):
            resource.attachment = None
        # Model constraint is also validated before writing, so publication never precedes permission.
        resource.full_clean()
        resource.save()
        after = {f: getattr(resource, f) for f in DIGITAL_FIELDS}
        after["attachment_id"] = resource.attachment_id
        record(actor, "digital", resource.pk, data["reason"], {"before": before, "after": after}, book)
    return resource


def check_available(copy, borrower):
    if not borrowers().filter(pk=borrower.pk).exists():
        raise Conflict("Peminjam tidak aktif atau tidak memiliki peran yang diizinkan. Periksa akun peminjam.")
    if copy.book.archived or copy.condition != BookCopy.Condition.GOOD or copy.loans.filter(returned_at__isnull=True).exists():
        raise Conflict("Eksemplar tidak tersedia untuk dipinjam. Periksa arsip, kondisi dan pinjaman aktifnya.")
    if Loan.objects.filter(borrower=borrower, returned_at__isnull=True).count() >= settings.LIBRARY_LOAN_QUOTA:
        raise Conflict("Peminjam telah mencapai kuota pengembangan sementara. Periksa pinjaman aktif atau konfigurasi yang disetujui petugas.")


def lend(actor, data):
    require_librarian(actor)
    barcode = canonical_code(data["barcode"])
    with library_transaction():
        previous = Loan.objects.filter(token=data["token"]).first()
        if previous:
            if previous.borrower_id != data["borrower"].pk or previous.barcode != barcode:
                raise Conflict("Identitas permintaan dipakai untuk pinjaman berbeda. Muat ulang formulir.")
            return previous
        initial = BookCopy.objects.filter(barcode=barcode).first()
        if not initial:
            raise ValidationError("Barcode belum terdaftar. Periksa hasil pindai/ketikan atau daftarkan eksemplar.")
        book = BookTitle.objects.select_for_update().get(pk=initial.book_id)
        copy = BookCopy.objects.select_for_update().get(pk=initial.pk)
        copy.book = book
        borrower = get_user_model().objects.select_for_update().get(pk=data["borrower"].pk)
        # Recheck after locks: retries and different copies for one borrower are serialized.
        previous = Loan.objects.filter(token=data["token"]).first()
        if previous:
            if previous.borrower_id != borrower.pk or previous.barcode != barcode:
                raise Conflict("Identitas permintaan tidak sesuai pinjaman ini.")
            return previous
        check_available(copy, borrower)
        now = timezone.now()
        loan = Loan.objects.create(copy=copy, borrower=borrower, lent_by=actor, token=data["token"], borrowed_at=now,
            due_at=now + timedelta(days=settings.LIBRARY_LOAN_DAYS), duration_days=settings.LIBRARY_LOAN_DAYS, quota=settings.LIBRARY_LOAN_QUOTA,
            book_title=book.title, catalog_code=book.catalog_code, barcode=copy.barcode)
        record(actor, "loan", loan.pk, data["reason"], {"action": "borrow", "borrower_id": borrower.pk, "receipt": str(loan.receipt), "due_at": loan.due_at.isoformat(), "duration_days": loan.duration_days, "quota": loan.quota}, book)
    return loan


def return_loan(actor, pk, data):
    require_librarian(actor)
    with library_transaction():
        initial = Loan.objects.select_related("copy").get(pk=pk)
        book = BookTitle.objects.select_for_update().get(pk=initial.copy.book_id)
        copy = BookCopy.objects.select_for_update().get(pk=initial.copy_id)
        loan = Loan.objects.select_for_update().get(pk=pk)
        if loan.returned_at:
            return loan
        if data["condition"] not in BookCopy.Condition.values:
            raise ValidationError("Pilih kondisi pengembalian yang tersedia.")
        loan.returned_at = timezone.now()
        loan.returned_by = actor
        loan.return_receipt = uuid4()
        loan.return_condition = data["condition"]
        loan.save()
        copy.condition = data["condition"]
        copy.revision += 1
        copy.save()
        record(actor, "loan", loan.pk, data["reason"], {"action": "return", "return_receipt": str(loan.return_receipt), "condition": copy.condition}, book)
    return loan
