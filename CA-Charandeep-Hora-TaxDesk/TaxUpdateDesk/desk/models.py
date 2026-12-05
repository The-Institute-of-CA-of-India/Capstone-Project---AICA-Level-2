from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone
from .crypto import EncryptedField

NS = "Not specified in the document"
HEADS = [("IT", "Income Tax"), ("GST", "GST")]
AUTHORITIES = [(a, a) for a in ["CBDT", "CBIC", "GSTN", "GST Council", "Gazette", "PIB"]]
TYPES = [(t, t) for t in ["Notification", "Circular", "Instruction", "Order", "Press release", "Advisory",
                          "Central Tax", "Central Tax (Rate)", "Integrated Tax", "Integrated Tax (Rate)",
                          "UT Tax", "UT Tax (Rate)", "Compensation Cess"]]
ACTS = [(a, a) for a in ["Income-tax Act, 2025", "Income-tax Act, 1961", "Both Income-tax Acts",
                         "GST law", NS]]
IMPACTS = [("High", "High"), ("Medium", "Medium"), ("Low", "Low")]
INDUSTRIES = ["Hotels", "Trader", "Manufacturers", "Mining", "Service Provider", "Real Estate",
              "Restaurants", "Ecommerce", "Others"]
STATES = [("new", "New"), ("amended", "Amended"), ("withdrawn", "Withdrawn")]

class TwoStep(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    secret = EncryptedField(blank=True)
    confirmed = models.BooleanField(default=False)
    last_step = models.BigIntegerField(default=0)
    backups = models.TextField(blank=True)

class Tag(models.Model):
    name = models.CharField(max_length=40, unique=True)
    class Meta:
        ordering = ["id"]
    def __str__(self):
        return self.name

class Source(models.Model):
    name = models.CharField(max_length=60)
    url = models.URLField()
    method = models.CharField(max_length=60)
    last_checked = models.DateTimeField(null=True, blank=True)
    failed = models.BooleanField(default=False)
    message = models.CharField(max_length=200, blank=True)
    automated = models.BooleanField(default=False)

    @property
    def alert(self):
        if not self.automated:
            return False
        hours = 48 if self.method.startswith("Imported") else 2
        stale = not self.last_checked or timezone.now() - self.last_checked > timedelta(hours=hours)
        return self.failed or stale

class Update(models.Model):
    head = models.CharField(max_length=3, choices=HEADS)
    authority = models.CharField("Source", max_length=20, choices=AUTHORITIES)
    type = models.CharField(max_length=30, choices=TYPES)
    number = models.CharField(max_length=80)
    subject = models.CharField(max_length=250)
    act = models.CharField(max_length=40, choices=ACTS, default=NS)
    issue_date = models.DateField()
    captured = models.DateTimeField(auto_now_add=True)
    official_link = models.URLField(max_length=500, blank=True)
    pdf = models.FileField(upload_to="pdf/", blank=True)
    pdf_text = models.TextField(blank=True)
    needs_manual_review = models.BooleanField(default=False)
    state = models.CharField(max_length=10, choices=STATES, default="new")
    industries = models.ManyToManyField(Tag, blank=True, verbose_name="Industry")
    related = models.ManyToManyField("self", blank=True)
    is_sample = models.BooleanField(default=False)
    collected = models.BooleanField(default=False)
    pdf_hash = models.CharField(max_length=64, blank=True, db_index=True)
    rechecked = models.DateTimeField(null=True, blank=True)
    class Meta:
        ordering = ["-issue_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["authority", "type", "number", "issue_date"],
                                               name="no_duplicate_update")]

class Summary(models.Model):
    update = models.OneToOneField(Update, on_delete=models.CASCADE, related_name="summary")
    subject_line = models.CharField(max_length=250)
    old_position = models.TextField(default=NS)
    new_position = models.TextField(default=NS)
    effective_date = models.CharField(max_length=100, default=NS)
    due_date = models.DateField(null=True, blank=True)
    affected = models.TextField(default=NS)
    action = models.TextField(default=NS)
    sections = models.CharField(max_length=250, default=NS)
    rules = models.CharField(max_length=250, default=NS)
    forms = models.CharField(max_length=250, default=NS)
    supersedes = models.CharField(max_length=250, default=NS)
    impact = models.CharField(max_length=6, choices=IMPACTS, default="Medium")
    impact_reason = models.TextField(default=NS)
    learning_points = models.TextField(blank=True)
    plain_summary = models.TextField("Plain-language summary for clients", blank=True)
    drafted = models.BooleanField(default=False)
    warnings = models.TextField(blank=True)
    approved = models.BooleanField(default=False)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    approved_at = models.DateTimeField(null=True, blank=True)

class UserState(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    update = models.ForeignKey(Update, on_delete=models.CASCADE)
    read = models.BooleanField(default=False)
    important = models.BooleanField(default=False)
    nickname = models.CharField(max_length=80, blank=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "update"], name="one_state")]

class Note(models.Model):
    update = models.ForeignKey(Update, on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    text = models.TextField()
    created = models.DateTimeField(auto_now_add=True)

class Client(models.Model):
    name = models.CharField(max_length=120)
    email = EncryptedField(blank=True)
    mobile = EncryptedField(blank=True)
    profiles = models.ManyToManyField(Tag, blank=True, verbose_name="Industry")
    consent_email = models.DateField("Email consent given on", null=True, blank=True)
    consent_whatsapp = models.DateField("WhatsApp consent given on", null=True, blank=True)
    consent_method = models.CharField("How consent was recorded", max_length=120, blank=True)
    opted_out = models.DateField("Opted out on", null=True, blank=True)
    is_sample = models.BooleanField(default=False)
    class Meta:
        ordering = ["name"]
    def can_receive(self, channel):
        if self.opted_out:
            return False
        if channel == "email":
            return bool(self.consent_email and self.email)
        return bool(self.consent_whatsapp and self.mobile)

class Template(models.Model):
    kind = models.CharField(max_length=6, choices=[("staff", "Staff"), ("client", "Client")], unique=True)
    subject = models.CharField(max_length=200)
    opening = models.TextField()
    item = models.TextField("Block repeated for each update")
    signature = models.TextField()
    disclaimer = models.TextField(blank=True)

class SendLog(models.Model):
    client = models.ForeignKey(Client, null=True, on_delete=models.SET_NULL)
    recipient = models.CharField(max_length=150)
    channel = models.CharField(max_length=10)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    updates = models.ManyToManyField(Update)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    at = models.DateTimeField(auto_now_add=True)
    result = models.CharField(max_length=60)
    class Meta:
        ordering = ["-at"]
