from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.db import DatabaseError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from modules.accounts.roles import role_names
from .access import can_manage, require_role, teaching_assignments, visible_materials
from .forms import MaterialFilter, MaterialForm, StatusForm
from .models import Material, MaterialRevision
from .services import MaterialConflict, SaveFailure, TRANSITIONS, change_status, save_content
from .uploads import upload_issue


def managed_material(user, pk):
    require_role(user)
    return get_object_or_404(visible_materials(user).filter(teaching_assignment__in=teaching_assignments(user)), pk=pk)


def upload_context():
    return {"upload_limit_mb": round(settings.MATERIAL_MAX_UPLOAD_BYTES / 1024 / 1024, 2),
            "upload_types": ", ".join(kind.upper() for kind in settings.MATERIAL_ALLOWED_TYPES)}


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def index(request):
    require_role(request.user)
    form = MaterialFilter(request.GET, user=request.user)
    queryset = visible_materials(request.user)
    if form.is_valid():
        data = form.cleaned_data
        if data.get("q"):
            queryset = queryset.filter(Q(title__icontains=data["q"]) | Q(summary__icontains=data["q"]))
        for name in ("class_group", "subject", "semester"):
            if data.get(name):
                queryset = queryset.filter(**{f"teaching_assignment__{name}": data[name]})
        for name in ("week_number", "status"):
            if data.get(name):
                queryset = queryset.filter(**{name: data[name]})
    else:
        queryset = queryset.none()
    page = Paginator(queryset, 12).get_page(request.GET.get("page"))
    roles = role_names(request.user)
    for item in page.object_list:
        item.manageable = "teacher" in roles and item.teaching_assignment.teacher_id == request.user.pk
    parameters = request.GET.copy()
    parameters.pop("page", None)
    return render(request, "materials/index.html", {"filter_form": form, "page_obj": page,
        "filter_query": parameters.urlencode(), "can_create": teaching_assignments(request.user).exists(),
        "is_teacher": "teacher" in roles, "has_filters": bool(parameters)})


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def detail(request, pk):
    require_role(request.user)
    material = get_object_or_404(visible_materials(request.user), pk=pk)
    manager = can_manage(request.user, material)
    current = get_object_or_404(MaterialRevision, material=material, number=material.revision)
    actions = [(key, label) for key, (_, label, allowed) in TRANSITIONS.items() if material.status in allowed] if manager else []
    return render(request, "materials/detail.html", {"material": material, "current": current, "manager": manager, "actions": actions})


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def edit(request, pk=None):
    require_role(request.user)
    if not teaching_assignments(request.user).exists():
        raise PermissionDenied
    material = managed_material(request.user, pk) if pk else None
    if material and material.status != Material.Status.DRAFT:
        return render(request, "status.html", {"code": "409", "title": "Kembalikan materi ke draf",
            "explanation": "Materi terbit atau arsip tidak diubah langsung. Buka detail materi, kembalikan ke draf, lalu sunting dan terbitkan ulang."}, status=409)
    form = MaterialForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
                        user=request.user, material=material, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            saved = save_content(request.user, form.cleaned_data, material_id=pk)
        except MaterialConflict as exc:
            form.add_error(None, str(exc))
            status = 409
        except SaveFailure as exc:
            form.add_error(None, str(exc))
            status = 503
        except ValidationError as exc:
            form.add_error("attachment", " ".join(exc.messages))
        else:
            messages.success(request, "Materi disimpan sebagai draf. Periksa isinya sebelum menerbitkan kepada siswa.")
            return redirect("materials:detail", pk=saved.pk)
    return render(request, "materials/form.html", {"form": form, "material": material, **upload_context()}, status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def status_change(request, pk, action):
    material = managed_material(request.user, pk)
    if action not in TRANSITIONS:
        raise Http404
    _, label, allowed = TRANSITIONS[action]
    if request.method == "GET" and material.status not in allowed:
        return render(request, "status.html", {"code": "409", "title": "Status materi sudah berubah",
            "explanation": "Tindakan ini tidak sesuai dengan status saat ini. Buka kembali detail materi untuk melihat tindakan yang tersedia."}, status=409)
    form = StatusForm(request.POST if request.method == "POST" else None, initial={"revision": material.revision})
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Lampiran tidak diterima pada perubahan status. Gunakan formulir ubah draf untuk mengunggah berkas.")
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            change_status(request.user, pk, action, form.cleaned_data["revision"], form.cleaned_data["reason"])
        except MaterialConflict as exc:
            form.add_error(None, str(exc))
            status = 409
        except DatabaseError:
            form.add_error(None, "Perubahan status belum berhasil disimpan. Periksa detail materi lalu coba kembali setelah koneksi pulih.")
            status = 503
        else:
            messages.success(request, "Status materi berhasil diperbarui.")
            return redirect("materials:detail", pk=pk)
    return render(request, "materials/status.html", {"form": form, "material": material, "action": action, "action_label": label}, status=status)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def history(request, pk):
    material = managed_material(request.user, pk)
    page = Paginator(material.history.select_related("changed_by", "attachment"), 10).get_page(request.GET.get("page"))
    return render(request, "materials/history.html", {"material": material, "page_obj": page})


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def download(request, pk, revision_pk):
    require_role(request.user)
    material = get_object_or_404(visible_materials(request.user), pk=pk)
    revision = get_object_or_404(MaterialRevision.objects.select_related("attachment"), pk=revision_pk, material=material)
    if not can_manage(request.user, material) and revision.number != material.revision:
        raise Http404
    if not revision.attachment_id:
        raise Http404
    attachment = revision.attachment
    try:
        stream = attachment.file.open("rb")
    except OSError as exc:
        error_status = 410 if isinstance(exc, FileNotFoundError) else 503
        return render(request, "status.html", {"code": str(error_status), "title": "Lampiran belum dapat diambil",
            "explanation": "Catatan lampiran masih ada, tetapi berkasnya belum dapat dibaca. Hubungi guru atau operator untuk memeriksa penyimpanan. Materi dan riwayat tidak dihapus."}, status=error_status)
    response = FileResponse(stream, as_attachment=True, filename=attachment.original_name, content_type=attachment.content_type)
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
