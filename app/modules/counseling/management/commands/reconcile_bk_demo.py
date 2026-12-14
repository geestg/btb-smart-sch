from uuid import uuid4
from django.conf import settings
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from modules.accounts.demo import reconcile_bk_accounts
from modules.accounts.models import User, GuardianLink
from modules.counseling.family import revoke_link
from modules.counseling.models import Mandate


class Command(BaseCommand):
    help='Penyesuaian demo BK atas instruksi pemilik, tanpa reset sandi atau pemindahan surat.'

    @transaction.atomic
    def handle(self,*args,**options):
        if not settings.ENABLE_DEMO_DATA: raise CommandError('Hanya untuk lingkungan sintetis lokal.')
        parent=reconcile_bk_accounts()
        actor=User.objects.get(username='demo.bk',is_demo=True,is_active=True)
        if parent:
            # Keep the established A episode; never infer or move ownership of another account's history.
            for link in GuardianLink.objects.select_related('student__user').filter(is_active=True,guardian=parent):
                if link.student.user.username!='demo.siswa.a':
                    revoke_link(actor,link.pk,{'token':uuid4(),'reason':'Instruksi pemilik: demo Orang Tua hanya terhubung ke Siswa A'})
        for link in GuardianLink.objects.filter(is_active=True,guardian__username__in=['demo.wali','demo.wali.lain','demo.ibu'],guardian__is_demo=True):
            revoke_link(actor,link.pk,{'token':uuid4(),'reason':'Instruksi pemilik: mengakhiri alur relasi pengganti demo lama'})
        for grant in Mandate.objects.filter(user__username='demo.bk.penyetuju',user__is_demo=True,is_active=True):
            grant.is_active=False;grant.save(update_fields=['is_active'])
            LogEntry.objects.log_actions(user_id=actor.pk,queryset=Mandate.objects.filter(pk=grant.pk),action_flag=CHANGE,
                change_message=[{'changed':{'fields':['Instruksi pemilik: mandat akun penyetuju demo lama diakhiri; riwayat tetap']}}])
        self.stdout.write('Identitas dan relasi demo disesuaikan secara idempoten; surat/sandi/aktor historis dipertahankan.')
