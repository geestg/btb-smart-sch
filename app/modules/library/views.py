import csv
from datetime import timedelta
from io import StringIO
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from modules.materials.uploads import upload_issue
from .access import is_librarian, require_librarian, require_reader, visible_books, visible_loans, visible_digital
from .forms import BookForm, CopyForm, DigitalForm, CheckoutForm, ReturnForm, CSVForm, ReasonForm
from .imports import COLUMNS, preview_import, apply_import
from .models import BookTitle, BookCopy, Loan, DigitalResource, ImportBatch, LibraryEvent
from .services import Conflict, SaveFailure, save_book, save_copy, save_digital, lend, return_loan, check_available


def context(request, **extra):
    return {"manager": is_librarian(request.user), "loan_days": settings.LIBRARY_LOAN_DAYS, "loan_quota": settings.LIBRARY_LOAN_QUOTA,
        "upload_limit_mb": settings.LIBRARY_MAX_UPLOAD_BYTES / 1048576, "upload_types": ", ".join(t.upper() for t in settings.LIBRARY_ALLOWED_TYPES),
        "csv_limit_mb": settings.LIBRARY_CSV_MAX_BYTES / 1048576, "csv_rows": settings.LIBRARY_CSV_MAX_ROWS, **extra}


def failure(form, exc):
    form.add_error(None, " ".join(exc.messages) if isinstance(exc, ValidationError) else str(exc))
    return 409 if isinstance(exc, Conflict) else 503 if isinstance(exc, SaveFailure) else 200


def available_copies():
    return BookCopy.objects.filter(condition="good", book__archived=False).exclude(pk__in=Loan.objects.filter(returned_at__isnull=True).values("copy_id"))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def index(request):
    books = visible_books(request.user)
    q, category = request.GET.get("q", "")[:200], request.GET.get("category", "")[:100]
    state = request.GET.get("state", "active")
    if is_librarian(request.user):
        if state != "all":
            books = books.filter(archived=state == "archived")
    if q:
        books = books.filter(Q(title__icontains=q) | Q(author__icontains=q) | Q(isbn__icontains=q) | Q(catalog_code__icontains=q))
    if category:
        books = books.filter(category=category)
    if request.GET.get("available") == "yes":
        books = books.filter(pk__in=available_copies().values("book_id"))
    page = Paginator(books, 12).get_page(request.GET.get("page"))
    for book in page:
        book.total_copies = book.copies.count()
        book.available_count = available_copies().filter(book=book).count()
    params = request.GET.copy()
    params.pop("page", None)
    categories = visible_books(request.user).exclude(category="").order_by("category").values_list("category", flat=True).distinct()
    return render(request, "library/index.html", context(request, page_obj=page, q=q, category=category, categories=categories,
        state=state, available=request.GET.get("available") == "yes", filter_query=params.urlencode()))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def detail(request, pk):
    book = get_object_or_404(visible_books(request.user), pk=pk)
    copies = Paginator(book.copies.select_related("book"), 30).get_page(request.GET.get("page"))
    return render(request, "library/detail.html", context(request, book=book, page_obj=copies, resources=visible_digital(request.user).filter(book=book)))


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def book_edit(request, pk=None):
    require_librarian(request.user)
    book = get_object_or_404(BookTitle, pk=pk) if pk else None
    form = BookForm(request.POST if request.method == "POST" else None, instance=book)
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Berkas tidak diterima pada formulir judul. Gunakan koleksi digital atau impor CSV.")
    if request.method == "POST" and form.is_valid():
        try:
            saved = save_book(request.user, form.cleaned_data, pk)
        except (ValidationError, Conflict, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Judul tersimpan. Arsip tidak menghapus eksemplar atau riwayat pinjaman.")
            return redirect("library:detail", pk=saved.pk)
    return render(request, "library/form.html", context(request, form=form, book=book, heading="Ubah judul" if pk else "Tambah judul", button="Simpan judul"), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def copy_edit(request, book_pk, pk=None):
    require_librarian(request.user)
    book = get_object_or_404(BookTitle, pk=book_pk)
    copy = get_object_or_404(BookCopy, pk=pk, book=book) if pk else None
    form = CopyForm(request.POST if request.method == "POST" else None, instance=copy)
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Formulir eksemplar tidak menerima lampiran.")
    if request.method == "POST" and form.is_valid():
        try:
            save_copy(request.user, book_pk, form.cleaned_data, pk)
        except (ValidationError, Conflict, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Eksemplar tersimpan. Barcode dan judul eksemplar historis tidak dapat ditukar.")
            return redirect("library:detail", pk=book_pk)
    return render(request, "library/form.html", context(request, form=form, book=book, heading="Ubah eksemplar" if pk else "Tambah eksemplar", button="Simpan eksemplar"), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def digital_edit(request, book_pk, pk=None):
    require_librarian(request.user)
    book = get_object_or_404(BookTitle, pk=book_pk)
    resource = get_object_or_404(DigitalResource, pk=pk, book=book) if pk else None
    form = DigitalForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None,
        resource=resource, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            save_digital(request.user, book_pk, form.cleaned_data, pk)
        except (ValidationError, Conflict, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Metadata dan berkas digital tersimpan sesuai status izin. Unggahan tidak memberi izin publikasi otomatis.")
            return redirect("library:detail", pk=book_pk)
    return render(request, "library/form.html", context(request, form=form, book=book, resource=resource, heading="Ubah koleksi digital" if pk else "Tambah koleksi digital", button="Simpan koleksi digital", digital_form=True), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def digital_download(request, pk):
    resource = get_object_or_404(visible_digital(request.user), pk=pk)
    if not resource.attachment_id:
        raise Http404
    attachment = resource.attachment
    try:
        stream = attachment.file.open("rb")
    except OSError as exc:
        status = 410 if isinstance(exc, FileNotFoundError) else 503
        return render(request, "status.html", {"code": str(status), "title": "Berkas belum dapat diambil", "explanation": "Metadata koleksi tetap tersimpan. Coba lagi setelah penyimpanan pulih atau hubungi pustakawan."}, status=status)
    response = FileResponse(stream, as_attachment=True, filename=attachment.original_name, content_type=attachment.content_type)
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def loans(request):
    query = visible_loans(request.user)
    state = request.GET.get("state", "active")
    if state == "returned":
        query = query.filter(returned_at__isnull=False)
    elif state != "all":
        query = query.filter(returned_at__isnull=True)
    return render(request, "library/loans.html", context(request, page_obj=Paginator(query, 30).get_page(request.GET.get("page")), state=state, filter_query=f"state={state}" if state in {"active", "returned", "all"} else "state=active"))


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def loan_detail(request, pk):
    loan = get_object_or_404(visible_loans(request.user), pk=pk)
    return render(request, "library/loan_detail.html", context(request, loan=loan))


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def checkout(request):
    require_librarian(request.user)
    form = CheckoutForm(request.POST if request.method == "POST" else None)
    preview, status = None, 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Peminjaman tidak menerima lampiran.")
    if request.method == "POST" and form.is_valid():
        action = request.POST.get("action")
        if action == "preview":
            copy = BookCopy.objects.select_related("book").filter(barcode=form.cleaned_data["barcode"]).first()
            try:
                if not copy:
                    raise ValidationError("Barcode belum terdaftar. Periksa hasil pindai/ketikan atau daftarkan eksemplar.")
                check_available(copy, form.cleaned_data["borrower"])
                preview = {"copy": copy, "borrower": form.cleaned_data["borrower"], "due_at": timezone.now() + timedelta(days=settings.LIBRARY_LOAN_DAYS)}
            except (ValidationError, Conflict) as exc:
                status = failure(form, exc)
        elif action == "confirm":
            try:
                loan = lend(request.user, form.cleaned_data)
            except (ValidationError, Conflict, SaveFailure) as exc:
                status = failure(form, exc)
            else:
                messages.success(request, "Pinjaman tercatat. Simpan ID bukti dan periksa jatuh tempo berikut.")
                return redirect("library:loan", pk=loan.pk)
        else:
            form.add_error(None, "Periksa ketersediaan sebelum mengonfirmasi pinjaman.")
    return render(request, "library/checkout.html", context(request, form=form, preview=preview), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def return_view(request, pk):
    require_librarian(request.user)
    loan = get_object_or_404(Loan.objects.select_related("copy__book", "borrower"), pk=pk)
    form = ReturnForm(request.POST if request.method == "POST" else None, initial={"condition": loan.copy.condition})
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Pengembalian tidak menerima lampiran.")
    if request.method == "POST" and form.is_valid():
        try:
            return_loan(request.user, pk, form.cleaned_data)
        except (ValidationError, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Pengembalian terkonfirmasi. Permintaan berulang memakai bukti pengembalian yang sama.")
            return redirect("library:loan", pk=pk)
    return render(request, "library/form.html", context(request, form=form, loan=loan, book=loan.copy.book, heading="Konfirmasi pengembalian", button="Konfirmasi pengembalian"), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def import_upload(request):
    require_librarian(request.user)
    form = CSVForm(request.POST if request.method == "POST" else None, request.FILES if request.method == "POST" else None, upload_error=upload_issue(request))
    status = 200
    if request.method == "POST" and form.is_valid():
        try:
            batch = preview_import(request.user, form.cleaned_data["attachment"])
        except (ValidationError, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            return redirect("library:import_preview", pk=batch.pk)
    return render(request, "library/import_upload.html", context(request, form=form), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
def import_preview(request, pk):
    require_librarian(request.user)
    batch = get_object_or_404(ImportBatch, pk=pk, actor=request.user)
    form = ReasonForm(request.POST if request.method == "POST" else None)
    status = 200
    if request.method == "POST" and (request.FILES or upload_issue(request)):
        form.add_error(None, "Penerapan impor tidak menerima berkas tambahan. Unggah CSV dari halaman impor.")
    if request.method == "POST" and form.is_valid():
        try:
            apply_import(request.user, pk, form.cleaned_data["reason"])
        except (Conflict, SaveFailure) as exc:
            status = failure(form, exc)
        else:
            messages.success(request, "Impor terkonfirmasi. Ringkasan berikut berasal dari transaksi yang tersimpan.")
            return redirect("library:import_preview", pk=pk)
    return render(request, "library/import_preview.html", context(request, batch=batch, form=form, invalid=any(p["errors"] for p in batch.preview)), status=status)


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def import_template(request):
    require_librarian(request.user)
    content = StringIO(newline="")
    writer = csv.writer(content)
    writer.writerow(COLUMNS)
    # Header-only template never introduces copies merely by downloading/reuploading it.
    response = HttpResponse("\ufeff" + content.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="template-katalog.csv"'
    return response


@never_cache
@login_required
@require_http_methods(["GET", "HEAD"])
def history(request, pk):
    require_librarian(request.user)
    book = get_object_or_404(BookTitle, pk=pk)
    events = LibraryEvent.objects.filter(book=book).select_related("actor")
    return render(request, "library/history.html", context(request, book=book, page_obj=Paginator(events, 20).get_page(request.GET.get("page"))))
