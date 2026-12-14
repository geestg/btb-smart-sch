import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.admin.models import LogEntry
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, close_old_connections, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.client import encode_multipart
from django.utils import timezone
from modules.accounts.roles import setup_roles
from modules.library.models import BookTitle, BookCopy, Loan, DigitalResource, ImportBatch, LibraryEvent
from modules.library.services import save_book, save_copy, save_digital, lend, return_loan, Conflict, SaveFailure
from modules.library.imports import COLUMNS, read_csv, preview_import, apply_import
from modules.materials.models import Attachment
from tests import test_materials as fixtures

User = get_user_model()


def book_data(**kw):
    return dict(catalog_code="DEMO-BUKU", title="Buku Uji Sintetis", author="Penulis Sintetis", isbn="9780000000000", publisher="Penerbit Uji", publication_year=2026,
        category="Sintetis", description="Bukan data koleksi nyata.", archived=False, revision=1, reason="Pengujian sintetis", **kw)


def copy_data(barcode="DEMO-001", **kw):
    return {"barcode": barcode, "condition": "good", "shelf": "DEMO Rak A", "revision": 1, "reason": "Uji eksemplar", **kw}


def digital_data(**kw):
    return {"label": "Koleksi Uji Sintetis", "permission": "pending", "rights_holder": "", "permission_basis": "", "allow_teacher": True,
        "allow_student": True, "published": False, "revision": 1, "reason": "Uji izin digital", **kw}


def csv_file(rows, **kw):
    output = StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return SimpleUploadedFile("koleksi.csv", output.getvalue().encode("utf-8-sig"), content_type="text/csv", **kw)


def csv_row(barcode="DEMO-CSV-01", **kw):
    return {"catalog_code": "DEMO-CSV", "title": "Buku Impor Sintetis", "author": "Penulis Impor", "isbn": "", "publisher": "", "publication_year": "2026", "category": "Uji", "barcode": barcode, "condition": "good", "shelf": "DEMO Rak B", **kw}


def setup_data(target):
    setup_roles()
    def account(username, role, **kw):
        u = User.objects.create(username=username, **kw)
        u.groups.add(Group.objects.get(name=role))
        return u
    target.librarian = account("pustakawan.uji", "librarian")
    target.other_librarian = account("pustakawan.b.uji", "librarian")
    target.student = account("siswa.pustaka.uji", "student")
    target.other_student = account("siswa.pustaka.b.uji", "student")
    target.teacher = account("guru.pustaka.uji", "teacher")
    target.admin = account("admin.pustaka.uji", "platform_admin", is_staff=True)
    target.operator = account("operator.pustaka.uji", "operator", is_staff=True)
    target.guardian = account("wali.pustaka.uji", "guardian")
    target.book = save_book(target.librarian, book_data())
    target.copy = save_copy(target.librarian, target.book.pk, copy_data())


@override_settings(ALLOWED_HOSTS=["testserver"])
class LibraryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_data(cls)

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        override = override_settings(STORAGES={"default": {"BACKEND": "modules.accounts.storage.PrivateFileSystemStorage", "OPTIONS": {"location": self.directory.name}},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}})
        override.enable()
        self.addCleanup(override.disable)
        self.client.force_login(self.librarian)

    def loan_data(self, **kw):
        return {"borrower": self.student, "barcode": self.copy.barcode, "token": uuid4(), "reason": "Pinjam uji sintetis", **kw}

    def test_catalog_copies_checkout_return_history_and_same_isbn(self):
        second = save_copy(self.librarian, self.book.pk, copy_data("DEMO-002"))
        data = book_data()
        data["catalog_code"] = "DEMO-BUKU-B"
        same_isbn = save_book(self.librarian, data)
        self.assertEqual(same_isbn.isbn, self.book.isbn)
        loan = lend(self.librarian, self.loan_data())
        self.assertEqual(self.copy.availability, "Sedang dipinjam")
        self.assertEqual(second.availability, "Tersedia")
        self.assertEqual(loan.due_at - loan.borrowed_at, timedelta(days=7))
        result = return_loan(self.librarian, loan.pk, {"condition": "good", "reason": "Kembali uji"})
        self.assertTrue(result.return_receipt)
        self.assertEqual(self.copy.availability, "Tersedia")
        self.assertEqual(Loan.objects.count(), 1)
        self.assertEqual(self.client.get(f"/perpustakaan/judul/{self.book.pk}/riwayat/").status_code, 200)

    def test_barcode_unique_canonical_and_copy_identity_stable(self):
        with self.assertRaises(ValidationError):
            save_copy(self.librarian, self.book.pk, copy_data(" demo-001 "))
        with self.assertRaises(ValidationError):
            save_copy(self.librarian, self.book.pk, copy_data("../bad code"))
        response = self.client.post(f"/perpustakaan/judul/{self.book.pk}/eksemplar/{self.copy.pk}/ubah/", copy_data("FORGED"))
        self.assertEqual(response.status_code, 302)
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.barcode, "DEMO-001")
        with self.assertRaises(IntegrityError), transaction.atomic():
            BookCopy.objects.create(book=self.book, barcode="DEMO-001")

    def test_unavailable_conditions_archive_preserve_loan_and_return(self):
        for condition in ["damaged", "lost", "retired"]:
            copy = save_copy(self.librarian, self.book.pk, copy_data(f"DEMO-{condition.upper()}", condition=condition))
            with self.assertRaises(Conflict):
                lend(self.librarian, self.loan_data(barcode=copy.barcode))
        loan = lend(self.librarian, self.loan_data())
        data = book_data()
        data["archived"] = True
        save_book(self.librarian, data, self.book.pk)
        self.client.force_login(self.student)
        self.assertContains(self.client.get(f"/perpustakaan/pinjaman/{loan.pk}/"), str(loan.receipt))
        self.assertEqual(self.client.get(f"/perpustakaan/judul/{self.book.pk}/").status_code, 404)
        result = return_loan(self.librarian, loan.pk, {"condition": "good", "reason": "Kembali judul arsip"})
        self.assertTrue(result.returned_at)
        with self.assertRaises(Conflict):
            lend(self.librarian, self.loan_data())

    def test_catalog_search_filters_and_reader_pages(self):
        for account in [self.student, self.teacher]:
            self.client.force_login(account)
            self.assertContains(self.client.get("/perpustakaan/?q=Buku&category=Sintetis&available=yes"), self.book.title)
            self.assertNotContains(self.client.get("/perpustakaan/?q=TidakAda"), self.book.title)
            self.assertEqual(self.client.get(f"/perpustakaan/judul/{self.book.pk}/").status_code, 200)

    def test_get_post_management_import_history_other_loans_denied(self):
        loan = lend(self.librarian, self.loan_data())
        paths = ["judul/tambah/", f"judul/{self.book.pk}/ubah/", f"judul/{self.book.pk}/eksemplar/tambah/", f"judul/{self.book.pk}/eksemplar/{self.copy.pk}/ubah/",
            f"judul/{self.book.pk}/digital/tambah/", f"judul/{self.book.pk}/riwayat/", "pinjam/", f"pinjaman/{loan.pk}/kembali/", "impor/", "impor/template/"]
        for user in [self.teacher, self.student, self.admin, self.operator, self.guardian]:
            self.client.force_login(user)
            for path in paths:
                self.assertEqual(self.client.get("/perpustakaan/" + path).status_code, 403)
                self.assertIn(self.client.post("/perpustakaan/" + path, {}).status_code, [403, 405])
        self.client.force_login(self.other_student)
        self.assertEqual(self.client.get(f"/perpustakaan/pinjaman/{loan.pk}/").status_code, 404)
        self.assertNotContains(self.client.get("/perpustakaan/pinjaman/?state=all&borrower=" + str(self.student.pk)), self.student.username)
        self.client.force_login(self.student)
        self.assertContains(self.client.get("/perpustakaan/pinjaman/?state=all"), self.book.title)

    def test_lending_and_return_retries_do_not_duplicate(self):
        data = self.loan_data()
        first, second = lend(self.librarian, data), lend(self.librarian, data)
        self.assertEqual(first.receipt, second.receipt)
        with self.assertRaises(Conflict):
            lend(self.librarian, {**data, "borrower": self.other_student})
        first = return_loan(self.librarian, first.pk, {"condition": "damaged", "reason": "Perlu perawatan"})
        second = return_loan(self.other_librarian, first.pk, {"condition": "good", "reason": "Coba ulang"})
        self.assertEqual(first.return_receipt, second.return_receipt)
        self.assertEqual(second.return_condition, "damaged")
        self.assertEqual(LibraryEvent.objects.filter(entity="loan", key=str(first.pk)).count(), 2)
        self.copy.refresh_from_db()
        self.assertEqual(self.copy.availability, "Rusak / perlu perawatan")

    @override_settings(LIBRARY_LOAN_DAYS=4, LIBRARY_LOAN_QUOTA=1)
    def test_quota_configuration_due_time_and_inactive_borrower(self):
        second = save_copy(self.librarian, self.book.pk, copy_data("DEMO-002"))
        loan = lend(self.librarian, self.loan_data())
        self.assertEqual(loan.due_at - loan.borrowed_at, timedelta(days=4))
        with self.assertRaises(Conflict):
            lend(self.librarian, self.loan_data(barcode=second.barcode))
        self.other_student.is_active = False
        self.other_student.save()
        with self.assertRaises(Conflict):
            lend(self.librarian, self.loan_data(barcode=second.barcode, borrower=self.other_student))
        with patch("django.utils.timezone.now", return_value=loan.due_at):
            self.assertTrue(loan.overdue)

    def test_lend_and_return_rollback_keep_availability(self):
        with patch("modules.library.services.record", side_effect=IntegrityError("audit unavailable")):
            with self.assertRaises(SaveFailure):
                lend(self.librarian, self.loan_data())
        self.assertFalse(Loan.objects.exists())
        self.assertEqual(self.copy.availability, "Tersedia")
        loan = lend(self.librarian, self.loan_data())
        with patch("modules.library.services.record", side_effect=IntegrityError("audit unavailable")):
            with self.assertRaises(SaveFailure):
                return_loan(self.librarian, loan.pk, {"condition": "damaged", "reason": "Uji rollback"})
        loan.refresh_from_db()
        self.copy.refresh_from_db()
        self.assertIsNone(loan.returned_at)
        self.assertEqual(self.copy.condition, "good")
        self.assertEqual(self.copy.availability, "Sedang dipinjam")

    def test_active_loan_copy_condition_and_stale_forms_protected(self):
        lend(self.librarian, self.loan_data())
        with self.assertRaises(Conflict):
            save_copy(self.librarian, self.book.pk, copy_data(condition="lost"), self.copy.pk)
        data = book_data()
        save_book(self.librarian, data, self.book.pk)
        with self.assertRaises(Conflict):
            save_book(self.librarian, data, self.book.pk)

    def test_checkout_http_confirmation_return_receipt_and_form_errors(self):
        data = self.loan_data(action="preview")
        data["borrower"] = self.student.pk
        response = self.client.post("/perpustakaan/pinjam/", data)
        self.assertContains(response, "Periksa calon pinjaman")
        self.assertFalse(Loan.objects.exists())
        data["action"] = "confirm"
        response = self.client.post("/perpustakaan/pinjam/", data)
        loan = Loan.objects.get()
        self.assertRedirects(response, f"/perpustakaan/pinjaman/{loan.pk}/")
        response = self.client.post(f"/perpustakaan/pinjaman/{loan.pk}/kembali/", {"condition": "good", "reason": "Kembali HTTP"})
        self.assertRedirects(response, f"/perpustakaan/pinjaman/{loan.pk}/")
        self.assertContains(self.client.get(response["Location"]), "Pengembalian terkonfirmasi")
        self.assertContains(self.client.post("/perpustakaan/pinjam/", {**data, "barcode": "TIDAK-ADA", "action": "preview"}), "Barcode belum terdaftar")

    def test_database_active_copy_constraint(self):
        loan = lend(self.librarian, self.loan_data())
        with self.assertRaises(IntegrityError), transaction.atomic():
            Loan.objects.create(copy=self.copy, borrower=self.other_student, lent_by=self.librarian, token=uuid4(), borrowed_at=loan.borrowed_at,
                due_at=loan.due_at, duration_days=7, quota=3, book_title=self.book.title, catalog_code=self.book.catalog_code, barcode=self.copy.barcode)

    def test_digital_pending_publish_audience_revoke_and_private_download(self):
        resource = save_digital(self.librarian, self.book.pk, digital_data(attachment=fixtures.txt()))
        self.client.force_login(self.student)
        route = f"/perpustakaan/digital/{resource.pk}/unduh/"
        self.assertEqual(self.client.get(route).status_code, 404)
        with self.assertRaises(ValidationError):
            save_digital(self.librarian, self.book.pk, digital_data(published=True), resource.pk)
        permitted = digital_data(permission="granted", rights_holder="Penulis Sintetis", permission_basis="Izin contoh untuk uji, bukan izin buku nyata.", published=True, allow_student=False)
        resource = save_digital(self.librarian, self.book.pk, permitted, resource.pk)
        self.assertEqual(self.client.get(route).status_code, 404)
        self.client.force_login(self.teacher)
        response = self.client.get(route)
        self.assertEqual(b"".join(response.streaming_content), b"Isi materi sintetis, bukan data siswa.")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("sandbox", response["Content-Security-Policy"])
        save_digital(self.librarian, self.book.pk, digital_data(permission="withdrawn", revision=resource.revision), resource.pk)
        self.assertEqual(self.client.get(route).status_code, 404)
        self.client.force_login(self.librarian)
        self.assertEqual(self.client.get(route).status_code, 200)
        self.assertEqual(self.client.get("/media/library/guess.txt").status_code, 404)

    def test_digital_archived_book_disables_reader_download(self):
        resource = save_digital(self.librarian, self.book.pk, digital_data(permission="granted", rights_holder="Sintetis", permission_basis="Izin uji", published=True, attachment=fixtures.txt()))
        data = book_data()
        data["archived"] = True
        save_book(self.librarian, data, self.book.pk)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/perpustakaan/digital/{resource.pk}/unduh/").status_code, 404)

    def test_valid_pdf_download_and_library_type_configuration(self):
        with override_settings(LIBRARY_ALLOWED_TYPES=("txt",)):
            with self.assertRaises(ValidationError):
                save_digital(self.librarian, self.book.pk, digital_data(attachment=fixtures.pdf()))
        upload = fixtures.pdf()
        expected = upload.read()
        upload.seek(0)
        resource = save_digital(self.librarian, self.book.pk, digital_data(permission="granted", rights_holder="Pemegang hak sintetis",
            permission_basis="PDF dibuat sendiri untuk pengujian", published=True, attachment=upload))
        self.client.force_login(self.student)
        response = self.client.get(f"/perpustakaan/digital/{resource.pk}/unduh/")
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(response.streaming_content), expected)

    def test_digital_invalid_upload_preserves_form_and_metadata(self):
        response = self.client.post(f"/perpustakaan/judul/{self.book.pk}/digital/tambah/", digital_data(attachment=fixtures.txt(b"<html>bad</html>", "bad.html")))
        self.assertContains(response, "Koleksi Uji Sintetis")
        self.assertContains(response, "Tipe lampiran tidak diizinkan")
        self.assertFalse(DigitalResource.objects.exists())
        for upload in [fixtures.pdf(encrypted=True), fixtures.txt(b"\x00", "bad.txt")]:
            with self.assertRaises(ValidationError):
                save_digital(self.librarian, self.book.pk, digital_data(attachment=upload))

    def test_digital_storage_and_database_failure_cleanup_old_file_retained(self):
        resource = save_digital(self.librarian, self.book.pk, digital_data(attachment=fixtures.txt()))
        original = resource.attachment.file.name
        for target, error in [("modules.library.services.default_storage.save", OSError("unavailable")), ("modules.library.services.record", IntegrityError("unavailable"))]:
            with patch(target, side_effect=error):
                with self.assertRaises(SaveFailure):
                    save_digital(self.librarian, self.book.pk, digital_data(attachment=fixtures.txt(b"Isi baru", "baru.txt")), resource.pk)
            resource.refresh_from_db()
            self.assertEqual(resource.attachment.file.name, original)
            self.assertEqual(Attachment.objects.count(), 1)
        self.assertEqual(len(list(Path(self.directory.name).rglob("*.txt"))), 1)

    @override_settings(LIBRARY_MAX_UPLOAD_BYTES=12)
    def test_digital_stream_limit_and_interrupted_upload(self):
        route = f"/perpustakaan/judul/{self.book.pk}/digital/tambah/"
        response = self.client.post(route, digital_data(attachment=fixtures.txt(b"x" * 100)))
        self.assertContains(response, "melewati batas")
        with override_settings(LIBRARY_MAX_UPLOAD_BYTES=1024):
            body = encode_multipart("BOUNDARY", digital_data(attachment=fixtures.txt())).rsplit(b"\r\n--BOUNDARY--", 1)[0]
            self.assertContains(self.client.post(route, body, content_type="multipart/form-data; boundary=BOUNDARY"), "Unggahan lampiran terputus")
        self.assertFalse(DigitalResource.objects.exists())

    def test_csv_preview_apply_reimport_and_repeat_confirm(self):
        rows = [csv_row(), csv_row("DEMO-CSV-02")]
        batch = preview_import(self.librarian, csv_file(rows))
        self.assertEqual(BookCopy.objects.count(), 1)
        self.assertFalse(any(r["errors"] for r in batch.preview))
        batch = apply_import(self.librarian, batch.pk, "Impor sintetis")
        self.assertEqual(batch.result, {"titles_created": 1, "copies_created": 2, "skipped": 0})
        self.assertEqual(apply_import(self.librarian, batch.pk, "Retry").result, batch.result)
        again = preview_import(self.librarian, csv_file(rows))
        again = apply_import(self.librarian, again.pk, "Impor ulang")
        self.assertEqual(again.result["skipped"], 2)
        self.assertEqual(BookCopy.objects.count(), 3)

    def test_csv_duplicate_conflict_invalid_all_or_nothing(self):
        cases = [[csv_row(), csv_row()], [csv_row(), csv_row("DEMO-CSV-02", title="Judul berbeda")],
                 [csv_row(), csv_row("DEMO-001")], [csv_row(), csv_row("DEMO-CSV-02", condition="tidak-valid")],
                 [csv_row(), csv_row("DEMO-CSV-02", publication_year="tahun-rusak")]]
        for rows in cases:
            batch = preview_import(self.librarian, csv_file(rows))
            self.assertTrue(any(p["errors"] for p in batch.preview))
            with self.assertRaises(Conflict):
                apply_import(self.librarian, batch.pk, "Uji pembatalan")
            self.assertEqual(BookCopy.objects.count(), 1)
            self.assertEqual(BookTitle.objects.count(), 1)

    def test_csv_title_conflict_and_conflict_after_preview(self):
        batch = preview_import(self.librarian, csv_file([csv_row(catalog_code=self.book.catalog_code)]))
        self.assertTrue(batch.preview[0]["errors"])
        batch = preview_import(self.librarian, csv_file([csv_row()]))
        save_copy(self.librarian, self.book.pk, copy_data("DEMO-CSV-01"))
        with self.assertRaises(Conflict):
            apply_import(self.librarian, batch.pk, "Konfirmasi setelah berubah")
        self.assertFalse(BookTitle.objects.filter(catalog_code="DEMO-CSV").exists())

    def test_csv_malformed_headers_encoding_size_row_limit(self):
        bad = [b"bad,headers\na,b", b"\xff\xfe", b"", (",".join(COLUMNS) + '\n"unterminated').encode()]
        for content in bad:
            with self.assertRaises(ValidationError):
                read_csv(SimpleUploadedFile("bad.csv", content))
        with override_settings(LIBRARY_CSV_MAX_ROWS=1):
            with self.assertRaises(ValidationError):
                read_csv(csv_file([csv_row(), csv_row("DEMO-CSV-02")]))
        with override_settings(LIBRARY_CSV_MAX_BYTES=10):
            with self.assertRaises(ValidationError):
                read_csv(csv_file([csv_row()]))
        raw = ",".join(COLUMNS) + "\na,b,c"
        batch = preview_import(self.librarian, SimpleUploadedFile("bad.csv", raw.encode()))
        self.assertTrue(batch.preview[0]["errors"])

    def test_csv_transaction_failure_and_expired_preview(self):
        batch = preview_import(self.librarian, csv_file([csv_row(), csv_row("DEMO-CSV-02")]))
        with patch("modules.library.imports.record", side_effect=[None, IntegrityError("failure on second row")]):
            with self.assertRaises(SaveFailure):
                apply_import(self.librarian, batch.pk, "Uji rollback impor")
        self.assertEqual(BookTitle.objects.count(), 1)
        self.assertEqual(BookCopy.objects.count(), 1)
        batch.refresh_from_db()
        self.assertIsNone(batch.applied_at)
        with patch("django.utils.timezone.now", return_value=batch.created_at + timedelta(minutes=30)):
            with self.assertRaises(Conflict):
                apply_import(self.librarian, batch.pk, "Pratinjau kedaluwarsa")

    def test_csv_http_template_preview_confirmation_and_ownership(self):
        self.assertEqual(self.client.get("/perpustakaan/impor/template/").status_code, 200)
        response = self.client.post("/perpustakaan/impor/", {"attachment": csv_file([csv_row()])})
        batch = ImportBatch.objects.get()
        self.assertRedirects(response, f"/perpustakaan/impor/{batch.pk}/")
        self.client.force_login(self.other_librarian)
        self.assertEqual(self.client.get(response["Location"]).status_code, 404)
        self.assertEqual(self.client.post(response["Location"], {"reason": "Akses lain"}).status_code, 404)
        self.client.force_login(self.librarian)
        self.assertEqual(self.client.post(response["Location"], {"reason": "Impor HTTP"}).status_code, 302)
        self.assertContains(self.client.get(response["Location"]), "Impor sudah diterapkan")

    def test_platform_grants_librarian_with_audit_no_escalation_operator_denied(self):
        self.client.force_login(self.admin)
        data = {"username": self.teacher.username, "is_active": "on", "groups": [Group.objects.get(name="librarian").pk], "change_reason": "Penugasan pustakawan sintetis", "is_superuser": "on", "is_staff": "on"}
        self.assertEqual(self.client.post(f"/kelola/accounts/user/{self.teacher.pk}/change/", data).status_code, 302)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_superuser or self.teacher.is_staff)
        self.assertTrue(self.teacher.groups.filter(name="librarian").exists())
        self.assertIn("librarian", LogEntry.objects.latest("pk").change_message)
        self.client.force_login(self.operator)
        data["username"] = self.other_student.username
        self.assertEqual(self.client.post(f"/kelola/accounts/user/{self.other_student.pk}/change/", data).status_code, 200)
        self.assertFalse(self.other_student.groups.filter(name="librarian").exists())
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get("/kelola/").status_code, 403)
        self.assertEqual(self.client.get("/perpustakaan/judul/tambah/").status_code, 200)

    def test_revoked_librarian_role_cannot_mutate_or_download(self):
        self.librarian.groups.clear()
        with self.assertRaises(PermissionDenied):
            lend(self.librarian, self.loan_data())
        self.assertEqual(self.client.post("/perpustakaan/judul/tambah/", {}).status_code, 403)


@override_settings(ALLOWED_HOSTS=["testserver"])
class LibraryConcurrencyTests(TransactionTestCase):
    def setUp(self):
        setup_data(self)

    def concurrent(self, func):
        barrier = Barrier(2)
        def execute(index):
            close_old_connections()
            try:
                actor = User.objects.get(pk=[self.librarian.pk, self.other_librarian.pk][index])
                barrier.wait(timeout=10)
                try:
                    return func(index, actor)
                except Conflict:
                    return "conflict"
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            return list(pool.map(execute, range(2)))

    def test_two_staff_same_copy_one_active_loan(self):
        def send(i, actor):
            return str(lend(actor, {"borrower": self.student, "barcode": self.copy.barcode, "token": uuid4(), "reason": "Uji bersamaan"}).receipt)
        results = self.concurrent(send)
        self.assertEqual(results.count("conflict"), 1)
        self.assertEqual(Loan.objects.count(), 1)

    def test_same_token_parallel_one_receipt(self):
        token = uuid4()
        results = self.concurrent(lambda i, actor: str(lend(actor, {"borrower": self.student, "barcode": self.copy.barcode, "token": token, "reason": "Retry bersamaan"}).receipt))
        self.assertEqual(results[0], results[1])
        self.assertEqual(Loan.objects.count(), 1)

    @override_settings(LIBRARY_LOAN_QUOTA=1)
    def test_quota_parallel_different_books_one_borrower(self):
        data = book_data()
        data["catalog_code"] = "DEMO-B"
        other_book = save_book(self.librarian, data)
        other = save_copy(self.librarian, other_book.pk, copy_data("DEMO-002"))
        barcodes = [self.copy.barcode, other.barcode]
        results = self.concurrent(lambda i, actor: str(lend(actor, {"borrower": self.student, "barcode": barcodes[i], "token": uuid4(), "reason": "Kuota bersama"}).receipt))
        self.assertEqual(results.count("conflict"), 1)
        self.assertEqual(Loan.objects.count(), 1)

    def test_parallel_returns_one_receipt_and_one_return_event(self):
        loan = lend(self.librarian, {"borrower": self.student, "barcode": self.copy.barcode, "token": uuid4(), "reason": "Pinjam uji"})
        results = self.concurrent(lambda i, actor: str(return_loan(actor, loan.pk, {"condition": "good", "reason": "Kembali bersamaan"}).return_receipt))
        self.assertEqual(results[0], results[1])
        self.assertEqual(LibraryEvent.objects.filter(entity="loan").count(), 2)

    def test_parallel_imports_identical_no_duplicate(self):
        batches = [preview_import(actor, csv_file([csv_row()])) for actor in [self.librarian, self.other_librarian]]
        results = self.concurrent(lambda i, actor: apply_import(actor, batches[i].pk, "Impor bersamaan").result)
        self.assertEqual(sum(r["copies_created"] for r in results), 1)
        self.assertEqual(sum(r["skipped"] for r in results), 1)
        self.assertEqual(BookCopy.objects.count(), 2)
