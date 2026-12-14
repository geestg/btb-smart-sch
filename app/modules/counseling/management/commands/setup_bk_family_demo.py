from uuid import uuid4
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from modules.accounts.models import User, GuardianLink
from modules.academics.models import StudentProfile
from modules.counseling.family import save_link


class Command(BaseCommand):
    help='Relasi keluarga sintetis terverifikasi untuk BK saja; tidak mengaktifkan kembali relasi yang dicabut.'

    @transaction.atomic
    def handle(self,*args,**options):
        if not settings.ENABLE_DEMO_DATA: raise CommandError('Hanya lingkungan sintetis lokal.')
        actor=User.objects.get(username='demo.bk',is_demo=True,is_active=True)
        from django.core.management import call_command
        call_command('reconcile_bk_demo',stdout=self.stdout)
        guardian=User.objects.get(username='demo.orangtua',is_demo=True,is_active=True)
        student=StudentProfile.objects.get(user__username='demo.siswa.a',user__is_demo=True)
        if not GuardianLink.objects.filter(guardian=guardian,student=student).exists():
            save_link(actor,dict(token=uuid4(),student=student,guardian=guardian,relationship='parent',
                verification_reference='DEMO: relasi Orang Tua sintetis sesuai instruksi pemilik, bukan verifikasi keluarga nyata',reason='Penyiapan relasi demo langsung'))
            self.stdout.write('Satu relasi demo Orang Tua–Siswa A dibuat.')
        else: self.stdout.write('Relasi demo diperiksa; riwayat lama dan pencabutan tetap dihormati.')
