from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.db import close_old_connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.core.management import call_command
from unittest.mock import patch
from io import StringIO
from modules.accounts.roles import setup_roles

User = get_user_model()


@override_settings(ALLOWED_HOSTS=["testserver"])
class PlatformAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        setup_roles()
        def account(name, role=None, **kw):
            u = User.objects.create(username=name, **kw)
            if role:
                u.groups.add(Group.objects.get(name=role))
            return u
        cls.admin = account("admin.sintetis", "platform_admin", is_staff=True)
        cls.operator = account("operator.sintetis", "operator", is_staff=True)
        cls.teacher = account("guru.sintetis", "teacher")
        cls.student = account("siswa.sintetis", "student")
        cls.root = account("teknis.sintetis", is_staff=True, is_superuser=True)

    def data(self, user, roles, **kw):
        return {"username": user.username, "first_name": "Uji", "is_active": "on", "groups": list(Group.objects.filter(name__in=roles).values_list("pk", flat=True)), "change_reason": "Pengujian administrasi sintetis", **kw}

    def test_admin_portal_and_real_summary(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/portal/"), "Kelola akun dan data")
        self.assertContains(self.client.get("/kelola/"), "5 akun aktif")
        self.assertEqual(self.client.get("/materi/").status_code, 403)

    def test_manage_account_roles_status_and_audit(self):
        self.client.force_login(self.admin)
        url = f"/kelola/accounts/user/{self.teacher.pk}/change/"
        self.assertEqual(self.client.post(url, self.data(self.teacher, ["student"])).status_code, 302)
        self.teacher.refresh_from_db()
        self.assertEqual(list(self.teacher.groups.values_list("name", flat=True)), ["student"])
        self.assertIn("student", LogEntry.objects.latest("pk").change_message)
        data = self.data(self.teacher, ["student"])
        data.pop("is_active")
        self.assertEqual(self.client.post(url, data).status_code, 302)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_active)
        self.assertEqual(self.client.post(url, self.data(self.teacher, ["student"])).status_code, 302)

    def test_admin_cannot_escalate_or_change_privileged_or_self(self):
        self.client.force_login(self.admin)
        url = f"/kelola/accounts/user/{self.teacher.pk}/change/"
        response = self.client.post(url, self.data(self.teacher, ["platform_admin"], is_superuser="on", is_staff="on"))
        self.assertEqual(response.status_code, 200)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_superuser)
        response = self.client.post(url, self.data(self.teacher, ["teacher"], is_superuser="on", is_staff="on", user_permissions=[Permission.objects.first().pk]))
        self.assertEqual(response.status_code, 302)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_superuser or self.teacher.is_staff or self.teacher.user_permissions.exists())
        for u in [self.root, self.admin]:
            for method in [self.client.get, self.client.post]:
                self.assertIn(method(f"/kelola/accounts/user/{u.pk}/change/", self.data(u, [])).status_code, [302, 403, 404])
        self.assertEqual(self.client.get("/kelola/auth/group/").status_code, 403)
        self.assertIn(self.client.post(f"/kelola/accounts/user/{self.root.pk}/password/", {}).status_code, [302, 403, 404])

    def test_last_manager_and_role_preserved(self):
        self.client.force_login(self.admin)
        data = self.data(self.operator, ["teacher"])
        self.assertContains(self.client.post(f"/kelola/accounts/user/{self.operator.pk}/change/", data), "Pengelola aktif terakhir")
        self.operator.refresh_from_db()
        self.assertTrue(self.operator.groups.filter(name="operator").exists())
        self.client.force_login(self.root)
        data = self.data(self.admin, [], is_staff="on")
        self.assertContains(self.client.post(f"/kelola/accounts/user/{self.admin.pk}/change/", data), "Pengelola aktif terakhir")

    def test_teacher_student_direct_get_post_denied(self):
        for user in [self.teacher, self.student]:
            self.client.force_login(user)
            for url in ["/kelola/", "/kelola/accounts/user/add/", "/kelola/academics/subject/add/"]:
                for method in [self.client.get, self.client.post]:
                    self.assertEqual(method(url).status_code, 403)

    def test_create_operator_without_superuser_and_protect_direct_permissions(self):
        self.client.force_login(self.admin)
        password = "Sandi-Uji-Sintetis!84726"
        response = self.client.post("/kelola/accounts/user/add/", {"username": "operator.baru.sintetis", "password1": password,
            "password2": password, "groups": [Group.objects.get(name="operator").pk], "is_active": "on", "is_superuser": "on", "change_reason": "Penugasan operator sintetis"})
        self.assertEqual(response.status_code, 302)
        account = User.objects.get(username="operator.baru.sintetis")
        self.assertTrue(account.is_staff)
        self.assertFalse(account.is_superuser)
        self.assertFalse(account.user_permissions.exists())

    def test_platform_admin_writes_all_academic_master_models_and_audit(self):
        from modules.academics.models import AcademicYear, Semester, ClassGroup, Subject, StudentProfile, Enrollment, TeachingAssignment
        self.client.force_login(self.admin)
        reason = "Data induk uji Admin Platform"
        def add(model, data):
            response = self.client.post(f"/kelola/academics/{model._meta.model_name}/add/", {**data, "change_reason": reason})
            self.assertEqual(response.status_code, 302, model.__name__)
            obj = model.objects.latest("pk")
            self.assertIn(reason, LogEntry.objects.latest("pk").change_message)
            return obj
        year = add(AcademicYear, {"name": "DEMO Admin Year", "starts_on": "2026-07-01", "ends_on": "2027-06-30"})
        semester = add(Semester, {"academic_year": year.pk, "name": "DEMO Semester", "starts_on": "2026-07-01", "ends_on": "2026-12-31"})
        group = add(ClassGroup, {"academic_year": year.pk, "name": "DEMO Kelas"})
        subject = add(Subject, {"code": "DEMO-ADM", "name": "Mapel sintetis admin"})
        profile = add(StudentProfile, {"user": self.student.pk})
        enrollment = add(Enrollment, {"student": profile.pk, "class_group": group.pk, "is_active": "on"})
        assignment = add(TeachingAssignment, {"teacher": self.teacher.pk, "class_group": group.pk, "subject": subject.pk, "semester": semester.pk, "is_active": "on"})
        response = self.client.post(f"/kelola/academics/teachingassignment/{assignment.pk}/change/", {
            "teacher": self.teacher.pk, "class_group": group.pk, "subject": subject.pk, "semester": semester.pk, "change_reason": "Akhiri penugasan sintetis"})
        self.assertEqual(response.status_code, 302)
        assignment.refresh_from_db()
        self.assertFalse(assignment.is_active)
        for obj in [year, semester, group, subject, profile, enrollment, assignment]:
            self.assertEqual(self.client.post(f"/kelola/academics/{obj._meta.model_name}/{obj.pk}/delete/", {"post": "yes"}).status_code, 403)

    @override_settings(ENABLE_DEMO_DATA=True)
    def test_single_account_demo_seed_preserves_password_status_and_roles(self):
        from modules.academics.models import AcademicYear
        with patch.dict("os.environ", {"DEMO_PASSWORD": "Sandi-Uji-Sintetis!84726"}):
            call_command("seed_demo", account="demo.admin", stdout=StringIO())
        account = User.objects.get(username="demo.admin")
        self.assertTrue(account.is_staff and account.is_active and account.is_demo)
        self.assertFalse(account.is_superuser)
        hashed = account.password
        account.is_active = False
        account.save()
        with patch.dict("os.environ", {"DEMO_PASSWORD": "Sandi-Lain-Sintetis!5928"}):
            call_command("seed_demo", account="demo.admin", stdout=StringIO())
        account.refresh_from_db()
        self.assertEqual(account.password, hashed)
        self.assertFalse(account.is_active)
        self.assertTrue(account.groups.filter(name="platform_admin").exists())
        self.assertFalse(AcademicYear.objects.exists())


@override_settings(ALLOWED_HOSTS=["testserver"])
class ManagerConcurrencyTests(TransactionTestCase):
    def test_two_parallel_deactivations_preserve_one_platform_manager(self):
        setup_roles()
        root = User.objects.create(username="root.concurrent.synthetic", is_staff=True, is_superuser=True)
        managers = [User.objects.create(username=f"admin.concurrent.{i}", is_staff=True) for i in range(2)]
        for manager in managers:
            manager.groups.add(Group.objects.get(name="platform_admin"))
        group = Group.objects.get(name="platform_admin")
        barrier = Barrier(2)
        def disable(manager):
            close_old_connections()
            try:
                client = Client()
                client.force_login(User.objects.get(pk=root.pk))
                barrier.wait(timeout=10)
                response = client.post(f"/kelola/accounts/user/{manager.pk}/change/", {
                    "username": manager.username, "groups": [group.pk], "is_staff": "on", "change_reason": "Uji serentak sintetis"})
                return response.status_code
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(disable, managers))
        self.assertEqual(sorted(results), [200, 302])
        self.assertEqual(User.objects.filter(is_active=True, is_staff=True, groups__name="platform_admin").count(), 1)
