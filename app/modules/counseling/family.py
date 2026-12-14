"""Verified family identity and explicitly approved family summaries, within BK."""
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F, Exists, OuterRef, Q
from django.utils import timezone
from modules.accounts.models import User, GuardianLink, GuardianLinkEvent
from modules.accounts.roles import role_names
from modules.academics.models import StudentProfile
from .access import require
from .models import Incident, GuardianPublication, CaseAction
from .services import bk_transaction, Conflict


def valid_links(user=None):
    query=GuardianLink.objects.filter(is_active=True,verified_at__isnull=False,verified_by__isnull=False,
        guardian__is_active=True,guardian__groups__name="guardian",student__user__is_active=True,conflict_note="")
    ambiguous=GuardianLink.objects.filter(is_active=True,verified_at__isnull=False,verified_by__isnull=False).exclude(pk=OuterRef('pk')).filter(Q(guardian_id=OuterRef('guardian_id'))|Q(student_id=OuterRef('student_id')))
    query=query.annotate(ambiguous=Exists(ambiguous)).filter(ambiguous=False)
    if user is not None:
        if "guardian" not in role_names(user): return query.none()
        query=query.filter(guardian=user)
    return query


def children(user):
    return StudentProfile.objects.filter(pk__in=valid_links(user).values("student_id")).select_related("user").distinct()


def destination(student):
    return valid_links().filter(student=student).first()


def linked_student(user):
    link=valid_links(user).select_related('student__user').first()
    return link.student if link else None


def active_publications():
    return GuardianPublication.objects.filter(withdrawn_at__isnull=True,incident__status="verified",
        content_revision_id=F("incident__current_content_id")).select_related("content_revision__rule__version","incident__student__user")


def guardian_entries(user,student):
    if not children(user).filter(pk=student.pk).exists(): raise PermissionDenied
    return active_publications().filter(incident__student=student)


def link_state(link):
    return {**{f:getattr(link,f) for f in ["guardian_id","student_id","relationship","is_active","is_primary","is_fallback","verified_by_id","verification_reference"]},
        "verified_at":link.verified_at.isoformat() if link.verified_at else None,"revoked_at":link.revoked_at.isoformat() if link.revoked_at else None}


def save_link(actor,data,pk=None):
    with bk_transaction():
        student=StudentProfile.objects.select_for_update().get(pk=data["student"].pk)
        require(actor,"guardians",student)
        guardian=User.objects.select_for_update().get(pk=data['guardian'].pk)
        previous=GuardianLinkEvent.objects.filter(token=data["token"]).first()
        if previous:
            if (previous.actor_id!=actor.pk or previous.link.student_id!=student.pk or previous.link.guardian_id!=data['guardian'].pk
                or previous.kind!=("update" if pk else "verify") or (pk and previous.link_id!=pk)):
                raise Conflict("Identitas verifikasi relasi tidak sesuai.")
            return previous.link
        if pk:
            link=GuardianLink.objects.select_for_update().get(pk=pk)
            if link.student_id!=student.pk or link.guardian_id!=data["guardian"].pk or link.relationship!=data["relationship"]:
                raise ValidationError("Identitas relasi tidak ditukar. Cabut relasi lama dan verifikasi relasi baru.")
            if not link.is_active: raise Conflict("Relasi telah dicabut; verifikasi relasi baru, bukan mengaktifkan kembali episode lama.")
            if (link.verified_at.isoformat() if link.verified_at else "")!=data.get("expected_verification",""):
                raise Conflict("Relasi berubah sejak formulir dibuka. Muat ulang sebelum melanjutkan.")
        else: link=GuardianLink(student=student,guardian=guardian,relationship=data["relationship"])
        before=link_state(link) if pk else {}
        if "guardian" not in role_names(guardian): raise ValidationError("Pilih akun Orang Tua aktif yang perannya sudah ditetapkan petugas akun.")
        if not data["verification_reference"].strip(): raise ValidationError("Catat rujukan verifikasi; jangan menebak hubungan dari nama akun.")
        other=GuardianLink.objects.filter(is_active=True,verified_at__isnull=False,verified_by__isnull=False).exclude(pk=link.pk)
        if other.filter(Q(student=student)|Q(guardian=data['guardian'])).exists():
            raise ValidationError('Akun Orang Tua atau siswa sudah memiliki relasi aktif terverifikasi. Akhiri relasi lama terlebih dahulu.')
        link.verification_reference=data["verification_reference"]
        link.verified_by,link.verified_at=actor,timezone.now()
        link.full_clean(); link.save()
        GuardianLinkEvent.objects.create(link=link,token=data["token"],actor=actor,kind="verify" if not pk else "update",reason=data["reason"],before=before,after=link_state(link))
        # A previously authorized letter without a destination can resume after verification commits.
        from .correspondence import resume_pending
        transaction.on_commit(lambda: resume_pending(student.pk))
        return link


def revoke_link(actor,pk,data):
    identity=GuardianLink.objects.only("student_id").get(pk=pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=identity.student_id)
        link=GuardianLink.objects.select_for_update().get(pk=pk)
        require(actor,"guardians",link.student)
        previous=GuardianLinkEvent.objects.filter(token=data["token"]).first()
        if previous:
            if previous.actor_id!=actor.pk or previous.link_id!=link.pk or previous.kind!='revoke': raise Conflict("Identitas pencabutan tidak sesuai.")
            return link
        if not link.is_active: return link
        before=link_state(link)
        link.is_active=False; link.revoked_at=timezone.now(); link.save()
        GuardianLinkEvent.objects.create(link=link,token=data["token"],actor=actor,kind="revoke",reason=data["reason"],before=before,after=link_state(link))
        return link


def withdraw_publications(case,actor,reason):
    from .correspondence import withdraw_for_publications
    pubs=case.guardian_publications.filter(withdrawn_at__isnull=True)
    ids=list(pubs.values_list("pk",flat=True))
    pubs.update(withdrawn_at=timezone.now(),withdrawn_by=actor,withdrawal_reason=reason)
    if ids: withdraw_for_publications(ids,actor,reason)


def publish_guardian(actor,pk,data,*,withdraw=False):
    identity=Incident.objects.only("student_id").get(pk=pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=identity.student_id)
        case=Incident.objects.select_for_update(of=("self",)).select_related("current_content").get(pk=pk)
        require(actor,"publish",case.student)
        previous=CaseAction.objects.filter(token=data["token"]).first()
        if previous:
            if previous.actor_id!=actor.pk or previous.incident_id!=case.pk or previous.kind!=("guardian_withdraw" if withdraw else "guardian_publish"):
                raise Conflict("Identitas publikasi berbeda; muat ulang formulir.")
            return case
        if case.revision!=data["revision"]: raise Conflict("Laporan berubah. Tinjau ulang sebelum publikasi Orang Tua.")
        if case.status!="verified": raise Conflict("Hanya catatan sah yang belum dibatalkan dapat dipublikasikan kepada Orang Tua.")
        old=case.guardian_publications.first()
        withdraw_publications(case,actor,data["reason"])
        before={"revision":case.revision}
        pub=None
        if not withdraw:
            c=case.current_content
            pub=GuardianPublication.objects.create(incident=case,content_revision=c,token=data["token"],replaces=old,
                summary=data["summary"],follow_up=data.get("follow_up",""),decision_summary=data.get("decision_summary",""),
                rule_code=c.rule_code,rule_text=c.rule_text,points=c.points,approved_by=actor,reason=data["reason"])
        case.revision+=1; case.save(update_fields=["revision"])
        CaseAction.objects.create(incident=case,token=data["token"],actor=actor,kind="guardian_withdraw" if withdraw else "guardian_publish",reason=data["reason"],before=before,
            after={"revision":case.revision,"guardian_publication_id":pub.pk if pub else None})
        return case
