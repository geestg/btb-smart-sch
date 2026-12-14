import getpass
import os
from datetime import date

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from modules.accounts.roles import ROLES, setup_roles
from modules.academics.models import AcademicYear, Semester, ClassGroup, Subject, StudentProfile, Enrollment, TeachingAssignment

DEMO_USERS = {
    "demo.kurikulum": ("Petugas Kurikulum Sintetis", ["curriculum"]),
    "demo.orangtua": ("Orang Tua Sintetis", ["guardian"]),
    "demo.bk": ("Guru BK Sintetis", ["bk_staff"]),
    "demo.pustakawan": ("Pustakawan Sintetis", ["librarian"]),
    "demo.admin": ("Admin Platform Sintetis", ["platform_admin"]),
    "demo.operator": ("Operator Sintetis", ["operator"]),
    "demo.guru": ("Guru Sintetis", ["teacher"]),
    "demo.guru.b": ("Guru Sintetis B", ["teacher"]),
    "demo.siswa.a": ("Siswa Sintetis A", ["student"]),
    "demo.siswa.b": ("Siswa Sintetis B", ["student"]),
    "demo.semua": ("Akun Uji Multiperan", [role for role in ROLES if role not in {"operator", "platform_admin"}]),
    "demo.tanpa.peran": ("Akun Uji Tanpa Peran", []),
    "demo.nonaktif": ("Akun Uji Nonaktif", ["student"]),
}


class Command(BaseCommand):
    help = "Muat data SINTETIS secara idempoten. Tidak membuat relasi wali atau isi layanan."

    def add_arguments(self, parser):
        parser.add_argument("--account", choices=DEMO_USERS, help="Hanya pastikan satu akun demo; jangan menyentuh data akademik.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.ENABLE_DEMO_DATA:
            raise CommandError("Data demo dinonaktifkan. Aktifkan ENABLE_DEMO_DATA hanya pada lingkungan sintetis lokal.")
        User = get_user_model()
        if User.objects.filter(username__in=['demo.ibu','demo.wali','demo.wali.lain','demo.bk.penyetuju']).exists():
            from modules.accounts.demo import reconcile_bk_accounts
            reconcile_bk_accounts()
        selected = {options["account"]: DEMO_USERS[options["account"]]} if options.get("account") else DEMO_USERS
        existing = User.objects.filter(username__in=selected)
        if existing.filter(is_demo=False).exists():
            raise CommandError("Nama akun demo berbenturan dengan akun yang bukan sintetis. Tidak ada perubahan disimpan.")
        password = os.environ.get("DEMO_PASSWORD")
        missing = set(selected) - set(existing.values_list("username", flat=True))
        if missing:
            password = password or getpass.getpass("Kata sandi lokal untuk akun demo baru (minimal 12 karakter): ")
            try:
                for username in missing:
                    validate_password(password, User(username=username))
            except ValidationError as exc:
                raise CommandError(" ".join(exc.messages)) from exc
        setup_roles()
        users = {}
        for username, (label, roles) in selected.items():
            user, created = User.objects.get_or_create(username=username, defaults={
                "first_name": label, "is_demo": True, "is_staff": username in {"demo.operator", "demo.admin"},
                "is_active": username != "demo.nonaktif",
            })
            if created:
                user.set_password(password)
                user.save()
                user.groups.set(Group.objects.filter(name__in=roles))
            # Re-running never resets credentials, privileges or edited accounts.
            users[username] = user
        if options.get("account"):
            self.stdout.write(self.style.SUCCESS("Akun sintetis diperiksa/dibuat. Akun lama dan data akademik tidak diubah."))
            return
        year, _ = AcademicYear.objects.get_or_create(name="DEMO 2026/2027 — sintetis", defaults={"starts_on": date(2026, 7, 1), "ends_on": date(2027, 6, 30)})
        semester, _ = Semester.objects.get_or_create(academic_year=year, name="Semester contoh", defaults={
            "starts_on": date(2026, 7, 1), "ends_on": date(2026, 12, 31),
            "is_current": not Semester.objects.filter(is_current=True).exists(),
        })
        classes = [ClassGroup.objects.get_or_create(academic_year=year, name=f"DEMO Kelas {letter}")[0] for letter in "AB"]
        subject, _ = Subject.objects.get_or_create(code="DEMO-MAPEL", defaults={"name": "Mata pelajaran sintetis"})
        for suffix, group in zip("ab", classes):
            profile, _ = StudentProfile.objects.get_or_create(user=users[f"demo.siswa.{suffix}"])
            Enrollment.objects.get_or_create(student=profile, class_group=group)
        TeachingAssignment.objects.get_or_create(teacher=users["demo.guru"], class_group=classes[0], subject=subject, semester=semester)
        TeachingAssignment.objects.get_or_create(teacher=users["demo.guru.b"], class_group=classes[1], subject=subject, semester=semester)
        self.stdout.write(self.style.SUCCESS("Data SINTETIS tersedia. Akun baru memakai sandi lokal; akun lama tidak diubah. Tidak ada relasi wali yang dibuat."))
