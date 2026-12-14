"""Explicit, audited transition of local BK demo identities. Never merge accounts."""
from django.contrib.admin.models import CHANGE, LogEntry
from django.core.management.base import CommandError
from django.db import transaction
from .models import User


def audit_account(actor,account,message):
    LogEntry.objects.log_actions(user_id=actor.pk,queryset=User.objects.filter(pk=account.pk),action_flag=CHANGE,
        change_message=[{'changed':{'fields':[message]}}])


@transaction.atomic
def reconcile_bk_accounts():
    from modules.counseling.models import LetterDelivery
    from .models import GuardianLink
    from django.db import connection
    with connection.cursor() as cursor: cursor.execute('SELECT pg_advisory_xact_lock(%s)',[482083])
    accounts={u.username:u for u in User.objects.select_for_update().filter(username__in=[
        'demo.ibu','demo.orangtua','demo.wali','demo.wali.lain','demo.bk.penyetuju','demo.bk'])}
    if any(not u.is_demo for u in accounts.values()): raise CommandError('Nama demo berbenturan dengan akun bukan sintetis. Tidak ada perubahan.')
    actor=accounts.get('demo.bk')
    if not actor or not actor.is_active: raise CommandError('Akun demo.bk aktif diperlukan; tidak diaktifkan ulang otomatis.')
    old,new=accounts.get('demo.ibu'),accounts.get('demo.orangtua')
    if old and new:
        if GuardianLink.objects.filter(guardian=old).exists() or LetterDelivery.objects.filter(guardian=old).exists():
            raise CommandError('Kedua akun Orang Tua tersedia dan akun lama memiliki riwayat. Tinjau kepemilikan secara manual; tidak menggabungkan atau memindahkan surat.')
    if old and not new:
        old.username='demo.orangtua';old.save(update_fields=['username']);new=old
        audit_account(actor,old,'Instruksi pemilik: demo.ibu menjadi demo.orangtua; ID, sandi, relasi dan surat dipertahankan')
    for name in ['demo.wali','demo.wali.lain','demo.bk.penyetuju','demo.ibu']:
        account=accounts.get(name)
        if account and account!=new and account.is_active:
            account.is_active=False;account.save(update_fields=['is_active'])
            audit_account(actor,account,'Instruksi pemilik: akun demo BK lama dinonaktifkan; riwayat dan sandi tidak dihapus')
    return new
