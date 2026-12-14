import sys

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import connection, InterfaceError, OperationalError
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache

from modules.accounts.roles import ROLES, can_administer, role_names
from modules.academics.models import Semester
from .middleware import unavailable_response
from .services import SERVICES, services_for


@never_cache
@login_required
def portal(request):
    roles = role_names(request.user)
    services = services_for(request.user)
    from modules.academics.models import Enrollment, TeachingAssignment
    from modules.accounts.models import User
    from modules.library.models import BookTitle, Loan, DigitalResource
    from modules.materials.models import Material
    from modules.assignments.models import Task, Submission
    can_manage = can_administer(request.user)
    overview, work_items, work_title = [], [], "Penugasan Anda"
    intro = "Pilih layanan dan pekerjaan sekolah yang tersedia untuk akun Anda."
    if can_manage:
        intro = "Kelola akun dan data sekolah dari satu tempat."
        overview = [{"label": "Akun aktif", "value": User.objects.filter(is_active=True).count()},
                    {"label": "Keanggotaan kelas aktif", "value": Enrollment.objects.filter(is_active=True).count()},
                    {"label": "Penugasan mengajar aktif", "value": TeachingAssignment.objects.filter(is_active=True).count()}]
    elif "teacher" in roles:
        assignments = TeachingAssignment.objects.filter(teacher=request.user, is_active=True).select_related("subject", "class_group", "semester")
        intro = "Bahan belajar, tugas dan penugasan mengajar Anda."
        work_items = [f"{item.subject.name} · {item.class_group.name} · {item.semester.name}" for item in assignments[:4]]
        overview = [{"label": "Penugasan aktif", "value": assignments.count()},
                    {"label": "Draf materi Anda", "value": Material.objects.filter(teaching_assignment__in=assignments, status="draft").count()},
                    {"label": "Tugas terbit Anda", "value": Task.objects.filter(teaching_assignment__in=assignments, status="published").count()}]
    elif "student" in roles:
        intro = "Lanjutkan belajar dan lihat informasi yang tersedia untuk diri Anda."
        work_title = "Kelas Anda"
        work_items = [str(e.class_group) for e in Enrollment.objects.filter(student__user=request.user, is_active=True).select_related("class_group__academic_year")[:4]]
        overview = [{"label": "Tugas sudah dikumpulkan", "value": Submission.objects.filter(student=request.user, current_version__gt=0).count()},
                    {"label": "Pinjaman aktif Anda", "value": Loan.objects.filter(borrower=request.user, returned_at__isnull=True).count()}]
    elif "librarian" in roles:
        intro = "Kelola koleksi dan layani peminjaman perpustakaan."
        overview = [{"label": "Judul aktif", "value": BookTitle.objects.filter(archived=False).count()},
                    {"label": "Pinjaman aktif", "value": Loan.objects.filter(returned_at__isnull=True).count()},
                    {"label": "Koleksi digital terbit", "value": DigitalResource.objects.filter(published=True, permission="granted", book__archived=False).count()}]
    elif 'curriculum' in roles:
        from modules.learning.access import review_assignments
        scope=review_assignments(request.user)
        intro='Tinjau rencana dan rekap akademik dalam cakupan mandat Anda.'
        overview=[{'label':'Ruang dalam mandat','value':scope.count()},
                  {'label':'Rencana sudah terbit','value':scope.filter(learning_plan__status='published').count()},
                  {'label':'Belum ada rencana terbit','value':scope.exclude(learning_plan__status='published').count()}]
    elif roles & {"bk_staff", "bk_reporter", "leadership"}:
        from modules.counseling.access import visible_incidents, mandates
        cases = visible_incidents(request.user)
        intro = "Tata tertib dan pendampingan siswa sesuai mandat Anda."
        if mandates(request.user).exists():
            overview = [{"label": "Laporan dalam cakupan Anda", "value": cases.count()},
                        {"label": "Menunggu pemeriksaan", "value": cases.filter(status="pending_review").count()}]
    elif 'guardian' in roles:
        from modules.counseling.family import linked_student
        from modules.counseling.correspondence import guardian_deliveries
        linked=linked_student(request.user)
        intro="Skor kedisiplinan yang disetujui dan kotak masuk BK anak Anda." if linked else "Hubungi petugas BK untuk menghubungkan akun Anda dengan siswa."
        work_title="Informasi siswa"
        work_items=[str(linked)] if linked else []
        overview=[{"label":"Surat belum dibaca","value":guardian_deliveries(request.user).filter(read_at__isnull=True,letter__status='authorized',letter__delivery_state='sent').count()}] if linked else []
    return render(request, "portal/index.html", {
        "services": services,
        "role_labels": [label for role, label in ROLES.items() if role in roles],
        "can_manage": can_manage, "overview": overview, "work_items": work_items, "work_title": work_title, "workspace_intro": intro,
        "current_semester": Semester.objects.select_related("academic_year").filter(is_current=True).first(),
        "demo_environment": settings.ENABLE_DEMO_DATA,
    })


@never_cache
@login_required
def service_unavailable(request, slug):
    service = next(item for item in SERVICES if item.slug == slug)
    if not service.roles & role_names(request.user):
        raise PermissionDenied
    return render(request, "status.html", {"code": "404", "title": "Layanan belum tersedia",
                  "explanation": f"{service.name} belum dibuka. Silakan kembali ke portal untuk melihat status layanan."}, status=404)


@never_cache
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except (OperationalError, InterfaceError):
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


def forbidden(request, exception=None):
    explanation="Akun Anda tidak memiliki izin untuk halaman ini. Kembali ke portal atau hubungi operator jika penugasan Anda perlu diperiksa."
    if request.path.startswith('/bk/'):
        explanation="Tindakan ini memerlukan mandat BK yang sesuai. Hubungi petugas BK untuk memeriksa kewenangan Anda; izin membaca tata tertib tidak memberi akses ke kasus atau konseling."
    return render(request, "status.html", {"code": "403", "title": "Akses tidak diizinkan",
                  "explanation": explanation}, status=403)


def csrf_failure(request, reason=""):
    return render(request, "status.html", {"code": "403", "title": "Formulir perlu dimuat ulang",
                  "explanation": "Sesi formulir sudah tidak sesuai. Muat ulang halaman asal sebelum mengirim kembali. Jika masalah berulang, masuk kembali."}, status=403)


def not_found(request, exception=None):
    return render(request, "status.html", {"code": "404", "title": "Halaman tidak ditemukan",
                  "explanation": "Periksa alamat halaman atau kembali ke portal untuk melihat layanan yang tersedia."}, status=404)


def server_error(request):
    if isinstance(sys.exception(), (OperationalError, InterfaceError)):
        return unavailable_response()
    # No request context: error rendering must not perform another database lookup.
    from django.template.loader import render_to_string
    return HttpResponse(render_to_string("500.html"), status=500)

