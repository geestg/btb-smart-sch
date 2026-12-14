from django.conf import settings
from django.contrib.admin.models import ADDITION,LogEntry
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from modules.accounts.models import User
from modules.academics.models import TeachingAssignment
from modules.learning.models import ReviewGrant


class Command(BaseCommand):
    help='Mandat peninjauan Kurikulum sintetis terbatas A/B; tidak mengubah akun, jawaban atau nilai.'
    @transaction.atomic
    def handle(self,*args,**options):
        if not settings.ENABLE_DEMO_DATA:raise CommandError('Hanya lingkungan sintetis lokal.')
        user=User.objects.filter(username='demo.kurikulum',is_demo=True,is_active=True,groups__name='curriculum').first()
        actor=User.objects.filter(username='demo.admin',is_demo=True,is_active=True).first()
        if not user or not actor:raise CommandError('Akun demo.kurikulum dan demo.admin aktif diperlukan; tidak diaktifkan ulang otomatis.')
        scope=TeachingAssignment.objects.filter(teacher__username__in=['demo.guru','demo.guru.b'],subject__code='DEMO-MAPEL',
            class_group__name__in=['DEMO Kelas A','DEMO Kelas B'],class_group__academic_year__name='DEMO 2026/2027 — sintetis',semester__name='Semester contoh',is_active=True)
        if scope.count()!=2:raise CommandError('Dua penugasan demo A/B belum lengkap; tidak mengarang penugasan akademik.')
        count=0
        for course in scope:
            grant,created=ReviewGrant.objects.get_or_create(user=user,teaching_assignment=course,defaults={'granted_by':actor})
            if created:
                count+=1
                LogEntry.objects.log_actions(user_id=actor.pk,queryset=ReviewGrant.objects.filter(pk=grant.pk),action_flag=ADDITION,
                    change_message=[{'added':{'name':'Mandat Kurikulum sintetis','object':'Instruksi pemilik: peninjauan rencana/rekap pada penugasan DEMO ini saja, tanpa jawaban, perubahan nilai atau BK'}}])
        self.stdout.write(f'{count} mandat peninjauan sintetis baru; sandi/mandat lama tidak direset atau diaktifkan ulang.')
