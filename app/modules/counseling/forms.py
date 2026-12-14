from uuid import uuid4
from django import forms
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from modules.materials.uploads import inspect_upload
from .access import scoped_students
from .models import Decision, ViolationRule


def inspect_evidence(upload):
    return inspect_upload(upload, max_bytes=settings.BK_MAX_UPLOAD_BYTES, allowed_types=settings.BK_ALLOWED_TYPES)


class ActionForm(forms.Form):
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    reason = forms.CharField(label="Alasan tindakan", max_length=200)


class ReportForm(ActionForm):
    student = forms.ModelChoiceField(label="Siswa", queryset=None)
    title = forms.CharField(label="Judul laporan", max_length=200)
    occurred_on = forms.DateField(label="Tanggal kejadian", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    location = forms.CharField(label="Lokasi", max_length=200)
    narrative = forms.CharField(label="Uraian faktual internal", max_length=15000, widget=forms.Textarea(attrs={"rows": 6}))
    rule = forms.ModelChoiceField(label="Klasifikasi utama kejadian", queryset=None, help_text="Pilih satu klasifikasi untuk satu kejadian; jangan menghitung ulang kejadian yang sama pada kategori tumpang tindih.")
    special_context = forms.ChoiceField(label="Konteks khusus yang diperiksa", choices=[("general", "Umum / perlu pemeriksaan"), ("gambling_watch", "Menonton / barang judi"), ("gambling_play", "Bermain judi"), ("smoking", "Membawa / menghisap rokok")])
    repeat_assessment = forms.ChoiceField(label="Peninjauan pengulangan", choices=[("unknown", "Belum dipastikan"), ("first", "Pertama, telah diperiksa petugas"), ("repeated", "Berulang, dengan rujukan yang diperiksa")])
    repeat_reference = forms.CharField(label="Rujukan peninjauan pengulangan", max_length=1000, required=False)
    attachment = forms.FileField(label="Bukti internal (opsional)", required=False)
    remove_attachment = forms.BooleanField(label="Lepaskan bukti dari isi saat ini", required=False)

    def __init__(self, *args, user, incident=None, correction=False, upload_error=None, **kwargs):
        self.upload_error = upload_error
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = scoped_students(user, "correct" if correction else "report")
        self.fields["rule"].queryset = ViolationRule.objects.filter(version__active=True).select_related("version")
        self.fields["attachment"].widget.attrs["accept"] = ",".join(f".{t}" for t in settings.BK_ALLOWED_TYPES)
        if incident:
            c = incident.current_content
            self.initial.update({f: getattr(c, f) for f in ["title", "occurred_on", "location", "narrative", "rule", "special_context", "repeat_assessment", "repeat_reference"]})
            self.initial.update(student=incident.student_id, revision=incident.revision)
            self.fields["student"].disabled = True
            self.fields["student"].queryset = type(incident.student).objects.filter(pk=incident.student_id)
            self.fields["rule"].queryset = ViolationRule.objects.filter(Q(version__active=True) | Q(pk=c.rule_id)).select_related("version")
        else:
            self.initial["revision"] = 1
        if not incident or not incident.current_content.attachment_id:
            self.fields.pop("remove_attachment")
        self.order_fields(["student", "title", "occurred_on", "location", "narrative", "rule", "special_context", "repeat_assessment", "repeat_reference", "attachment", "remove_attachment", "reason", "token", "revision"])

    def clean(self):
        data = super().clean()
        if self.upload_error:
            self.add_error("attachment", self.upload_error)
        if data.get("attachment"):
            inspect_evidence(data["attachment"])
        if data.get("attachment") and data.get("remove_attachment"):
            self.add_error("attachment", "Pilih mengganti atau melepaskan bukti.")
        if data.get("occurred_on") and data["occurred_on"] > timezone.localdate():
            self.add_error("occurred_on", "Tanggal kejadian tidak boleh di masa depan.")
        if data.get("repeat_assessment") == "repeated" and not data.get("repeat_reference"):
            self.add_error("repeat_reference", "Isi rujukan yang diperiksa petugas; pengulangan tidak diputuskan dari kata-kata otomatis.")
        expected = {"gambling_watch": "B-11", "gambling_play": "B-06", "smoking": "B-10"}
        if data.get("special_context") in expected and data.get("rule") and data["rule"].code != expected[data["special_context"]]:
            self.add_error("rule", "Klasifikasi tidak sesuai konteks khusus yang dipilih. Periksa kembali terhadap sumber.")
        return data


class FollowUpForm(ActionForm):
    text = forms.CharField(label="Catatan pembinaan / tindak lanjut internal", max_length=10000, widget=forms.Textarea(attrs={"rows": 5}))
    next_on = forms.DateField(label="Tanggal tindak lanjut (opsional)", required=False, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))


class DecisionForm(ActionForm):
    kind = forms.ChoiceField(label="Jenis keputusan manual", choices=Decision._meta.get_field("kind").choices)
    text = forms.CharField(label="Keputusan petugas berwenang", max_length=10000, widget=forms.Textarea(attrs={"rows": 5}))
    source_reference = forms.CharField(label="Rujukan sumber dan pertimbangan", max_length=1000)
    completed_on = forms.DateField(label="Tanggal telah dilaksanakan (opsional)", required=False, widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))
    execution_evidence = forms.CharField(label="Rujukan bukti pelaksanaan", max_length=1000, required=False)
    replaces = forms.IntegerField(label="ID keputusan yang dikoreksi (opsional)", min_value=1, required=False)

    def clean(self):
        data = super().clean()
        if data.get("completed_on") and (data["completed_on"] > timezone.localdate() or not data.get("execution_evidence")):
            self.add_error("execution_evidence", "Pelaksanaan harus telah terjadi dan memiliki rujukan bukti yang diperiksa petugas.")
        return data


class ProposalForm(ActionForm):
    summary = forms.CharField(label="Ringkasan untuk siswa", max_length=5000, widget=forms.Textarea(attrs={"rows": 5}))
    follow_up = forms.CharField(label="Pembinaan / tindak lanjut yang boleh dilihat siswa", max_length=5000, required=False, widget=forms.Textarea(attrs={"rows": 3}))
    decision_summary = forms.CharField(label="Ringkasan keputusan yang boleh dilihat siswa", max_length=5000, required=False, widget=forms.Textarea(attrs={"rows": 3}))


class PrivateNoteForm(forms.Form):
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)
    text = forms.CharField(label="Catatan konseling privat", max_length=15000, widget=forms.Textarea(attrs={"rows": 7}))
    reason = forms.CharField(label="Alasan pencatatan / koreksi", max_length=200)
    replaces = forms.IntegerField(label="ID catatan privat yang dikoreksi (opsional)", min_value=1, required=False)


class GuardianLinkForm(forms.Form):
    token=forms.UUIDField(widget=forms.HiddenInput,initial=uuid4)
    expected_verification=forms.CharField(widget=forms.HiddenInput,required=False)
    student=forms.ModelChoiceField(label="Siswa",queryset=None)
    guardian=forms.ModelChoiceField(label="Akun Orang Tua",queryset=None)
    verification_reference=forms.CharField(label="Rujukan verifikasi hubungan",max_length=300,help_text="Catat metode/rujukan pemeriksaan; jangan masukkan NIK, sandi atau salinan dokumen keluarga.")
    reason=forms.CharField(label="Alasan penetapan",max_length=200)

    def __init__(self,*args,user,link=None,**kwargs):
        from modules.accounts.models import User
        self.link=link
        super().__init__(*args,**kwargs)
        self.fields['student'].queryset=scoped_students(user,'guardians')
        self.fields['guardian'].queryset=User.objects.filter(is_active=True,groups__name='guardian').distinct()
        if link:
            for field in ['student','guardian']:
                self.fields[field].disabled=True
                self.initial[field]=getattr(link,field+'_id') if field!='relationship' else link.relationship
            self.initial.update({field:getattr(link,field) for field in ['verification_reference']})
            self.initial['expected_verification']=link.verified_at.isoformat() if link.verified_at else ''

    def clean(self):
        data=super().clean()
        data['relationship']=self.link.relationship if self.link else 'parent'
        return data


class GuardianPublicationForm(ProposalForm):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['summary'].label="Ringkasan yang disetujui untuk Orang Tua"
        self.fields['summary'].help_text="Persetujuan baru mengganti ringkasan Orang Tua sebelumnya dan menarik surat yang memakai versi lama. Publikasi siswa tetap terpisah."
        self.fields['follow_up'].label="Tindak lanjut yang boleh dibaca Orang Tua"
        self.fields['decision_summary'].label="Keputusan yang boleh dibaca Orang Tua"


class ReviewForm(forms.Form):
    token=forms.UUIDField(widget=forms.HiddenInput,initial=uuid4)
    choice=forms.ChoiceField(label="Tindak lanjut yang ditentukan petugas",choices=[('none','Catat peninjauan, tanpa surat'),('statement40','Siapkan pernyataan pertama'),('call50','Siapkan panggilan tahap 50–75 (satu tahap)'),('call90','Siapkan panggilan tahap 90'),('special','Siapkan surat tindak lanjut khusus')])
    resolution=forms.CharField(label="Pertimbangan dan rujukan sumber",max_length=2000,widget=forms.Textarea(attrs={'rows':5}),help_text="Ini penetapan tindak lanjut surat; keputusan skorsing/pengembalian tetap dicatat terpisah oleh pihak berwenang.")


class LetterForm(ActionForm):
    basis_fingerprint=forms.CharField(widget=forms.HiddenInput,max_length=64)
    number=forms.CharField(label="Nomor pencatatan surat CONTOH",max_length=100,required=False,help_text="Isi saat pengesahan; bukan format nomor resmi sekolah. Nomor terbit tidak diganti ketika proses PDF diulang.")
    letter_date=forms.DateField(label="Tanggal surat",required=False,widget=forms.DateInput(format='%Y-%m-%d',attrs={'type':'date'}))
    subject=forms.CharField(label="Perihal",max_length=200,required=False)
    basis_text=forms.CharField(label="Dasar panggilan yang boleh diketahui Orang Tua",max_length=2500,required=False,widget=forms.Textarea(attrs={'rows':3}))
    body=forms.CharField(label="Redaksi surat untuk Orang Tua",max_length=5000,required=False,widget=forms.Textarea(attrs={'rows':5}))
    agenda=forms.CharField(label="Agenda",max_length=1000,required=False)
    scheduled_at=forms.DateTimeField(label="Jadwal pertemuan (WIB)",required=False,widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M',attrs={'type':'datetime-local'}))
    place=forms.CharField(label="Tempat",max_length=500,required=False)
    signer_name=forms.CharField(label="Nama pejabat penandatangan",max_length=200,required=False)
    signer_position=forms.CharField(label="Jabatan penandatangan",max_length=200,required=False)

    def __init__(self,*args,letter,authorize=False,**kwargs):
        from .correspondence import FIELDS, approval_basis
        super().__init__(*args,**kwargs)
        self.initial.update({field:getattr(letter,field) for field in FIELDS})
        self.initial.update(revision=letter.revision,number=letter.number,basis_fingerprint=approval_basis(letter.stage.student)[2])
        if letter.scheduled_at: self.initial['scheduled_at']=timezone.localtime(letter.scheduled_at)
        if not letter.letter_date: self.initial['letter_date']=timezone.localdate()
        if authorize:
            for field in [*FIELDS,'number']: self.fields[field].required=True
        else:
            self.fields['number'].disabled=True

    def clean_number(self):
        value=self.cleaned_data['number'].strip()
        if any(ord(c)<32 or ord(c)==127 for c in value): raise forms.ValidationError("Nomor surat tidak boleh berisi baris baru atau karakter kontrol.")
        return value

