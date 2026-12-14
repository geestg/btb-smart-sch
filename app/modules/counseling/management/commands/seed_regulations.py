from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from modules.counseling.models import RegulationVersion, RegulationSection, ViolationRule
from modules.counseling.source import parse_source


class Command(BaseCommand):
    help = "Muat sumber internal 2026 yang ditinjau; tidak menimpa versi/aturan lama. PDF tetap di luar image/repo publik."

    def add_arguments(self, parser):
        parser.add_argument("--pdf", required=True)
        parser.add_argument("--catalog", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        try:
            sha, content_hash, rules, sections = parse_source(options["pdf"], options["catalog"])
        except (OSError, ValidationError) as exc:
            raise CommandError(" ".join(exc.messages) if isinstance(exc, ValidationError) else "Sumber lokal belum dapat dibaca.") from exc
        # Serializes seed processes even when no version row exists yet.
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [482081])
        existing = RegulationVersion.objects.filter(source_sha256=sha).first()
        if existing:
            actual_rules = list(existing.rules.values("code", "group", "text", "points", "printed_page", "pdf_page"))
            actual_sections = list(existing.sections.values("code", "title", "body", "pdf_page", "printed_page"))
            if existing.content_sha256 != content_hash or actual_rules != rules or actual_sections != sections:
                raise CommandError("Versi sumber sudah ada dengan isi berbeda. Tidak menimpa catatan lama; perlu tinjauan petugas teknis.")
            self.stdout.write("Versi 2026 sudah cocok. Tidak ada aturan, status aktif atau riwayat yang diubah.")
            return
        version = RegulationVersion.objects.create(label="Buku Pribadi Siswa — Balige 2026", year=2026, source_sha256=sha, content_sha256=content_hash,
            active=not RegulationVersion.objects.filter(active=True).exists())
        for row in rules:
            ViolationRule.objects.create(version=version, **row)
        for row in sections:
            RegulationSection.objects.create(version=version, **row)
        self.stdout.write("Versi 2026 tersimpan: 66 klasifikasi dan 13 bagian sumber berhalaman. Tidak ada kejadian atau relasi wali yang dibuat.")
