from django.core.management.base import BaseCommand, CommandError
from django.core.exceptions import ValidationError
from django.db import transaction, connection
from modules.counseling.models import RegulationTopic, RegulationVersion
from modules.counseling.source import SOURCE_SHA
from modules.counseling.topics import build_topics


class Command(BaseCommand):
    help="Siapkan edisi baca bertopik dari PDF/ekstraksi yang cocok; tidak mengubah aturan, snapshot atau edisi lama."
    def add_arguments(self,parser):
        parser.add_argument("--pdf",required=True); parser.add_argument("--text",required=True)

    @transaction.atomic
    def handle(self,*args,**options):
        try: rows=build_topics(options["pdf"],options["text"])
        except (OSError,ValidationError) as exc: raise CommandError(str(exc)) from exc
        with connection.cursor() as cursor: cursor.execute("SELECT pg_advisory_xact_lock(%s)",[482082])
        version=RegulationVersion.objects.filter(source_sha256=SOURCE_SHA).first()
        if not version: raise CommandError("Muat versi aturan yang ditinjau terlebih dahulu.")
        existing=list(version.topics.values(*rows[0].keys()))
        if existing:
            if existing!=rows: raise CommandError("Edisi baca tersimpan berbeda. Tidak menimpa; perlu tinjauan edisi baru.")
            self.stdout.write("25 topik cocok; tidak ada aturan atau edisi yang ditimpa."); return
        for row in rows: RegulationTopic.objects.create(version=version,**row)
        self.stdout.write("25 topik tersimpan; sumber, katalog, kejadian dan riwayat lama tidak diubah.")
