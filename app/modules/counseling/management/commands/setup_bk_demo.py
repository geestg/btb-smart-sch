from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from modules.academics.models import ClassGroup
from modules.counseling.models import Mandate


class Command(BaseCommand):
    help = "Mandat sintetis BK terbatas pada kelas DEMO; tidak mengubah peran/sandi atau mandat lama."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.ENABLE_DEMO_DATA:
            raise CommandError("Mandat demo hanya untuk lingkungan sintetis yang diaktifkan.")
        User = get_user_model()
        approver = User.objects.filter(username="demo.admin", is_demo=True, is_active=True).first()
        if not approver:
            raise CommandError("Akun administrasi sintetis aktif belum tersedia. Tidak ada perubahan disimpan.")
        plans = [("demo.bk", "B", ["guardians"], "Verifikator relasi sintetis"), ("demo.bk", "A", ["report", "verify", "support", "correct", "private", "guardians", "letters", "decide", "publish", "sign_letter"], "BK sintetis"),
                 ("demo.guru", "A", ["report"], "Pelapor sintetis"),
                 ("demo.guru.b", "B", ["support"], "Wali kelas sintetis (bukan turunan penugasan mengajar)")]
        created_count = 0
        for name, suffix, caps, unit in plans:
            user = User.objects.filter(username=name, is_demo=True, is_active=True).first()
            group = ClassGroup.objects.filter(name=f"DEMO Kelas {suffix}", academic_year__name="DEMO 2026/2027 — sintetis").first()
            if not user or not group:
                raise CommandError("Akun/kelas sintetis belum lengkap. Siapkan akun satu-per-satu tanpa mereset data lama.")
            for cap in caps:
                grant, created = Mandate.objects.get_or_create(user=user, capability=cap, class_group=group, defaults={"unit": unit, "granted_by": approver})
                if created:
                    created_count += 1
                    LogEntry.objects.log_actions(user_id=approver.pk, queryset=Mandate.objects.filter(pk=grant.pk), action_flag=ADDITION,
                        change_message=[{"added": {"name": "Mandat BK sintetis", "object": f"{name}: {cap} / DEMO Kelas {suffix}; penyiapan lokal atas instruksi pemilik, bukan pengesahan kewenangan sekolah"}}])
        self.stdout.write(f"{created_count} mandat sintetis baru dicatat; mandat lama, peran dan sandi tidak diubah. Tidak membuat kasus siswa.")
