from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from modules.accounts.roles import role_names
from modules.academics.models import StudentProfile
from modules.materials.uploads import upload_issue
from .access import allowed, capabilities, mandates, public_entries, require, require_rules_reader, scoped_students, visible_incidents
from .forms import ActionForm, DecisionForm, FollowUpForm, PrivateNoteForm, ProposalForm, ReportForm
from .models import Decision, Incident, IncidentRevision, Mandate, PrivateNote, RegulationSection, RegulationTopic, RegulationVersion, ViolationRule
from .services import ACTION_CAP, Conflict, SaveFailure, act, guidance, save_private_note, save_report, total_points


def context(request, **extra):
    roles = role_names(request.user)
    return {"is_student": "student" in roles, "is_guardian": "guardian" in roles,
        "may_cases": mandates(request.user).filter(capability__in=['report','verify','support','correct','decide','publish']).exists(),
        "may_support": mandates(request.user,"support").exists(),
        "may_guardians": mandates(request.user,"guardians").exists(), "may_letters": mandates(request.user,"letters").exists() or mandates(request.user,"sign_letter").exists(), "may_review": mandates(request.user,"decide").exists(), "bk_mandated": mandates(request.user).exists(),
        "may_report": mandates(request.user, "report").exists(), "source_version": RegulationVersion.objects.filter(active=True).first(),
        "upload_limit_mb": settings.BK_MAX_UPLOAD_BYTES / 1048576, "upload_types": ", ".join(t.upper() for t in settings.BK_ALLOWED_TYPES), **extra}


def failure(form, exc):
    form.add_error(None, " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
    return 409 if isinstance(exc, Conflict) else 503 if isinstance(exc, SaveFailure) else 200


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def index(request):
    if 'guardian' in role_names(request.user) and not mandates(request.user).exists():
        from .family_views import parent_home
        return parent_home(request)
    require_rules_reader(request.user)
    query = visible_incidents(request.user)
    summary = []
    if mandates(request.user).exists():
        summary = [{"label": "Laporan dalam cakupan Anda", "value": query.count()},
            {"label": "Menunggu pemeriksaan", "value": query.filter(status="pending_review").count()}]
    return render(request, "counseling/index.html", context(request, overview=summary))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def regulations(request):
    require_rules_reader(request.user)
    from .topics import walk
    query = RegulationTopic.objects.filter(version__active=True)
    q = request.GET.get("q", "")[:200]
    if q:
        match_rule=ViolationRule.objects.filter(version__active=True).filter(Q(code__icontains=q)|Q(text__icontains=q)).first()
        query = query.filter(Q(title__icontains=q) | Q(search_text__icontains=q) | Q(code__icontains=q) | (Q(slug="katalog-pelanggaran") if match_rule else Q(pk__in=[])))
        for topic in query:
            block=next((b for b in walk(topic.blocks) if q.lower() in b["text"].lower()),None)
            text=block["text"] if block else topic.title
            at=max(0,text.lower().find(q.lower())-65)
            topic.snippet=("…" if at else "")+text[at:at+220]+("…" if len(text)>at+220 else "")
            topic.anchor=block["id"] if block else ""
            if topic.slug=="katalog-pelanggaran" and match_rule:
                topic.snippet=f"{match_rule.code} · {match_rule.text}"; topic.anchor=f"aturan-{match_rule.code}"
    return render(request, "counseling/regulations.html", context(request, topics=query, q=q))


@never_cache
@login_required
@require_http_methods(["GET","HEAD"])
def regulation_topic(request,slug):
    from .topics import lists
    require_rules_reader(request.user)
    topic=get_object_or_404(RegulationTopic.objects.select_related("version"),slug=slug,version__active=True)
    return render(request,"counseling/topic.html",context(request,topic=topic,blocks=lists(topic.blocks),
        printed_pages=[p-3 for p in topic.source_pages], rules=topic.version.rules.all() if slug=="katalog-pelanggaran" else []))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def catalog(request):
    require_rules_reader(request.user)
    q, group = request.GET.get("q", "")[:200], request.GET.get("group", "")
    query = ViolationRule.objects.filter(version__active=True).select_related("version")
    if q:
        query = query.filter(Q(code__icontains=q) | Q(text__icontains=q))
    if group:
        query = query.filter(group=group) if group in "ABC" and len(group) == 1 else query.none()
    params = request.GET.copy(); params.pop("page", None)
    return render(request, "counseling/catalog.html", context(request, page_obj=Paginator(query, 24).get_page(request.GET.get("page")), q=q, group=group, filter_query=params.urlencode()))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def my_book(request):
    entries = public_entries(request.user)
    return render(request, "counseling/my_book.html", context(request, page_obj=Paginator(entries.order_by("-approved_at"), 15).get_page(request.GET.get("page")),
        public_total=entries.aggregate(total=Sum("points"))["total"] or 0, group_a=entries.filter(points__isnull=True).exists()))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def public_detail(request, pk):
    entry = get_object_or_404(public_entries(request.user), pk=pk)
    return render(request, "counseling/public_detail.html", context(request, entry=entry))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def incidents(request):
    require_rules_reader(request.user)
    if not mandates(request.user).exists():
        raise PermissionDenied
    query = visible_incidents(request.user)
    state = request.GET.get("status", "")
    if state:
        query = query.filter(status=state)
    return render(request, "counseling/incidents.html", context(request, page_obj=Paginator(query, 20).get_page(request.GET.get("page")), state=state))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def case_detail(request, pk):
    case = get_object_or_404(visible_incidents(request.user), pk=pk)
    caps = capabilities(request.user, case.student)
    manager = bool(caps & {"verify", "support", "correct", "decide", "publish"})
    content = case.current_content if manager else case.contents.filter(actor=request.user).first()
    total, notes = None, []
    if manager:
        total = total_points(case.student)
        completed = Decision.objects.filter(incident__student=case.student, incident__status="verified", kind="suspension", completed_on__isnull=False,
            superseded_by__isnull=True).exclude(execution_evidence="").exists()
        notes = guidance(total, has_group_a=case.student.bk_incidents.filter(status="verified", current_content__points__isnull=True).exists(),
            special_context=case.current_content.special_context, repeat_assessment=case.current_content.repeat_assessment, suspension_completed=completed)
    return render(request, "counseling/case_detail.html", context(request, incident=case, content=content, caps=caps, manager=manager, internal_total=total, guidance=notes,
        can_evidence=bool(caps & {"verify", "correct", "decide", "publish"}) or (content and case.author_id == request.user.pk and content.actor_id == request.user.pk), can_audit=bool(caps & {"verify", "correct", "decide", "publish"}),
        followups=case.followups.select_related("actor") if manager else [], decisions=case.decisions.select_related("actor") if manager else [],
        proposal=case.proposals.first() if manager else None))


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def report_edit(request, pk=None, correction=False):
    if not mandates(request.user, "correct" if correction else "report").exists():
        raise PermissionDenied
    case = get_object_or_404(visible_incidents(request.user), pk=pk) if pk else None
    if case:
        require(request.user, "correct" if correction else "report", case.student)
        if not correction and case.author_id != request.user.pk:
            raise PermissionDenied
        if request.method == "GET" and case.status != ("verified" if correction else "draft"):
            return render(request, "status.html", {"code": "409", "title": "Status laporan sudah berubah",
                "explanation": "Formulir ini tidak sesuai dengan status saat ini. Buka laporan dari daftar untuk memilih tindakan yang tersedia."}, status=409)
    form = ReportForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
        user=request.user, incident=case, correction=correction, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = save_report(request.user, form.cleaned_data, pk, correction=correction)
        except (Conflict, SaveFailure, ValidationError) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Koreksi tersimpan; publikasi lama ditarik untuk pemeriksaan ulang." if correction else "Draf tersimpan. Ajukan untuk pemeriksaan sebelum dihitung sebagai catatan sah.")
            return redirect("counseling:case", pk=saved.pk)
    return render(request, "counseling/form.html", context(request, form=form, incident=case, heading="Koreksi catatan terverifikasi" if correction else "Ubah draf laporan" if case else "Buat laporan", button="Simpan koreksi" if correction else "Simpan draf", evidence_form=True), status=status)


LABELS = {"submit": "Ajukan laporan", "verify": "Verifikasi kejadian", "reject": "Tolak laporan", "void": "Batalkan catatan sah",
    "support": "Catat pembinaan", "decide": "Catat keputusan manual", "propose": "Siapkan ringkasan siswa", "approve": "Setujui publikasi", "withdraw": "Tarik publikasi"}


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def action(request, pk, kind):
    if kind not in LABELS:
        raise Http404
    case = get_object_or_404(visible_incidents(request.user), pk=pk)
    require(request.user, ACTION_CAP[kind], case.student)
    if kind == "submit" and case.author_id != request.user.pk:
        raise PermissionDenied
    expected = "draft" if kind == "submit" else "pending_review" if kind in {"verify", "reject"} else "verified"
    if request.method == "GET" and (case.status != expected or kind == "approve" and case.publication_state != "pending" or kind == "withdraw" and case.publication_state != "published"):
        return render(request, "status.html", {"code": "409", "title": "Tindakan belum sesuai status laporan",
            "explanation": "Tidak ada perubahan tersimpan. Buka kembali detail laporan untuk memeriksa status dan tindakan yang tersedia."}, status=409)
    form_class = {"support": FollowUpForm, "decide": DecisionForm, "propose": ProposalForm}.get(kind, ActionForm)
    form = form_class(request.POST if request.method == "POST" else None, initial={"revision": case.revision})
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Tindakan ini tidak menerima lampiran. Unggah bukti melalui formulir isi/koreksi laporan.")
    if request.method == "POST" and form.is_valid():
        try:
            act(request.user, pk, kind, form.cleaned_data)
        except (Conflict, SaveFailure, ValidationError) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Tindakan tercatat. Verifikasi, keputusan dan publikasi tetap terpisah.")
            return redirect("counseling:case", pk=pk)
    return render(request, "counseling/form.html", context(request, form=form, incident=case, heading=LABELS[kind], button=LABELS[kind], kind=kind,
        proposal=case.proposals.first() if kind == "approve" else None), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def evidence(request, pk, revision_pk):
    case = get_object_or_404(visible_incidents(request.user), pk=pk)
    content = get_object_or_404(IncidentRevision.objects.select_related("attachment"), pk=revision_pk, incident=case)
    caps = capabilities(request.user, case.student)
    if not (caps & {"verify", "correct", "decide", "publish"}) and not (case.author_id == request.user.pk and content.actor_id == request.user.pk):
        raise PermissionDenied
    if not content.attachment_id:
        raise Http404
    attachment = content.attachment
    try:
        stream = attachment.file.open("rb")
    except OSError as exc:
        return render(request, "status.html", {"code": "410", "title": "Bukti belum dapat diambil", "explanation": "Catatan tetap tersimpan. Hubungi petugas penyimpanan atau coba setelah layanan pulih."}, status=410 if isinstance(exc, FileNotFoundError) else 503)
    response = FileResponse(stream, as_attachment=True, filename=attachment.original_name, content_type=attachment.content_type)
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def audit(request, pk):
    case = get_object_or_404(visible_incidents(request.user), pk=pk)
    caps = capabilities(request.user, case.student)
    if not caps & {"verify", "correct", "decide", "publish"}:
        raise PermissionDenied
    return render(request, "counseling/audit.html", context(request, incident=case, revisions=case.contents.select_related("actor", "rule__version", "attachment"), actions=case.actions.select_related("actor")))


def assigned_students(user):
    query = StudentProfile.objects.none()
    for cap in ["verify", "support", "correct", "decide", "publish", "private"]:
        query = query | scoped_students(user, cap)
    return query.distinct().select_related("user")


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def students(request):
    if not mandates(request.user).exists():
        raise PermissionDenied
    return render(request, "counseling/students.html", context(request, students=assigned_students(request.user)))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def student_book(request, pk):
    student = get_object_or_404(assigned_students(request.user), pk=pk)
    caps = capabilities(request.user, student)
    return render(request, "counseling/student_book.html", context(request, student=student, caps=caps,
        cases=visible_incidents(request.user).filter(student=student), internal_total=total_points(student) if caps & {"verify", "support", "correct", "decide", "publish"} else None))


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def private_notes(request, pk):
    student = get_object_or_404(scoped_students(request.user, "private").select_related("user"), pk=pk)
    require(request.user, "private", student)
    form = PrivateNoteForm(request.POST if request.method == "POST" else None)
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Catatan konseling tidak menerima lampiran pada formulir ini.")
    if request.method == "POST" and form.is_valid():
        try:
            save_private_note(request.user, student, form.cleaned_data)
        except (Conflict, SaveFailure, ValidationError) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Catatan privat tersimpan terpisah dari laporan dan ringkasan siswa.")
            return redirect("counseling:private", pk=pk)
    return render(request, "counseling/private.html", context(request, form=form, student=student, notes=PrivateNote.objects.filter(student=student).select_related("actor")), status=status)
