from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from modules.academics.models import Enrollment
from modules.materials.forms import StatusForm, CourseFields
from modules.materials.access import scoped_assignments
from modules.materials.uploads import upload_issue
from .access import visible_tasks, require_role, require_student, teaching_assignments, can_manage
from .forms import TaskForm, AnswerForm, FeedbackForm
from .models import Task, Submission, SubmissionVersion
from .services import Conflict, SaveFailure, save_task, save_answer, change_status, grade, answer_window


def task_for(user, pk, manage=False):
    require_role(user)
    query = visible_tasks(user)
    if manage:
        query = query.filter(teaching_assignment__in=teaching_assignments(user))
    return get_object_or_404(query, pk=pk)


def upload_context():
    return {"upload_limit_mb": settings.TASK_MAX_UPLOAD_BYTES / 1048576,
            "upload_types": ", ".join(t.upper() for t in settings.TASK_ALLOWED_TYPES)}


def failure(form, exc):
    form.add_error(None, " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
    return 409 if isinstance(exc, Conflict) else 503 if isinstance(exc, SaveFailure) else 200


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def index(request):
    require_role(request.user)
    form = CourseFields(request.GET)
    form.set_courses(scoped_assignments(request.user))
    tasks = visible_tasks(request.user)
    if form.is_valid():
        for field in ["class_group", "subject", "semester"]:
            if form.cleaned_data[field]:
                tasks = tasks.filter(**{f"teaching_assignment__{field}": form.cleaned_data[field]})
    else:
        tasks = tasks.none()
    parameters = request.GET.copy()
    parameters.pop("page", None)
    return render(request, "assignments/index.html", {"form": form, "filter_query": parameters.urlencode(), "page_obj": Paginator(tasks, 12).get_page(request.GET.get("page")),
        "can_create": teaching_assignments(request.user).exists()})


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def detail(request, pk):
    task = task_for(request.user, pk)
    manager = can_manage(request.user, task)
    own = Submission.objects.filter(task=task, student=request.user).first()
    may_answer, explanation = False, ""
    if not manager:
        try:
            require_student(request.user, task)
            answer_window(task, own or Submission(task=task, student=request.user), timezone.now())
            may_answer = True
        except Conflict as exc:
            explanation = str(exc)
    return render(request, "assignments/detail.html", {"task": task, "manager": manager, "submission": own,
        "may_answer": may_answer, "answer_explanation": explanation})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def edit(request, pk=None):
    require_role(request.user)
    if not teaching_assignments(request.user).exists():
        raise PermissionDenied
    task = task_for(request.user, pk, True) if pk else None
    if task and task.status != "draft":
        return render(request, "status.html", {"code": "409", "title": "Tugas terkunci", "explanation": "Hanya draf tugas yang belum menerima jawaban dapat diubah. Kembali ke detail tugas."}, status=409)
    form = TaskForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
                    user=request.user, task=task, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = save_task(request.user, form.cleaned_data, pk)
        except (Conflict, SaveFailure, ValidationError) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Draf tugas tersimpan. Periksa sebelum diterbitkan.")
            return redirect("assignments:detail", pk=saved.pk)
    return render(request, "assignments/form.html", {"form": form, "task": task, "heading": "Ubah draf tugas" if task else "Tambah tugas", "button": "Simpan draf", **upload_context()}, status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def status_change(request, pk, action):
    task = task_for(request.user, pk, True)
    labels = {"publish": "Terbitkan tugas", "archive": "Arsipkan tugas", "draft": "Kembalikan ke draf"}
    if action not in labels:
        raise Http404
    form = StatusForm(request.POST if request.method == "POST" else None, initial={"revision": task.revision})
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Lampiran tidak diterima pada perubahan status.")
    if request.method == "POST" and form.is_valid():
        try:
            change_status(request.user, pk, action, form.cleaned_data["revision"], form.cleaned_data["reason"])
        except (Conflict, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Status tugas diperbarui.")
            return redirect("assignments:detail", pk=pk)
    return render(request, "assignments/form.html", {"form": form, "task": task, "heading": labels[action], "button": labels[action]}, status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def answer(request, pk):
    task = task_for(request.user, pk)
    require_student(request.user, task)
    own = Submission.objects.filter(task=task, student=request.user).first()
    form = AnswerForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
                      task=task, submission=own, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action")
        if action not in {"draft", "submit"}:
            form.add_error(None, "Pilih Simpan draf atau Kumpulkan jawaban.")
        else:
            try:
                saved = save_answer(request.user, pk, form.cleaned_data, submit=action == "submit")
            except (Conflict, SaveFailure, ValidationError) as exc:
                status = failure(form, exc)
            else:
                if action == "submit":
                    messages.success(request, "Jawaban diterima server. Simpan ID bukti berikut.")
                    return redirect("assignments:version", pk=saved.pk)
                messages.success(request, "Draf tersimpan; belum menjadi pengumpulan dan belum memiliki bukti penerimaan.")
                return redirect("assignments:answer", pk=pk)
    return render(request, "assignments/form.html", {"form": form, "task": task, "submission": own, "heading": "Jawaban Anda", "answer_form": True, **upload_context()}, status=status)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def recap(request, pk):
    task = task_for(request.user, pk, True)
    students = Enrollment.objects.filter(class_group=task.teaching_assignment.class_group, is_active=True,
        student__user__is_active=True, student__user__groups__name="student").select_related("student__user").distinct()
    submitted = task.submissions.filter(current_version__gt=0).select_related("student").order_by("student__username")
    received = set(submitted.values_list("student_id", flat=True))
    page = Paginator(submitted, 30).get_page(request.GET.get("page"))
    for row in page:
        row.latest = row.versions.get(number=row.current_version)
        row.latest_feedback = row.latest.feedback.first()
    return render(request, "assignments/recap.html", {"task": task, "page_obj": page, "received_count": len(received),
        "missing": [e.student.user for e in students if e.student.user_id not in received]})


def visible_version(user, pk):
    require_role(user)
    version = get_object_or_404(SubmissionVersion.objects.select_related("submission__task__teaching_assignment", "submission__student", "attachment"), pk=pk)
    task = task_for(user, version.submission.task_id)
    if not can_manage(user, task) and version.submission.student_id != user.pk:
        raise Http404
    return version, task


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def version(request, pk):
    entry, task = visible_version(request.user, pk)
    return render(request, "assignments/version.html", {"entry": entry, "task": task, "manager": can_manage(request.user, task),
        "versions": entry.submission.versions.all(), "feedback": entry.feedback.select_related("actor")})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def feedback(request, pk):
    entry, task = visible_version(request.user, pk)
    if not can_manage(request.user, task):
        raise PermissionDenied
    form = FeedbackForm(request.POST if request.method == "POST" else None, task=task, latest=entry.feedback.first())
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Penilaian tidak menerima lampiran.")
    if request.method == "POST" and form.is_valid():
        try:
            grade(request.user, pk, form.cleaned_data)
        except (Conflict, SaveFailure, ValidationError) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Penilaian tersimpan dan dapat dilihat siswa. Riwayat sebelumnya dipertahankan.")
            return redirect("assignments:version", pk=pk)
    return render(request, "assignments/form.html", {"form": form, "task": task, "heading": f"Penilaian versi {entry.number}", "button": "Simpan penilaian"}, status=status)


def file_response(request, attachment):
    if not attachment:
        raise Http404
    try:
        stream = attachment.file.open("rb")
    except OSError as exc:
        return render(request, "status.html", {"code": "410" if isinstance(exc, FileNotFoundError) else "503", "title": "Lampiran belum dapat diambil", "explanation": "Catatan tetap tersimpan. Coba lagi setelah penyimpanan pulih atau hubungi pengelola."}, status=410 if isinstance(exc, FileNotFoundError) else 503)
    response = FileResponse(stream, as_attachment=True, filename=attachment.original_name, content_type=attachment.content_type)
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def task_download(request, pk):
    return file_response(request, task_for(request.user, pk).attachment)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def version_download(request, pk):
    entry, _ = visible_version(request.user, pk)
    return file_response(request, entry.attachment)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def draft_download(request, pk):
    task = task_for(request.user, pk)
    require_student(request.user, task)
    submission = get_object_or_404(Submission, task=task, student=request.user)
    return file_response(request, submission.draft_attachment)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def history(request, pk):
    task = task_for(request.user, pk, True)
    page = Paginator(task.history.select_related("actor"), 15).get_page(request.GET.get("page"))
    for change in page:
        change.due_at = parse_datetime(change.snapshot["due_at"])
        change.status_label = dict(Task.Status.choices).get(change.snapshot["status"], change.snapshot["status"])
    return render(request, "assignments/history.html", {"task": task, "page_obj": page})
