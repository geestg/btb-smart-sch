"""Readable edition, derived from the local source; source rows/snapshots remain immutable."""
import hashlib
import json
import re
from pathlib import Path
from pypdf import PdfReader
from django.core.exceptions import ValidationError
from .source import SOURCE_SHA

SLUGS = ["sebelum-pbm", "pembelajaran", "kehadiran-izin", "ketertiban", "perundungan", "judi", "pergaulan", "upacara", "keagamaan", "fasilitas", "osis", "ekstrakurikuler", "hp", "ulangan", "kendaraan", "seragam", "sepatu-atribut", "penampilan", "perhiasan", "perlengkapan", "buku-pribadi", "hukuman-sanksi"]


def clean(text):
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s*-\s*", "-", text).replace("rambu-ram bu", "rambu-rambu")


def walk(blocks):
    for block in blocks:
        yield block
        yield from walk(block.get("children", []))


def build_topics(pdf_path, text_path):
    if hashlib.sha256(Path(pdf_path).read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValidationError("Sumber berbeda dari PDF 2026 yang ditinjau; edisi lama tidak ditimpa.")
    reader, markdown = PdfReader(pdf_path), Path(text_path).read_text(encoding="utf-8-sig")
    pages = {}
    for number in [*range(6, 17), 19, 20]:
        match = re.search(r"## Halaman PDF " + str(number) + r"\s+```text\n(.*?)```", markdown, re.S)
        if not match or re.sub(r"\s+", "", match[1]) != re.sub(r"\s+", "", reader.pages[number-1].extract_text(extraction_mode="layout")):
            raise ValidationError(f"Ekstraksi dan PDF halaman {number} berbeda selain spasi. Perlu tinjauan sumber; tidak ada topik disimpan.")
        lines = match[1].strip().splitlines()
        if lines[-1].strip() != str(number-3):
            raise ValidationError("Penanda halaman sumber tidak sesuai.")
        pages[number] = lines[:-1]
    topics, current, stack, last = [], None, [], None

    def topic(slug, code, title):
        nonlocal current, stack, last
        current = {"slug":slug,"code":code,"title":title,"position":len(topics)+1,"blocks":[],"source_pages":[]}
        topics.append(current); stack=[]; last=None

    def add(kind, text, page, label="", level=0):
        nonlocal last, stack
        block={"kind":kind,"text":text,"pages":[page],"children":[],"label":label}
        if kind=="item":
            while stack and stack[-1][0]>=level: stack.pop()
            (stack[-1][1]["children"] if stack else current["blocks"]).append(block)
            stack.append((level,block))
        else:
            stack=[]; current["blocks"].append(block)
        last=block

    topic("ketentuan-umum", "I–III / A", "Ketentuan umum dan kerja sama orang tua")
    for page, lines in pages.items():
        if page==19:
            topic("ambang-ketentuan-khusus", "C · Keterangan 1–7", "Poin, panggilan dan ketentuan khusus")
            lines=lines[next(i for i,line in enumerate(lines) if line.strip()=="Keterangan:"):]
        for raw in lines:
            line=clean(raw)
            if not line: continue
            heading=re.match(r"^(\d{1,2})\.\s+(.+)$",line)
            if heading and heading[2].isupper() and page<=16:
                n=int(heading[1])
                if not 1<=n<=22: raise ValidationError("Nomor topik tidak dikenali.")
                intro=current["blocks"] if n==1 and current["slug"]=="prinsip" else []
                if intro: topics.pop()
                title=heading[2].rstrip(":").capitalize()
                title=re.sub(r"\b(pbm|hp|osis)\b",lambda m:m[0].upper(),title,flags=re.I)
                topic(SLUGS[n-1],f"B.{n}",title); current["blocks"]=intro
                current["source_pages"].append(page)
                continue
            if line.startswith("B. PRINSIP"):
                topic("prinsip","B","Prinsip"); add("heading",line,page); continue
            if re.match(r"^(I{1,3}\.|A\.)\s",line) or line.startswith(("Keterangan:","Akibat buruk Bullying:")):
                add("heading" if not line.startswith("Keterangan: Yang") else "paragraph",line,page)
            else:
                item=re.match(r"^(\d+)[.)]\s+(.+)$",line)
                letter=re.match(r"^([a-z])[.)]\s+(.+)$",line)
                bullet=re.match(r"^•\s*(.+)$",line)
                if item: add("item",item[2],page,label=item[1],level=1)
                elif letter: add("item",letter[2],page,label=letter[1],level=2)
                elif bullet: add("item",bullet[1],page,label="•",level=3 if any(level==2 for level,b in stack) else 2)
                elif last:
                    last["text"]=clean(last["text"]+" "+line)
                    if page not in last["pages"]: last["pages"].append(page)
                else: add("paragraph",line,page)
            if page not in current["source_pages"]: current["source_pages"].append(page)
    topic("katalog-pelanggaran","C · A/B/C","Katalog 66 pelanggaran")
    current["source_pages"]=[17,18,19]
    current["blocks"]=[{"kind":"paragraph","text":"Kelompok A, B dan C (penomoran sumber per kelompok).","children":[],"pages":[17,18,19],"label":""}]
    for t in topics:
        for index,block in enumerate(walk(t["blocks"]),1):
            block["id"]=f"ketentuan-{t['slug']}-{index}"
        t["source_pages"]=sorted(set(t["source_pages"]+ [p for b in walk(t["blocks"]) for p in b["pages"]]))
        t["search_text"]=" ".join(b["text"] for b in walk(t["blocks"]))
        t["content_sha256"]=hashlib.sha256(json.dumps(t,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    if len(topics)!=25 or {t['code'] for t in topics if t['code'].startswith('B.')}!={f'B.{n}' for n in range(1,23)}:
        raise ValidationError("Edisi baca harus mencakup semua pasal B.1–B.22 dan tiga topik umum/katalog/keterangan.")
    return topics


def lists(blocks):
    """Group sibling items into real HTML lists while retaining nonstandard source numbering."""
    result=[]
    for block in blocks:
        b={**block,"children":lists(block.get("children",[]))}
        if b["kind"]!="item": result.append(b); continue
        mode="number" if b["label"].isdigit() else "bullet" if b["label"]=="•" else "letter"
        b["value"]=int(b["label"]) if mode=="number" else ord(b["label"])-96 if mode=="letter" else None
        if not result or result[-1]["kind"]!="list" or result[-1]["mode"]!=mode:
            result.append({"kind":"list","mode":mode,"children":[]})
        result[-1]["children"].append(b)
    return result
