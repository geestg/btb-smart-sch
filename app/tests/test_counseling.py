from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from modules.counseling.models import Incident, IncidentRevision, ViolationRule, RegulationVersion, RegulationSection, Mandate, CaseAction, Publication, PrivateNote
from modules.counseling.services import save_report, act, total_points, guidance, save_private_note, Conflict, SaveFailure
from modules.materials.models import Attachment
from tests import test_materials as fixtures


def points(group, number):
    if group == "A": return None
    if group == "B": return 75 if number <= 9 else 50
    for last, value in [(3,40),(4,35),(8,25),(10,20),(13,15),(22,10),(39,5)]:
        if number <= last: return value


def setup_data(cls):
    fixtures.MaterialTests.setUpTestData.__func__(cls)
    User = get_user_model()
    def user(name, role, **kw):
        account = User.objects.create(username=name, **kw)
        account.groups.add(Group.objects.get(name=role))
        return account
    cls.bk = user("bk.sintetis", "bk_staff")
    cls.publisher = user("penyetuju.sintetis", "leadership")
    cls.admin = user("admin.bk.sintetis", "platform_admin", is_staff=True)
    cls.root = User.objects.create(username="pemulihan.bk.sintetis", is_staff=True, is_superuser=True)
    cls.version = RegulationVersion.objects.create(label="DEMO Aturan 2026 sintetis", year=2026, source_sha256="a"*64, content_sha256="b"*64)
    for group, count in [("A",6),("B",21),("C",39)]:
        for n in range(1,count+1):
            ViolationRule.objects.create(version=cls.version, code=f"{group}-{n:02}", group=group, text=f"Klasifikasi uji sintetis {group}-{n:02}", points=points(group,n), printed_page=14, pdf_page=17)
    cls.rule = ViolationRule.objects.get(code="C-30")
    for cap in ["report","verify","support","correct","private"]:
        Mandate.objects.create(user=cls.bk, capability=cap, class_group=cls.class_a, unit="BK sintetis", granted_by=cls.root)
    for cap in ["decide","publish"]:
        Mandate.objects.create(user=cls.publisher, capability=cap, class_group=cls.class_a, unit="Penyetuju sintetis", granted_by=cls.root)
    Mandate.objects.create(user=cls.teacher, capability="report", class_group=cls.class_a, unit="Pelapor sintetis", granted_by=cls.root)
    Mandate.objects.create(user=cls.other_teacher, capability="support", class_group=cls.class_b, unit="Wali kelas sintetis", granted_by=cls.root)


def report_data(cls, **kw):
    return {"student":cls.student.student_profile, "title":"Laporan DEMO sintetis", "occurred_on":timezone.localdate(), "location":"Lokasi sintetis", "narrative":"RAHASIA INTERNAL SINTETIS", "rule":cls.rule,
        "special_context":"general", "repeat_assessment":"unknown", "repeat_reference":"", "token":uuid4(), "revision":1, "reason":"Uji laporan sintetis", **kw}


def action_data(case, **kw):
    case.refresh_from_db()
    return {"token":uuid4(),"revision":case.revision,"reason":"Uji tindakan sintetis",**kw}


@override_settings(ALLOWED_HOSTS=["testserver"])
class CounselingTests(TestCase):
    @classmethod
    def setUpTestData(cls): setup_data(cls)

    def setUp(self):
        fixtures.MaterialTests.setUp(self)

    def create(self, **kw): return save_report(self.teacher, report_data(self, **kw))

    def verified(self, **kw):
        case=self.create(**kw)
        act(self.teacher,case.pk,"submit",action_data(case))
        return act(self.bk,case.pk,"verify",action_data(case))

    def publish(self, case, **kw):
        act(self.bk,case.pk,"propose",action_data(case,summary="RINGKASAN DISETUJUI SINTETIS",follow_up="Pendampingan sintetis",decision_summary="",**kw))
        return act(self.publisher,case.pk,"approve",action_data(case))

    def test_catalog_66_groups_points_and_source_access(self):
        self.assertEqual(ViolationRule.objects.count(),66)
        for group,count in [("A",6),("B",21),("C",39)]:
            self.assertEqual(ViolationRule.objects.filter(group=group).count(),count)
        for rule in ViolationRule.objects.all(): self.assertEqual(rule.points,points(rule.group,int(rule.code[2:])))
        self.client.force_login(self.student)
        self.assertContains(self.client.get("/bk/katalog/?group=A"),"Tanpa angka")
        self.assertEqual(self.client.get("/bk/tata-tertib/").status_code,200)
        self.assertEqual(self.client.get("/docs/sources/tata_tertib.pdf").status_code,404)
        self.client.force_login(self.guardian)
        self.assertEqual(self.client.get("/bk/tata-tertib/").status_code,403)

    def test_home_reader_student_and_mandated_actions_remain_scoped(self):
        self.client.force_login(self.admin)
        response=self.client.get('/bk/')
        self.assertContains(response,'Buka katalog pelanggaran')
        self.assertNotContains(response,'Pendampingan sesuai mandat')
        self.assertNotContains(response,'Pekerjaan BK')
        response=self.client.get('/bk/laporan/')
        self.assertContains(response,'memerlukan mandat BK yang sesuai',status_code=403)
        self.client.force_login(self.student)
        self.assertContains(self.client.get('/bk/'),'Buka buku pribadi')
        self.client.force_login(self.bk)
        response=self.client.get('/bk/')
        self.assertContains(response,'Pembinaan dan tindak lanjut')
        self.assertContains(response,'Laporan sesuai mandat')
        self.assertNotContains(response,'>Surat BK</a>')

    def test_draft_pending_rejection_no_points_and_group_a_null(self):
        case=self.create()
        self.assertEqual(total_points(case.student),0)
        act(self.teacher,case.pk,"submit",action_data(case))
        self.assertEqual(total_points(case.student),0)
        act(self.bk,case.pk,"reject",action_data(case))
        self.assertEqual(total_points(case.student),0)
        a=self.verified(rule=ViolationRule.objects.get(code="A-01"))
        self.assertIsNone(a.current_content.points)
        self.assertEqual(total_points(a.student),0)

    def test_verification_retry_exact_once_and_snapshot(self):
        case=self.create()
        act(self.teacher,case.pk,"submit",action_data(case))
        data=action_data(case)
        act(self.bk,case.pk,"verify",data)
        act(self.bk,case.pk,"verify",data)
        self.assertEqual(total_points(case.student),5)
        self.assertEqual(CaseAction.objects.filter(incident=case,kind="verify").count(),1)
        ViolationRule.objects.filter(pk=self.rule.pk).update(points=40,text="Katalog berubah untuk uji")
        case.refresh_from_db()
        self.assertEqual(case.current_content.points,5)
        self.assertNotEqual(case.current_content.rule_text,"Katalog berubah untuk uji")

    def test_creation_retry_does_not_duplicate(self):
        data=report_data(self)
        first=save_report(self.teacher,data)
        second=save_report(self.teacher,data)
        self.assertEqual(first.pk,second.pk)
        self.assertEqual(Incident.objects.count(),1)

    def test_followup_decision_publication_separate_and_no_automatic_account_changes(self):
        case=self.verified()
        self.assertEqual(case.publication_state,"unpublished")
        with self.assertRaises(PermissionDenied): act(self.bk,case.pk,"approve",action_data(case))
        with self.assertRaises(PermissionDenied): act(self.bk,case.pk,"decide",action_data(case))
        act(self.bk,case.pk,"support",action_data(case,text="PEMBINAAN INTERNAL",next_on=timezone.localdate()))
        act(self.publisher,case.pk,"decide",action_data(case,kind="suspension",text="Keputusan manual sintetis",source_reference="PDF 16–17; tinjauan BK-03",completed_on=timezone.localdate(),execution_evidence="BUKTI PELAKSANAAN SINTETIS"))
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_active)
        self.assertEqual(case.publications.count(),0)
        case=self.publish(case)
        self.assertEqual(case.publication_state,"published")
        self.assertEqual(case.current_publication.points,5)

    def test_student_only_approved_own_summary_no_internal_private_or_evidence(self):
        case=self.verified(attachment=fixtures.txt(b"BUKTI INTERNAL"))
        save_private_note(self.bk,case.student,{"token":uuid4(),"text":"KONSELING RAHASIA","reason":"Uji privat"})
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get("/bk/buku-saya/"),"Laporan DEMO")
        case=self.publish(case)
        pub=case.current_publication
        response=self.client.get(f"/bk/buku-saya/{pub.pk}/")
        self.assertContains(response,"RINGKASAN DISETUJUI")
        for text in ["RAHASIA INTERNAL","KONSELING RAHASIA","BUKTI INTERNAL"]: self.assertNotContains(response,text)
        for route in [f"/bk/laporan/{case.pk}/",f"/bk/laporan/{case.pk}/bukti/{case.current_content_id}/",f"/bk/siswa/{case.student_id}/konseling/"]:
            self.assertIn(self.client.get(route).status_code,[403,404])
        self.client.force_login(self.other_student)
        self.assertEqual(self.client.get(f"/bk/buku-saya/{pub.pk}/").status_code,404)

    def test_correction_withdraws_old_publication_and_points_history_retained(self):
        case=self.publish(self.verified(attachment=fixtures.txt()))
        old=case.current_publication
        corrected=report_data(self,revision=case.revision,rule=ViolationRule.objects.get(code="C-01"),title="Laporan dikoreksi")
        case=save_report(self.bk,corrected,case.pk,correction=True)
        self.assertEqual(total_points(case.student),40)
        self.assertTrue(case.contents.filter(points=5).exists())
        self.assertEqual(case.publication_state,"withdrawn")
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/bk/buku-saya/{old.pk}/").status_code,404)
        case=self.publish(case)
        self.assertEqual(self.client.get(f"/bk/buku-saya/{old.pk}/").status_code,404)
        self.assertContains(self.client.get(f"/bk/buku-saya/{case.current_publication_id}/"),"40")

    def test_withdraw_and_void_hide_publication_without_hard_delete(self):
        case=self.publish(self.verified())
        old=case.current_publication_id
        act(self.publisher,case.pk,"withdraw",action_data(case))
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/bk/buku-saya/{old}/").status_code,404)
        act(self.bk,case.pk,"void",action_data(case))
        self.assertEqual(total_points(case.student),0)
        self.assertTrue(Publication.objects.filter(pk=old).exists())
        self.assertGreater(case.actions.count(),0)

    def test_class_teacher_homeroom_and_individual_mandate_scopes(self):
        case=self.verified(attachment=fixtures.txt())
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.client.get(f"/bk/laporan/{case.pk}/").status_code,404)
        # TeachingAssignment to a class by itself does not give reporting or homeroom scope.
        with self.assertRaises(PermissionDenied): save_report(self.other_teacher,report_data(self))
        Mandate.objects.create(user=self.other_teacher,capability="support",student=case.student,unit="Mandat individu sintetis",granted_by=self.root)
        self.assertEqual(self.client.get(f"/bk/laporan/{case.pk}/").status_code,200)
        self.assertEqual(self.client.get(f"/bk/laporan/{case.pk}/bukti/{case.current_content_id}/").status_code,403)
        self.assertEqual(self.client.get(f"/bk/siswa/{case.student_id}/konseling/").status_code,404)
        self.enrollment.is_active=False; self.enrollment.save()
        self.client.force_login(self.bk)
        self.assertEqual(self.client.get(f"/bk/laporan/{case.pk}/").status_code,404)

    def test_admin_and_unmandated_bk_cannot_read_cases_or_private(self):
        case=self.verified()
        for user in [self.admin,self.root,self.other_student]:
            self.client.force_login(user)
            for route in [f"/bk/laporan/{case.pk}/",f"/bk/siswa/{case.student_id}/konseling/",f"/bk/laporan/{case.pk}/audit/"]:
                self.assertIn(self.client.get(route).status_code,[403,404])
        Mandate.objects.filter(user=self.bk,is_active=True).update(is_active=False)
        self.client.force_login(self.bk)
        self.assertEqual(self.client.get(f"/bk/laporan/{case.pk}/").status_code,404)

    def test_private_corrections_keep_history_not_public_and_not_in_audit(self):
        student=self.student.student_profile
        first=save_private_note(self.bk,student,{"token":uuid4(),"text":"RAHASIA LAMA","reason":"Uji privat"})
        second=save_private_note(self.bk,student,{"token":uuid4(),"text":"RAHASIA BARU","reason":"Koreksi privat","replaces":first.pk})
        self.assertEqual(second.replaces_id,first.pk)
        self.assertEqual(PrivateNote.objects.count(),2)
        self.client.force_login(self.bk)
        self.assertContains(self.client.get(f"/bk/siswa/{student.pk}/konseling/"),"RAHASIA BARU")
        self.client.force_login(self.publisher)
        self.assertEqual(self.client.get(f"/bk/siswa/{student.pk}/konseling/").status_code,404)

    def test_thresholds_special_and_ambiguity_never_decide_automatically(self):
        for value in [39,40,49,50,75,76,89,90,99,100,101,85]:
            text=" ".join(guidance(value))
            self.assertIn("bukan keputusan",text)
            if value in [39,49,76,89,99,100,85]: self.assertIn("peninjauan manual",text)
            if value==101: self.assertIn("Belum ada rujukan pelaksanaan",text)
        self.assertIn("Ada catatan pelaksanaan"," ".join(guidance(101,suspension_completed=True)))
        self.assertIn("tanpa tahapan"," ".join(guidance(0,has_group_a=True)))
        self.assertIn("2 minggu"," ".join(guidance(75,special_context="gambling_play")))
        self.assertIn("1 minggu"," ".join(guidance(50,special_context="smoking",repeat_assessment="repeated")))
        case=self.verified(rule=ViolationRule.objects.get(code="B-10"),special_context="smoking",repeat_assessment="first")
        self.assertEqual(total_points(case.student),50)
        self.assertEqual(case.decisions.count(),0)

    def test_duplicate_context_and_repeat_without_evidence_rejected(self):
        with self.assertRaises(ValidationError): self.create(rule=self.rule,special_context="smoking")
        with self.assertRaises(ValidationError): self.create(repeat_assessment="repeated",repeat_reference="")
        self.assertEqual(Incident.objects.count(),0)

    def test_storage_and_audit_failure_rollback_keep_old_state(self):
        with patch("modules.counseling.services.default_storage.save",side_effect=OSError("storage unavailable")):
            with self.assertRaises(SaveFailure): self.create(attachment=fixtures.txt())
        self.assertFalse(Incident.objects.exists())
        self.assertFalse(Attachment.objects.exists())
        case=self.verified(attachment=fixtures.txt())
        old=case.current_content_id
        with patch("modules.counseling.services.action_record",side_effect=IntegrityError("audit failure")):
            with self.assertRaises(SaveFailure): save_report(self.bk,report_data(self,revision=case.revision,attachment=fixtures.txt(b"Baru")),case.pk,correction=True)
        case.refresh_from_db()
        self.assertEqual(case.current_content_id,old)
        self.assertEqual(Attachment.objects.count(),1)

    def test_http_forms_errors_status_permissions_and_private_routes(self):
        self.client.force_login(self.teacher)
        data=report_data(self,attachment=fixtures.txt(b"bad","bad.html")); data.update(student=data["student"].pk,rule=self.rule.pk)
        response=self.client.post("/bk/laporan/baru/",data)
        self.assertContains(response,"RAHASIA INTERNAL SINTETIS")
        self.assertContains(response,"Tipe lampiran tidak diizinkan")
        self.assertFalse(Incident.objects.exists())
        data["attachment"]=fixtures.txt()
        response=self.client.post("/bk/laporan/baru/",data)
        case=Incident.objects.get()
        self.assertRedirects(response,f"/bk/laporan/{case.pk}/")
        self.assertIn(self.client.post(f"/bk/laporan/{case.pk}/tindakan/verify/",action_data(case)).status_code,[403,404])
        self.assertEqual(self.client.get("/bk/laporan/baru/").status_code,200)
        self.client.force_login(self.student)
        self.assertEqual(self.client.post("/bk/laporan/baru/",{}).status_code,403)

    def test_seed_idempotent_and_does_not_overwrite_existing_version(self):
        rules=list(self.version.rules.values("code","group","text","points","printed_page","pdf_page"))
        result=("a"*64,"b"*64,rules,[])
        with patch("modules.counseling.management.commands.seed_regulations.parse_source",return_value=result):
            call_command("seed_regulations",pdf="local",catalog="reviewed",stdout=StringIO())
            call_command("seed_regulations",pdf="local",catalog="reviewed",stdout=StringIO())
        self.assertEqual(ViolationRule.objects.count(),66)
        ViolationRule.objects.filter(pk=self.rule.pk).update(points=25)
        with patch("modules.counseling.management.commands.seed_regulations.parse_source",return_value=result):
            with self.assertRaises(CommandError): call_command("seed_regulations",pdf="local",catalog="reviewed",stdout=StringIO())
        self.rule.refresh_from_db(); self.assertEqual(self.rule.points,25)

    def test_mandate_admin_only_superuser_audited_and_no_privilege_from_role_alone(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post("/kelola/counseling/mandate/add/",{}).status_code,403)
        self.client.force_login(self.root)
        response=self.client.post("/kelola/counseling/mandate/add/",{"user":self.teacher.pk,"capability":"publish","student":self.other_student.student_profile.pk,"unit":"Uji individu","is_active":"on","change_reason":"Mandat sintetis terbatas"})
        self.assertEqual(response.status_code,302)
        self.assertTrue(Mandate.objects.filter(user=self.teacher,capability="publish").exists())

    def test_direct_post_and_get_cross_scope_cannot_mutate_or_download(self):
        case=self.verified(attachment=fixtures.txt())
        routes=[f"/bk/laporan/{case.pk}/ubah/",f"/bk/laporan/{case.pk}/koreksi/"]
        routes += [f"/bk/laporan/{case.pk}/tindakan/{kind}/" for kind in ["submit","verify","reject","void","support","decide","propose","approve","withdraw"]]
        for user in [self.other_teacher,self.student,self.other_student,self.admin]:
            self.client.force_login(user)
            for route in routes:
                self.assertIn(self.client.get(route).status_code,[403,404],route)
                self.assertIn(self.client.post(route,action_data(case)).status_code,[403,404],route)
            self.assertIn(self.client.get(f"/bk/laporan/{case.pk}/bukti/{case.current_content_id}/").status_code,[403,404])
        case.refresh_from_db(); self.assertEqual(case.status,"verified")
        self.assertEqual(case.actions.count(),3)

    def test_decision_correction_withdraws_publication_and_preserves_original(self):
        case=self.verified()
        act(self.publisher,case.pk,"decide",action_data(case,kind="guidance",text="Keputusan awal",source_reference="Tinjauan manual",completed_on=None))
        original=case.decisions.get()
        case=self.publish(case); old=case.current_publication_id
        act(self.publisher,case.pk,"decide",action_data(case,kind="guidance",text="Koreksi keputusan",source_reference="Tinjauan baru",completed_on=None,replaces=original.pk))
        case.refresh_from_db()
        self.assertEqual(case.publication_state,"withdrawn")
        self.assertEqual(case.decisions.count(),2)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(f"/bk/buku-saya/{old}/").status_code,404)

    @override_settings(BK_MAX_UPLOAD_BYTES=16)
    def test_upload_limits_names_and_content_reject_without_record(self):
        for file in [fixtures.txt(b"X"*17),fixtures.txt(b"bad","bad.html"),fixtures.txt(b"bad","CON.txt"),fixtures.txt(b"not a pdf","bad.pdf")]:
            with self.assertRaises(ValidationError): self.create(attachment=file)
        self.assertFalse(Incident.objects.exists())

    def test_stale_form_and_csrf_rejected_without_second_action(self):
        from django.test import Client
        case=self.verified(); old=action_data(case)
        act(self.bk,case.pk,"support",action_data(case,text="Pembinaan pertama"))
        with self.assertRaises(Conflict): act(self.bk,case.pk,"support",{**old,"text":"Tab tertinggal"})
        self.assertEqual(case.followups.count(),1)
        client=Client(enforce_csrf_checks=True); client.force_login(self.bk)
        self.assertEqual(client.post(f"/bk/laporan/{case.pk}/tindakan/void/",action_data(case)).status_code,403)

    def test_reporter_progress_does_not_expose_staff_corrections_or_notes(self):
        case=self.verified()
        save_report(self.bk,report_data(self,revision=case.revision,title="JUDUL PEMERIKSAAN INTERNAL",narrative="HASIL PEMERIKSAAN RAHASIA"),case.pk,correction=True)
        act(self.bk,case.pk,"support",action_data(case,text="PEMBINAAN KHUSUS INTERNAL"))
        self.client.force_login(self.teacher)
        for route in ["/bk/laporan/",f"/bk/laporan/{case.pk}/"]:
            response=self.client.get(route)
            for secret in ["JUDUL PEMERIKSAAN INTERNAL","HASIL PEMERIKSAAN RAHASIA","PEMBINAAN KHUSUS INTERNAL"]:
                self.assertNotContains(response,secret)

    @override_settings(BK_MAX_UPLOAD_BYTES=16)
    def test_http_stream_limit_and_interrupted_upload_never_save_without_evidence(self):
        self.client.force_login(self.teacher)
        data=report_data(self,attachment=fixtures.txt(b"X"*20)); data.update(student=data["student"].pk,rule=self.rule.pk)
        response=self.client.post("/bk/laporan/baru/",data)
        self.assertContains(response,"melewati batas")
        self.assertFalse(Incident.objects.exists())
        body=b'--broken\r\nContent-Disposition: form-data; name="attachment"; filename="evidence.txt"\r\nContent-Type: text/plain\r\n\r\nunfinished'
        response=self.client.post("/bk/laporan/baru/",body,content_type="multipart/form-data; boundary=broken")
        self.assertContains(response,"terputus")
        self.assertFalse(Incident.objects.exists())

    def test_evidence_missing_and_database_failure_are_recoverable(self):
        case=self.verified(attachment=fixtures.txt())
        self.client.force_login(self.bk)
        with patch("django.core.files.storage.FileSystemStorage.open",side_effect=FileNotFoundError()):
            response=self.client.get(f"/bk/laporan/{case.pk}/bukti/{case.current_content_id}/")
            self.assertContains(response,"Catatan tetap tersimpan",status_code=410)
        with patch("modules.counseling.services.action_record",side_effect=IntegrityError("failure")):
            response=self.client.post(f"/bk/laporan/{case.pk}/tindakan/void/",action_data(case))
            self.assertContains(response,"Perubahan belum tersimpan",status_code=503)
        case.refresh_from_db(); self.assertEqual(case.status,"verified")

    def test_stale_get_forms_show_conflict_instead_of_unusable_action(self):
        case=self.publish(self.verified())
        for user,route in [(self.teacher,f"/bk/laporan/{case.pk}/ubah/"),(self.bk,f"/bk/laporan/{case.pk}/tindakan/verify/"),(self.publisher,f"/bk/laporan/{case.pk}/tindakan/approve/")]:
            self.client.force_login(user)
            self.assertEqual(self.client.get(route).status_code,409)


@override_settings(ALLOWED_HOSTS=["testserver"])
class CounselingConcurrencyTests(TransactionTestCase):
    def setUp(self): setup_data(type(self))

    def concurrent(self,func):
        barrier=Barrier(2)
        def run(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try: return func(index)
                except Conflict: return "conflict"
            finally: close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool: return list(pool.map(run,range(2)))

    def pending(self):
        case=save_report(self.teacher,report_data(self))
        return act(self.teacher,case.pk,"submit",action_data(case))

    def test_parallel_same_verification_token_once(self):
        case=self.pending(); data=action_data(case)
        results=self.concurrent(lambda i: act(get_user_model().objects.get(pk=self.bk.pk),case.pk,"verify",data).revision)
        self.assertEqual(results[0],results[1])
        self.assertEqual(total_points(case.student),5)
        self.assertEqual(CaseAction.objects.filter(kind="verify").count(),1)

    def test_parallel_different_verification_tokens_once(self):
        case=self.pending(); data=action_data(case)
        results=self.concurrent(lambda i: act(get_user_model().objects.get(pk=self.bk.pk),case.pk,"verify",{**data,"token":uuid4()}).revision)
        self.assertEqual(results.count("conflict"),1)
        self.assertEqual(total_points(case.student),5)

    def test_parallel_same_report_token_once(self):
        data=report_data(self)
        results=self.concurrent(lambda i: save_report(get_user_model().objects.get(pk=self.teacher.pk),data).pk)
        self.assertEqual(results[0],results[1]); self.assertEqual(Incident.objects.count(),1)
