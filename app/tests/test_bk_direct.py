from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.admin.models import LogEntry
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction, IntegrityError, connection, close_old_connections
from django.db.migrations.executor import MigrationExecutor
from django.forms import modelform_factory
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from modules.accounts.models import GuardianLink, GuardianLinkEvent
from modules.accounts.demo import reconcile_bk_accounts
from modules.counseling import family, correspondence as letters
from modules.counseling.forms import GuardianLinkForm
from modules.counseling.models import Mandate, LetterDelivery, LetterVersion
from tests.test_bk_family import Flow, setup_family
from tests import test_materials as fixtures


@override_settings(ALLOWED_HOSTS=['testserver'],ENABLE_DEMO_DATA=True)
class DirectParentTests(Flow,TestCase):
    @classmethod
    def setUpTestData(cls): setup_family(cls)
    def setUp(self): fixtures.MaterialTests.setUp(self)

    def test_home_direct_score_inbox_without_child_selection_or_mandate_card(self):
        self.client.force_login(self.mother)
        self.assertContains(self.client.get('/bk/'),'Hubungi petugas BK untuk menghubungkan akun Anda dengan siswa.')
        self.link();self.verified()
        response=self.client.get('/bk/')
        for text in ['Skor anak','Kotak masuk BK',str(self.student.student_profile),self.class_a.name,'40 poin']:
            self.assertContains(response,text)
        for text in ['Pilih anak','Anak terhubung','Pilihan anak','Pendampingan sesuai mandat','Wali pengganti','RAHASIA INTERNAL']:
            self.assertNotContains(response,text)
        self.assertRedirects(self.client.get('/bk/anak/'),'/bk/')
        self.assertEqual(self.client.get(f'/bk/anak/{self.other_student.student_profile.pk}/').status_code,404)
        self.assertContains(self.client.get('/portal/'),'Orang Tua')

    def test_model_form_and_database_reject_both_second_relations(self):
        self.link()
        kwargs=dict(verified_by=self.bk,verified_at=timezone.now(),relationship='parent')
        for guardian,student in [(self.mother,self.other_student.student_profile),(self.guardian,self.student.student_profile)]:
            with self.assertRaises(IntegrityError):
                with transaction.atomic(): GuardianLink.objects.bulk_create([GuardianLink(guardian=guardian,student=student,**kwargs)])
            form=modelform_factory(GuardianLink,fields=['guardian','student','relationship','is_active','verified_by','verified_at'])(data={
                'guardian':guardian.pk,'student':student.pk,'relationship':'parent','is_active':True,'verified_by':self.bk.pk,'verified_at':timezone.now()})
            self.assertFalse(form.is_valid())
        other=GuardianLink.objects.create(guardian=self.guardian,student=self.other_student.student_profile,**kwargs)
        for changes in [{'guardian_id':self.mother.pk},{'student_id':self.student.student_profile.pk}]:
            with self.assertRaises(IntegrityError):
                with transaction.atomic(): GuardianLink.objects.filter(pk=other.pk).update(**changes)

    def test_form_has_no_recipient_selection_flags_and_server_rejects_second_relation(self):
        self.link()
        Mandate.objects.create(user=self.bk,capability='guardians',class_group=self.class_b,granted_by=self.root)
        form=GuardianLinkForm(user=self.bk)
        self.assertFalse({'is_primary','is_fallback','relationship'}&form.fields.keys())
        self.client.force_login(self.bk)
        response=self.client.post('/bk/relasi-wali/baru/',{'token':uuid4(),'student':self.other_student.student_profile.pk,'guardian':self.mother.pk,
            'verification_reference':'DEMO checked','reason':'DEMO attempted duplicate','is_fallback':'on'})
        self.assertContains(response,'sudah memiliki relasi aktif terverifikasi')
        self.assertEqual(GuardianLink.objects.filter(is_active=True).count(),1)

    def test_parent_a_cannot_read_real_published_score_or_letter_of_b(self):
        from modules.counseling.models import ViolationRule, GuardianPublication
        from modules.counseling.services import save_report, act
        from tests.test_counseling import report_data, action_data
        for cap in ['report','verify','publish','letters','sign_letter','guardians']:
            Mandate.objects.create(user=self.bk,capability=cap,class_group=self.class_b,granted_by=self.root)
        self.link();student_b=self.other_student.student_profile
        self.link(self.guardian,student=student_b)
        case=save_report(self.bk,report_data(self,student=student_b,rule=ViolationRule.objects.get(code='C-01')))
        act(self.bk,case.pk,'submit',action_data(case));case=act(self.bk,case.pk,'verify',action_data(case))
        family.publish_guardian(self.bk,case.pk,action_data(case,summary='APPROVED ONLY FOR PARENT B',follow_up='B follow-up',decision_summary=''))
        letter=LetterVersion.objects.get(stage__student=student_b)
        letter=letters.save_letter(self.bk,letter.pk,self.data(letter),authorize=True)
        delivery=letter.delivery
        self.client.force_login(self.mother)
        self.assertNotContains(self.client.get('/bk/'),'APPROVED ONLY FOR PARENT B')
        pub=GuardianPublication.objects.get(incident=case)
        for url in [f'/bk/anak/{student_b.pk}/catatan/{pub.pk}/',f'/bk/kotak-masuk/{delivery.pk}/',f'/bk/kotak-masuk/{delivery.pk}/pdf/']:
            self.assertEqual(self.client.get(url).status_code,404,url)
        self.client.force_login(self.guardian)
        self.assertContains(self.client.get('/bk/'),'APPROVED ONLY FOR PARENT B',html=False)
        self.assertEqual(self.client.get(f'/bk/kotak-masuk/{delivery.pk}/pdf/').status_code,200)

    def test_rename_preserves_password_delivery_and_old_actor_history(self):
        self.link();letter=self.call();letter=letters.save_letter(self.bk,letter.pk,self.data(letter),authorize=True)
        parent_id=self.mother.pk;password=self.mother.password;delivery=letter.delivery
        self.mother.username='demo.ibu';self.mother.save(update_fields=['username'])
        old=get_user_model().objects.create(username='demo.bk.penyetuju',is_demo=True)
        LetterVersion.objects.filter(pk=letter.pk).update(authorized_by=old)
        for name in ['demo.wali','demo.wali.lain']:get_user_model().objects.create(username=name,is_demo=True)
        parent=reconcile_bk_accounts();reconcile_bk_accounts()
        self.assertEqual(parent.pk,parent_id);self.assertEqual(parent.password,password)
        self.assertEqual(letters.guardian_letter(parent,delivery.pk).guardian_id,parent_id)
        letter.refresh_from_db();self.assertEqual(letter.authorized_by_id,old.pk)
        self.assertFalse(get_user_model().objects.filter(username__in=['demo.bk.penyetuju','demo.wali','demo.wali.lain'],is_active=True).exists())
        self.assertEqual(LogEntry.objects.filter(object_id=str(parent_id),change_message__contains='demo.ibu menjadi').count(),1)
        self.client.force_login(old)
        self.assertEqual(self.client.get('/bk/surat/').status_code,302)
        call_command('seed_demo',account='demo.orangtua',stdout=StringIO())
        self.assertFalse(get_user_model().objects.filter(username='demo.ibu').exists())
        parent.refresh_from_db();self.assertEqual(parent.password,password)
        self.assertFalse(get_user_model().objects.get(pk=old.pk).is_active)

    def test_both_names_with_history_require_manual_resolution_no_merge(self):
        self.link();old=get_user_model().objects.create(username='demo.ibu',is_demo=True)
        old.groups.add(Group.objects.get(name='guardian'))
        GuardianLink.objects.create(guardian=old,student=self.other_student.student_profile,verified_by=self.bk,verified_at=timezone.now())
        with self.assertRaises(CommandError):reconcile_bk_accounts()
        self.assertEqual(GuardianLink.objects.get(guardian=old).student_id,self.other_student.student_profile.pk)
        self.assertEqual(family.linked_student(self.mother),self.student.student_profile)
        self.assertTrue(get_user_model().objects.get(pk=old.pk).is_active)



class DirectParentConcurrency(Flow,TransactionTestCase):
    def setUp(self):
        setup_family(self);fixtures.MaterialTests.setUp(self)
        Mandate.objects.create(user=self.bk,capability='guardians',class_group=self.class_b,granted_by=self.root)

    def race(self,pairs):
        barrier=Barrier(2)
        def work(pair):
            close_old_connections()
            try:
                guardian,student=pair;barrier.wait(timeout=10)
                try:
                    family.save_link(self.bk,dict(guardian=guardian,student=student,relationship='parent',token=uuid4(),verification_reference='Concurrent synthetic verification',reason='DEMO concurrent'))
                    return 'saved'
                except ValidationError:return 'rejected'
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:return sorted(pool.map(work,pairs))

    def test_same_parent_two_students_serialized(self):
        self.assertEqual(self.race([(self.mother,self.student.student_profile),(self.mother,self.other_student.student_profile)]),['rejected','saved'])
        self.assertEqual(GuardianLink.objects.filter(is_active=True).count(),1)

    def test_same_student_two_parents_serialized(self):
        self.assertEqual(self.race([(self.mother,self.student.student_profile),(self.guardian,self.student.student_profile)]),['rejected','saved'])
        self.assertEqual(GuardianLink.objects.filter(is_active=True).count(),1)

    def test_legacy_duplicate_migration_quarantines_and_audits_without_deletion(self):
        target=('accounts','0003_remove_guardianlink_guardian_active_pair_unique_and_more')
        executor=MigrationExecutor(connection);executor.migrate([('accounts','0002_guardianlink_guardianlinkevent_and_more')])
        historical=executor.loader.project_state([('accounts','0002_guardianlink_guardianlinkevent_and_more')]).apps
        Link=historical.get_model('accounts','GuardianLink')
        try:
            for guardian,student in [(self.mother,self.student.student_profile),(self.mother,self.other_student.student_profile),(self.guardian,self.other_student.student_profile)]:
                Link.objects.create(guardian_id=guardian.pk,student_id=student.pk,verified_by_id=self.bk.pk,verified_at=timezone.now())
            executor=MigrationExecutor(connection);executor.migrate([target])
            self.assertEqual(GuardianLink.objects.count(),3)
            self.assertFalse(GuardianLink.objects.filter(is_active=True).exists())
            self.assertEqual(GuardianLinkEvent.objects.filter(kind='conflict',actor__isnull=True).count(),3)
            self.assertFalse(family.children(self.mother).exists())
            with self.assertRaises(IntegrityError):
                with transaction.atomic():GuardianLink.objects.filter(pk=GuardianLink.objects.first().pk).update(is_active=True)
        finally:MigrationExecutor(connection).migrate([target])

    def test_legacy_demo_migration_keeps_a_episode_and_ends_b_and_replacement(self):
        User=get_user_model()
        User.objects.filter(pk=self.student.pk).update(username='demo.siswa.a',is_demo=True)
        User.objects.filter(pk=self.other_student.pk).update(username='demo.siswa.b',is_demo=True)
        User.objects.filter(pk=self.mother.pk).update(username='demo.ibu')
        User.objects.filter(pk=self.guardian.pk).update(username='demo.wali',is_demo=True)
        target=('accounts','0003_remove_guardianlink_guardian_active_pair_unique_and_more')
        executor=MigrationExecutor(connection);executor.migrate([('accounts','0002_guardianlink_guardianlinkevent_and_more')])
        Link=executor.loader.project_state([('accounts','0002_guardianlink_guardianlinkevent_and_more')]).apps.get_model('accounts','GuardianLink')
        try:
            kept=Link.objects.create(guardian_id=self.mother.pk,student_id=self.student.student_profile.pk,verified_by_id=self.bk.pk,verified_at=timezone.now())
            Link.objects.create(guardian_id=self.mother.pk,student_id=self.other_student.student_profile.pk,verified_by_id=self.bk.pk,verified_at=timezone.now())
            Link.objects.create(guardian_id=self.guardian.pk,student_id=self.student.student_profile.pk,verified_by_id=self.bk.pk,verified_at=timezone.now())
            MigrationExecutor(connection).migrate([target])
            self.assertEqual(list(GuardianLink.objects.filter(is_active=True).values_list('pk',flat=True)),[kept.pk])
            self.assertEqual(GuardianLinkEvent.objects.filter(kind='revoke',actor=self.bk).count(),2)
            parent=reconcile_bk_accounts()
            self.assertEqual(parent.pk,self.mother.pk)
            self.assertEqual(parent.username,'demo.orangtua')
            self.assertEqual(family.linked_student(parent).pk,self.student.student_profile.pk)
        finally:MigrationExecutor(connection).migrate([target])
