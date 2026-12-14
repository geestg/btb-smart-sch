from uuid import uuid4
from django import forms
from django.conf import settings
from django.utils import timezone
from modules.materials.access import teaching_assignments
from modules.materials.forms import StatusForm
from modules.materials.uploads import inspect_upload


def inspect_task_upload(upload):
    return inspect_upload(upload, max_bytes=settings.TASK_MAX_UPLOAD_BYTES, allowed_types=settings.TASK_ALLOWED_TYPES)


class LocalDateTime(forms.DateTimeField):
    def __init__(self, **kwargs):
        super().__init__(widget=forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}),
                         input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"], help_text="Waktu Indonesia Barat (WIB), diperiksa dengan waktu server.", **kwargs)


class UploadForm(forms.Form):
    attachment = forms.FileField(label="Lampiran", required=False)
    remove_attachment = forms.BooleanField(label="Lepaskan lampiran saat ini", required=False)

    def __init__(self, *args, upload_error=None, **kwargs):
        self.upload_error = upload_error
        super().__init__(*args, **kwargs)
        self.fields["attachment"].widget.attrs["accept"] = ",".join(f".{t}" for t in settings.TASK_ALLOWED_TYPES)

    def clean(self):
        data = super().clean()
        if self.upload_error:
            self.add_error("attachment", self.upload_error)
        if data.get("attachment"):
            inspect_task_upload(data["attachment"])
        if data.get("attachment") and data.get("remove_attachment"):
            self.add_error("attachment", "Pilih mengganti atau melepaskan lampiran.")
        return data


class TaskForm(UploadForm):
    teaching_assignment = forms.ModelChoiceField(label="Penugasan kelas / mapel / semester", queryset=None)
    title = forms.CharField(label="Judul", max_length=200)
    instructions = forms.CharField(label="Instruksi", max_length=20000, widget=forms.Textarea(attrs={"rows": 7}))
    due_at = LocalDateTime(label="Tenggat pengumpulan")
    allow_text = forms.BooleanField(label="Izinkan jawaban teks", required=False, initial=True)
    allow_file = forms.BooleanField(label="Izinkan lampiran jawaban", required=False, initial=True)
    allow_late = forms.BooleanField(label="Terima kiriman pertama setelah tenggat (tanpa penalti otomatis)", required=False)
    max_score = forms.DecimalField(label="Nilai maksimum tugas ini", min_value=0.01, max_digits=8, decimal_places=2,
                                   help_text="Diisi guru untuk uji pengembangan; bukan skala nilai resmi sekolah.")
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1, required=False)
    reason = forms.CharField(label="Alasan perubahan", max_length=200)

    def __init__(self, *args, user, task=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["teaching_assignment"].queryset = teaching_assignments(user)
        if task:
            self.initial.update({f: getattr(task, f) for f in ["teaching_assignment", "title", "instructions", "due_at", "allow_text", "allow_file", "allow_late", "max_score", "revision"]})
            self.fields["teaching_assignment"].disabled = True
            self.fields["revision"].required = True
        if not task or not task.attachment_id:
            self.fields.pop("remove_attachment")
        self.order_fields(["teaching_assignment", "title", "instructions", "due_at", "allow_text", "allow_file", "allow_late", "max_score", "attachment", "remove_attachment", "reason", "revision"])

    def clean(self):
        data = super().clean()
        if not data.get("allow_text") and not data.get("allow_file"):
            raise forms.ValidationError("Izinkan setidaknya satu bentuk jawaban.")
        return data


class AnswerForm(UploadForm):
    text = forms.CharField(label="Jawaban teks", max_length=20000, required=False, widget=forms.Textarea(attrs={"rows": 9}))
    token = forms.UUIDField(widget=forms.HiddenInput, initial=uuid4)
    expected_version = forms.IntegerField(widget=forms.HiddenInput, min_value=0, initial=0)
    draft_revision = forms.IntegerField(widget=forms.HiddenInput, min_value=0, initial=0)

    def __init__(self, *args, task, submission=None, **kwargs):
        self.task = task
        self.submission = submission
        super().__init__(*args, **kwargs)
        if submission:
            self.initial.update(text=submission.draft_text, expected_version=submission.current_version, draft_revision=submission.draft_revision)
        if not task.allow_text:
            self.fields["text"].widget = forms.HiddenInput()
        if not task.allow_file:
            self.fields["attachment"].widget = forms.HiddenInput()
            self.fields["remove_attachment"].widget = forms.HiddenInput()
        if not submission or not submission.draft_attachment_id:
            self.fields.pop("remove_attachment")
        self.order_fields(["text", "attachment", "remove_attachment", "token", "expected_version", "draft_revision"])

    def clean(self):
        data = super().clean()
        if data.get("text") and not self.task.allow_text:
            self.add_error("text", "Tugas ini tidak menerima jawaban teks.")
        if data.get("attachment") and not self.task.allow_file:
            self.add_error("attachment", "Tugas ini tidak menerima lampiran jawaban.")
        return data


class FeedbackForm(forms.Form):
    score = forms.DecimalField(label="Nilai (opsional)", min_value=0, max_digits=8, decimal_places=2, required=False)
    comment = forms.CharField(label="Umpan balik", max_length=10000, widget=forms.Textarea(attrs={"rows": 5}))
    allow_revision = forms.BooleanField(label="Izinkan satu revisi berikutnya", required=False)
    revision_until = LocalDateTime(label="Tenggat revisi yang diizinkan", required=False)
    reason = forms.CharField(label="Alasan penilaian / koreksi", max_length=200)
    expected_feedback = forms.IntegerField(widget=forms.HiddenInput, min_value=0)

    def __init__(self, *args, task, latest=None, **kwargs):
        self.task = task
        super().__init__(*args, **kwargs)
        self.initial["expected_feedback"] = latest.number if latest else 0
        if latest:
            self.initial.update(score=latest.score, comment=latest.comment)

    def clean(self):
        data = super().clean()
        if data.get("score") is not None and data["score"] > self.task.max_score:
            self.add_error("score", "Nilai melebihi maksimum tugas ini.")
        if data.get("allow_revision") and (not data.get("revision_until") or data["revision_until"] <= timezone.now()):
            self.add_error("revision_until", "Isi tenggat revisi yang masih akan datang.")
        if not data.get("allow_revision"):
            data["revision_until"] = None
        return data
