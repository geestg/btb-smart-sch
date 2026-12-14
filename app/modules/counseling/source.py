import hashlib
import json
import re
from pathlib import Path
from pypdf import PdfReader
from django.core.exceptions import ValidationError

SOURCE_SHA = "871318c2f735c76a7df0a4040fd18e8c7892043c26e1289467cc8c7eb694d247"
TOPICS = {
    6: ("A", "Ketentuan umum, kerja sama orang tua dan sekolah"),
    7: ("B.1–B.3", "Pembelajaran, kegiatan pagi, masuk dan pulang"),
    8: ("B.3–B.4", "Kehadiran, izin, kebersihan dan ketertiban"),
    9: ("B.4", "Ketertiban, keamanan dan barang pribadi"),
    10: ("B.5–B.6", "Perundungan dan judi"),
    11: ("B.6–B.9", "Pergaulan, upacara dan kegiatan keagamaan"),
    12: ("B.9–B.11", "Keagamaan, fasilitas sekolah dan OSIS"),
    13: ("B.11–B.14", "Ekstrakurikuler, handphone dan ulangan"),
    14: ("B.14–B.16", "Ulangan, kendaraan dan pakaian sekolah"),
    15: ("B.16–B.19", "Seragam, atribut, sepatu, penampilan dan perhiasan"),
    16: ("B.20–B.22", "Perlengkapan, buku pribadi dan jenis sanksi"),
    19: ("C.Keterangan-1", "Rujukan ambang dan ketentuan khusus"),
    20: ("C.Keterangan-2", "Ketentuan judi, merokok dan di atas 100"),
}


def parse_source(pdf_path, catalog_path):
    raw = Path(pdf_path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != SOURCE_SHA:
        raise ValidationError("Hash PDF berbeda dari sumber 2026 yang ditinjau. Tinjau sumber/versi baru terlebih dahulu; versi lama tidak ditimpa.")
    reader = PdfReader(pdf_path)
    pages = [p.extract_text(extraction_mode="layout") for p in reader.pages]
    if len(pages) != 25:
        raise ValidationError("Jumlah halaman sumber tidak sesuai hasil peninjauan.")
    catalog = Path(catalog_path).read_text(encoding="utf-8-sig")
    rows = []
    for code, text, points, printed in re.findall(r"^\| ([ABC]-\d{2}) \| (.*?) \| (—|\d+) \| (\d+) \|", catalog, re.M):
        rows.append({"code": code, "group": code[0], "text": text, "points": None if points == "—" else int(points), "printed_page": int(printed), "pdf_page": int(printed) + 3})
    if len(rows) != 66 or len({r['code'] for r in rows}) != 66 or [sum(r['group'] == g for r in rows) for g in "ABC"] != [6, 21, 39]:
        raise ValidationError("Katalog tinjauan harus tepat 66: A=6, B=21, C=39.")
    # Independently read point columns from the original PDF, not just the reviewed Markdown.
    pdf_points = {}
    current = "B"
    for page_no in [17, 18, 19]:
        text = pages[page_no - 1]
        if page_no == 17:
            text = text.split("II.", 1)[-1]
        if page_no == 19:
            text = text.split("Keterangan", 1)[0]
        for line in text.splitlines():
            if "Kelompok C" in line:
                current = "C"
            match = re.match(r"\s*(\d{1,2})\s+.+?\s+(75|50|40|35|25|20|15|10|5)\s*$", line)
            if match:
                pdf_points[f"{current}-{int(match[1]):02d}"] = int(match[2])
    expected = {r["code"]: r["points"] for r in rows if r["group"] != "A"}
    if pdf_points != expected or any(r["points"] is not None for r in rows if r["group"] == "A"):
        raise ValidationError("Kolom poin pada PDF dan katalog tinjauan tidak cocok; tidak ada perubahan aturan disimpan.")
    sections = []
    for number, (code, title) in TOPICS.items():
        body = pages[number - 1]
        if number == 19:
            body = "Keterangan:" + body.split("Keterangan:", 1)[-1]
        lines = [line.strip() for line in body.splitlines()]
        while lines and not lines[-1]:
            lines.pop()
        if lines and lines[-1] == str(number - 3):
            lines.pop()
        body = "\n".join(lines).strip()
        body = re.sub(r"\n{3,}", "\n\n", body)
        sections.append({"code": code, "title": title, "body": body, "pdf_page": number, "printed_page": number - 3})
    content_hash = hashlib.sha256(json.dumps({"rules": rows, "sections": sections}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return sha, content_hash, rows, sections
