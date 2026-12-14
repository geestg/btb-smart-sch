from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from threading import Barrier
from uuid import uuid4
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.test.client import encode_multipart
from django.utils import timezone
from modules.assignments.models import Task, Submission, SubmissionVersion, Feedback
from modules.assignments.services import save_task, change_status, save_answer, grade, Conflict, SaveFailure
from modules.materials.models import Attachment
from tests import test_materials as fixtures
from tests.test_materials import txt


def task_data(assignment, **kw):
    return {"teaching_assignment": assignment, "title": "DEMO Tugas sintetis", "instructions": "Jelaskan dengan kata sendiri.",
            "due_at": timezone.now() + timedelta(days=2), "allow_text": True, "allow_file": True, "allow_late": False,
            "max_score": Decimal("20"), "reason": "Pengujian sintetis", **kw}


def answer_data(**kw):
    return {"text": "Jawaban sintetis", "token": uuid4(), "expected_version": 0, "draft_revision": 0, **kw}


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class AssignmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixtures.MaterialTests.setUpTestData.__func__(cls)
        cls.task = save_task(cls.teacher, task_data(cls.assignment))

    def setUp(self):
        fixtures.MaterialTests.setUp(self)

    def publish(self):
        self.task = change_status(self.teacher, self.task.pk, "publish", self.task.revision, "Terbit uji")

    def submit(self, **kw):
        return save_answer(self.student, self.task.pk, answer_data(**kw), submit=True)

    def feedback(self, version, **kw):
        return grade(self.teacher, version.pk, {"score": Decimal("15"), "comment": "Perbaiki penjelasan.", "reason": "Penilaian uji",
            "allow_revision": True, "revision_until": timezone.now() + timedelta(days=3), "expected_feedback": 0, **kw})

    def test_complete_flow_draft_receipt_grade_revision_correction_history(self):
        self.publish()
        data = answer_data(attachment=txt())
        draft = save_answer(self.student, self.task.pk, data, submit=False)
        self.assertFalse(draft.versions.exists())
        data.update(draft_revision=1, attachment=None)
        first = save_answer(self.student, self.task.pk, data, submit=True)
        self.assertEqual(first.number, 1)
        self.assertTrue(first.receipt)
        self.assertEqual(first.attachment_id, draft.draft_attachment_id)
        self.feedback(first)
        self.feedback(first, score=Decimal("16"), expected_feedback=1, reason="Koreksi pemeriksaan")
        second = self.submit(expected_version=1, draft_revision=2, text="Jawaban revisi sintetis")
        self.assertEqual(second.number, 2)
        self.assertEqual(first.feedback.count(), 2)
        self.assertFalse(second.feedback.exists())
        first.refresh_from_db()
        self.assertEqual(first.text, "Jawaban sintetis")
        for u in [self.student, self.teacher]:
            self.client.force_login(u)
            self.assertContains(self.client.get(f"/tugas/jawaban/{first.pk}/"), str(first.receipt))
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(f"/tugas/{self.task.pk}/rekap/"), self.student.username)

    def test_retry_same_token_even_after_deadline_returns_same_receipt(self):
        self.publish()
        data = answer_data(attachment=txt())
        first = save_answer(self.student, self.task.pk, data, submit=True)
        with patch("modules.assignments.services.timezone.now", return_value=self.task.due_at + timedelta(seconds=1)):
            second = save_answer(self.student, self.task.pk, data, submit=True)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(SubmissionVersion.objects.count(), 1)
        self.assertEqual(Attachment.objects.count(), 1)

    def test_http_retry_when_first_response_was_not_seen(self):
        self.publish()
        self.client.force_login(self.student)
        payload = answer_data(action="submit")
        # Ignore the first response, as when acknowledgement is lost in transit.
        first = self.client.post(f"/tugas/{self.task.pk}/jawab/", payload)
        retry = self.client.post(f"/tugas/{self.task.pk}/jawab/", payload)
        self.assertEqual(retry.status_code, 302)
        self.assertEqual(first["Location"], retry["Location"])
        self.assertEqual(SubmissionVersion.objects.count(), 1)

    def test_http_storage_failure_returns_recoverable_form_without_receipt(self):
        self.publish()
        self.client.force_login(self.student)
        with patch("modules.assignments.services.default_storage.save", side_effect=OSError("private storage unavailable")):
            response = self.client.post(f"/tugas/{self.task.pk}/jawab/", answer_data(action="submit", attachment=txt()))
        self.assertContains(response, "Jawaban sintetis", status_code=503)
        self.assertContains(response, "pilih ulang lampiran", status_code=503)
        self.assertNotContains(response, "private storage unavailable", status_code=503)
        self.assertFalse(SubmissionVersion.objects.exists())

    def test_different_token_stale_form_conflicts(self):
        self.publish()
        self.submit()
        with self.assertRaises(Conflict):
            self.submit()
        self.assertEqual(SubmissionVersion.objects.count(), 1)

    def test_deadline_boundary_and_explicit_late_setting(self):
        self.publish()
        with patch("modules.assignments.services.timezone.now", return_value=self.task.due_at):
            with self.assertRaises(Conflict):
                self.submit()
        self.assertFalse(Submission.objects.exists())
        Task.objects.filter(pk=self.task.pk).update(allow_late=True)
        with patch("modules.assignments.services.timezone.now", return_value=self.task.due_at):
            version = self.submit()
        self.assertTrue(version.late)
        self.assertFalse(version.feedback.exists())

    def test_deadline_rechecked_after_storage(self):
        self.publish()
        with patch("modules.assignments.services.answer_window", side_effect=[None, Conflict("Tenggat habis saat unggah")]):
            with self.assertRaises(Conflict):
                self.submit(attachment=txt())
        self.assertFalse(Attachment.objects.exists())
        self.assertFalse(SubmissionVersion.objects.exists())
        self.assertEqual(list(__import__('pathlib').Path(self.directory.name).rglob("*.txt")), [])

    def test_revisions_require_current_feedback_and_own_deadline(self):
        self.publish()
        version = self.submit()
        with self.assertRaises(Conflict):
            self.submit(expected_version=1, draft_revision=1)
        feedback = self.feedback(version)
        with patch("modules.assignments.services.timezone.now", return_value=feedback.revision_until):
            with self.assertRaises(Conflict):
                self.submit(expected_version=1, draft_revision=1)
        self.feedback(version, expected_feedback=1, allow_revision=False)
        with self.assertRaises(Conflict):
            self.submit(expected_version=1, draft_revision=1)

    def test_draft_and_archived_access_and_immutable_submitted_task(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/tugas/{self.task.pk}/").status_code, 404)
        with self.assertRaises(Conflict):
            self.submit()
        self.publish()
        version = self.submit()
        with self.assertRaises(Conflict):
            change_status(self.teacher, self.task.pk, "draft", self.task.revision, "Uji")
        change_status(self.teacher, self.task.pk, "archive", self.task.revision, "Uji arsip")
        self.assertContains(self.client.get(f"/tugas/jawaban/{version.pk}/"), str(version.receipt))
        with self.assertRaises(Conflict):
            self.submit(expected_version=1, draft_revision=1)

    def test_other_class_teacher_student_and_admin_objects_downloads_post(self):
        self.publish()
        version = self.submit(attachment=txt())
        for u in [self.other_student, self.other_teacher, self.operator]:
            self.client.force_login(u)
            for url in [f"/tugas/{self.task.pk}/", f"/tugas/{self.task.pk}/status/publish/", f"/tugas/{self.task.pk}/jawab/", f"/tugas/{self.task.pk}/ubah/",
                        f"/tugas/{self.task.pk}/rekap/", f"/tugas/{self.task.pk}/riwayat/", f"/tugas/{self.task.pk}/lampiran/",
                        f"/tugas/jawaban/{version.pk}/", f"/tugas/jawaban/{version.pk}/lampiran/", f"/tugas/jawaban/{version.pk}/nilai/"]:
                self.assertIn(self.client.get(url).status_code, [403, 404])
                self.assertIn(self.client.post(url, {}).status_code, [403, 404, 405])
        # A second student in the same class still cannot see this answer.
        from modules.academics.models import Enrollment
        Enrollment.objects.create(student=self.other_student.student_profile, class_group=self.class_a)
        self.client.force_login(self.other_student)
        self.assertEqual(self.client.get(f"/tugas/{self.task.pk}/").status_code, 200)
        for suffix in ["", "lampiran/", "nilai/"]:
            self.assertEqual(self.client.get(f"/tugas/jawaban/{version.pk}/{suffix}").status_code, 404)

    def test_teacher_cannot_see_unsubmitted_draft_file(self):
        self.publish()
        save_answer(self.student, self.task.pk, answer_data(attachment=txt()), submit=False)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(f"/tugas/{self.task.pk}/lampiran-draf/").status_code, 403)
        self.assertNotContains(self.client.get(f"/tugas/{self.task.pk}/rekap/"), "Jawaban sintetis")

    def test_revoked_membership_role_assignment(self):
        self.publish()
        version = self.submit()
        self.enrollment.is_active = False
        self.enrollment.save()
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/tugas/jawaban/{version.pk}/").status_code, 404)
        with self.assertRaises(PermissionDenied):
            self.submit(expected_version=1, draft_revision=1)
        self.assignment.is_active = False
        self.assignment.save()
        with self.assertRaises(PermissionDenied):
            self.feedback(version)

    def test_invalid_upload_keeps_text_and_has_no_receipt(self):
        self.publish()
        self.client.force_login(self.student)
        data = answer_data(attachment=txt(b"<html>bad</html>", "bad.html"), action="submit")
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", data)
        self.assertContains(response, "Jawaban sintetis")
        self.assertContains(response, "Tipe lampiran tidak diizinkan")
        self.assertFalse(SubmissionVersion.objects.exists())

    @override_settings(TASK_MAX_UPLOAD_BYTES=12)
    def test_oversized_stream_is_rejected(self):
        self.publish()
        self.client.force_login(self.student)
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", answer_data(attachment=txt(b"x" * 100), action="submit"))
        self.assertContains(response, "melewati batas")
        self.assertFalse(SubmissionVersion.objects.exists())

    def test_storage_and_transaction_failures_rollback_and_cleanup(self):
        self.publish()
        for target, error in [("modules.assignments.services.default_storage.save", OSError("storage unavailable")),
                              ("modules.assignments.services.SubmissionVersion.objects.create", IntegrityError("database unavailable"))]:
            with patch(target, side_effect=error):
                with self.assertRaises(SaveFailure):
                    self.submit(attachment=txt())
            self.assertFalse(Submission.objects.exists())
            self.assertFalse(Attachment.objects.exists())
        self.assertEqual(list(__import__('pathlib').Path(self.directory.name).rglob("*.txt")), [])

    def test_grade_bounds_correction_conflicts_and_old_version(self):
        self.publish()
        version = self.submit()
        with self.assertRaises(ValidationError):
            self.feedback(version, score=Decimal("21"))
        self.feedback(version)
        with self.assertRaises(Conflict):
            self.feedback(version)
        self.submit(expected_version=1, draft_revision=1)
        with self.assertRaises(Conflict):
            self.feedback(version, expected_feedback=1)
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(f"/tugas/jawaban/{version.pk}/nilai/", {}).status_code, 403)

    def test_answer_shape_empty_and_file_only(self):
        self.publish()
        with self.assertRaises(ValidationError):
            self.submit(text="")
        Task.objects.filter(pk=self.task.pk).update(allow_text=False)
        with self.assertRaises(ValidationError):
            self.submit()
        self.assertTrue(self.submit(text="", attachment=txt()).attachment_id)

    def test_http_submission_feedback_and_missing_attachment_recovery(self):
        self.publish()
        self.client.force_login(self.student)
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", answer_data(action="submit", attachment=txt()))
        version = SubmissionVersion.objects.get()
        self.assertRedirects(response, f"/tugas/jawaban/{version.pk}/")
        response = self.client.get(f"/tugas/jawaban/{version.pk}/lampiran/")
        self.assertEqual(b"".join(response.streaming_content), b"Isi materi sintetis, bukan data siswa.")
        version.attachment.file.delete(save=False)
        self.assertEqual(self.client.get(f"/tugas/jawaban/{version.pk}/lampiran/").status_code, 410)
        self.client.force_login(self.teacher)
        response = self.client.post(f"/tugas/jawaban/{version.pk}/nilai/", {"score": 12, "comment": "Baik", "reason": "Pemeriksaan", "expected_feedback": 0})
        self.assertRedirects(response, f"/tugas/jawaban/{version.pk}/")

    def test_truncated_unknown_and_multiple_uploads_never_submit(self):
        self.publish()
        self.client.force_login(self.student)
        data = answer_data(action="submit", attachment=txt())
        # Put the file last to emulate a connection lost during the file part.
        body = encode_multipart("BOUNDARY", data).rsplit(b"\r\n--BOUNDARY--", 1)[0]
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", body, content_type="multipart/form-data; boundary=BOUNDARY")
        self.assertContains(response, "Unggahan lampiran terputus")
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", answer_data(action="submit", unknown_file=txt()))
        self.assertContains(response, "Lampiran tidak dikenali")
        response = self.client.post(f"/tugas/{self.task.pk}/jawab/", answer_data(action="submit", attachment=[txt(), txt()]))
        self.assertContains(response, "Unggah satu lampiran")
        self.assertFalse(SubmissionVersion.objects.exists())

    def test_task_form_crud_permissions_configuration_and_snapshot(self):
        data = task_data(self.assignment)
        data["teaching_assignment"] = self.assignment.pk
        data["due_at"] = timezone.localtime(data["due_at"]).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post("/tugas/tambah/", data)
        created = Task.objects.exclude(pk=self.task.pk).get()
        self.assertRedirects(response, f"/tugas/{created.pk}/")
        data.update(title="Judul koreksi sintetis", revision=1, attachment=txt())
        response = self.client.post(f"/tugas/{created.pk}/ubah/", data)
        self.assertRedirects(response, f"/tugas/{created.pk}/")
        created.refresh_from_db()
        self.assertEqual(created.history.count(), 2)
        self.assertEqual(created.title, data["title"])
        data.pop("attachment")
        self.assertEqual(self.client.post(f"/tugas/{created.pk}/ubah/", data).status_code, 409)
        forged = {**data, "teaching_assignment": self.other_assignment.pk}
        invalid = self.client.post("/tugas/tambah/", forged)
        self.assertIn("teaching_assignment", invalid.context["form"].errors)
        self.assertEqual(Task.objects.count(), 2)
        self.assertContains(self.client.get(f"/tugas/{created.pk}/riwayat/"), "WIB")

    def test_failed_upload_keeps_previous_version_and_grade(self):
        self.publish()
        first = self.submit(attachment=txt())
        self.feedback(first)
        old_file = first.attachment.file.name
        with patch("modules.assignments.services.SubmissionVersion.objects.create", side_effect=IntegrityError("failure")):
            with self.assertRaises(SaveFailure):
                self.submit(expected_version=1, draft_revision=1, attachment=txt(b"Revisi gagal", "revisi.txt"))
        first.refresh_from_db()
        self.assertEqual(first.submission.current_version, 1)
        self.assertEqual(first.feedback.count(), 1)
        self.assertTrue(first.attachment.file.storage.exists(old_file))
        self.assertEqual(Attachment.objects.count(), 1)


@override_settings(ALLOWED_HOSTS=["testserver"])
class SubmissionConcurrencyTests(TransactionTestCase):
    def setUp(self):
        fixtures.MaterialTests.setUpTestData.__func__(type(self))
        self.task = save_task(self.teacher, task_data(self.assignment))
        self.task = change_status(self.teacher, self.task.pk, "publish", 1, "Uji bersamaan")

    def parallel(self, same_token):
        barrier = Barrier(2)
        token = uuid4()
        def send(index):
            close_old_connections()
            try:
                actor = get_user_model().objects.get(pk=self.student.pk)
                barrier.wait(timeout=10)
                try:
                    result = save_answer(actor, self.task.pk, answer_data(token=token if same_token else uuid4()), submit=True)
                    return str(result.receipt)
                except Conflict:
                    return "conflict"
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            return list(executor.map(send, range(2)))

    def test_same_token_parallel_one_receipt(self):
        results = self.parallel(True)
        self.assertEqual(results[0], results[1])
        self.assertEqual(SubmissionVersion.objects.count(), 1)
        self.assertEqual(Submission.objects.count(), 1)

    def test_two_tabs_different_tokens_one_receipt(self):
        results = self.parallel(False)
        self.assertEqual(results.count("conflict"), 1)
        self.assertEqual(SubmissionVersion.objects.count(), 1)
