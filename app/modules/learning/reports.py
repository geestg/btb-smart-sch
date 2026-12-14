"""Read current academic facts; never store a second grade or read answer text/files."""
from django.db.models import F,OuterRef,Subquery,Exists
from modules.academics.models import Enrollment
from modules.assignments.models import Task,Submission,SubmissionVersion,Feedback
from .models import TopicTask


DEFINITION='Menghitung sekali setiap Tugas terbit atau diarsipkan yang ditautkan pada rencana ini. Rekap kelas memakai siswa dengan keanggotaan dan akun aktif. Draf tugas/jawaban tidak dihitung sebagai pengumpulan. Hanya versi jawaban terkini dan koreksi penilaian terakhir pada versi itu yang berlaku. Membuka Materi bukan bukti penguasaan.'


def relevant_tasks(room):
    return Task.objects.filter(teaching_assignment=room,status__in=['published','archived'],
        pk__in=TopicTask.objects.filter(topic__plan__teaching_assignment=room).values('task_id')).order_by('title','pk')


def students(room):
    return Enrollment.objects.filter(class_group=room.class_group,is_active=True,student__user__is_active=True,student__user__groups__name='student')


def submissions(tasks,student_ids,include_comments=False):
    version=SubmissionVersion.objects.filter(submission_id=OuterRef('pk'),number=OuterRef('current_version'))
    feedback=Feedback.objects.filter(version__submission_id=OuterRef('pk'),version__number=OuterRef('current_version')).order_by('-number')
    query=Submission.objects.filter(task__in=tasks,student_id__in=student_ids).only('id','task_id','student_id','current_version').annotate(
        confirmed=Exists(version),latest_version_id=Subquery(version.values('pk')[:1]),received_at=Subquery(version.values('received_at')[:1]),
        current_score=Subquery(feedback.values('score')[:1]),has_feedback=Exists(feedback))
    return query.annotate(current_comment=Subquery(feedback.values('comment')[:1])) if include_comments else query


def row(task,submission=None,student_name=None):
    submitted=bool(submission and submission.confirmed)
    assessed=submitted and submission.current_score is not None
    return {'task':task,'student_name':student_name,'submitted':submitted,'assessed':assessed,
        'state':'Sudah dinilai' if assessed else 'Terkumpul' if submitted else 'Belum mengumpulkan',
        'score':submission.current_score if assessed else None,'comment':getattr(submission,'current_comment','') if submitted and submission.has_feedback else '',
        'version_id':submission.latest_version_id if submitted else None,'version':submission.current_version if submitted else None,
        'received_at':submission.received_at if submitted else None}


def enrollment_pairs(room,tasks):
    # One SQL join produces the bounded, paginated student × task rows, including missing submissions.
    return students(room).filter(class_group__teachingassignment__pk=room.pk,class_group__teachingassignment__task__in=tasks).annotate(
        task_id=F('class_group__teachingassignment__task__pk')).values('student__user_id','student__user__username',
        'student__user__first_name','student__user__last_name','task_id').order_by('student__user__username','task_id')
