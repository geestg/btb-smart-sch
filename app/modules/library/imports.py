import csv
from datetime import timedelta
from io import StringIO
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from .access import require_librarian
from .forms import canonical_code
from .models import BookTitle, BookCopy, ImportBatch
from .services import Conflict, catalog_lock, library_transaction, record

COLUMNS = ["catalog_code", "title", "author", "isbn", "publisher", "publication_year", "category", "barcode", "condition", "shelf"]
TITLE_FIELDS = ["title", "author", "isbn", "publisher", "publication_year", "category"]


def read_csv(upload):
    if not upload.name.lower().endswith(".csv"):
        raise ValidationError("Pilih berkas CSV sesuai template.")
    try:
        raw = upload.read(settings.LIBRARY_CSV_MAX_BYTES + 1)
        if not raw or len(raw) > settings.LIBRARY_CSV_MAX_BYTES:
            raise ValidationError("CSV kosong atau melebihi batas ukuran pengembangan.")
        text = raw.decode("utf-8-sig")
        if "\x00" in text:
            raise ValueError
        reader = csv.DictReader(StringIO(text, newline=""), strict=True)
        if reader.fieldnames is None or len(reader.fieldnames) != len(COLUMNS) or set(reader.fieldnames) != set(COLUMNS):
            raise ValidationError("Kolom CSV harus sama persis dengan template; jangan menambah, mengulang atau menghilangkan kolom.")
        rows = []
        for index, source in enumerate(reader, 2):
            if len(rows) >= settings.LIBRARY_CSV_MAX_ROWS:
                raise ValidationError("Jumlah baris CSV melewati batas pengembangan. Bagi menjadi beberapa berkas.")
            errors = []
            if None in source or any(v is None for v in source.values()):
                errors.append("Jumlah nilai tidak sama dengan jumlah kolom.")
            data = {f: (source.get(f) or "").strip() for f in COLUMNS}
            data["catalog_code"] = canonical_code(data["catalog_code"])
            data["barcode"] = canonical_code(data["barcode"])
            try:
                data["publication_year"] = int(data["publication_year"]) if data["publication_year"] else None
                book = BookTitle(catalog_code=data["catalog_code"], **{f: data[f] for f in TITLE_FIELDS})
                book.full_clean(validate_unique=False, validate_constraints=False)
                for f in ["barcode", "condition", "shelf"]:
                    BookCopy._meta.get_field(f).clean(data[f], None)
            except (ValueError, ValidationError) as exc:
                errors.extend(exc.messages if isinstance(exc, ValidationError) else ["Tahun terbit harus berupa bilangan bulat atau kosong."])
            rows.append({"line": index, "data": data, "errors": errors})
        if not rows:
            raise ValidationError("CSV tidak memiliki baris data. Gunakan template lalu isi minimal satu eksemplar.")
        return rows
    except (UnicodeError, csv.Error, ValueError, OSError) as exc:
        raise ValidationError("CSV rusak atau bukan UTF-8. Simpan ulang sesuai template dan unggah kembali.") from exc


def plan_import(rows):
    plans = []
    seen_barcodes, seen_titles = set(), {}
    for row in rows:
        data = row["data"]
        errors = list(row["errors"])
        code, barcode = data["catalog_code"], data["barcode"]
        metadata = {f: data[f] for f in TITLE_FIELDS}
        if barcode in seen_barcodes:
            errors.append("Barcode berulang di dalam CSV. Sisakan satu baris per eksemplar.")
        seen_barcodes.add(barcode)
        if code in seen_titles and seen_titles[code] != metadata:
            errors.append("Kode katalog yang sama memiliki metadata berbeda dalam CSV.")
        seen_titles[code] = metadata
        book = BookTitle.objects.filter(catalog_code=code).first()
        if book and (book.archived or any(getattr(book, f) != data[f] for f in TITLE_FIELDS)):
            errors.append("Kode katalog berbenturan dengan judul tersimpan atau judul sudah diarsipkan. Tidak ada penimpaan otomatis.")
        copy = BookCopy.objects.select_related("book").filter(barcode=barcode).first()
        action = "new"
        if copy:
            if copy.book.catalog_code == code and copy.condition == data["condition"] and copy.shelf == data["shelf"]:
                action = "skip"
            else:
                errors.append("Barcode sudah dipakai eksemplar dengan data berbeda. Perbaiki CSV atau gunakan pengelolaan eksemplar.")
        plans.append({"line": row["line"], "data": data, "errors": errors, "action": "error" if errors else action})
    return plans


def preview_import(actor, upload):
    require_librarian(actor)
    rows = read_csv(upload)
    with library_transaction():
        return ImportBatch.objects.create(actor=actor, rows=rows, preview=plan_import(rows))


def apply_import(actor, pk, reason):
    require_librarian(actor)
    with library_transaction():
        catalog_lock()
        batch = ImportBatch.objects.select_for_update().get(pk=pk, actor=actor)
        if batch.applied_at:
            return batch
        if timezone.now() >= batch.created_at + timedelta(minutes=30):
            raise Conflict("Pratinjau sudah lebih dari 30 menit. Unggah ulang untuk memeriksa data terkini.")
        plans = plan_import(batch.rows)
        if any(p["errors"] for p in plans):
            raise Conflict("Impor dibatalkan seluruhnya: ada baris tidak valid atau data berubah sejak pratinjau. Unggah ulang CSV yang sudah diperbaiki.")
        counts = {"titles_created": 0, "copies_created": 0, "skipped": 0}
        for plan in plans:
            if plan["action"] == "skip":
                counts["skipped"] += 1
                continue
            data = plan["data"]
            book, created = BookTitle.objects.get_or_create(catalog_code=data["catalog_code"], defaults={f: data[f] for f in TITLE_FIELDS})
            counts["titles_created"] += int(created)
            copy = BookCopy(book=book, barcode=data["barcode"], condition=data["condition"], shelf=data["shelf"])
            copy.full_clean()
            copy.save()
            counts["copies_created"] += 1
            record(actor, "copy", copy.pk, reason, {"action": "import", "batch": str(batch.pk), "barcode": copy.barcode, "catalog_code": book.catalog_code, "title_created": created}, book)
        batch.applied_at = timezone.now()
        batch.preview, batch.result = plans, counts
        batch.save()
        record(actor, "import", batch.pk, reason, counts)
    return batch
