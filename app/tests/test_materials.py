from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import Client, TestCase, override_settings
from django.test.client import encode_multipart
from pypdf import PdfWriter

from modules.accounts.roles import setup_roles
from modules.academics.models import AcademicYear, Semester, ClassGroup, Subject, StudentProfile, Enrollment, TeachingAssignment
from modules.materials.models import Attachment, Material, MaterialRevision
from modules.materials.services import change_status, save_content
from modules.materials.uploads import inspect_upload


def txt(content=b"Isi materi sintetis, bukan data siswa.", name="referensi.txt", mime="text/plain"):
    return SimpleUploadedFile(name, content, content_type=mime)


def pdf(encrypted=False):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    if encrypted:
        writer.encrypt("sandi-uji-sintetis", algorithm="RC4-128")
    output = BytesIO()
    writer.write(output)
    return SimpleUploadedFile("referensi.pdf", output.getvalue(), content_type="application/pdf")


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class MaterialTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_roles()
        User = get_user_model()

        def user(username, roles):
            account = User.objects.create(username=username)
            account.groups.set(Group.objects.filter(name__in=roles))
            return account

        cls.teacher = user("guru.materi.a.sintetis", ["teacher"])
        cls.other_teacher = user("guru.materi.b.sintetis", ["teacher"])
        cls.unassigned = user("guru.tanpa.penugasan", ["teacher"])
        cls.student = user("siswa.materi.a.sintetis", ["student"])
        cls.other_student = user("siswa.materi.b.sintetis", ["student"])
        cls.guardian = user("wali.materi.sintetis", ["guardian"])
        cls.operator = user("operator.materi.sintetis", ["operator"])
        cls.year = AcademicYear.objects.create(name="DEMO TA Materi", starts_on=date(2026, 7, 1), ends_on=date(2027, 6, 30))
        cls.semester = Semester.objects.create(academic_year=cls.year, name="Semester sintetis", starts_on=date(2026, 7, 1), ends_on=date(2026, 12, 31))
        cls.class_a = ClassGroup.objects.create(academic_year=cls.year, name="Kelas materi A sintetis")
        cls.class_b = ClassGroup.objects.create(academic_year=cls.year, name="Kelas materi B sintetis")
        cls.subject = Subject.objects.create(code="DEMO-X", name="Mapel X sintetis")
        cls.other_subject = Subject.objects.create(code="DEMO-Y", name="Mapel Y sintetis")
        cls.assignment = TeachingAssignment.objects.create(teacher=cls.teacher, class_group=cls.class_a, subject=cls.subject, semester=cls.semester)
        cls.extra_assignment = TeachingAssignment.objects.create(teacher=cls.teacher, class_group=cls.class_b, subject=cls.other_subject, semester=cls.semester)
        cls.other_assignment = TeachingAssignment.objects.create(teacher=cls.other_teacher, class_group=cls.class_a, subject=cls.other_subject, semester=cls.semester)
        cls.enrollment = Enrollment.objects.create(student=StudentProfile.objects.create(user=cls.student), class_group=cls.class_a)
        Enrollment.objects.create(student=StudentProfile.objects.create(user=cls.other_student), class_group=cls.class_b)

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.storage_settings = override_settings(STORAGES={
            "default": {"BACKEND": "modules.accounts.storage.PrivateFileSystemStorage", "OPTIONS": {"location": self.directory.name}},
            "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
        })
        self.storage_settings.enable()
        self.addCleanup(self.storage_settings.disable)
        self.client.force_login(self.teacher)

    def data(self, **extra):
        payload = {"class_group": self.class_a.pk, "subject": self.subject.pk, "semester": self.semester.pk,
                   "title": "Materi DEMO sintetis", "summary": "Ringkasan sintetis untuk pengujian.", "week_number": 1,
                   "attachment": txt()}
        payload.update(extra)
        return payload

    def create(self, **extra):
        response = self.client.post("/materi/baru/", self.data(**extra))
        self.assertEqual(response.status_code, 302)
        return Material.objects.latest("pk")

    def transition(self, material, action, **extra):
        material.refresh_from_db()
        payload = {"revision": material.revision, "reason": "Perubahan status sintetis"}
        payload.update(extra)
        response = self.client.post(f"/materi/{material.pk}/status/{action}/", payload)
        material.refresh_from_db()
        return response

    def publish(self, material):
        self.assertEqual(self.transition(material, "publish").status_code, 302)

    def url(self, material, revision=None):
        if revision is None:
            revision = material.history.get(number=material.revision)
        return f"/materi/{material.pk}/lampiran/{revision.pk}/"

    def consume(self, response):
        # Django's test client closes the streaming response when exhausted.
        return b"".join(response.streaming_content)

    def test_teacher_draft_publish_student_read_filter_download(self):
        material = self.create()
        self.assertEqual(material.status, "draft")
        self.assertEqual(material.history.count(), 1)
        self.assertEqual(material.history.get().changed_by_id, self.teacher.pk)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/materi/{material.pk}/").status_code, 404)
        self.assertEqual(self.client.get(self.url(material)).status_code, 404)
        self.client.force_login(self.teacher)
        self.publish(material)
        self.client.force_login(self.student)
        response = self.client.get("/materi/", {"class_group": self.class_a.pk, "subject": self.subject.pk, "semester": self.semester.pk, "week_number": 1, "q": "DEMO"})
        self.assertContains(response, material.title)
        self.assertContains(self.client.get(f"/materi/{material.pk}/"), material.summary)
        response = self.client.get(self.url(material))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response.headers["Content-Disposition"])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        self.assertIn("sandbox", response.headers["Content-Security-Policy"])
        self.assertEqual(self.consume(response), b"Isi materi sintetis, bukan data siswa.")

    def test_cross_class_and_assignment_are_denied_on_all_object_routes(self):
        material = self.create()
        self.publish(material)
        download = self.url(material)
        for account in [self.other_student, self.other_teacher]:
            self.client.force_login(account)
            for route in [f"/materi/{material.pk}/", f"/materi/{material.pk}/ubah/", f"/materi/{material.pk}/riwayat/", f"/materi/{material.pk}/status/archive/", download]:
                with patch("modules.accounts.storage.PrivateFileSystemStorage.open") as open_file:
                    response = self.client.get(route)
                    expected = 403 if account == self.other_student and route.endswith("/ubah/") else 404
                    self.assertEqual(response.status_code, expected, route)
                    open_file.assert_not_called()
                self.assertNotContains(response, material.title, status_code=expected)
            self.assertEqual(self.client.post(f"/materi/{material.pk}/ubah/", self.data(revision=material.revision, reason="Tidak sah")).status_code, 403 if account == self.other_student else 404)
            self.assertEqual(self.client.post(f"/materi/{material.pk}/status/draft/", {"revision": material.revision, "reason": "Tidak sah"}).status_code, 404)
        material.refresh_from_db()
        self.assertEqual(material.status, "published")
        self.assertEqual(material.history.count(), 2)

    def test_anonymous_unrelated_roles_and_unassigned_teacher(self):
        self.client.logout()
        self.assertEqual(self.client.get("/materi/").status_code, 302)
        for account in [self.guardian, self.operator]:
            self.client.force_login(account)
            self.assertEqual(self.client.get("/materi/").status_code, 403)
            self.assertEqual(self.client.post("/materi/baru/", self.data()).status_code, 403)
        self.client.force_login(self.unassigned)
        self.assertContains(self.client.get("/materi/"), "Periksa penugasan mengajar")
        self.assertEqual(self.client.get("/materi/baru/").status_code, 403)

    def test_students_cannot_create_edit_publish_or_view_history(self):
        material = self.create()
        self.publish(material)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get("/materi/baru/").status_code, 403)
        self.assertEqual(self.client.post("/materi/baru/", self.data()).status_code, 403)
        for suffix in ["ubah/", "riwayat/", "status/archive/"]:
            self.assertEqual(self.client.get(f"/materi/{material.pk}/{suffix}").status_code, 403 if suffix == "ubah/" else 404)
            self.assertEqual(self.client.post(f"/materi/{material.pk}/{suffix}", {}).status_code, 405 if suffix == "riwayat/" else 403 if suffix == "ubah/" else 404)

    def test_forged_course_combination_and_status_do_not_escalate(self):
        response = self.client.post("/materi/baru/", self.data(class_group=self.class_b.pk, subject=self.subject.pk))
        self.assertContains(response, "Kombinasi kelas")
        self.assertFalse(Material.objects.exists())
        material = self.create(status="published", teaching_assignment=self.other_assignment.pk)
        self.assertEqual(material.teaching_assignment_id, self.assignment.pk)
        self.assertEqual(material.status, "draft")

    def test_archive_reopen_edit_replace_and_history_preserve_original_file(self):
        material = self.create()
        original = material.history.get()
        original_path = material.attachment.file.name
        self.publish(material)
        old_published = material.history.get(number=2)
        self.assertEqual(self.client.post(f"/materi/{material.pk}/ubah/", self.data(revision=2, reason="Langsung edit")).status_code, 409)
        self.assertEqual(self.transition(material, "archive").status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/materi/{material.pk}/").status_code, 404)
        self.assertEqual(self.client.get(self.url(material, old_published)).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(f"/materi/{material.pk}/ubah/").status_code, 409)
        self.assertEqual(self.transition(material, "draft").status_code, 302)
        response = self.client.post(f"/materi/{material.pk}/ubah/", self.data(title="Materi revisi sintetis", attachment=txt(b"Lampiran baru sintetis", "baru.txt"), revision=material.revision, reason="Koreksi isi dan lampiran"))
        self.assertEqual(response.status_code, 302)
        material.refresh_from_db()
        self.publish(material)
        self.assertTrue(default_storage.exists(original_path))
        self.assertNotEqual(material.attachment.file.name, original_path)
        self.assertEqual(self.consume(self.client.get(self.url(material, original))), b"Isi materi sintetis, bukan data siswa.")
        self.assertContains(self.client.get(f"/materi/{material.pk}/riwayat/"), "Koreksi isi dan lampiran")
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.url(material, old_published)).status_code, 404)
        self.assertEqual(self.consume(self.client.get(self.url(material))), b"Lampiran baru sintetis")

    def test_remove_attachment_retains_teacher_history_without_student_old_download(self):
        material = self.create()
        original = material.history.get()
        data = self.data(revision=1, reason="Versi teks tanpa lampiran", remove_attachment="on")
        data.pop("attachment")
        self.assertEqual(self.client.post(f"/materi/{material.pk}/ubah/", data).status_code, 302)
        material.refresh_from_db()
        self.assertIsNone(material.attachment_id)
        self.publish(material)
        self.assertEqual(self.client.get(self.url(material, original)).status_code, 200)
        self.client.force_login(self.student)
        self.assertContains(self.client.get(f"/materi/{material.pk}/"), "tidak memiliki lampiran")
        self.assertEqual(self.client.get(self.url(material, original)).status_code, 404)

    def test_revoked_assignment_membership_and_role_close_existing_session_access(self):
        material = self.create()
        self.publish(material)
        self.client.force_login(self.student)
        self.enrollment.is_active = False
        self.enrollment.save()
        self.assertEqual(self.client.get(self.url(material)).status_code, 404)
        self.enrollment.is_active = True
        self.enrollment.save()
        self.student.groups.clear()
        self.assertEqual(self.client.get(self.url(material)).status_code, 403)
        self.client.force_login(self.teacher)
        self.assignment.is_active = False
        self.assignment.save()
        self.assertEqual(self.client.get(self.url(material)).status_code, 404)

    def test_status_get_is_read_only_post_requires_csrf_and_revision(self):
        material = self.create()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.teacher)
        self.assertEqual(client.get(f"/materi/{material.pk}/status/publish/").status_code, 200)
        self.assertEqual(client.post(f"/materi/{material.pk}/status/publish/", {"revision": 1, "reason": "Uji"}).status_code, 403)
        material.refresh_from_db()
        self.assertEqual(material.status, "draft")
        response = client.post(f"/materi/{material.pk}/status/publish/", {"revision": 1, "reason": "Terbit sintetis", "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.post(f"/materi/{material.pk}/status/publish/", {"revision": 1, "reason": "Retry"}).status_code, 409)
        self.assertEqual(MaterialRevision.objects.count(), 2)

    def test_stale_editor_cannot_overwrite_content_or_save_another_file(self):
        material = self.create()
        first = self.data(title="Pembaruan pertama", revision=1, reason="Uji perubahan")
        self.assertEqual(self.client.post(f"/materi/{material.pk}/ubah/", first).status_code, 302)
        response = self.client.post(f"/materi/{material.pk}/ubah/", self.data(title="Pembaruan terlambat", revision=1, reason="Uji lama"))
        self.assertContains(response, "sudah berubah", status_code=409)
        material.refresh_from_db()
        self.assertEqual(material.title, "Pembaruan pertama")
        self.assertEqual(Attachment.objects.count(), 2)
        self.assertEqual(material.history.count(), 2)

    def test_existing_course_cannot_be_moved_by_posted_foreign_keys(self):
        material = self.create()
        response = self.client.post(f"/materi/{material.pk}/ubah/", self.data(class_group=self.class_b.pk, subject=self.other_subject.pk,
                                   revision=1, reason="Uji relasi tetap"))
        self.assertEqual(response.status_code, 302)
        material.refresh_from_db()
        self.assertEqual(material.teaching_assignment_id, self.assignment.pk)

    def test_pdf_validated_with_parser_not_browser_mime_and_downloaded_as_attachment(self):
        upload = pdf()
        upload.content_type = "text/plain"
        payload = upload.read()
        upload.seek(0)
        material = self.create(attachment=upload)
        response = self.client.get(self.url(material))
        self.assertEqual(response.headers["Content-Type"], "application/pdf")
        self.assertEqual(self.consume(response), payload)

    def test_invalid_pdf_encrypted_pdf_binary_txt_and_executable_are_rejected(self):
        bad = [txt(b"<script>alert('no')</script>", "palsu.pdf", "application/pdf"), txt(b"%PDF-1.7\nnot a document\n%%EOF", "rusak.pdf"),
               pdf(encrypted=True), txt(b"\xff\x00", "biner.txt"), txt(b"MZ executable", "jalankan.exe")]
        for upload in bad:
            response = self.client.post("/materi/baru/", self.data(attachment=upload))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, "Masukan belum berhasil disimpan")
        self.assertFalse(Material.objects.exists())
        self.assertFalse(Attachment.objects.exists())

    def test_invalid_names_empty_files_and_disallowed_config_type(self):
        for name in ["CON.txt", "nama:buruk.txt", "nama.txt."]:
            response = self.client.post("/materi/baru/", self.data(attachment=txt(name=name)))
            self.assertEqual(response.status_code, 200, repr(name))
            self.assertFalse(Material.objects.exists())
        response = self.client.post("/materi/baru/", self.data(attachment=txt(b"")))
        self.assertEqual(response.status_code, 200)
        with override_settings(MATERIAL_ALLOWED_TYPES=("txt",)):
            self.assertEqual(self.client.post("/materi/baru/", self.data(attachment=pdf())).status_code, 200)
        self.assertFalse(Material.objects.exists())

    def test_filename_normalization_and_control_character_validation_never_become_storage_paths(self):
        with self.assertRaises(ValidationError):
            inspect_upload(txt(name="nama\rburuk.txt"))
        # Django strips header control characters and basename paths before FileField validation.
        material = self.create(attachment=txt(name="../nama\rburuk.txt"))
        self.assertNotIn("\r", material.attachment.original_name)
        self.assertNotIn("/", material.attachment.original_name)
        self.assertTrue(material.attachment.file.name.startswith("materials/"))
        self.assertNotIn("namaburuk", material.attachment.file.name)

    @override_settings(MATERIAL_MAX_UPLOAD_BYTES=32)
    def test_oversized_upload_is_stopped_without_accidental_text_only_save(self):
        response = self.client.post("/materi/baru/", self.data(attachment=txt(b"x" * 200000)))
        self.assertContains(response, "melewati batas pengembangan")
        self.assertContains(response, "Materi DEMO sintetis")
        self.assertFalse(Material.objects.exists())
        self.assertEqual(list(Path(self.directory.name).rglob("*")), [])

    def test_multiple_parts_are_not_silently_treated_as_single_successful_upload(self):
        response = self.client.post("/materi/baru/", self.data(attachment=[txt(name="satu.txt"), txt(name="dua.txt")]))
        self.assertContains(response, "satu lampiran saja")
        self.assertFalse(Material.objects.exists())

    def test_truncated_multipart_is_not_silently_saved_without_attachment(self):
        body = encode_multipart("BOUNDARY", self.data()).rsplit(b"\r\n--BOUNDARY--", 1)[0]
        response = self.client.post("/materi/baru/", body, content_type="multipart/form-data; boundary=BOUNDARY")
        self.assertContains(response, "Unggahan lampiran terputus")
        self.assertContains(response, "Materi DEMO sintetis")
        self.assertFalse(Material.objects.exists())

    def test_unexpected_file_part_and_status_upload_do_not_succeed_silently(self):
        payload = self.data()
        payload["unknown_file"] = payload.pop("attachment")
        self.assertContains(self.client.post("/materi/baru/", payload), "Lampiran tidak dikenali")
        self.assertFalse(Material.objects.exists())
        material = self.create()
        response = self.client.post(f"/materi/{material.pk}/status/publish/", {"revision": 1, "reason": "Uji", "attachment": txt()})
        self.assertContains(response, "Lampiran tidak diterima")
        material.refresh_from_db()
        self.assertEqual(material.status, "draft")

    def test_unreadable_upload_has_safe_validation_error(self):
        upload = txt()
        with patch.object(upload.file, "read", side_effect=OSError("private read failure")):
            with self.assertRaisesMessage(ValidationError, "Lampiran belum dapat dibaca"):
                inspect_upload(upload)

    def test_storage_failure_preserves_form_and_removes_partial_new_file(self):
        real_save = default_storage.save

        def save_then_fail(name, upload):
            real_save(name, upload)
            raise OSError("private storage details must not be shown")

        with patch("modules.materials.services.default_storage.save", side_effect=save_then_fail):
            response = self.client.post("/materi/baru/", self.data())
        self.assertContains(response, "Materi belum berhasil disimpan", status_code=503)
        self.assertContains(response, "Materi DEMO sintetis", status_code=503)
        self.assertNotContains(response, "private storage details", status_code=503)
        self.assertFalse(Material.objects.exists())
        self.assertFalse(Attachment.objects.exists())
        self.assertFalse(any(path.is_file() for path in Path(self.directory.name).rglob("*")))

    def test_revision_write_failure_rolls_back_metadata_and_new_file(self):
        material = self.create()
        old_file = material.attachment.file.name
        with patch("modules.materials.services.record_revision", side_effect=IntegrityError("synthetic failure")):
            response = self.client.post(f"/materi/{material.pk}/ubah/", self.data(title="Tidak tersimpan", revision=1, reason="Uji rollback"))
        self.assertEqual(response.status_code, 503)
        material.refresh_from_db()
        self.assertEqual(material.title, "Materi DEMO sintetis")
        self.assertEqual(material.history.count(), 1)
        self.assertEqual(Attachment.objects.count(), 1)
        self.assertTrue(default_storage.exists(old_file))
        self.assertEqual(len([path for path in Path(self.directory.name).rglob("*") if path.is_file()]), 1)

    def test_status_revision_failure_cannot_publish_half_a_transaction(self):
        material = self.create()
        with patch("modules.materials.services.record_revision", side_effect=IntegrityError("synthetic failure")):
            self.assertEqual(self.transition(material, "publish").status_code, 503)
        self.assertEqual(material.status, "draft")
        self.assertEqual(material.revision, 1)
        self.assertEqual(material.history.count(), 1)

    def test_guessed_storage_paths_and_mismatched_revision_ids_are_closed(self):
        first = self.create()
        second = self.create(title="Materi kedua")
        for path in ["/media/" + first.attachment.file.name, "/private/" + first.attachment.file.name, "/" + first.attachment.file.name]:
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(self.url(first, second.history.get())).status_code, 404)
        self.assertNotIn(first.attachment.file.name.encode(), self.client.get(f"/materi/{first.pk}/").content)

    def test_missing_file_has_explanation_and_preserves_history(self):
        material = self.create()
        default_storage.delete(material.attachment.file.name)
        response = self.client.get(self.url(material))
        self.assertContains(response, "Lampiran belum dapat diambil", status_code=410)
        self.assertEqual(material.history.count(), 1)
        self.assertTrue(Attachment.objects.exists())

    def test_unavailable_storage_download_has_safe_503_without_losing_metadata(self):
        material = self.create()
        with patch("modules.accounts.storage.PrivateFileSystemStorage.open", side_effect=PermissionError("private path details")):
            response = self.client.get(self.url(material))
        self.assertContains(response, "Lampiran belum dapat diambil", status_code=503)
        self.assertNotContains(response, "private path details", status_code=503)
        self.assertEqual(response.context["code"], "503")
        self.assertEqual(material.history.count(), 1)

    def test_invalid_replacement_keeps_current_file_and_metadata_unchanged(self):
        material = self.create()
        original_file = material.attachment.file.name
        response = self.client.post(f"/materi/{material.pk}/ubah/", self.data(title="Perubahan belum sah", revision=1,
            reason="Uji lampiran rusak", attachment=txt(b"not PDF", "palsu.pdf")))
        self.assertContains(response, "PDF tidak dapat diperiksa")
        material.refresh_from_db()
        self.assertEqual(material.title, "Materi DEMO sintetis")
        self.assertEqual(material.attachment.file.name, original_file)
        self.assertEqual(material.history.count(), 1)
        self.assertTrue(default_storage.exists(original_file))

    def test_second_page_and_filter_links_never_include_another_class(self):
        for number in range(13):
            material = save_content(self.teacher, {"teaching_assignment": self.assignment, "title": f"Halaman Sintetis {number}",
                                                   "summary": "Uji paginasi berizin", "week_number": 1})
            change_status(self.teacher, material.pk, "publish", 1, "Terbit sintetis")
        forbidden = save_content(self.teacher, {"teaching_assignment": self.extra_assignment, "title": "Halaman Sintetis Rahasia Kelas B",
                                               "summary": "Tidak boleh masuk paginasi siswa kelas A", "week_number": 1})
        change_status(self.teacher, forbidden.pk, "publish", 1, "Terbit kelas B sintetis")
        self.client.force_login(self.student)
        response = self.client.get("/materi/", {"q": "Halaman Sintetis", "week_number": 1, "page": 2})
        self.assertEqual(response.context["page_obj"].paginator.count, 13)
        self.assertEqual(len(response.context["page_obj"].object_list), 1)
        self.assertNotContains(response, forbidden.title)
        self.assertContains(response, "q=Halaman+Sintetis")

    def test_filters_empty_results_escaped_text_and_pagination_are_scoped(self):
        material = self.create(title="<script>demo</script>", summary="<img src=x onerror=alert(1)>")
        self.publish(material)
        self.client.force_login(self.student)
        response = self.client.get(f"/materi/{material.pk}/")
        self.assertContains(response, "&lt;script&gt;demo&lt;/script&gt;")
        self.assertNotContains(response, "<img src=x")
        response = self.client.get("/materi/", {"class_group": self.class_b.pk})
        self.assertNotContains(response, self.class_b.name)
        self.assertContains(response, "Pilihan filter belum sesuai")
        self.assertContains(self.client.get("/materi/", {"q": "TidakAda"}), "Tidak ada materi yang sesuai")
        self.assertEqual(self.client.get("/materi/", {"page": "tidak-valid"}).status_code, 200)
        self.assertContains(self.client.get("/materi/", {"status": "draft"}), "&lt;script&gt;demo&lt;/script&gt;")

    def test_service_rechecks_actor_before_any_persistent_file_write(self):
        material_data = {"teaching_assignment": self.assignment, "title": "Tidak sah", "summary": "Uji", "week_number": 1, "attachment": txt()}
        with patch("modules.materials.services.default_storage.save") as save_file:
            with self.assertRaises(PermissionDenied):
                save_content(self.other_teacher, material_data)
            save_file.assert_not_called()
        self.assertFalse(Material.objects.exists())
