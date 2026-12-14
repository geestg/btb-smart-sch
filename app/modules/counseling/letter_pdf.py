"""A4 example correspondence. No unapproved logo, seal or signature assets."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import reportlab
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
from django.utils import timezone
from modules.academics.models import Enrollment

FONT_DIR=Path(reportlab.__file__).parent/"fonts"
pdfmetrics.registerFont(TTFont("BKText",str(FONT_DIR/"Vera.ttf")))
pdfmetrics.registerFont(TTFont("BKBold",str(FONT_DIR/"VeraBd.ttf")))
pdfmetrics.registerFontFamily("BKText",normal="BKText",bold="BKBold",italic="BKText",boldItalic="BKBold")


def render_letter(letter):
    output=BytesIO()
    doc=SimpleDocTemplate(output,pagesize=A4,rightMargin=22*mm,leftMargin=22*mm,topMargin=18*mm,bottomMargin=22*mm,
        title=f"CONTOH Surat BK {letter.number or 'DRAF'}",author="SMA Swasta Bintang Timur 1 Balige")
    body=ParagraphStyle("body",fontName="BKText",fontSize=10.5,leading=16,spaceAfter=9)
    small=ParagraphStyle("small",parent=body,fontSize=8,leading=11,textColor=colors.HexColor("#475569"))
    heading=ParagraphStyle("heading",parent=body,fontName="BKBold",fontSize=12,leading=18,alignment=TA_CENTER,spaceAfter=3)
    marker=ParagraphStyle("marker",parent=heading,fontSize=10,textColor=colors.HexColor("#B91C1C"),spaceAfter=12)
    def p(text,style=body): return Paragraph(escape(str(text)).replace("\n","<br/>"),style)
    def field(label,value): return Paragraph(f"<b>{escape(label)}:</b> {escape(str(value or '(belum diisi)'))}",body)
    snapshot=letter.snapshot
    student_name=snapshot.get("student_name",str(letter.stage.student))
    class_name=snapshot.get("class_name") or ", ".join(Enrollment.objects.filter(student=letter.stage.student,is_active=True).values_list("class_group__name",flat=True)) or "(belum tersedia)"
    when=timezone.localtime(letter.scheduled_at) if letter.scheduled_at else None
    days=["Senin","Selasa","Rabu","Kamis","Jumat","Sabtu","Minggu"]
    date_text=letter.letter_date.strftime("%d-%m-%Y") if letter.letter_date else "(belum diisi)"
    story=[p("SMA SWASTA BINTANG TIMUR 1 BALIGE",heading),p("Bimbingan Konseling - Balige",ParagraphStyle("sub",parent=body,alignment=TA_CENTER)),
        p("DRAF - CONTOH" if letter.status=="draft" else "CONTOH - PENGESAHAN ALUR APLIKASI",marker),
        field("Nomor",letter.number or "DRAF / belum diberikan"),field("Tanggal surat",date_text),field("Perihal",letter.subject),
        Spacer(1,3*mm),p("Yth. "+snapshot.get("recipient_name","Orang tua/wali - penerima sah belum tersedia")),p("di tempat"),Spacer(1,2*mm),
        field("Nama siswa",student_name),field("Kelas",class_name),field("Dasar",letter.basis_text),
        field("Poin pada catatan sah saat pengesahan" if letter.status!="draft" else "Total rujukan draf",snapshot.get("total",0)),
        Spacer(1,2*mm),p(letter.body or "(Redaksi belum dilengkapi petugas.)"),field("Agenda",letter.agenda),
        field("Hari / tanggal",f"{days[when.weekday()]}, {when.strftime('%d-%m-%Y')}" if when else None),
        field("Waktu",when.strftime("%H:%M WIB") if when else None),field("Tempat",letter.place),
        p("Demikian disampaikan untuk proses pembinaan. Keputusan tindakan sesuai tata tertib tetap dicatat oleh petugas berwenang."),
        KeepTogether([Spacer(1,5*mm),p(letter.signer_position or "(Jabatan penandatangan)",ParagraphStyle("sign",parent=body,alignment=TA_RIGHT)),
            Spacer(1,18*mm),p(letter.signer_name or "(Nama penandatangan)",ParagraphStyle("signname",parent=body,fontName="BKBold",alignment=TA_RIGHT)),
            p("Belum dibubuhi tanda tangan/cap resmi",ParagraphStyle("signnote",parent=small,alignment=TA_RIGHT))]),
        Spacer(1,4*mm),p("Format CONTOH: template, nomor resmi, logo, cap dan mekanisme tanda tangan sekolah belum disahkan. Pengesahan di aplikasi bukan tanda tangan sekolah. Status baca bukan persetujuan hukum wali.",small)]
    def footer(canvas,document):
        canvas.saveState(); canvas.setFont("BKText",7); canvas.setFillColor(colors.HexColor("#475569"))
        reference=letter.number or 'DRAF'
        if len(reference)>48: reference=reference[:45]+'...'
        canvas.drawString(22*mm,12*mm,f"CONTOH | Versi {letter.version} | {reference}")
        canvas.drawRightString(A4[0]-22*mm,12*mm,f"Halaman {document.page}"); canvas.restoreState()
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()
