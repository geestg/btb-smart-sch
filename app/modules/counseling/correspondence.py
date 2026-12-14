"""Synchronous, recoverable BK correspondence. No external delivery or automatic sanctions."""
import hashlib
import json
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone
from modules.academics.models import StudentProfile, Enrollment
from modules.materials.models import Attachment
from .access import require, scoped_students
from .family import active_publications, destination, valid_links
from .models import Incident, Decision, FollowUpReview, LetterStage, LetterVersion, LetterBasis, LetterDelivery, LetterEvent
from .services import bk_transaction, Conflict, total_points, guidance

FIELDS=["letter_date","subject","basis_text","body","agenda","scheduled_at","place","signer_name","signer_position"]
LABELS={"statement40":"Surat pernyataan pertama","call50":"Panggilan orang tua / tahap 50–75","call90":"Panggilan orang tua / tahap 90","special":"Undangan tindak lanjut khusus"}
INVITATION="Kami mengundang Bapak/Ibu selaku orang tua/wali dari siswa tersebut untuk hadir dalam pertemuan pembinaan dan membahas tindak lanjut atas catatan kedisiplinan yang telah diverifikasi."


def cases(student):
    return Incident.objects.filter(student=student,status="verified").select_related("current_content__rule__version").order_by("pk")


def fingerprint(student):
    rows=[(c.pk,c.current_content_id,c.current_content.points) for c in cases(student)]
    return hashlib.sha256(json.dumps(rows).encode()).hexdigest()


def approval_basis(student):
    current=list(cases(student))
    pubs={p.incident_id:p for p in active_publications().filter(incident__student=student)}
    signature=hashlib.sha256((fingerprint(student)+json.dumps([(c.pk,pubs[c.pk].pk if c.pk in pubs else None) for c in current])).encode()).hexdigest()
    return current,pubs,signature


def classify_transition(before,after,*,special=False,group_a=False):
    if group_a or special: return None,"Kelompok A/ketentuan khusus atau kondisi bertumpang tindih: tentukan tindak lanjut secara manual."
    if after<before: return None,"Total berkurang karena koreksi/pembatalan; tinjau tindak lanjut dan surat yang pernah disiapkan."
    if after<40: return None,""
    if before==after or 50<=before<=after<=75: return None,""
    crossed=sum(before<value<=after for value in [40,50,90])
    if crossed>1: return None,"Total melompati beberapa ambang; sistem tidak memilih prosedur atau panggilan secara otomatis."
    if after==40 and before<40: return "statement40",""
    if after==50 and before<50: return "call50",""
    if after==90 and 50<=before<90: return "call90",""
    return None,"Rentang/loncatan atau tepat/di atas 100 memerlukan peninjauan petugas; tidak ada sanksi otomatis."


def special_conditions(student):
    current=list(cases(student))
    return any(c.current_content.rule.group=="A" for c in current),any(c.current_content.special_context!="general" or c.current_content.rule_code in {"B-06","B-10","B-11"} for c in current)


def event(letter,actor,kind,reason,token=None,snapshot=None):
    return LetterEvent.objects.create(letter=letter,actor=actor,kind=kind,reason=reason[:300],token=token or uuid4(),snapshot=snapshot or {})


def create_stage(student,kind,actor,before,after,*,key=None,review=None,allow_new=False):
    stage,created=LetterStage.objects.get_or_create(student=student,key=key or kind,defaults={"kind":kind})
    latest=stage.versions.first()
    if latest and not (allow_new and latest.status=="withdrawn"):
        if review and latest.status=="draft":
            latest.review=review; latest.revision+=1; latest.save()
            event(latest,actor,"review",review.resolution)
        return latest
    statement=kind=="statement40"
    letter=LetterVersion.objects.create(stage=stage,version=latest.version+1 if latest else 1,review=review,
        subject=LABELS[kind],basis_text="Tata tertib SMA Swasta Bintang Timur 1 Balige tahun 2026, hlm. tercetak 16–17; catatan terverifikasi yang disetujui untuk Orang Tua.",
        body="Surat pernyataan pertama disiapkan untuk pembinaan. Pernyataan dan tanda tangan siswa, wali kelas, serta Guru BK dilengkapi sesuai tata tertib; belum ditandatangani melalui aplikasi." if statement else INVITATION,
        agenda="Bimbingan dan penyiapan surat pernyataan pertama" if statement else "Pertemuan pembinaan dan pembahasan tindak lanjut",
        snapshot={"before_total":before,"total":after,"format":"CONTOH"})
    event(letter,actor,"draft","Draf dari catatan sah; perlu pemeriksaan serta pengesahan petugas.")
    return letter


def observe_transition(case,actor,before,kind):
    after=total_points(case.student)
    group_a,special=special_conditions(case.student)
    stage,reason=classify_transition(before,after,special=special,group_a=group_a)
    if reason:
        FollowUpReview.objects.get_or_create(event_key=f"{kind}:{case.pk}:{case.revision}",defaults={"student":case.student,"incident":case,
            "before_total":before,"after_total":after,"fingerprint":fingerprint(case.student),"references":[reason,*guidance(after,has_group_a=group_a,special_context=case.current_content.special_context,repeat_assessment=case.current_content.repeat_assessment,suspension_completed=suspension_completed(case.student))]})
    if stage: create_stage(case.student,stage,actor,before,after)


def suspension_completed(student):
    return Decision.objects.filter(incident__student=student,incident__status="verified",kind="suspension",completed_on__isnull=False,superseded_by__isnull=True).exclude(execution_evidence="").exists()


def refresh_review(actor,letter_pk,data):
    letter=LetterVersion.objects.select_related("stage__student").get(pk=letter_pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=letter.stage.student_id)
        from .access import allowed
        if not (allowed(actor,"letters",letter.stage.student) or allowed(actor,"sign_letter",letter.stage.student)): require(actor,"letters",letter.stage.student)
        current=list(cases(letter.stage.student))
        if not current: raise ValidationError("Belum ada catatan sah untuk ditinjau.")
        fp=fingerprint(letter.stage.student); total=total_points(letter.stage.student)
        review,_=FollowUpReview.objects.get_or_create(event_key=f"manual:{letter.stage.student_id}:{fp[:48]}",defaults={"student":letter.stage.student,"incident":current[-1],
            "before_total":letter.snapshot.get("total",total),"after_total":total,"fingerprint":fp,"references":[data["reason"],*guidance(total,suspension_completed=suspension_completed(letter.stage.student))]})
        return review


def resolve_review(actor,pk,data):
    identity=FollowUpReview.objects.get(pk=pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=identity.student_id)
        review=FollowUpReview.objects.select_for_update().get(pk=pk)
        require(actor,"decide",review.student)
        if review.resolution_token==data["token"] and review.resolved_by_id==actor.pk: return review
        if review.resolved_at: raise Conflict("Peninjauan sudah diselesaikan; periksa jejak keputusan.")
        if review.fingerprint!=fingerprint(review.student): raise Conflict("Catatan sah telah berubah. Gunakan peninjauan terbaru atau siapkan peninjauan ulang dari surat.")
        review.resolved_by,review.resolved_at,review.resolution_token=actor,timezone.now(),data["token"]
        review.resolution=data["resolution"]; review.save()
        if data["choice"]!="none":
            choice=data["choice"]
            create_stage(review.student,choice,actor,review.before_total,review.after_total,
                key=f"review-{review.pk}" if choice=="special" else choice,review=review,allow_new=True)
        return review


def visible_letters(user):
    scope=scoped_students(user,"letters")|scoped_students(user,"sign_letter")
    return LetterVersion.objects.filter(stage__student__in=scope).select_related("stage__student__user","recipient_link__guardian","attachment")


def recorded_token(actor,letter,token,kind):
    previous=LetterEvent.objects.filter(token=token).first()
    if previous:
        if previous.actor_id!=actor.pk or previous.letter_id!=letter.pk or previous.kind!=kind: raise Conflict("Identitas tindakan surat tidak sesuai.")
        return True
    return False


def letter_state(letter):
    values={f:str(getattr(letter,f) or "") for f in FIELDS}
    return {**values,"status":letter.status,"delivery":letter.delivery_state,"number":letter.number,"revision":letter.revision}


def eligible(letter,student):
    total=total_points(student)
    if letter.review_id:
        review=letter.review
        return review.resolved_at is not None and review.fingerprint==fingerprint(student)
    group_a,special=special_conditions(student)
    if group_a or special: return False
    return (letter.stage.kind=="statement40" and total==40 or letter.stage.kind=="call50" and 50<=total<=75 or letter.stage.kind=="call90" and total==90)


def save_letter(actor,pk,data,*,authorize=False):
    identity=LetterVersion.objects.select_related("stage").get(pk=pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=identity.stage.student_id)
        letter=LetterVersion.objects.select_for_update(of=("self",)).select_related("stage__student__user","review").get(pk=pk)
        require(actor,"sign_letter" if authorize else "letters",letter.stage.student)
        kind="authorize" if authorize else "edit"
        if recorded_token(actor,letter,data["token"],kind):
            retry=True
        else:
            retry=False
            if letter.status!="draft" or letter.revision!=data["revision"]: raise Conflict("Surat telah berubah atau disahkan; isi terbit tidak ditimpa.")
            current,pubs,signature=approval_basis(letter.stage.student)
            if data["basis_fingerprint"]!=signature: raise Conflict("Dasar/publikasi berubah sejak formulir dibuka; tinjau kembali sebelum menyimpan.")
            before=letter_state(letter)
            for field in FIELDS: setattr(letter,field,data.get(field))
            if authorize:
                if not current or not eligible(letter,letter.stage.student): raise ValidationError("Tahap/total atau ketentuan khusus memerlukan peninjauan manual yang masih sesuai catatan terkini.")
                if len(pubs)!=len(current): raise ValidationError("Belum semua catatan dasar disetujui untuk Orang Tua. Minta petugas publikasi menyiapkan ringkasan Orang Tua terlebih dahulu.")
                if not all(data.get(f) for f in FIELDS) or not data.get("number"): raise ValidationError("Lengkapi nomor, tanggal, jadwal, tempat, agenda, dasar dan penandatangan sebelum pengesahan.")
                if letter.scheduled_at<=timezone.now(): raise ValidationError("Jadwal pertemuan harus di masa mendatang saat pengesahan.")
                class_names=list(Enrollment.objects.filter(student=letter.stage.student,is_active=True).values_list("class_group__name",flat=True))
                if not class_names: raise ValidationError("Keanggotaan kelas aktif belum tersedia; periksa data siswa.")
                letter.number=data["number"].strip()
                letter.status,letter.delivery_state="authorized","pending"
                letter.authorized_by,letter.authorized_at=actor,timezone.now()
                letter.source_fingerprint=fingerprint(letter.stage.student)
                letter.snapshot={"student_name":str(letter.stage.student),"class_name":", ".join(class_names),"total":sum(c.current_content.points or 0 for c in current),
                    "format":"CONTOH","rules":sorted({c.current_content.rule.version.label for c in current})}
                letter.recipient_link=destination(letter.stage.student)
                if letter.recipient_link: letter.snapshot["recipient_name"]=letter.recipient_link.guardian.get_full_name() or letter.recipient_link.guardian.username
            letter.revision+=1
            letter.full_clean(); letter.save()
            if authorize:
                for c in current: LetterBasis.objects.create(letter=letter,publication=pubs[c.pk])
            event(letter,actor,kind,data["reason"],token=data["token"],snapshot={"before":before,"after":letter_state(letter)})
    if authorize: process_letter(actor,letter.pk)
    return LetterVersion.objects.get(pk=letter.pk)


def basis_valid(letter):
    return letter.basis.exists() and not letter.basis.exclude(publication__withdrawn_at__isnull=True,
        publication__incident__status="verified",publication__incident__current_content_id__isnull=False,publication__content_revision_id=F("publication__incident__current_content_id")).exists()


def process_letter(actor,pk):
    from .letter_pdf import render_letter
    identity=LetterVersion.objects.select_related("stage").get(pk=pk)
    files=[]
    try:
        with bk_transaction() as files:
            StudentProfile.objects.select_for_update().get(pk=identity.stage.student_id)
            letter=LetterVersion.objects.select_for_update(of=("self",)).select_related("stage__student__user","recipient_link__guardian").get(pk=pk)
            # Automatic execution is part of the authorizer's action; retries also require an explicit letter mandate.
            if actor is not None:
                from .access import allowed
                if not (allowed(actor,"letters",letter.stage.student) or allowed(actor,"sign_letter",letter.stage.student)): require(actor,"sign_letter",letter.stage.student)
            if letter.status!="authorized": raise Conflict("Hanya surat yang telah disahkan dan belum ditarik dapat diproses.")
            if not basis_valid(letter):
                _withdraw(letter,actor,"Dasar surat berubah/ditarik; penerbitan ulang perlu pengesahan baru.")
                return letter
            if letter.delivery_state=="sent": return letter
            if letter.recipient_link_id:
                target=valid_links().filter(pk=letter.recipient_link_id,student=letter.stage.student).select_for_update(of=("self",)).first()
                if not target:
                    letter.delivery_state="pending"; letter.processing_note="Tujuan yang telah ditetapkan tidak lagi sah. Periksa relasi dan terbitkan ulang untuk penerima yang telah diverifikasi ulang."; letter.save(); return letter
            else:
                target=destination(letter.stage.student)
                if target: target=valid_links().select_for_update(of=("self",)).get(pk=target.pk)
                if not target:
                    letter.delivery_state="pending"; letter.processing_note="Belum ada relasi Orang Tua–siswa yang aktif dan terverifikasi."; letter.save(); event(letter,actor,"pending",letter.processing_note); return letter
                letter.recipient_link=target
                letter.snapshot={**letter.snapshot,"recipient_name":target.guardian.get_full_name() or target.guardian.username}
            if not letter.attachment_id:
                content=render_letter(letter)
                name=f"counseling/letters/{uuid4().hex}.pdf"; files.append(name)
                saved=default_storage.save(name,ContentFile(content)); files.append(saved) if saved!=name else None
                letter.attachment=Attachment.objects.create(file=saved,original_name=f"surat-bk-{letter.pk}-v{letter.version}.pdf",content_type="application/pdf",byte_size=len(content),sha256=hashlib.sha256(content).hexdigest())
            LetterDelivery.objects.get_or_create(letter=letter,defaults={"guardian":target.guardian,"link":target})
            letter.delivery_state,letter.processing_note="sent","Surat tersedia di kotak masuk penerima yang sah."
            letter.save(); event(letter,actor,"sent","PDF dan satu pemberitahuan kotak masuk tersimpan.")
            return letter
    except (PermissionDenied,Conflict,ValidationError): raise
    except Exception:
        # Authorization/number were committed separately. PDF or storage failure is recoverable.
        with transaction.atomic():
            letter=LetterVersion.objects.select_for_update().get(pk=pk)
            if letter.status=="authorized" and letter.delivery_state!="sent":
                letter.delivery_state="failed"; letter.processing_note="Pembuatan PDF/pengiriman belum berhasil. Coba proses ulang; nomor yang sudah disahkan tetap sama."; letter.save()
                event(letter,actor,"failed",letter.processing_note)
        return letter


def resume_pending(student_id):
    pending=LetterVersion.objects.filter(stage__student_id=student_id,status='authorized',delivery_state='pending',recipient_link__isnull=True)
    for pk in list(pending.values_list('pk',flat=True)):
        try: process_letter(None,pk)
        except (Conflict,LetterVersion.DoesNotExist):
            # Another authorized action changed/withdrew it after the pending list was read.
            continue


def _withdraw(letter,actor,reason):
    if letter.status=="withdrawn": return
    letter.status,letter.delivery_state="withdrawn","withdrawn"
    letter.withdrawn_at,letter.withdrawn_by=timezone.now(),actor
    letter.processing_note=reason; letter.revision+=1; letter.save()
    event(letter,actor,"withdraw",reason)


def withdraw_for_publications(ids,actor,reason):
    for letter in LetterVersion.objects.select_for_update().filter(pk__in=LetterBasis.objects.filter(publication_id__in=ids).values("letter_id"),status="authorized"):
        _withdraw(letter,actor,reason)


def withdraw_letter(actor,pk,data,*,reissue=False):
    identity=LetterVersion.objects.select_related("stage").get(pk=pk)
    with bk_transaction():
        StudentProfile.objects.select_for_update().get(pk=identity.stage.student_id)
        letter=LetterVersion.objects.select_for_update().select_related("stage").get(pk=pk)
        require(actor,"sign_letter",letter.stage.student)
        kind="reissue" if reissue else "withdraw_request"
        if recorded_token(actor,letter,data["token"],kind): return letter.stage.versions.first()
        if letter.revision!=data["revision"]: raise Conflict("Surat berubah sejak formulir dibuka.")
        if reissue and letter.stage.versions.first().pk!=letter.pk: raise Conflict("Gunakan versi surat terbaru untuk penerbitan ulang.")
        if letter.stage.versions.exclude(pk=letter.pk).filter(status__in=["draft","authorized"]).exists(): raise Conflict("Versi pengganti sudah tersedia.")
        _withdraw(letter,actor,data["reason"])
        result=letter
        if reissue:
            result=LetterVersion.objects.create(stage=letter.stage,version=letter.version+1,review=letter.review,
                **{f:getattr(letter,f) for f in FIELDS},snapshot={"total":total_points(letter.stage.student),"format":"CONTOH"})
            event(result,actor,"draft","Penerbitan ulang; versi/nomor/isi lama tetap dalam audit.")
        event(letter,actor,kind,data["reason"],token=data["token"],snapshot={"replacement_id":result.pk})
        return result


def guardian_deliveries(user,student=None):
    links=valid_links(user)
    query=LetterDelivery.objects.filter(guardian=user,link__in=links,link__student_id=F('letter__stage__student_id'),
        letter__recipient_link_id=F('link_id')).select_related("letter__stage__student__user","letter__attachment","link")
    return query.filter(letter__stage__student=student) if student else query


def guardian_letter(user,pk):
    delivery=guardian_deliveries(user).get(pk=pk)
    if delivery.letter.status!="authorized" or delivery.letter.delivery_state!="sent" or not basis_valid(delivery.letter): raise LetterDelivery.DoesNotExist
    return delivery


def mark_read(user,pk):
    identity=guardian_deliveries(user).select_related("letter__stage").get(pk=pk)
    with transaction.atomic():
        StudentProfile.objects.select_for_update().get(pk=identity.letter.stage.student_id)
        delivery=guardian_letter(user,pk)
        if not delivery.read_at:
            delivery.read_at=timezone.now(); delivery.save(update_fields=["read_at"])
        return delivery
