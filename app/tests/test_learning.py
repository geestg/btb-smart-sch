from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied,ValidationError
from django.core.management import call_command
from django.db import close_old_connections,IntegrityError
from django.test import TestCase,TransactionTestCase,Client,override_settings
from django.utils import timezone
from modules.academics.models import TeachingAssignment,Subject,Semester,Enrollment
from modules.materials.models import Material
from modules.assignments.models import Task,Submission,SubmissionVersion,Feedback
from modules.learning.models import LearningPlan,Topic,TopicMaterial,TopicTask,PlanChange,ReviewGrant
from modules.learning.services import change,Conflict,SaveFailure
from tests import test_materials as fixtures


def setup_data(cls):
    fixtures.MaterialTests.setUpTestData.__func__(cls)
    cls.curriculum=get_user_model().objects.create(username='curriculum.synthetic')
    cls.curriculum.groups.add(Group.objects.get(name='curriculum'))
    cls.reviewer=ReviewGrant.objects.create(user=cls.curriculum,teaching_assignment=cls.assignment,granted_by=cls.teacher)
    cls.material=Material.objects.create(teaching_assignment=cls.assignment,title='Materi terkait',summary='Isi materi privat',week_number=1,status='published')
    cls.task=Task.objects.create(teaching_assignment=cls.assignment,title='Tugas terkait',instructions='Instruksi sumber',due_at=timezone.now()+timedelta(days=10),max_score=100,status='published')


class Flow:
    def data(self,**kw):
        plan=LearningPlan.objects.filter(teaching_assignment=self.assignment).first()
        return {'token':uuid4(),'revision':plan.revision if plan else None,'reason':'Pengujian sintetis','title':'Rencana sintetis',**kw}
    def plan(self):return change(self.teacher,self.assignment.pk,'create',self.data())
    def topic(self,**kw):
        data=dict(title='Topik sintetis',week_number=1,objectives='Tujuan terukur',activities='Aktivitas sintetis',materials=[self.material],tasks=[self.task]);data.update(kw)
        return change(self.teacher,self.assignment.pk,'topic',self.data(**data))
    def published(self):
        self.plan();self.topic();return change(self.teacher,self.assignment.pk,'publish',self.data())
    def url(self,suffix=''):return f'/lms/ruang/{self.assignment.pk}/'+suffix
    def sent(self,number=1,score=Decimal('80')):
        submission,_=Submission.objects.get_or_create(task=self.task,student=self.student)
        submission.current_version=number;submission.save()
        version=SubmissionVersion.objects.create(submission=submission,number=number,token=uuid4(),received_at=timezone.now(),text='ANSWER SECRET')
        if score is not None:Feedback.objects.create(version=version,number=1,score=score,comment='Umpan balik untuk saya',actor=self.teacher,reason='Uji')
        return version


@override_settings(ALLOWED_HOSTS=['testserver'])
class LearningTests(Flow,TestCase):
    @classmethod
    def setUpTestData(cls):setup_data(cls)
    def setUp(self):fixtures.MaterialTests.setUp(self)

    def test_teacher_plan_topics_publish_student_source_links(self):
        plan=self.published();self.client.force_login(self.student)
        response=self.client.get(self.url())
        self.assertContains(response,'Tujuan terukur');self.assertContains(response,f'/materi/{self.material.pk}/');self.assertContains(response,f'/tugas/{self.task.pk}/')
        self.assertContains(self.client.get(self.url('rekap/')),'0 dari 1 tugas')
        self.assertEqual(PlanChange.objects.count(),3)
        self.assertEqual(plan.status,'published')

    def test_draft_other_class_and_foreign_teacher_denied_all_routes(self):
        self.plan();self.topic()
        for user in [self.student,self.other_student,self.other_teacher]:
            self.client.force_login(user)
            for path in [self.url(),self.url('rekap/'),self.url('tindakan/title/'),self.url('riwayat/')]:
                self.assertEqual(self.client.get(path).status_code,404)
                self.assertIn(self.client.post(path,{}).status_code,[404,405])
        with self.assertRaises(PermissionDenied):change(self.other_teacher,self.assignment.pk,'title',self.data())

    def test_curriculum_review_only_with_grant_no_answers_private_notes_or_edit(self):
        self.published();version=self.sent()
        self.client.force_login(self.curriculum)
        response=self.client.get(self.url('rekap/'))
        self.assertContains(response,'80');self.assertNotContains(response,'ANSWER SECRET');self.assertNotContains(response,'Umpan balik untuk saya')
        self.assertNotContains(response,f'/tugas/jawaban/{version.pk}/')
        self.assertEqual(self.client.get(self.url('tindakan/title/')).status_code,403)
        self.assertEqual(self.client.post(self.url('tindakan/draft/'),self.data()).status_code,403)
        self.assertEqual(self.client.get(f'/tugas/jawaban/{version.pk}/').status_code,403)
        self.assertEqual(self.client.get('/bk/laporan/').status_code,403)
        ReviewGrant.objects.filter(pk=self.reviewer.pk).update(is_active=False)
        self.assertEqual(self.client.get(self.url()).status_code,404)
        self.assertNotContains(self.client.get('/lms/'),'Rencana sintetis')

    def test_reject_foreign_class_subject_semester_and_teacher_links(self):
        self.plan()
        other_subject=Subject.objects.create(code='OTHER',name='Lain')
        other_semester=Semester.objects.create(academic_year=self.year,name='Semester lain',starts_on=self.semester.starts_on,ends_on=self.semester.ends_on)
        for assignment in [self.extra_assignment,self.other_assignment,TeachingAssignment.objects.create(teacher=self.teacher,class_group=self.class_a,subject=other_subject,semester=self.semester),
            TeachingAssignment.objects.create(teacher=self.teacher,class_group=self.class_a,subject=self.subject,semester=other_semester),
            TeachingAssignment.objects.create(teacher=self.other_teacher,class_group=self.class_a,subject=self.subject,semester=self.semester)]:
            material=Material.objects.create(teaching_assignment=assignment,title='Rahasia lain',summary='X',week_number=1,status='published')
            with self.assertRaises(ValidationError):self.topic(materials=[material])
            task=Task.objects.create(teaching_assignment=assignment,title='Tugas asing',instructions='Tidak sesuai ruang',due_at=timezone.now()+timedelta(days=1),max_score=10,status='published')
            with self.assertRaises(ValidationError):self.topic(tasks=[task])
        self.assertFalse(Topic.objects.exists())

    def test_link_form_forgery_rejected_and_no_uploads(self):
        self.plan();self.client.force_login(self.teacher)
        foreign=Material.objects.create(teaching_assignment=self.other_assignment,title='Asing',summary='X',week_number=1)
        payload={**self.data(),'title':'Uji','week_number':1,'objectives':'Tujuan','activities':'Aktivitas','materials':[foreign.pk],'tasks':[self.task.pk]}
        self.assertContains(self.client.post(self.url('tindakan/topic/'),payload),'Perubahan belum tersimpan')
        self.assertFalse(Topic.objects.exists())

    def test_publish_requires_topics_and_published_sources(self):
        self.plan()
        with self.assertRaises(ValidationError):change(self.teacher,self.assignment.pk,'publish',self.data())
        self.topic();Material.objects.filter(pk=self.material.pk).update(status='draft')
        with self.assertRaises(ValidationError):change(self.teacher,self.assignment.pk,'publish',self.data())
        self.assertEqual(LearningPlan.objects.get().status,'draft')

    def test_withdrawn_material_not_restored_by_lms_and_origin_rechecks(self):
        self.published();self.client.force_login(self.student)
        for status in ['draft','archived']:
            Material.objects.filter(pk=self.material.pk).update(status=status)
            response=self.client.get(self.url());self.assertNotContains(response,f'/materi/{self.material.pk}/');self.assertContains(response,'Belum ada Materi yang dapat diakses.',count=1)
            self.assertEqual(self.client.get(f'/materi/{self.material.pk}/').status_code,404)

    def test_revision_latest_feedback_correction_live_no_double_count(self):
        self.published()
        change(self.teacher,self.assignment.pk,'draft',self.data());self.topic();change(self.teacher,self.assignment.pk,'publish',self.data())
        version=self.sent();self.client.force_login(self.student)
        response=self.client.get(self.url('rekap/'));self.assertContains(response,'1 dari 1 tugas');self.assertContains(response,'80,00')
        Feedback.objects.create(version=version,number=2,score=85,comment='Koreksi terbaru',actor=self.teacher,reason='Koreksi')
        self.assertContains(self.client.get(self.url('rekap/')),'85,00')
        self.sent(number=2,score=None)
        response=self.client.get(self.url('rekap/'));self.assertContains(response,'1 dari 1 tugas');self.assertContains(response,'Terkumpul');self.assertNotContains(response,'Koreksi terbaru');self.assertNotContains(response,'85,00')

    def test_comment_without_score_not_claimed_assessed_and_draft_not_collected(self):
        self.published();Submission.objects.create(task=self.task,student=self.student,draft_text='DRAFT SECRET')
        self.client.force_login(self.student);self.assertContains(self.client.get(self.url('rekap/')),'0 dari 1 tugas')
        v=self.sent(score=None);Feedback.objects.create(version=v,number=1,comment='Komentar saja',actor=self.teacher,reason='Uji')
        response=self.client.get(self.url('rekap/'));self.assertContains(response,'Komentar saja');self.assertNotContains(response,'Sudah dinilai');self.assertNotContains(response,'DRAFT SECRET')

    def test_draft_task_excluded_archive_retained_and_empty_no_ratio(self):
        self.published();self.client.force_login(self.student)
        Task.objects.filter(pk=self.task.pk).update(status='draft')
        response=self.client.get(self.url('rekap/'));self.assertContains(response,'Belum ada Tugas untuk dihitung');self.assertNotContains(response,'0 dari 0')
        self.assertNotContains(self.client.get(self.url()),f'/tugas/{self.task.pk}/')
        Task.objects.filter(pk=self.task.pk).update(status='archived');self.sent()
        response=self.client.get(self.url('rekap/'));self.assertContains(response,'1 dari 1 tugas');self.assertContains(response,'Arsip · tetap dihitung')

    def test_platform_admin_cannot_manage_review_mandates(self):
        admin=get_user_model().objects.create(username='platform.synthetic',is_staff=True);admin.groups.add(Group.objects.get(name='platform_admin'))
        self.client.force_login(admin)
        self.assertEqual(self.client.get('/kelola/learning/reviewgrant/').status_code,403)
        self.assertEqual(self.client.post('/kelola/learning/reviewgrant/add/',{}).status_code,403)

    def test_reorder_retry_stale_form_and_published_lock(self):
        self.plan();self.topic();self.topic()
        first,second=list(Topic.objects.all());data=self.data()
        change(self.teacher,self.assignment.pk,'up',data,second.pk);change(self.teacher,self.assignment.pk,'up',data,second.pk)
        self.assertEqual(list(Topic.objects.values_list('pk',flat=True)),[second.pk,first.pk])
        with self.assertRaises(Conflict):change(self.teacher,self.assignment.pk,'title',data)
        change(self.teacher,self.assignment.pk,'publish',self.data())
        with self.assertRaises(Conflict):self.topic()

    def test_rollback_on_audit_failure(self):
        self.plan();before=LearningPlan.objects.get().revision
        with patch.object(PlanChange.objects,'create',side_effect=IntegrityError('Audit failed')):
            with self.assertRaises(SaveFailure):self.topic()
        self.assertFalse(Topic.objects.exists());self.assertEqual(LearningPlan.objects.get().revision,before)

    def test_coverage_filters_pagination_and_scoped_report(self):
        self.published();self.client.force_login(self.curriculum)
        self.assertNotContains(self.client.get('/lms/?coverage=missing'),'Rencana sintetis')
        response=self.client.get('/lms/',{'class_group':self.class_b.pk,'page':999})
        self.assertNotContains(response,'Rencana sintetis')
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(self.url('rekap/')),'0 dari 1 pengumpulan')
        for i in range(27):
            user=get_user_model().objects.create(username=f'student.extra.{i}');user.groups.add(Group.objects.get(name='student'))
            from modules.academics.models import StudentProfile
            Enrollment.objects.create(student=StudentProfile.objects.create(user=user),class_group=self.class_a)
        response=self.client.get(self.url('rekap/'));self.assertEqual(len(response.context['rows']),25)
        self.assertEqual(len(self.client.get(self.url('rekap/?page=2')).context['rows']),3)
        self.assertFalse(any(row['student_name']==self.other_student.username for row in response.context['rows']))

    def test_revoked_enrollment_role_and_assignment_close_rooms(self):
        self.published();self.client.force_login(self.student)
        Enrollment.objects.filter(student__user=self.student).update(is_active=False)
        self.assertEqual(self.client.get(self.url()).status_code,404)
        self.client.force_login(self.teacher);TeachingAssignment.objects.filter(pk=self.assignment.pk).update(is_active=False)
        self.assertEqual(self.client.get(self.url()).status_code,404)

    def test_csrf_readonly_and_unauthorized_admin_guardian(self):
        self.published()
        secure=Client(enforce_csrf_checks=True);secure.force_login(self.teacher)
        self.assertEqual(secure.post(self.url('tindakan/draft/'),self.data()).status_code,403)
        for user in [self.guardian]:
            self.client.force_login(user);self.assertEqual(self.client.get('/lms/').status_code,403)
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(self.url('rekap/'),{}).status_code,405)
        self.assertContains(self.client.get(self.url('rekap/')),'Hasil ujian belum tersedia')

    def test_compact_rooms_actions_filters_and_manual_topic_order(self):
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get('/lms/'),self.url('tindakan/create/'))
        self.client.force_login(self.curriculum)
        response=self.client.get('/lms/?coverage=missing')
        self.assertNotContains(response,self.url('tindakan/create/'))
        self.assertTrue(response.context['more_filters_open'])
        self.assertContains(response,'Belum terbit')
        self.plan();self.topic(title='Pertama',week_number=1);self.topic(title='Kedua',week_number=2)
        second=Topic.objects.order_by('-position').first()
        change(self.teacher,self.assignment.pk,'up',self.data(),second.pk)
        change(self.teacher,self.assignment.pk,'publish',self.data())
        Material.objects.filter(pk=self.material.pk).update(status='archived')
        self.client.force_login(self.student);response=self.client.get(self.url())
        self.assertEqual([t.week_number for t in response.context['page_obj']],[2,1])
        self.assertContains(response,'0 Materi · 1 Tugas tersedia',count=2)
        self.assertNotContains(response,'Posisi ')
        self.assertNotContains(response,f'/materi/{self.material.pk}/')
        self.assertContains(response,f'/tugas/{self.task.pk}/')
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(self.url('tindakan/draft/')),'siswa tidak dapat membuka rencana ini')

    def test_history_resolves_only_authorized_titles_without_changing_snapshot(self):
        self.published();self.client.force_login(self.teacher)
        item=PlanChange.objects.order_by('-number').first()
        original=item.snapshot
        Material.objects.filter(pk=self.material.pk).update(title='Judul materi terkini')
        response=self.client.get(self.url('riwayat/'))
        self.assertContains(response,'Judul materi terkini')
        self.assertContains(response,'Tugas terkait')
        item.refresh_from_db();self.assertEqual(item.snapshot,original)
        foreign=Material.objects.create(teaching_assignment=self.other_assignment,title='FOREIGN SECRET TITLE',summary='Private',week_number=1)
        snapshot={**item.snapshot,'topics':[{**item.snapshot['topics'][0],'materials':[foreign.pk]}]}
        PlanChange.objects.filter(pk=item.pk).update(snapshot=snapshot)
        response=self.client.get(self.url('riwayat/'))
        self.assertNotContains(response,'FOREIGN SECRET TITLE')
        self.assertContains(response,f'Materi #{foreign.pk} · tidak tersedia untuk akun ini')
        self.client.force_login(self.curriculum)
        self.assertEqual(self.client.get(self.url('riwayat/')).status_code,403)

    def test_student_filters_only_when_choices_differ_and_tasks_use_own_status(self):
        self.published();self.sent();self.client.force_login(self.student)
        response=self.client.get('/lms/')
        self.assertContains(response,'Ruang belajar saya');self.assertContains(response,'Buka pembelajaran')
        self.assertEqual(response.context['primary_filters'],[])
        self.assertNotContains(response,'<select')
        response=self.client.get(self.url())
        self.assertContains(response,'Sudah dinilai')
        self.assertContains(response,'Rekap saya')
        self.assertNotContains(response,'class="when-open"')
        LearningPlan.objects.create(teaching_assignment=self.other_assignment,title='Rencana lain',status='published')
        fields=self.client.get('/lms/').context['primary_filters']
        self.assertEqual([f.name for f in fields],['subject'])

    def test_multiple_roles_keep_workspaces_and_private_report_separate(self):
        self.published();self.sent()
        self.student.groups.add(Group.objects.get(name='teacher'),Group.objects.get(name='curriculum'))
        own=TeachingAssignment.objects.create(teacher=self.student,class_group=self.class_b,subject=self.subject,semester=self.semester)
        grant=ReviewGrant.objects.create(user=self.student,teaching_assignment=self.assignment,granted_by=self.teacher)
        self.client.force_login(self.student)
        for mode,expected in [('student',self.assignment.pk),('teacher',own.pk),('curriculum',self.assignment.pk)]:
            response=self.client.get('/lms/',{'mode':mode})
            self.assertEqual([r.pk for r in response.context['page_obj']],[expected])
            self.assertContains(response,'Pilih peran pembelajaran')
        response=self.client.get(self.url('rekap/?mode=student'))
        self.assertFalse(response.context['staff']);self.assertContains(response,'Umpan balik untuk saya')
        response=self.client.get(self.url('?mode=curriculum'))
        self.assertFalse(response.context['manager']);self.assertNotContains(response,f'/tugas/{self.task.pk}/')
        self.assertEqual(self.client.post(self.url('tindakan/title/?mode=curriculum'),{}).status_code,403)
        self.assertEqual(self.client.get('/lms/?mode=operator').status_code,403)
        grant.is_active=False;grant.save()
        self.assertEqual(self.client.get(self.url('?mode=curriculum')).status_code,404)
        self.assertEqual(self.client.get(self.url('?mode=student')).status_code,200)


class LearningConcurrency(Flow,TransactionTestCase):
    def setUp(self):setup_data(self);fixtures.MaterialTests.setUp(self)
    def test_two_creation_requests_same_assignment_one_plan(self):
        barrier=Barrier(2)
        def work(_):
            close_old_connections()
            try:
                data=self.data();barrier.wait(timeout=10)
                try:return change(self.teacher,self.assignment.pk,'create',data).pk
                except Conflict:return 'conflict'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(work,range(2)))
        self.assertEqual(results.count('conflict'),1);self.assertEqual(LearningPlan.objects.count(),1);self.assertEqual(PlanChange.objects.count(),1)
