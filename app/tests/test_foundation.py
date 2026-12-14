from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch

from axes.models import AccessAttempt
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group, Permission
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from modules.accounts.roles import setup_roles
from modules.accounts.storage import PrivateFileSystemStorage
from modules.academics.models import AcademicYear, Semester, ClassGroup, Subject, StudentProfile, Enrollment, TeachingAssignment

User = get_user_model()
PASSWORD = "Sandi-Uji-Sintetis!84726"


@override_settings(ALLOWED_HOSTS=["testserver", "localhost"])
class FoundationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_roles()
        hashed = make_password(PASSWORD)

        def user(name, roles=(), **kwargs):
            account = User.objects.create(username=name, password=hashed, **kwargs)
            account.groups.set(Group.objects.filter(name__in=roles))
            return account

        cls.operator = user("operator.uji", ["operator"], is_staff=True)
        cls.teacher = user("guru.uji", ["teacher"])
        cls.student = user("siswa.uji", ["student"])
        cls.guardian = user("wali.uji", ["guardian"])
        cls.bk = user("bk.uji", ["bk_staff"])
        cls.multi = user("multi.uji", ["teacher", "guardian", "bk_reporter"])
        cls.no_role = user("tanpa.peran")
        cls.inactive = user("nonaktif.uji", ["student"], is_active=False)
        cls.superuser = user("pemulihan.uji", is_staff=True, is_superuser=True)
        cls.year = AcademicYear.objects.create(name="TA sintetis", starts_on=date(2026, 7, 1), ends_on=date(2027, 6, 30))
        cls.semester = Semester.objects.create(academic_year=cls.year, name="Semester sintetis", starts_on=date(2026, 7, 1), ends_on=date(2026, 12, 31), is_current=True)
        cls.class_a = ClassGroup.objects.create(academic_year=cls.year, name="Kelas sintetis A")
        cls.class_b = ClassGroup.objects.create(academic_year=cls.year, name="Kelas sintetis B")
        cls.subject = Subject.objects.create(code="UJI", name="Mapel sintetis")
        cls.profile = StudentProfile.objects.create(user=cls.student)

    def test_anonymous_and_inactive_cannot_enter_portal(self):
        self.assertRedirects(self.client.get("/portal/"), "/masuk/?next=/portal/")
        self.client.force_login(self.inactive)
        self.assertEqual(self.client.get("/portal/").status_code, 302)

    def test_login_csrf_logout_and_old_session(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/masuk/", {"username": self.teacher.username, "password": PASSWORD}).status_code, 403)
        client.get("/masuk/")
        response = client.post("/masuk/", {"username": self.teacher.username, "password": PASSWORD,
                                         "csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertRedirects(response, "/portal/")
        old_session = client.session.session_key
        self.assertEqual(client.get("/keluar/").status_code, 405)
        self.assertEqual(client.post("/keluar/").status_code, 403)
        response = client.post("/keluar/", {"csrfmiddlewaretoken": client.cookies["csrftoken"].value})
        self.assertRedirects(response, "/masuk/")
        self.assertFalse(Session.objects.filter(session_key=old_session).exists())
        client.cookies["sessionid"] = old_session
        self.assertEqual(client.get("/portal/").status_code, 302)

    def test_login_next_cannot_redirect_to_external_site(self):
        response = self.client.post("/masuk/?next=https://example.invalid/", {"username": self.teacher.username, "password": PASSWORD})
        self.assertRedirects(response, "/portal/")

    def test_failed_login_keeps_username_and_hides_password(self):
        response = self.client.post("/masuk/", {"username": self.teacher.username, "password": "SandiSalahSintetis"})
        self.assertContains(response, self.teacher.username)
        self.assertContains(response, "tidak sesuai")
        self.assertNotContains(response, "SandiSalahSintetis")

    def test_inactive_login_has_no_distinct_account_disclosure(self):
        response = self.client.post("/masuk/", {"username": self.inactive.username, "password": PASSWORD})
        self.assertContains(response, "tidak sesuai")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(AXES_FAILURE_LIMIT=3)
    def test_login_rate_limit_across_ips_cooldown_and_shared_nat(self):
        for index in range(3):
            response = self.client.post("/masuk/", {"username": self.teacher.username, "password": "salah"}, REMOTE_ADDR=f"192.0.2.{index + 1}")
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, "Tunggu sebelum mencoba kembali", status_code=429)
        self.assertContains(response, "15", status_code=429)
        self.assertEqual(self.client.post("/masuk/", {"username": self.teacher.username, "password": PASSWORD}, REMOTE_ADDR="192.0.2.99").status_code, 429)
        self.assertEqual(self.client.post("/masuk/", {"username": self.student.username, "password": PASSWORD}, REMOTE_ADDR="192.0.2.1").status_code, 302)
        self.client.logout()
        AccessAttempt.objects.update(attempt_time=timezone.now() - timedelta(hours=1))
        self.assertEqual(self.client.post("/masuk/", {"username": self.teacher.username, "password": PASSWORD}).status_code, 302)

    def test_menu_matches_roles_and_never_links_unavailable_modules(self):
        self.client.force_login(self.teacher)
        response = self.client.get("/portal/")
        self.assertContains(response, "Belum tersedia", count=1)
        self.assertContains(response, 'href="/bk/"')
        self.assertNotContains(response, "Portal Wali")
        self.assertContains(response, 'href="/materi/"')
        self.client.force_login(self.multi)
        self.assertContains(self.client.get("/portal/"), "Belum tersedia", count=2)

    def test_no_role_empty_state_and_operator_management(self):
        self.client.force_login(self.no_role)
        self.assertContains(self.client.get("/portal/"), "Belum ada layanan untuk akun ini")
        self.client.force_login(self.operator)
        response = self.client.get("/portal/")
        self.assertContains(response, 'href="/kelola/"')
        self.assertContains(response, 'href="/bk/"')

    def test_direct_routes_and_nested_guesses_are_closed(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get("/materi/").status_code, 200)
        self.assertEqual(self.client.get("/tugas/").status_code, 200)
        self.assertEqual(self.client.get("/perpustakaan/").status_code, 200)
        self.assertEqual(self.client.get("/lms/").status_code,200)
        self.assertEqual(self.client.post("/lms/",{}).status_code,405)
        for url in ["/ujian/"]:
            for method in [self.client.get, self.client.post]:
                self.assertEqual(method(url).status_code, 404, url)
        self.assertEqual(self.client.get("/bk/").status_code, 200)
        for url in ["/wali/"]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
        for url in ["/materi/1/", "/bk/1/lampiran/", "/media/rahasia.pdf", "/private/rahasia.pdf"]:
            self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_revoked_roles_and_disabled_accounts_take_effect_in_existing_session(self):
        self.client.force_login(self.teacher)
        self.teacher.groups.clear()
        self.assertEqual(self.client.get("/materi/").status_code, 403)
        self.teacher.is_active = False
        self.teacher.save()
        self.assertEqual(self.client.get("/portal/").status_code, 302)

    def test_admin_rejects_nonoperators_even_if_staff_flag_set(self):
        for account in [self.teacher, self.student, self.guardian]:
            self.client.force_login(account)
            self.assertEqual(self.client.get("/kelola/").status_code, 403)
            self.assertEqual(self.client.post("/kelola/academics/subject/add/", {"code": "FORGED", "name": "Salah"}).status_code, 403)
        self.teacher.is_staff = True
        self.teacher.save()
        self.assertEqual(self.client.get("/kelola/").status_code, 403)
        self.assertFalse(Subject.objects.filter(code="FORGED").exists())

    def test_operator_can_create_account_without_forged_privileges(self):
        self.client.force_login(self.operator)
        self.assertEqual(self.client.get("/kelola/accounts/user/add/").status_code, 200)
        response = self.client.post("/kelola/accounts/user/add/", {
            "username": "akun.baru", "first_name": "Akun Sintetis", "password1": PASSWORD, "password2": PASSWORD,
            "groups": [Group.objects.get(name="student").pk], "is_staff": "on", "is_superuser": "on",
            "user_permissions": [Permission.objects.first().pk], "change_reason": "Pembuatan akun uji", "_save": "Simpan",
        })
        self.assertEqual(response.status_code, 302)
        account = User.objects.get(username="akun.baru")
        self.assertTrue(account.check_password(PASSWORD))
        self.assertFalse(account.is_staff)
        self.assertFalse(account.is_superuser)
        self.assertFalse(account.user_permissions.exists())
        log = LogEntry.objects.get(object_id=str(account.pk), content_type__app_label="accounts")
        self.assertIn("Pembuatan akun uji", log.change_message)
        self.assertNotIn(PASSWORD, log.change_message)

    def test_operator_cannot_assign_sensitive_role(self):
        self.client.force_login(self.operator)
        response = self.client.post("/kelola/accounts/user/add/", {
            "username": "eskalasi", "password1": PASSWORD, "password2": PASSWORD,
            "groups": [Group.objects.get(name="operator").pk], "change_reason": "Uji eskalasi", "_save": "Simpan",
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="eskalasi").exists())

    def test_operator_cannot_edit_or_reset_protected_account(self):
        self.client.force_login(self.operator)
        privileged = User.objects.create(username="direct.permission", password=make_password(PASSWORD))
        privileged.user_permissions.add(Permission.objects.first())
        for target in [self.superuser, self.operator, self.bk, self.guardian, privileged]:
            for suffix in ["change/", "password/", "history/", "delete/"]:
                response = self.client.post(f"/kelola/accounts/user/{target.pk}/{suffix}", {
                    "username": "diganti", "password1": PASSWORD, "password2": PASSWORD, "change_reason": "Tidak sah",
                })
                self.assertIn(response.status_code, [302, 403, 404])
            target.refresh_from_db()
            self.assertNotEqual(target.username, "diganti")
        self.assertEqual(self.client.get("/kelola/auth/group/").status_code, 403)
        self.assertEqual(self.client.post("/kelola/auth/group/add/", {"name": "Liar"}).status_code, 403)

    def test_operator_can_update_daily_account_and_reset_password(self):
        self.client.force_login(self.operator)
        response = self.client.post(f"/kelola/accounts/user/{self.student.pk}/change/", {
            "username": self.student.username, "first_name": "Diperbarui sintetis", "is_active": "on",
            "groups": [Group.objects.get(name="student").pk], "change_reason": "Koreksi akun sintetis", "_save": "Simpan",
        })
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertEqual(self.student.first_name, "Diperbarui sintetis")
        response = self.client.post(f"/kelola/accounts/user/{self.student.pk}/password/", {
            "password1": "Sandi-Pengganti-Sintetis!5928", "password2": "Sandi-Pengganti-Sintetis!5928",
            "usable_password": "true", "change_reason": "Pemulihan akun uji",
        })
        self.assertEqual(response.status_code, 302)
        self.student.refresh_from_db()
        self.assertTrue(self.student.check_password("Sandi-Pengganti-Sintetis!5928"))

    def test_operator_can_manage_master_data_with_reason_and_audit(self):
        self.client.force_login(self.operator)
        response = self.client.post("/kelola/academics/subject/add/", {
            "code": "BARU", "name": "Mapel uji baru", "change_reason": "Penambahan data sintetis", "_save": "Simpan",
        })
        self.assertEqual(response.status_code, 302)
        subject = Subject.objects.get(code="BARU")
        self.assertIn("Penambahan data sintetis", LogEntry.objects.get(object_id=str(subject.pk), content_type__model="subject").change_message)
        self.assertEqual(self.client.post(f"/kelola/academics/subject/{subject.pk}/delete/", {"post": "yes"}).status_code, 403)

    def test_invalid_form_preserves_input_and_never_saves(self):
        self.client.force_login(self.operator)
        response = self.client.post("/kelola/academics/academicyear/add/", {
            "name": "Tahun uji invalid", "starts_on": "2027-06-30", "ends_on": "2026-07-01", "change_reason": "Uji validasi",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Tahun uji invalid")
        self.assertFalse(AcademicYear.objects.filter(name="Tahun uji invalid").exists())

    def test_admin_transaction_rolls_back_when_audit_write_fails(self):
        self.client.force_login(self.operator)
        with patch("django.contrib.admin.models.LogEntry.objects.log_actions", side_effect=OperationalError("simulated unavailable database")):
            response = self.client.post("/kelola/academics/subject/add/", {"code": "ROLLBACK", "name": "Uji rollback", "change_reason": "Uji transaksi"})
        self.assertContains(response, "belum dapat dikonfirmasi tersimpan", status_code=503)
        self.assertNotContains(response, "simulated unavailable database", status_code=503)
        self.assertFalse(Subject.objects.filter(code="ROLLBACK").exists())

    def test_period_validation_and_immutable_historical_links(self):
        other_year = AcademicYear.objects.create(name="Tahun sintetis lain", starts_on=date(2027, 7, 1), ends_on=date(2028, 6, 30))
        other_class = ClassGroup.objects.create(academic_year=other_year, name="Kelas lain")
        with self.assertRaises(ValidationError):
            TeachingAssignment.objects.create(teacher=self.teacher, class_group=other_class, subject=self.subject, semester=self.semester)
        self.class_a.academic_year = other_year
        with self.assertRaises(ValidationError):
            self.class_a.save()
        self.semester.starts_on = date(2026, 1, 1)
        with self.assertRaises(ValidationError):
            self.semester.save()

    def test_database_constraints_reject_duplicates_and_multiple_current_semesters(self):
        Enrollment.objects.create(student=self.profile, class_group=self.class_a)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Enrollment.objects.bulk_create([Enrollment(student=self.profile, class_group=self.class_a)])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Semester.objects.bulk_create([Semester(academic_year=self.year, name="Kedua", starts_on=date(2027, 1, 1), ends_on=date(2027, 6, 30), is_current=True)])
        self.assertEqual(Enrollment.objects.count(), 1)

    def test_student_identity_cannot_move_existing_class_history_to_another_account(self):
        Enrollment.objects.create(student=self.profile, class_group=self.class_a)
        other = User.objects.create(username="siswa.lain.sintetis")
        other.groups.add(Group.objects.get(name="student"))
        self.profile.user = other
        with self.assertRaises(ValidationError):
            self.profile.save()
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.user_id, self.student.pk)
        self.assertEqual(Enrollment.objects.get().student.user_id, self.student.pk)

    def test_private_storage_has_no_public_url(self):
        with self.assertRaises(ValueError):
            PrivateFileSystemStorage().url("contoh.pdf")

    def test_readiness_and_portal_database_error_do_not_leak_details(self):
        self.assertJSONEqual(self.client.get("/health/ready/").content, {"status": "ok"})
        self.client.force_login(self.teacher)
        with patch("modules.portal.views.Semester.objects.select_related", side_effect=OperationalError("private connection details")):
            response = self.client.get("/portal/")
        self.assertEqual(response.status_code, 503)
        self.assertNotContains(response, "private connection details", status_code=503)
        self.assertIn("no-store", response.headers["Cache-Control"])


@override_settings(ENABLE_DEMO_DATA=True, ALLOWED_HOSTS=["testserver"])
class DemoSeedTests(TestCase):
    def seed(self):
        with patch.dict("os.environ", {"DEMO_PASSWORD": PASSWORD}):
            call_command("seed_demo", stdout=StringIO())

    def test_seed_is_idempotent_does_not_reset_passwords_or_create_guardian_links(self):
        self.seed()
        account = User.objects.get(username="demo.guru")
        account.set_password("Sandi-Diubah-Sintetis!3495")
        account.save()
        password_hash = account.password
        counts = (User.objects.count(), Group.objects.count(), Enrollment.objects.count(), TeachingAssignment.objects.count())
        self.seed()
        self.assertEqual(counts, (User.objects.count(), Group.objects.count(), Enrollment.objects.count(), TeachingAssignment.objects.count()))
        account.refresh_from_db()
        self.assertEqual(account.password, password_hash)
        self.assertFalse(User.objects.filter(is_demo=False).exists())
        self.assertFalse(User.objects.filter(is_superuser=True).exists())

    def test_seed_collision_preserves_existing_account_and_rolls_back(self):
        User.objects.create(username="demo.guru", first_name="Tidak boleh diubah")
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(User.objects.count(), 1)
        self.assertEqual(User.objects.get().first_name, "Tidak boleh diubah")
        self.assertFalse(AcademicYear.objects.exists())

    @override_settings(ENABLE_DEMO_DATA=False)
    def test_seed_is_explicitly_disabled_without_local_opt_in(self):
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(User.objects.exists())
