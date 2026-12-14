from django import forms
from django.conf import settings

from modules.academics.models import ClassGroup, Semester, Subject
from .access import scoped_assignments, teaching_assignments
from .models import Material
from .uploads import inspect_upload


class CourseFields(forms.Form):
    class_group = forms.ModelChoiceField(label="Kelas", queryset=ClassGroup.objects.none(), required=False, empty_label="Semua kelas")
    subject = forms.ModelChoiceField(label="Mata pelajaran", queryset=Subject.objects.none(), required=False, empty_label="Semua mata pelajaran")
    semester = forms.ModelChoiceField(label="Semester", queryset=Semester.objects.none(), required=False, empty_label="Semua semester")

    def set_courses(self, assignments):
        self.fields["class_group"].queryset = ClassGroup.objects.filter(pk__in=assignments.values("class_group_id"))
        self.fields["subject"].queryset = Subject.objects.filter(pk__in=assignments.values("subject_id"))
        self.fields["semester"].queryset = Semester.objects.filter(pk__in=assignments.values("semester_id"))


class MaterialForm(CourseFields):
    title = forms.CharField(label="Judul", max_length=200)
    summary = forms.CharField(label="Ringkasan / isi materi", max_length=10000, widget=forms.Textarea(attrs={"rows": 7}))
    week_number = forms.IntegerField(label="Minggu belajar ke-", min_value=1, max_value=2147483647,
                                     help_text="Isi nomor minggu belajar yang digunakan pada semester ini.")
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1, required=False)
    reason = forms.CharField(label="Alasan perubahan", max_length=200, required=False)
    attachment = forms.FileField(label="Lampiran", required=False)
    remove_attachment = forms.BooleanField(label="Lepaskan lampiran dari versi saat ini", required=False)

    def __init__(self, *args, user, material=None, upload_error=None, **kwargs):
        self.material = material
        self.upload_error = upload_error
        super().__init__(*args, **kwargs)
        self.assignments = teaching_assignments(user)
        self.set_courses(self.assignments)
        for field in ("class_group", "subject", "semester"):
            self.fields[field].required = True
            self.fields[field].empty_label = f"Pilih {self.fields[field].label.lower()}"
        self.fields["attachment"].widget.attrs["accept"] = ",".join(f".{kind}" for kind in settings.MATERIAL_ALLOWED_TYPES)
        if material:
            assignment = material.teaching_assignment
            self.initial.update({
                "class_group": assignment.class_group_id, "subject": assignment.subject_id,
                "semester": assignment.semester_id, "title": material.title, "summary": material.summary,
                "week_number": material.week_number, "revision": material.revision,
            })
            for field in ("class_group", "subject", "semester"):
                self.fields[field].disabled = True
            self.fields["revision"].required = True
            self.fields["reason"].required = True
        else:
            self.fields.pop("reason")
            self.fields.pop("remove_attachment")
        if not material or not material.attachment_id:
            self.fields.pop("remove_attachment", None)

    def clean_attachment(self):
        upload = self.cleaned_data.get("attachment")
        if self.upload_error:
            raise forms.ValidationError(self.upload_error)
        if upload:
            inspect_upload(upload)
        return upload

    def clean(self):
        cleaned = super().clean()
        if all(cleaned.get(field) for field in ("class_group", "subject", "semester")):
            assignment = self.assignments.filter(class_group=cleaned["class_group"], subject=cleaned["subject"], semester=cleaned["semester"]).first()
            if not assignment:
                raise forms.ValidationError("Kombinasi kelas, mata pelajaran dan semester tidak sesuai penugasan Anda. Periksa pilihan atau hubungi operator.")
            cleaned["teaching_assignment"] = assignment
        if cleaned.get("attachment") and cleaned.get("remove_attachment"):
            self.add_error("attachment", "Pilih mengganti lampiran atau melepaskannya, bukan keduanya sekaligus.")
        return cleaned


class MaterialFilter(CourseFields):
    q = forms.CharField(label="Cari judul atau ringkasan", max_length=200, required=False)
    week_number = forms.IntegerField(label="Minggu belajar", min_value=1, required=False)
    status = forms.ChoiceField(label="Status", required=False, choices=[("", "Semua status"), *Material.Status.choices])

    def __init__(self, *args, user, **kwargs):
        from modules.accounts.roles import role_names
        super().__init__(*args, **kwargs)
        self.set_courses(scoped_assignments(user))
        if "teacher" not in role_names(user):
            self.fields.pop("status")


class StatusForm(forms.Form):
    revision = forms.IntegerField(widget=forms.HiddenInput, min_value=1)
    reason = forms.CharField(label="Alasan perubahan status", max_length=200, widget=forms.Textarea(attrs={"rows": 3}))
