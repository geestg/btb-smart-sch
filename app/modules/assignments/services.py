import logging
from contextlib import contextmanager
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import DatabaseError, transaction
from django.utils import timezone
from modules.academics.models import TeachingAssignment
from modules.materials.models import Attachment
from .access import require_management, require_student
from .forms import inspect_task_upload
from .models import Task, TaskChange, Submission, SubmissionVersion, Feedback

logger = logging.getLogger(__name__)


class Conflict(Exception):
    pass


class SaveFailure(Exception):
    pass


@contextmanager
def private_transaction():
    files = []
    try:
        with transaction.atomic():
            yield files
    except Exception as exc:
        for name in files:
            try:
                default_storage.delete(name)
            except OSError:
                logger.error("Berkas privat baru perlu diperiksa setelah pembersihan gagal.")
        if isinstance(exc, (OSError, DatabaseError)):
            raise SaveFailure("Belum berhasil disimpan. Masukan dipertahankan; pilih ulang lampiran dan coba lagi setelah koneksi pulih.") from exc
        raise


def attachment_for(data, current, files):
    if data.get("attachment"):
        info = inspect_task_upload(data["attachment"])
        name = f"assignments/{uuid4().hex}.{info.pop('suffix')}"
        # Track intended path as well, so partial storage writes can be cleaned.
        files.append(name)
        saved = default_storage.save(name, data["attachment"])
        if saved != name:
            files.append(saved)
        return Attachment.objects.create(file=saved, **info)
    return None if data.get("remove_attachment") else current


def lock_task(pk):
    task = Task.objects.select_for_update().get(pk=pk)
    task.teaching_assignment = TeachingAssignment.objects.select_for_update().get(pk=task.teaching_assignment_id)
    return task


def record_task(task, actor, reason):
    TaskChange.objects.create(task=task, number=task.revision, actor=actor, reason=reason, snapshot={
        "title": task.title, "instructions": task.instructions, "due_at": task.due_at.isoformat(),
        "status": task.status, "attachment_id": task.attachment_id, "allow_text": task.allow_text,
        "allow_file": task.allow_file, "allow_late": task.allow_late, "max_score": str(task.max_score)})


def save_task(actor, data, pk=None):
    with private_transaction() as files:
        if pk:
            task = lock_task(pk)
            if task.status != Task.Status.DRAFT or task.submissions.filter(current_version__gt=0).exists() or task.revision != data["revision"]:
                raise Conflict("Tugas berubah atau sudah menerima jawaban. Muat ulang; isi tugas yang sudah dijawab tidak dapat ditimpa.")
            task.revision += 1
        else:
            assignment = TeachingAssignment.objects.select_for_update().get(pk=data["teaching_assignment"].pk)
            task = Task(teaching_assignment=assignment)
        require_management(actor, task.teaching_assignment)
        for field in ["title", "instructions", "due_at", "allow_text", "allow_file", "allow_late", "max_score"]:
            setattr(task, field, data[field])
        task.attachment = attachment_for(data, task.attachment, files)
        task.full_clean()
        task.save()
        record_task(task, actor, data["reason"])
    return task


def change_status(actor, pk, action, expected, reason):
    with private_transaction():
        task = lock_task(pk)
        require_management(actor, task.teaching_assignment)
        if task.revision != expected:
            raise Conflict("Status sudah berubah. Muat ulang detail tugas.")
        allowed = {"publish": ("draft", "published"), "archive": ("published", "archived"), "draft": ("published", "draft")}
        source, target = allowed[action]
        if task.status != source or (action == "draft" and task.submissions.filter(current_version__gt=0).exists()):
            raise Conflict("Tindakan tidak sesuai status atau tugas sudah dijawab. Arsipkan tanpa menghapus bukti dan riwayat.")
        if action == "publish" and not task.allow_late and task.due_at <= timezone.now():
            raise Conflict("Tenggat sudah lewat. Perbaiki tenggat draf sebelum diterbitkan.")
        task.status = target
        task.revision += 1
        task.save()
        record_task(task, actor, reason)
    return task


def answer_window(task, submission, now):
    if task.status != Task.Status.PUBLISHED:
        raise Conflict("Tugas tidak sedang menerima jawaban. Bukti yang sudah ada tetap tersimpan.")
    if submission.current_version:
        latest = submission.versions.get(number=submission.current_version)
        feedback = latest.feedback.first()
        if not feedback or not feedback.allow_revision or not feedback.revision_until or now >= feedback.revision_until:
            raise Conflict("Revisi belum diizinkan atau tenggat revisi sudah berakhir. Hubungi guru bila perlu membuka revisi.")
    elif now >= task.due_at and not task.allow_late:
        raise Conflict("Tenggat server sudah berakhir. Jawaban belum diterima; hubungi guru untuk tindak lanjut.")


def save_answer(actor, task_id, data, *, submit):
    with private_transaction() as files:
        task = lock_task(task_id)
        require_student(actor, task)
        submission, _ = Submission.objects.get_or_create(task=task, student=actor)
        # The task row serializes first submission, drafts, feedback and revisions.
        if submit:
            replay = SubmissionVersion.objects.filter(token=data["token"]).first()
            if replay:
                if replay.submission_id != submission.pk:
                    raise Conflict("Identitas kiriman tidak sesuai. Muat ulang formulir jawaban.")
                return replay
        if submission.current_version != data["expected_version"] or submission.draft_revision != data["draft_revision"]:
            raise Conflict("Jawaban berubah dari tab atau kiriman lain. Buka kembali jawaban terbaru dan bukti sebelum mengirim ulang.")
        now = timezone.now()
        answer_window(task, submission, now)
        text = data.get("text", "").strip()
        if (text and not task.allow_text) or (data.get("attachment") and not task.allow_file):
            raise ValidationError("Bentuk jawaban tidak sesuai pengaturan tugas.")
        attachment = attachment_for(data, submission.draft_attachment, files)
        if attachment and not task.allow_file:
            raise ValidationError("Tugas ini tidak menerima lampiran jawaban.")
        if submit and not text and not attachment:
            raise ValidationError("Isi jawaban teks atau pilih lampiran yang diizinkan sebelum mengumpulkan.")
        submission.draft_text = text
        submission.draft_attachment = attachment
        submission.draft_revision += 1
        version = None
        if submit:
            # Deadline checked again after potentially slow storage/parser work.
            now = timezone.now()
            answer_window(task, submission, now)
            submission.current_version += 1
            version = SubmissionVersion.objects.create(submission=submission, number=submission.current_version,
                token=data["token"], text=text, attachment=attachment, received_at=now, late=now >= task.due_at)
        submission.save()
    return version or submission


def grade(actor, version_id, data):
    with private_transaction():
        version = SubmissionVersion.objects.select_related("submission").get(pk=version_id)
        task = lock_task(version.submission.task_id)
        require_management(actor, task.teaching_assignment)
        submission = Submission.objects.get(pk=version.submission_id)
        if version.number != submission.current_version:
            raise Conflict("Siswa sudah mengirim versi baru. Nilai versi terkini melalui rekap.")
        latest = version.feedback.first()
        number = latest.number if latest else 0
        if number != data["expected_feedback"]:
            raise Conflict("Penilaian sudah berubah. Muat ulang sebelum membuat koreksi.")
        if data.get("score") is not None and not 0 <= data["score"] <= task.max_score:
            raise ValidationError("Nilai di luar rentang tugas.")
        if data.get("allow_revision") and (not data.get("revision_until") or data["revision_until"] <= timezone.now()):
            raise ValidationError("Tenggat revisi harus masih akan datang.")
        return Feedback.objects.create(version=version, number=number + 1, actor=actor,
            score=data.get("score"), comment=data["comment"], reason=data["reason"],
            allow_revision=data.get("allow_revision", False), revision_until=data.get("revision_until") if data.get("allow_revision") else None)
