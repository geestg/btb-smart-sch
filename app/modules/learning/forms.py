from uuid import uuid4
from django import forms
from modules.academics.models import AcademicYear
from modules.materials.forms import CourseFields
from modules.materials.models import Material
from modules.assignments.models import Task


class Filters(CourseFields):
    academic_year=forms.ModelChoiceField(label='Tahun ajaran',queryset=AcademicYear.objects.none(),required=False,empty_label='Semua tahun ajaran')
    coverage=forms.ChoiceField(label='Cakupan rencana',required=False,choices=[('','Semua ruang'),('published','Sudah terbit'),('missing','Belum ada rencana terbit')])
    def __init__(self,*args,scope,**kwargs):
        super().__init__(*args,**kwargs);self.set_courses(scope)
        self.fields['semester'].label='Periode'
        self.fields['academic_year'].queryset=AcademicYear.objects.filter(pk__in=scope.values('class_group__academic_year_id'))


class ActionForm(forms.Form):
    token=forms.UUIDField(initial=uuid4,widget=forms.HiddenInput)
    revision=forms.IntegerField(min_value=1,required=False,widget=forms.HiddenInput)
    reason=forms.CharField(label='Alasan tindakan',max_length=200)


class PlanForm(ActionForm):
    title=forms.CharField(label='Judul rencana',max_length=200)


class TopicForm(ActionForm):
    title=forms.CharField(label='Judul topik',max_length=200)
    week_number=forms.IntegerField(label='Minggu belajar (opsional)',min_value=1,max_value=2147483647,required=False,
        help_text='Nomor minggu ditentukan guru; urutan topik dapat diatur terpisah. Tidak menetapkan kalender sekolah.')
    objectives=forms.CharField(label='Tujuan pembelajaran',max_length=5000,widget=forms.Textarea(attrs={'rows':4}))
    activities=forms.CharField(label='Ringkasan aktivitas',max_length=10000,widget=forms.Textarea(attrs={'rows':5}))
    materials=forms.ModelMultipleChoiceField(label='Materi yang ditautkan',queryset=Material.objects.none(),required=False,
        help_text='Pilih dari penugasan ini. Gunakan Ctrl/Command atau Shift untuk beberapa pilihan; sumber harus diterbitkan sebelum rencana terbit.')
    tasks=forms.ModelMultipleChoiceField(label='Tugas yang ditautkan',queryset=Task.objects.none(),required=False)
    def __init__(self,*args,room,topic=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.fields['materials'].queryset=Material.objects.filter(teaching_assignment=room).order_by('title','pk')
        self.fields['tasks'].queryset=Task.objects.filter(teaching_assignment=room).order_by('title','pk')
        # Task has no __str__; give the native select a meaningful label.
        self.fields['tasks'].label_from_instance=lambda task:f'{task.title} · {task.get_status_display()}'
        self.fields['materials'].label_from_instance=lambda material:f'{material.title} · {material.get_status_display()}'
        if topic:
            self.initial.update({f:getattr(topic,f) for f in ['title','week_number','objectives','activities']})
            self.initial.update(materials=list(topic.material_links.values_list('material_id',flat=True)),tasks=list(topic.task_links.values_list('task_id',flat=True)))
