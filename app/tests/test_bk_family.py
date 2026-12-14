from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from pypdf import PdfReader
from modules.accounts.models import GuardianLink, GuardianLinkEvent
from modules.counseling import family, correspondence as letters
from modules.counseling.models import Mandate, ViolationRule, GuardianPublication, LetterVersion, LetterStage, LetterDelivery, LetterEvent, FollowUpReview
from modules.counseling.services import save_report, act, Conflict, total_points
from modules.materials.models import Attachment
from tests.test_counseling import setup_data, report_data, action_data
from tests import test_materials as fixtures


def setup_family(cls):
    setup_data(cls)
    cls.bk.username='demo.bk';cls.bk.is_demo=True;cls.bk.save(update_fields=['username','is_demo'])
    cls.mother=get_user_model().objects.create(username='demo.orangtua',is_demo=True)
    cls.mother.groups.add(Group.objects.get(name='guardian'))
    for cap in ['guardians','letters','decide','publish','sign_letter']:
        Mandate.objects.create(user=cls.bk,capability=cap,class_group=cls.class_a,granted_by=cls.root)
    cls.publisher=cls.bk


class Flow:
    def link(self,user=None,**kw):
        data=dict(student=self.student.student_profile,guardian=user or self.mother,relationship='parent',
            verification_reference='DEMO verified relationship',reason='Synthetic verification',token=uuid4())
        data.update(kw)
        return family.save_link(self.bk,data)

    def verified(self,code='C-01',publish=True):
        case=save_report(self.teacher,report_data(self,rule=ViolationRule.objects.get(code=code)))
        act(self.teacher,case.pk,'submit',action_data(case))
        case=act(self.bk,case.pk,'verify',action_data(case))
        if publish:
            family.publish_guardian(self.publisher,case.pk,action_data(case,summary='APPROVED FAMILY SUMMARY',follow_up='Family follow-up',decision_summary=''))
            case.refresh_from_db()
        return case

    def call(self):
        self.verified('C-01'); self.verified('C-30'); self.verified('C-30')
        return LetterVersion.objects.get(stage__kind='call50')

    def data(self,letter,**kw):
        letter.refresh_from_db()
        return dict(token=uuid4(),revision=letter.revision,basis_fingerprint=letters.approval_basis(letter.stage.student)[2],
            number='CONTOH-'+uuid4().hex,letter_date=timezone.localdate(),subject='Undangan CONTOH',basis_text='Catatan terverifikasi; aturan sumber 2026',
            body='Kami mengundang Bapak/Ibu <uji> & wali.',agenda='Pembinaan sintetis',scheduled_at=timezone.now()+timedelta(days=2),
            place='Ruang DEMO',signer_name='Pejabat Sintetis',signer_position='Jabatan DEMO',reason='Pengesahan uji sintetis',**kw)


@override_settings(ALLOWED_HOSTS=['testserver'])
class FamilyTests(Flow,TestCase):
    @classmethod
    def setUpTestData(cls): setup_family(cls)
    def setUp(self): fixtures.MaterialTests.setUp(self)

    def test_one_direct_parent_per_student_and_one_student_per_parent(self):
        self.assertIsNone(family.destination(self.student.student_profile))
        parent=self.link()
        self.assertEqual(family.destination(parent.student),parent)
        with self.assertRaises(ValidationError): self.link(self.guardian)
        Mandate.objects.create(user=self.bk,capability='guardians',class_group=self.class_b,granted_by=self.root)
        with self.assertRaises(ValidationError): self.link(student=self.other_student.student_profile)
        self.assertEqual(family.children(self.mother).count(),1)
        self.assertEqual(GuardianLinkEvent.objects.count(),1)
        self.mother.is_active=False; self.mother.save()
        self.assertIsNone(family.destination(parent.student))
        self.assertFalse(family.children(self.mother).exists())

    def test_family_publication_separate_scope_and_revocation(self):
        link=self.link(); case=self.verified()
        pub=GuardianPublication.objects.get(incident=case)
        self.client.force_login(self.mother)
        response=self.client.get(f'/bk/anak/{link.student_id}/catatan/{pub.pk}/')
        self.assertContains(response,'APPROVED FAMILY SUMMARY')
        self.assertNotContains(response,'RAHASIA INTERNAL')
        self.assertEqual(self.client.get(f'/bk/anak/{self.other_student.student_profile.pk}/').status_code,404)
        for url in [f'/bk/laporan/{case.pk}/',f'/bk/laporan/{case.pk}/audit/',f'/bk/laporan/{case.pk}/bukti/{case.current_content_id}/',f'/bk/siswa/{link.student_id}/konseling/']:
            self.assertEqual(self.client.get(url).status_code,404)
        self.assertIsNone(case.current_publication_id)
        family.revoke_link(self.bk,link.pk,{'token':uuid4(),'reason':'DEMO revoked'})
        link.refresh_from_db(); revoked_at=link.revoked_at
        family.revoke_link(self.bk,link.pk,{'token':uuid4(),'reason':'DEMO repeated revoke'})
        link.refresh_from_db(); self.assertEqual(link.revoked_at,revoked_at)
        self.assertEqual(self.client.get(f'/bk/anak/{link.student_id}/').status_code,404)
        self.assertEqual(self.client.get('/bk/tata-tertib/').status_code,403)
        self.link()
        self.assertEqual(self.client.get('/bk/tata-tertib/').status_code,200)

    def test_full_authorize_pdf_read_and_retry_one_notice(self):
        self.link(); letter=self.call(); data=self.data(letter)
        saved=letters.save_letter(self.publisher,letter.pk,data,authorize=True)
        self.assertEqual(saved.delivery_state,'sent',saved.processing_note)
        self.assertEqual(LetterDelivery.objects.count(),1)
        letters.save_letter(self.publisher,letter.pk,data,authorize=True)
        letters.process_letter(self.bk,letter.pk)
        self.assertEqual(LetterDelivery.objects.count(),1)
        self.assertEqual(Attachment.objects.count(),1)
        with saved.attachment.file.open('rb') as f: pdf=PdfReader(BytesIO(f.read()))
        self.assertAlmostEqual(float(pdf.pages[0].mediabox.width),595.276,places=2)
        text=''.join(p.extract_text() for p in pdf.pages)
        self.assertIn('CONTOH',text); self.assertIn('<uji> & wali',text); self.assertIn(data['number'],text)
        delivery=LetterDelivery.objects.get()
        self.client.force_login(self.mother)
        self.assertEqual(self.client.get(f'/bk/kotak-masuk/{delivery.pk}/baca/').status_code,405)
        self.assertIsNone(LetterDelivery.objects.get().read_at)
        self.assertEqual(self.client.post(f'/bk/kotak-masuk/{delivery.pk}/baca/').status_code,302)
        read=LetterDelivery.objects.get().read_at
        letters.mark_read(self.mother,delivery.pk)
        self.assertEqual(LetterDelivery.objects.get().read_at,read)
        self.assertEqual(self.client.get(f'/bk/kotak-masuk/{delivery.pk}/pdf/').status_code,200)
        self.client.force_login(self.guardian)
        self.assertEqual(self.client.get(f'/bk/kotak-masuk/{delivery.pk}/pdf/').status_code,404)
        # Even inconsistent legacy/imported FK data must not expose a letter for another student.
        GuardianLink.objects.filter(pk=saved.recipient_link_id).update(student=self.other_student.student_profile)
        self.client.force_login(self.mother)
        self.assertEqual(self.client.get(f'/bk/kotak-masuk/{delivery.pk}/pdf/').status_code,404)

    def test_failed_pdf_and_storage_rollback_recover_same_number(self):
        self.link(); letter=self.call(); data=self.data(letter)
        with patch('modules.counseling.letter_pdf.render_letter',side_effect=OSError('test')):
            saved=letters.save_letter(self.publisher,letter.pk,data,authorize=True)
        self.assertEqual(saved.status,'authorized'); self.assertEqual(saved.delivery_state,'failed')
        self.assertEqual(saved.number,data['number']); self.assertEqual(LetterDelivery.objects.count(),0)
        with patch.object(LetterDelivery.objects,'get_or_create',side_effect=RuntimeError('db rollback')):
            saved=letters.process_letter(self.bk,letter.pk)
        self.assertEqual(saved.delivery_state,'failed'); self.assertEqual(Attachment.objects.count(),0)
        saved=letters.process_letter(self.bk,letter.pk)
        self.assertEqual(saved.delivery_state,'sent',saved.processing_note)
        self.assertEqual(saved.number,data['number']); self.assertEqual(LetterDelivery.objects.count(),1)

    def test_pending_recipient_then_verified_direct_parent(self):
        letter=self.call(); saved=letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True)
        self.assertEqual(saved.delivery_state,'pending'); self.assertEqual(LetterDelivery.objects.count(),0)
        self.link(self.guardian)
        saved=letters.process_letter(self.bk,letter.pk)
        self.assertEqual(saved.delivery.guardian,self.guardian)
        self.assertEqual(saved.delivery_state,'sent')

    def test_pending_delivery_resumes_automatically_after_relationship_commit(self):
        letter=self.call();saved=letters.save_letter(self.bk,letter.pk,self.data(letter),authorize=True)
        self.assertEqual(saved.delivery_state,'pending')
        with self.captureOnCommitCallbacks(execute=True): self.link()
        saved.refresh_from_db()
        self.assertEqual(saved.delivery_state,'sent',saved.processing_note)
        self.assertEqual(saved.delivery.guardian,self.mother)
        letters.resume_pending(saved.stage.student_id)
        self.assertEqual(LetterDelivery.objects.count(),1)

    def test_revoke_old_episode_does_not_reopen_letter(self):
        link=self.link(); letter=self.call()
        saved=letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True); delivery=saved.delivery
        family.revoke_link(self.bk,link.pk,{'token':uuid4(),'reason':'DEMO revoked'})
        self.link()
        with self.assertRaises(LetterDelivery.DoesNotExist): letters.guardian_letter(self.mother,delivery.pk)

    def test_withdraw_reissue_history_and_number_preserved(self):
        self.link(); letter=self.call(); saved=letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True)
        old_number=saved.number; old_delivery=saved.delivery.pk; old_attachment=saved.attachment_id
        data=action_data(saved)
        new=letters.withdraw_letter(self.publisher,saved.pk,data,reissue=True)
        self.assertEqual(new.version,2); self.assertEqual(new.number,'')
        self.assertEqual(letters.withdraw_letter(self.publisher,saved.pk,data,reissue=True).pk,new.pk)
        saved.refresh_from_db(); self.assertEqual(saved.number,old_number); self.assertEqual(saved.attachment_id,old_attachment)
        with self.assertRaises(LetterDelivery.DoesNotExist): letters.guardian_letter(self.mother,old_delivery)
        new=letters.save_letter(self.publisher,new.pk,self.data(new),authorize=True)
        self.assertEqual(new.delivery_state,'sent'); self.assertEqual(LetterDelivery.objects.count(),2)

    def test_correction_withdraws_family_summary_and_dependent_letter(self):
        self.link(); letter=self.call(); saved=letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True)
        case=letter.stage.student.bk_incidents.filter(status='verified').first()
        oldpub=GuardianPublication.objects.get(incident=case)
        save_report(self.bk,report_data(self,revision=case.revision,reason='Koreksi sintetis',rule=case.current_content.rule),case.pk,correction=True)
        oldpub.refresh_from_db(); saved.refresh_from_db()
        self.assertIsNotNone(oldpub.withdrawn_at); self.assertEqual(saved.status,'withdrawn')
        with self.assertRaises(LetterDelivery.DoesNotExist): letters.guardian_letter(self.mother,saved.delivery.pk)
        self.client.force_login(self.mother)
        self.assertEqual(self.client.get(f'/bk/anak/{case.student_id}/catatan/{oldpub.pk}/').status_code,404)

    def test_approval_requires_all_curated_basis_and_current_form(self):
        self.link(); self.verified('C-01',publish=False); self.verified('C-30'); self.verified('C-30')
        letter=LetterVersion.objects.get(stage__kind='call50')
        with self.assertRaises(ValidationError): letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True)
        old=self.data(letter); self.verified('C-30')
        with self.assertRaises(Conflict): letters.save_letter(self.publisher,letter.pk,old,authorize=True)
        self.assertEqual(LetterDelivery.objects.count(),0)

    def test_boundary_stages_and_manual_ambiguities(self):
        self.assertEqual(letters.classify_transition(49,50),('call50',''))
        self.assertEqual(letters.classify_transition(50,75),(None,''))
        self.assertEqual(letters.classify_transition(75,90),('call90',''))
        for before,after in [(0,50),(45,60),(90,100),(100,110),(90,80)]:
            stage,reason=letters.classify_transition(before,after); self.assertIsNone(stage); self.assertTrue(reason)
        for flag in ['group_a','special']:
            self.assertTrue(letters.classify_transition(49,50,**{flag:True})[1])
        self.call(); first=LetterStage.objects.get(kind='call50')
        self.verified('C-05')
        self.assertEqual(total_points(self.student.student_profile),75)
        self.assertEqual(first.versions.count(),1)
        self.verified('C-11')
        self.assertEqual(total_points(self.student.student_profile),90)
        self.assertEqual(LetterStage.objects.filter(kind='call90').count(),1)
        self.verified('C-14')
        self.assertEqual(total_points(self.student.student_profile),100)
        self.assertTrue(FollowUpReview.objects.filter(after_total=100).exists())
        self.verified('C-14')
        self.assertEqual(total_points(self.student.student_profile),110)
        self.assertTrue(FollowUpReview.objects.filter(after_total=110).exists())

    def test_manual_review_scope_and_explicit_resolution(self):
        self.verified('B-06')
        review=FollowUpReview.objects.get()
        data={'token':uuid4(),'choice':'special','resolution':'Synthetic manual review of source overlap'}
        with self.assertRaises(PermissionDenied): letters.resolve_review(self.teacher,review.pk,data)
        letters.resolve_review(self.publisher,review.pk,data); letters.resolve_review(self.publisher,review.pk,data)
        self.assertEqual(LetterStage.objects.count(),1)
        self.assertEqual(LetterVersion.objects.count(),1)

    def test_admin_teacher_student_cannot_escalate_and_all_pages_render(self):
        self.link(); letter=self.call()
        for user in [self.admin,self.root,self.teacher,self.student,self.guardian]:
            self.client.force_login(user)
            for url in ['/bk/relasi-wali/','/bk/relasi-wali/baru/','/bk/surat/',f'/bk/surat/{letter.pk}/authorize/']:
                self.assertIn(self.client.get(url).status_code,[403,404])
                self.assertIn(self.client.post(url,{}).status_code,[403,404,405])
        self.client.force_login(self.bk)
        for url in ['/bk/relasi-wali/','/bk/relasi-wali/baru/','/bk/surat/',f'/bk/surat/{letter.pk}/',f'/bk/surat/{letter.pk}/edit/','/bk/peninjauan/']:
            self.assertEqual(self.client.get(url).status_code,200,url)

    def test_account_management_does_not_grant_family_model_permissions(self):
        from modules.accounts.roles import setup_roles
        setup_roles()
        for role in ['operator','platform_admin']:
            self.assertFalse(Group.objects.get(name=role).permissions.filter(content_type__model__in=['guardianlink','guardianlinkevent']).exists())

    def test_link_identity_tokens_and_unverified_relationship(self):
        link=self.link(); token=GuardianLinkEvent.objects.get().token
        with self.assertRaises(Conflict): family.revoke_link(self.bk,link.pk,{'token':token,'reason':'Wrong action'})
        link.verified_by=None;link.verified_at=None;link.save()
        self.assertFalse(family.children(self.mother).exists())
        self.client.force_login(self.mother)
        self.assertEqual(self.client.get('/bk/tata-tertib/').status_code,403)

    def test_mandate_revocation_and_csrf_enforced(self):
        from django.test import Client
        self.link(); letter=self.call()
        secure=Client(enforce_csrf_checks=True);secure.force_login(self.publisher)
        self.assertEqual(secure.post(f'/bk/surat/{letter.pk}/authorize/',{}).status_code,403)
        Mandate.objects.filter(user=self.publisher,capability='sign_letter').update(is_active=False)
        self.client.force_login(self.publisher)
        self.assertEqual(self.client.get(f'/bk/surat/{letter.pk}/').status_code,200)
        self.assertEqual(self.client.post(f'/bk/surat/{letter.pk}/authorize/',{}).status_code,403)
        Mandate.objects.filter(user=self.bk,capability='letters').update(is_active=False)
        self.assertEqual(self.client.get(f'/bk/surat/{letter.pk}/').status_code,404)

    def test_revoked_recipient_pending_requires_reissue_without_silent_redirect(self):
        link=self.link(); letter=self.call()
        with patch('modules.counseling.letter_pdf.render_letter',side_effect=OSError('test')):
            saved=letters.save_letter(self.publisher,letter.pk,self.data(letter),authorize=True)
        family.revoke_link(self.bk,link.pk,{'token':uuid4(),'reason':'Revoke synthetic identity'})
        self.link(self.guardian)
        saved=letters.process_letter(self.bk,letter.pk)
        self.assertEqual(saved.delivery_state,'pending');self.assertEqual(saved.recipient_link_id,link.pk)
        self.assertEqual(LetterDelivery.objects.count(),0)
        new=letters.withdraw_letter(self.publisher,saved.pk,action_data(saved),reissue=True)
        new=letters.save_letter(self.publisher,new.pk,self.data(new),authorize=True)
        self.assertEqual(new.delivery.guardian,self.guardian)

    def test_long_pdf_wraps_all_content_on_a4_pages(self):
        from modules.counseling.letter_pdf import render_letter
        self.link(); letter=self.call(); letter.body=('Narasi contoh panjang dengan karakter < > &. '*110)+'PENUTUP DEMO'
        letter.number='CONTOH-'+('1'*90)
        pdf=PdfReader(BytesIO(render_letter(letter)))
        self.assertGreater(len(pdf.pages),1)
        self.assertTrue(all(abs(float(p.mediabox.height)-841.89)<0.02 for p in pdf.pages))
        text=''.join(p.extract_text() for p in pdf.pages)
        self.assertIn('PENUTUP DEMO',text);self.assertIn(letter.number,''.join(text.split()));self.assertIn('DRAF - CONTOH',text)


class FamilyConcurrency(Flow,TransactionTestCase):
    def setUp(self):
        setup_family(self); fixtures.MaterialTests.setUp(self)

    def concurrent(self,operation):
        barrier=Barrier(2)
        def work(_):
            close_old_connections()
            try: barrier.wait(timeout=10); return operation()
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: return list(pool.map(work,range(2)))

    def test_authorization_and_pdf_processing_concurrent(self):
        self.link(); letter=self.call(); data=self.data(letter)
        self.concurrent(lambda: letters.save_letter(self.publisher,letter.pk,data,authorize=True))
        self.concurrent(lambda: letters.process_letter(self.bk,letter.pk))
        self.assertEqual(LetterDelivery.objects.count(),1); self.assertEqual(Attachment.objects.count(),1)
        self.assertEqual(LetterEvent.objects.filter(kind='authorize').count(),1)

    def test_two_incidents_same_student_threshold_once(self):
        self.verified('C-01')
        pending=[]
        for _ in range(2):
            case=save_report(self.teacher,report_data(self)); act(self.teacher,case.pk,'submit',action_data(case)); pending.append(case)
        barrier=Barrier(2)
        def work(case):
            close_old_connections()
            try:
                data=action_data(case); barrier.wait(timeout=10)
                return act(self.bk,case.pk,'verify',data)
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: list(pool.map(work,pending))
        self.assertEqual(total_points(self.student.student_profile),50)
        self.assertEqual(LetterStage.objects.filter(kind='call50').count(),1)
        self.assertEqual(LetterVersion.objects.filter(stage__kind='call50').count(),1)
