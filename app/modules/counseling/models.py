from django.conf import settings
from django.db import models
from django.db.models import Q


class RegulationVersion(models.Model):
    label = models.CharField(max_length=120)
    year = models.PositiveSmallIntegerField()
    source_sha256 = models.CharField(max_length=64, unique=True)
    content_sha256 = models.CharField(max_length=64)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["active"], condition=Q(active=True), name="bk_one_active_regulation")]

    def __str__(self):
        return self.label


class RegulationSection(models.Model):
    version = models.ForeignKey(RegulationVersion, on_delete=models.PROTECT, related_name="sections")
    code = models.CharField(max_length=30)
    title = models.CharField(max_length=200)
    body = models.TextField()
    pdf_page = models.PositiveSmallIntegerField()
    printed_page = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["pdf_page"]
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="bk_section_unique")]


class RegulationTopic(models.Model):
    version = models.ForeignKey(RegulationVersion, on_delete=models.PROTECT, related_name="topics")
    slug = models.SlugField(max_length=60)
    code = models.CharField(max_length=30)
    title = models.CharField(max_length=200)
    position = models.PositiveSmallIntegerField()
    blocks = models.JSONField(default=list)
    source_pages = models.JSONField(default=list)
    search_text = models.TextField()
    content_sha256 = models.CharField(max_length=64)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["version", "slug"], name="bk_topic_version_unique")]


class ViolationRule(models.Model):
    version = models.ForeignKey(RegulationVersion, on_delete=models.PROTECT, related_name="rules")
    code = models.CharField(max_length=8)
    group = models.CharField(max_length=1, choices=[("A", "A"), ("B", "B"), ("C", "C")])
    text = models.TextField()
    points = models.PositiveSmallIntegerField(null=True, blank=True)
    printed_page = models.PositiveSmallIntegerField()
    pdf_page = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["version", "code"], name="bk_rule_unique"),
            models.CheckConstraint(condition=Q(group="A", points__isnull=True) | Q(group__in=["B", "C"], points__isnull=False, points__gt=0), name="bk_rule_group_points")]

    def __str__(self):
        return f"{self.code} · {self.text}"


class Mandate(models.Model):
    class Capability(models.TextChoices):
        REPORT = "report", "Melaporkan"
        VERIFY = "verify", "Memverifikasi"
        SUPPORT = "support", "Mencatat pembinaan"
        CORRECT = "correct", "Mengoreksi / membatalkan"
        DECIDE = "decide", "Memutuskan tindakan"
        PUBLISH = "publish", "Menyetujui / menarik publikasi"
        PRIVATE = "private", "Membaca / mencatat konseling privat"
        GUARDIANS = "guardians", "Memverifikasi relasi Orang Tua"
        LETTERS = "letters", "Menyiapkan / memproses surat"
        SIGN_LETTER = "sign_letter", "Mengesahkan / menarik surat"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="Akun petugas")
    capability = models.CharField("Kewenangan", max_length=12, choices=Capability.choices)
    class_group = models.ForeignKey("academics.ClassGroup", null=True, blank=True, on_delete=models.PROTECT, verbose_name="Kelas yang ditugaskan")
    student = models.ForeignKey("academics.StudentProfile", null=True, blank=True, on_delete=models.PROTECT, verbose_name="Siswa yang ditugaskan")
    unit = models.CharField("Unit / mandat", max_length=100)
    is_active = models.BooleanField("Aktif", default=True)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bk_grants", editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "mandat BK terbatas"
        verbose_name_plural = "mandat BK terbatas"
        constraints = [models.CheckConstraint(condition=Q(class_group__isnull=False, student__isnull=True) | Q(class_group__isnull=True, student__isnull=False), name="bk_mandate_one_scope"),
            models.UniqueConstraint(fields=["user", "capability", "class_group"], condition=Q(class_group__isnull=False), name="bk_mandate_class_unique"),
            models.UniqueConstraint(fields=["user", "capability", "student"], condition=Q(student__isnull=False), name="bk_mandate_student_unique")]

    def __str__(self):
        return f"{self.user} · {self.get_capability_display()} · {self.unit}"


class Incident(models.Model):
    student = models.ForeignKey("academics.StudentProfile", on_delete=models.PROTECT, related_name="bk_incidents")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    token = models.UUIDField(unique=True)
    status = models.CharField(max_length=16, choices=[("draft", "Draf"), ("pending_review", "Menunggu pemeriksaan"), ("verified", "Terverifikasi"), ("rejected", "Ditolak"), ("voided", "Dibatalkan")], default="draft")
    revision = models.PositiveIntegerField(default=1)
    current_content = models.ForeignKey("IncidentRevision", null=True, on_delete=models.PROTECT, related_name="current_for")
    publication_state = models.CharField(max_length=16, choices=[("unpublished", "Belum dipublikasikan"), ("pending", "Menunggu persetujuan"), ("published", "Disetujui untuk siswa"), ("withdrawn", "Ditarik")], default="unpublished")
    current_publication = models.ForeignKey("Publication", null=True, on_delete=models.PROTECT, related_name="current_for")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        constraints = [models.CheckConstraint(condition=Q(status__in=["draft", "pending_review", "verified", "rejected", "voided"]), name="bk_incident_status_valid")]


class IncidentRevision(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="contents")
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    occurred_on = models.DateField()
    location = models.CharField(max_length=200)
    narrative = models.TextField(max_length=15000)
    rule = models.ForeignKey(ViolationRule, on_delete=models.PROTECT)
    rule_code = models.CharField(max_length=8)
    rule_text = models.TextField()
    points = models.PositiveSmallIntegerField(null=True, blank=True)
    special_context = models.CharField(max_length=20, default="general")
    repeat_assessment = models.CharField(max_length=10, default="unknown")
    repeat_reference = models.CharField(max_length=1000, blank=True)
    attachment = models.ForeignKey("materials.Attachment", null=True, blank=True, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["incident", "number"], name="bk_incident_revision_unique")]


class FollowUp(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="followups")
    text = models.TextField(max_length=10000)
    next_on = models.DateField(null=True, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class Decision(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="decisions")
    kind = models.CharField(max_length=16, choices=[("guidance", "Pembinaan / peringatan"), ("suspension", "Skorsing"), ("return", "Pengembalian kepada orang tua"), ("other", "Tindakan lain sesuai mandat")])
    text = models.TextField(max_length=10000)
    source_reference = models.CharField(max_length=1000)
    completed_on = models.DateField(null=True, blank=True)
    execution_evidence = models.CharField(max_length=1000, blank=True)
    replaces = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class PublicationProposal(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="proposals")
    content_revision = models.ForeignKey(IncidentRevision, on_delete=models.PROTECT)
    summary = models.TextField(max_length=5000)
    follow_up = models.TextField(max_length=5000, blank=True)
    decision_summary = models.TextField(max_length=5000, blank=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class Publication(models.Model):
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="publications")
    proposal = models.ForeignKey(PublicationProposal, on_delete=models.PROTECT)
    summary = models.TextField(max_length=5000)
    follow_up = models.TextField(max_length=5000, blank=True)
    decision_summary = models.TextField(max_length=5000, blank=True)
    rule_code = models.CharField(max_length=8)
    rule_text = models.TextField()
    points = models.PositiveSmallIntegerField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    approved_at = models.DateTimeField(auto_now_add=True)


class CaseAction(models.Model):
    token = models.UUIDField(unique=True)
    incident = models.ForeignKey(Incident, on_delete=models.PROTECT, related_name="actions")
    kind = models.CharField(max_length=20)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    before = models.JSONField()
    after = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class PrivateNote(models.Model):
    student = models.ForeignKey("academics.StudentProfile", on_delete=models.PROTECT, related_name="private_counseling")
    text = models.TextField(max_length=15000)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    reason = models.CharField(max_length=200)
    token = models.UUIDField(unique=True)
    replaces = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT, related_name="superseded_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class GuardianPublication(models.Model):
    incident = models.ForeignKey(Incident,on_delete=models.PROTECT,related_name="guardian_publications")
    content_revision = models.ForeignKey(IncidentRevision,on_delete=models.PROTECT)
    replaces = models.ForeignKey("self",null=True,blank=True,on_delete=models.PROTECT)
    token = models.UUIDField(unique=True)
    summary = models.TextField(max_length=5000)
    follow_up = models.TextField(max_length=5000,blank=True)
    decision_summary = models.TextField(max_length=5000,blank=True)
    rule_code = models.CharField(max_length=8)
    rule_text = models.TextField()
    points = models.PositiveSmallIntegerField(null=True,blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name="approved_guardian_publications")
    approved_at = models.DateTimeField(auto_now_add=True)
    reason = models.CharField(max_length=300)
    withdrawn_at = models.DateTimeField(null=True,blank=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name="withdrawn_guardian_publications")
    withdrawal_reason = models.CharField(max_length=300,blank=True)

    class Meta:
        ordering=["-approved_at","-pk"]
        constraints=[models.UniqueConstraint(fields=["incident"],condition=Q(withdrawn_at__isnull=True),name="bk_one_guardian_publication")]


class FollowUpReview(models.Model):
    student = models.ForeignKey("academics.StudentProfile",on_delete=models.PROTECT)
    incident = models.ForeignKey(Incident,on_delete=models.PROTECT)
    event_key = models.CharField(max_length=80,unique=True)
    before_total = models.PositiveIntegerField()
    after_total = models.PositiveIntegerField()
    fingerprint = models.CharField(max_length=64)
    references = models.JSONField(default=list)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT)
    resolved_at = models.DateTimeField(null=True,blank=True)
    resolution = models.TextField(max_length=2000,blank=True)
    resolution_token = models.UUIDField(null=True,blank=True,unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta: ordering=["-created_at","-pk"]


class LetterStage(models.Model):
    student = models.ForeignKey("academics.StudentProfile",on_delete=models.PROTECT,related_name="letter_stages")
    key = models.CharField(max_length=40)
    kind = models.CharField(max_length=16,choices=[("statement40","Pernyataan pertama / 40"),("call50","Panggilan tahap 50–75"),("call90","Panggilan tahap 90"),("special","Tindak lanjut khusus / manual")])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints=[models.UniqueConstraint(fields=["student","key"],name="bk_student_letter_stage")]


class LetterVersion(models.Model):
    stage = models.ForeignKey(LetterStage,on_delete=models.PROTECT,related_name="versions")
    version = models.PositiveIntegerField(default=1)
    revision = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=12,choices=[("draft","Draf"),("authorized","Disahkan dalam aplikasi"),("withdrawn","Ditarik")],default="draft")
    delivery_state = models.CharField(max_length=12,choices=[("not_ready","Belum disahkan"),("pending","Tertunda"),("failed","Gagal diproses"),("sent","Terkirim"),("withdrawn","Ditarik")],default="not_ready")
    number = models.CharField(max_length=100,blank=True)
    letter_date = models.DateField(null=True,blank=True)
    subject = models.CharField(max_length=200,blank=True)
    basis_text = models.TextField(max_length=2500,blank=True)
    body = models.TextField(max_length=5000,blank=True)
    agenda = models.CharField(max_length=1000,blank=True)
    scheduled_at = models.DateTimeField(null=True,blank=True)
    place = models.CharField(max_length=500,blank=True)
    signer_name = models.CharField(max_length=200,blank=True)
    signer_position = models.CharField(max_length=200,blank=True)
    review = models.ForeignKey(FollowUpReview,null=True,blank=True,on_delete=models.PROTECT)
    snapshot = models.JSONField(default=dict)
    source_fingerprint = models.CharField(max_length=64,blank=True)
    recipient_link = models.ForeignKey("accounts.GuardianLink",null=True,blank=True,on_delete=models.PROTECT)
    attachment = models.ForeignKey("materials.Attachment",null=True,blank=True,on_delete=models.PROTECT)
    processing_note = models.CharField(max_length=300,blank=True)
    authorized_by = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name="authorized_bk_letters")
    authorized_at = models.DateTimeField(null=True,blank=True)
    withdrawn_by = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,blank=True,on_delete=models.PROTECT,related_name="withdrawn_bk_letters")
    withdrawn_at = models.DateTimeField(null=True,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering=["-created_at","-pk"]
        constraints=[models.UniqueConstraint(fields=["stage","version"],name="bk_letter_version_unique"),
            models.UniqueConstraint(fields=["number"],condition=~Q(number=""),name="bk_letter_number_unique"),
            models.UniqueConstraint(fields=["stage"],condition=Q(status="authorized"),name="bk_one_active_letter_stage"),
            models.UniqueConstraint(fields=["stage"],condition=Q(status="draft"),name="bk_one_draft_letter_stage")]


class LetterBasis(models.Model):
    letter = models.ForeignKey(LetterVersion,on_delete=models.PROTECT,related_name="basis")
    publication = models.ForeignKey(GuardianPublication,on_delete=models.PROTECT,related_name="letter_basis")
    class Meta: constraints=[models.UniqueConstraint(fields=["letter","publication"],name="bk_letter_basis_unique")]


class LetterDelivery(models.Model):
    letter = models.OneToOneField(LetterVersion,on_delete=models.PROTECT,related_name="delivery")
    guardian = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
    link = models.ForeignKey("accounts.GuardianLink",on_delete=models.PROTECT)
    sent_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True,blank=True)


class LetterEvent(models.Model):
    letter = models.ForeignKey(LetterVersion,on_delete=models.PROTECT,related_name="events")
    token = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL,null=True,on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)
    reason = models.CharField(max_length=300)
    snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering=["-created_at","-pk"]
