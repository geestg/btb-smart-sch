import logging
from uuid import uuid4

from django.core.files.storage import default_storage
from django.db import DatabaseError, transaction

from modules.academics.models import TeachingAssignment
from .access import require_management
from .models import Attachment, Material, MaterialRevision
from .uploads import inspect_upload

logger = logging.getLogger(__name__)
TRANSITIONS = {
    "publish": (Material.Status.PUBLISHED, "Terbitkan materi", {Material.Status.DRAFT}),
    "draft": (Material.Status.DRAFT, "Kembalikan ke draf", {Material.Status.PUBLISHED, Material.Status.ARCHIVED}),
    "archive": (Material.Status.ARCHIVED, "Arsipkan materi", {Material.Status.DRAFT, Material.Status.PUBLISHED}),
}


class MaterialConflict(Exception):
    pass


class SaveFailure(Exception):
    pass


def record_revision(material, actor, reason):
    MaterialRevision.objects.create(
        material=material, number=material.revision, title=material.title, summary=material.summary,
        week_number=material.week_number, status=material.status, attachment=material.attachment,
        changed_by=actor, reason=reason,
    )


def assert_revision(material, expected):
    if material.revision != expected:
        raise MaterialConflict("Materi sudah berubah sejak formulir dibuka. Masukan Anda belum disimpan. Buka kembali versi terbaru sebelum mengirim perubahan.")


def save_content(actor, data, *, material_id=None):
    new_file = None
    try:
        with transaction.atomic():
            if material_id:
                material = Material.objects.select_for_update().get(pk=material_id)
                assignment_id = material.teaching_assignment_id
            else:
                assignment_id = data["teaching_assignment"].pk
                material = Material(teaching_assignment_id=assignment_id)
            assignment = TeachingAssignment.objects.select_for_update().get(pk=assignment_id)
            require_management(actor, assignment)
            if material_id:
                assert_revision(material, data["revision"])
                if material.status != Material.Status.DRAFT:
                    raise MaterialConflict("Kembalikan materi ke draf sebelum mengubah isinya. Materi terbit atau arsip tidak diubah langsung.")
                material.revision += 1
            upload = data.get("attachment")
            if upload:
                info = inspect_upload(upload)
                new_file = f"materials/{uuid4().hex}.{info.pop('suffix')}"
                new_file = default_storage.save(new_file, upload)
                material.attachment = Attachment.objects.create(file=new_file, **info)
            elif data.get("remove_attachment"):
                material.attachment = None
            material.title = data["title"]
            material.summary = data["summary"]
            material.week_number = data["week_number"]
            material.full_clean()
            material.save()
            record_revision(material, actor, data.get("reason") or "Materi dibuat sebagai draf.")
        return material
    except Exception as exc:
        if new_file:
            try:
                default_storage.delete(new_file)
            except OSError:
                # Never log file content, names, credentials, or a user-provided path.
                logger.error("Pembersihan berkas unggahan baru gagal; perlu pemeriksaan penyimpanan privat.")
        if isinstance(exc, (OSError, DatabaseError)):
            raise SaveFailure("Materi belum berhasil disimpan. Periksa kembali masukan, pilih ulang lampiran dan coba lagi. Hubungi operator jika gangguan berlanjut.") from exc
        raise


def change_status(actor, material_id, action, expected_revision, reason):
    with transaction.atomic():
        material = Material.objects.select_for_update().get(pk=material_id)
        assignment = TeachingAssignment.objects.select_for_update().get(pk=material.teaching_assignment_id)
        require_management(actor, assignment)
        assert_revision(material, expected_revision)
        target, _, allowed = TRANSITIONS[action]
        if material.status not in allowed:
            raise MaterialConflict("Status materi sudah berubah atau tindakan ini tidak sesuai. Muat ulang detail materi sebelum mencoba kembali.")
        material.status = target
        material.revision += 1
        material.save(update_fields=["status", "revision", "updated_at"])
        record_revision(material, actor, reason)
    return material
