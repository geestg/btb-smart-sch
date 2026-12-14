from django.core.management.base import BaseCommand
from django.db import transaction
from modules.accounts.roles import setup_roles


class Command(BaseCommand):
    help = "Siapkan peran fondasi dan izin operator secara idempoten; tidak membuat akun atau kata sandi."

    @transaction.atomic
    def handle(self, *args, **options):
        setup_roles()
        self.stdout.write(self.style.SUCCESS("Peran fondasi telah disiapkan."))
