import logging
from contextlib import contextmanager
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db import DatabaseError, transaction
from django.db.models import Sum
from django.utils import timezone
from modules.academics.models import StudentProfile
from modules.materials.models import Attachment
from .access import allowed, require
from .forms import inspect_evidence
from .models import Incident, IncidentRevision, ViolationRule, FollowUp, Decision, PublicationProposal, Publication, CaseAction, PrivateNote

logger = logging.getLogger(__name__)


class Conflict(Exception):
    pass


class SaveFailure(Exception):
    pass


@contextmanager
def bk_transaction():
    files = []
    try:
        with transaction.atomic():
            yield files
    except Exception as exc:
        for name in files:
            try:
                default_storage.delete(name)
            except OSError:
                logger.error("Bukti privat baru memerlukan pemeriksaan penyimpanan setelah pembersihan gagal.")
        if isinstance(exc, (OSError, DatabaseError)):
            raise SaveFailure("Perubahan belum tersimpan. Masukan tetap pada formulir; pilih ulang bukti bila perlu lalu coba setelah koneksi pulih.") from exc
        raise


def total_points(student):
    return Incident.objects.filter(student=student, status="verified").aggregate(total=Sum("current_content__points"))["total"] or 0


def state(case):
    return {"status": case.status, "revision": case.revision, "content_id": case.current_content_id,
        "publication_state": case.publication_state, "publication_id": case.current_publication_id}


def action_record(case, actor, kind, data, before):
    if not data.get("reason") or len(data["reason"]) > 200:
        raise ValidationError("Isi alasan tindakan, maksimal 200 karakter.")
    CaseAction.objects.create(incident=case, token=data["token"], actor=actor, kind=kind, reason=data["reason"], before=before, after=state(case))


def replay(case, actor, kind, data):
    previous = CaseAction.objects.filter(token=data["token"]).first()
    if previous:
        if previous.incident_id != case.pk or previous.actor_id != actor.pk or previous.kind != kind:
            raise Conflict("Identitas tindakan tidak sesuai. Muat ulang halaman untuk melanjutkan.")
        return True
    if case.revision != data["revision"]:
        raise Conflict("Catatan berubah sejak formulir dibuka. Masukan belum disimpan; periksa versi terbaru sebelum mencoba kembali.")
    return False


CONTENT_FIELDS = ["title", "occurred_on", "location", "narrative", "special_context", "repeat_assessment", "repeat_reference"]


def content_values(content):
    return {**{field: getattr(content, field) for field in CONTENT_FIELDS}, "rule": content.rule}


def create_content(case, actor, data, files):
    rule = ViolationRule.objects.select_related("version").get(pk=data["rule"].pk)
    if data["occurred_on"] > timezone.localdate():
        raise ValidationError("Tanggal kejadian belum terjadi.")
    context_rules = {"gambling_watch": "B-11", "gambling_play": "B-06", "smoking": "B-10"}
    if data["special_context"] not in {"general", *context_rules} or data["repeat_assessment"] not in {"unknown", "first", "repeated"}:
        raise ValidationError("Periksa konteks khusus dan peninjauan pengulangan.")
    if data["special_context"] in context_rules and rule.code != context_rules[data["special_context"]]:
        raise ValidationError("Klasifikasi berbeda dari konteks yang dipilih.")
    if data["repeat_assessment"] == "repeated" and not data["repeat_reference"].strip():
        raise ValidationError("Pengulangan memerlukan rujukan peninjauan manual.")
    attachment = case.current_content.attachment if case.current_content_id else None
    if data.get("attachment"):
        info = inspect_evidence(data["attachment"])
        name = f"counseling/{uuid4().hex}.{info.pop('suffix')}"
        files.append(name)
        saved = default_storage.save(name, data["attachment"])
        if saved != name:
            files.append(saved)
        attachment = Attachment.objects.create(file=saved, **info)
    elif data.get("remove_attachment"):
        attachment = None
    # Every verified/corrected record freezes the selected rule version and points.
    revision = IncidentRevision(incident=case, number=case.revision, actor=actor, reason=data["reason"],
        rule=rule, rule_code=rule.code, rule_text=rule.text, points=rule.points, attachment=attachment,
        **{field: data[field] for field in CONTENT_FIELDS})
    revision.full_clean()
    revision.save()
    case.current_content = revision


def save_report(actor, data, pk=None, *, correction=False):
    with bk_transaction() as files:
        if pk:
            identity=Incident.objects.only("student_id").get(pk=pk)
            StudentProfile.objects.select_for_update().get(pk=identity.student_id)
            case = Incident.objects.select_for_update().get(pk=pk)
            require(actor, "correct" if correction else "report", case.student)
            if not correction and case.author_id != actor.pk:
                raise PermissionDenied
            kind = "correct" if correction else "edit"
            if replay(case, actor, kind, data):
                return case
            if case.status != ("verified" if correction else "draft"):
                raise Conflict("Hanya draf sendiri atau koreksi catatan terverifikasi dengan mandat yang sesuai dapat disimpan.")
            before = state(case)
            previous_total=total_points(case.student)
            case.revision += 1
            if correction:
                case.publication_state = "withdrawn"
                case.current_publication = None
        else:
            require(actor, "report", data["student"])
            # Serialize creation retries for one student, including tokens not yet stored.
            StudentProfile.objects.select_for_update().get(pk=data["student"].pk)
            previous = Incident.objects.filter(token=data["token"]).first()
            if previous:
                if previous.author_id != actor.pk or previous.student_id != data["student"].pk:
                    raise Conflict("Identitas laporan tidak sesuai siswa atau pelapor.")
                return previous
            case = Incident.objects.create(student=data["student"], author=actor, token=data["token"])
            before, kind = {}, "create"
        create_content(case, actor, data, files)
        case.save()
        action_record(case, actor, kind, data, before)
        if correction:
            from .family import withdraw_publications
            from .correspondence import observe_transition
            withdraw_publications(case,actor,data["reason"])
            observe_transition(case,actor,previous_total,"correction")
    return case


ACTION_CAP = {"submit": "report", "verify": "verify", "reject": "verify", "void": "correct", "support": "support",
    "decide": "decide", "propose": "support", "approve": "publish", "withdraw": "publish"}


def act(actor, pk, kind, data):
    if kind not in ACTION_CAP:
        raise ValidationError("Tindakan tidak dikenal.")
    with bk_transaction() as files:
        identity=Incident.objects.only("student_id").get(pk=pk)
        StudentProfile.objects.select_for_update().get(pk=identity.student_id)
        case = Incident.objects.select_for_update().get(pk=pk)
        require(actor, ACTION_CAP[kind], case.student)
        if kind == "submit" and case.author_id != actor.pk:
            raise PermissionDenied
        if replay(case, actor, kind, data):
            return case
        before = state(case)
        previous_total=total_points(case.student)
        case.revision += 1
        if kind == "submit":
            if case.status != "draft":
                raise Conflict("Hanya draf yang dapat diajukan.")
            case.status = "pending_review"
        elif kind in {"verify", "reject"}:
            if case.status != "pending_review":
                raise Conflict("Laporan tidak sedang menunggu pemeriksaan. Tidak ada poin baru yang ditambahkan.")
            if kind == "verify":
                snapshot_data = {**content_values(case.current_content), "reason": data["reason"]}
                create_content(case, actor, snapshot_data, files)
            case.status = "verified" if kind == "verify" else "rejected"
        elif case.status != "verified":
            raise Conflict("Tindakan ini memerlukan catatan terverifikasi yang belum dibatalkan.")
        elif kind == "void":
            case.status, case.publication_state, case.current_publication = "voided", "withdrawn", None
        elif kind == "support":
            FollowUp.objects.create(incident=case, actor=actor, text=data["text"], next_on=data.get("next_on"), reason=data["reason"])
        elif kind == "decide":
            replaces = None
            if data.get("replaces"):
                replaces = Decision.objects.filter(pk=data["replaces"], incident=case, superseded_by__isnull=True).first()
                if not replaces:
                    raise Conflict("Keputusan lama tidak sesuai atau sudah dikoreksi. Periksa riwayat.")
            if data.get("completed_on") and (data["completed_on"] > timezone.localdate() or not data.get("execution_evidence")):
                raise ValidationError("Pelaksanaan memerlukan tanggal yang telah terjadi serta rujukan bukti.")
            decision = Decision(incident=case, actor=actor, reason=data["reason"], replaces=replaces,
                kind=data["kind"], text=data["text"], source_reference=data["source_reference"], completed_on=data.get("completed_on"), execution_evidence=data.get("execution_evidence", ""))
            decision.full_clean()
            decision.save()
            if case.publication_state in {"pending", "published"}:
                case.publication_state, case.current_publication = "withdrawn", None
        elif kind == "propose":
            PublicationProposal.objects.create(incident=case, content_revision=case.current_content, actor=actor,
                summary=data["summary"], follow_up=data.get("follow_up", ""), decision_summary=data.get("decision_summary", ""))
            case.publication_state, case.current_publication = "pending", None
        elif kind == "approve":
            proposal = case.proposals.first()
            if case.publication_state != "pending" or not proposal or proposal.content_revision_id != case.current_content_id:
                raise Conflict("Usulan belum ada, sudah berubah atau sudah disetujui. Siapkan ringkasan terbaru dahulu.")
            c = case.current_content
            case.current_publication = Publication.objects.create(incident=case, proposal=proposal, approved_by=actor,
                summary=proposal.summary, follow_up=proposal.follow_up, decision_summary=proposal.decision_summary,
                rule_code=c.rule_code, rule_text=c.rule_text, points=c.points)
            case.publication_state = "published"
        elif kind == "withdraw":
            case.publication_state, case.current_publication = "withdrawn", None
        case.save()
        action_record(case, actor, kind, data, before)
        if kind in {"void","decide"}:
            from .family import withdraw_publications
            withdraw_publications(case,actor,data["reason"])
        if kind in {"verify","void"}:
            from .correspondence import observe_transition
            observe_transition(case,actor,previous_total,kind)
    return case


def save_private_note(actor, student, data):
    require(actor, "private", student)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=student.pk)
        previous = PrivateNote.objects.filter(token=data["token"]).first()
        if previous:
            if previous.student_id != student.pk or previous.actor_id != actor.pk:
                raise Conflict("Identitas catatan tidak sesuai.")
            return previous
        replaced = None
        if data.get("replaces"):
            replaced = PrivateNote.objects.filter(pk=data["replaces"], student=student, superseded_by__isnull=True).first()
            if not replaced:
                raise Conflict("Catatan lama tidak sesuai atau sudah dikoreksi.")
        note = PrivateNote(student=student, actor=actor, replaces=replaced, text=data["text"], reason=data["reason"], token=data["token"])
        note.full_clean()
        note.save()
        return note


def guidance(total, *, has_group_a=False, special_context="general", repeat_assessment="unknown", suspension_completed=False):
    notes = ["Rujukan sumber untuk peninjauan petugas; bukan keputusan atau sanksi otomatis. Tidak ada reset poin semester/tahun."]
    if has_group_a:
        notes.append("Kelompok A: sumber menyebut pengembalian kepada orang tua tanpa tahapan surat/panggilan (hlm. 14,16). Harus diputuskan petugas berwenang; tidak menambah angka poin.")
    if total == 40:
        notes.append("Mencapai 40: bimbingan dan surat pernyataan pertama, siswa/wali kelas/BK (hlm. 16).")
    elif 50 <= total <= 75:
        notes.append("50–75: panggilan orang tua dan pernyataan bermeterai Rp10.000 dengan pihak yang disebut sumber (hlm. 16).")
    elif total == 90:
        notes.append("Mencapai 90: panggilan orang tua dan skorsing sesuai ketentuan; durasi umum tidak disebut (hlm. 16).")
    elif total > 100:
        notes.append("Di atas 100: sumber mensyaratkan sudah menjalani skorsing sebelum pengembalian (hlm. 17). " + ("Ada catatan pelaksanaan untuk ditinjau; validitas dan keputusan tetap manual." if suspension_completed else "Belum ada rujukan pelaksanaan skorsing yang lengkap; jangan menyimpulkan syarat terpenuhi."))
    else:
        notes.append("Nilai ini tidak diberi tindakan otomatis. Rentang yang tidak disebut, tepat 100, serta loncatan total perlu peninjauan manual (BK-01/BK-02).")
    if special_context.startswith("gambling"):
        notes.append("Judi (hlm. 16–17): menonton/barang terkait CP50; bermain CP75, SPO/perjanjian bermeterai dan skorsing 2 minggu sesuai redaksi sumber. Pengulangan dan tumpang tindih harus dipastikan manusia; tidak menambah CP di atas klasifikasi kejadian.")
    if special_context == "smoking":
        notes.append("Merokok (hlm. 17): pertama CP50, SPO/perjanjian bermeterai dan skorsing 1 minggu; pengulangan disebut pengembalian. Tetap keputusan manusia, bukan poin tambahan.")
    if special_context != "general":
        notes.append("Status pengulangan dipilih petugas: " + {"unknown": "belum dipastikan", "first": "pertama menurut pemeriksaan", "repeated": "berulang dengan rujukan"}.get(repeat_assessment, "perlu pemeriksaan") + ". Tidak ditentukan melalui pencocokan kata.")
    return notes
