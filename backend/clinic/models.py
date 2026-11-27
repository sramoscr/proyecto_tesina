"""Modelos de usuarios, historias clínicas, atenciones y registros firmados."""

from uuid import uuid4

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class Role(models.TextChoices):
    ADMIN = "admin", "Administrador de usuarios"
    ADMISSION = "admission", "Admisión"
    TRIAGE = "triage", "Triaje"
    DOCTOR = "doctor", "Médico"
    LAB = "lab", "Laboratorio"
    RADIOLOGY = "radiology", "Radiología"
    ULTRASOUND = "ultrasound", "Ecografía"
    PHARMACY = "pharmacy", "Farmacia"
    REPORTS = "reports", "Jefatura"


MEDICAL_ROLES = (Role.DOCTOR, Role.RADIOLOGY, Role.ULTRASOUND)


class User(AbstractUser):
    role = models.CharField(max_length=16, choices=Role.choices)
    birth_date = models.DateField(null=True)
    nationality = models.CharField(max_length=80)
    education = models.CharField(max_length=80)
    address = models.CharField(max_length=250)
    phone = models.CharField(max_length=25)
    specialty = models.CharField(max_length=100, blank=True)
    cmp = models.CharField(max_length=16, blank=True)
    must_change_password = models.BooleanField(default=False)


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class Patient(Record):
    class Document(models.TextChoices):
        DNI = "DNI", "DNI"
        CE = "CE", "Carné de extranjería"

    class Coverage(models.TextChoices):
        SIS = "SIS", "SIS"
        PRIVATE = "PARTICULAR", "Particular"

    class Sex(models.TextChoices):
        FEMALE = "female", "Femenino"
        MALE = "male", "Masculino"
        OTHER = "other", "Otro"
        UNKNOWN = "unknown", "Desconocido"

    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    birth_date = models.DateField(db_index=True)
    sex = models.CharField(max_length=8, choices=Sex.choices)
    nationality = models.CharField(max_length=80)
    education = models.CharField(max_length=80, blank=True)
    address = models.CharField(max_length=250)
    phone = models.CharField(max_length=25, blank=True)
    email = models.EmailField(blank=True)
    coverage = models.CharField(max_length=12, choices=Coverage.choices)
    document_type = models.CharField(max_length=3, choices=Document.choices, blank=True)
    document_number = models.CharField(max_length=20, blank=True)
    created_by = models.ForeignKey(User, on_delete=models.PROTECT)
    opening_revision = models.PositiveBigIntegerField(default=0)

    @property
    def chart_number(self):
        return f"HC-{self.pk.hex.upper()}"

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["document_type", "document_number"],
                condition=~Q(document_number=""),
                name="unique_patient_document",
            ),
            models.CheckConstraint(
                condition=Q(document_type="", document_number="") | (
                    Q(document_type__in=["DNI", "CE"]) & ~Q(document_number="")
                ),
                name="patient_document_pair",
            ),
        ]


class Audit(Record):
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    event = models.CharField(max_length=64, db_index=True)
    target = models.CharField(max_length=64)
    details = models.JSONField(default=dict, blank=True)


class Encounter(Record):
    class Status(models.TextChoices):
        TRIAGE = "triage", "En triaje"
        CONSULTATION = "consultation", "En consulta"
        PENDING = "pending_results", "Resultados pendientes"
        FINISHED = "finished", "Finalizada"
        CLOSED_OLD = "closed_old", "Cerrada por antigüedad"
        CANCELLED_DUPLICATE = "cancelled_duplicate", "Anulada por duplicidad"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="encounters")
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.TRIAGE, db_index=True)
    opened_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    doctor = models.ForeignKey(User, null=True, on_delete=models.PROTECT, related_name="+")
    finished_at = models.DateTimeField(null=True)


class EncounterRequest(Record):
    """Conserva el resultado de cada confirmación administrativa."""

    class Action(models.TextChoices):
        OPEN = "open", "Abrir atención"
        CLOSE = "close_old", "Cerrar por antigüedad"
        CANCEL = "cancel_duplicate", "Anular duplicado"

    class Outcome(models.TextChoices):
        APPLIED = "applied", "Aplicada"
        REJECTED = "rejected", "Rechazada"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    actor = models.ForeignKey(User, on_delete=models.PROTECT)
    action = models.CharField(max_length=24, choices=Action.choices)
    parameters = models.JSONField()
    outcome = models.CharField(max_length=8, choices=Outcome.choices, blank=True, default="")
    code = models.CharField(max_length=32, blank=True, default="")
    resolved_at = models.DateTimeField(null=True)
    encounter = models.ForeignKey(Encounter, on_delete=models.PROTECT, related_name="requests", null=True)
    retained_encounter = models.ForeignKey(Encounter, on_delete=models.PROTECT, related_name="+", null=True)

    class Meta:
        indexes = [models.Index(fields=["patient", "actor", "-resolved_at"], name="enc_request_history_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["encounter"],
                condition=Q(outcome="applied", action__in=["close_old", "cancel_duplicate"]),
                name="unique_applied_adm_change",
            ),
        ]


class Triage(Record):
    encounter = models.OneToOneField(Encounter, on_delete=models.PROTECT, related_name="triage")
    author = models.ForeignKey(User, on_delete=models.PROTECT)
    measured_at = models.DateTimeField()
    systolic = models.PositiveSmallIntegerField()
    diastolic = models.PositiveSmallIntegerField()
    pulse = models.PositiveSmallIntegerField()
    respiratory_rate = models.PositiveSmallIntegerField()
    temperature = models.DecimalField(max_digits=4, decimal_places=1)
    oxygen_saturation = models.DecimalField(max_digits=4, decimal_places=1)
    weight = models.DecimalField(max_digits=6, decimal_places=2)
    height = models.DecimalField(max_digits=5, decimal_places=1)


class DiagnosisCode(models.Model):
    code = models.CharField(max_length=16, primary_key=True)
    description = models.CharField(max_length=500)
    edition = models.CharField(max_length=80)
    active = models.BooleanField(default=True)


class ExamOrder(Record):
    class Kind(models.TextChoices):
        LAB = Role.LAB, "Laboratorio"
        RADIOLOGY = Role.RADIOLOGY, "Radiología"
        ULTRASOUND = Role.ULTRASOUND, "Ecografía"

    encounter = models.ForeignKey(Encounter, on_delete=models.PROTECT, related_name="orders")
    kind = models.CharField(max_length=16, choices=Kind.choices, db_index=True)
    description = models.CharField(max_length=250)
    instructions = models.CharField(max_length=2000, blank=True)
    ordered_by = models.ForeignKey(User, on_delete=models.PROTECT)


class SignedRecord(Record):
    """Base de los registros que conservan el contenido y la huella de una firma de prueba."""

    signer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+")
    signed_at = models.DateTimeField()
    snapshot = models.JSONField()
    digest = models.CharField(max_length=64)

    class Meta:
        abstract = True


class ExamResult(SignedRecord):
    order = models.ForeignKey(ExamOrder, on_delete=models.PROTECT, related_name="results")
    version = models.PositiveIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["order", "version"], name="unique_result_version")]


class Attachment(Record):
    result = models.ForeignKey(ExamResult, on_delete=models.PROTECT, related_name="attachments")
    filename = models.CharField(max_length=120)
    content_type = models.CharField(max_length=40)
    size = models.PositiveIntegerField()
    digest = models.CharField(max_length=64)


class AttachmentContent(models.Model):
    """Mantiene los bytes aparte para consultar metadatos sin cargar el archivo."""

    attachment = models.OneToOneField(Attachment, primary_key=True, on_delete=models.PROTECT)
    data = models.BinaryField()


class ClinicalNote(SignedRecord):
    encounter = models.ForeignKey(Encounter, on_delete=models.PROTECT, related_name="notes")
    version = models.PositiveIntegerField()
    prescription_origin = models.ForeignKey("self", null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["encounter", "version"], name="unique_note_version")]


class ClinicalDraft(models.Model):
    encounter = models.OneToOneField(Encounter, primary_key=True, on_delete=models.PROTECT, related_name="draft")
    author = models.ForeignKey(User, on_delete=models.PROTECT)
    content = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)


class PrescriptionItem(Record):
    note = models.ForeignKey(ClinicalNote, on_delete=models.PROTECT, related_name="medications")
    position = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=200)
    directions = models.CharField(max_length=500)
    quantity = models.PositiveIntegerField()
    dispensed = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0, dispensed__lte=models.F("quantity")),
                name="dispense_within_prescription",
            ),
        ]


class Dispense(SignedRecord):
    note = models.ForeignKey(ClinicalNote, on_delete=models.PROTECT, related_name="deliveries")


class DispenseItem(models.Model):
    delivery = models.ForeignKey(Dispense, on_delete=models.PROTECT, related_name="items")
    prescription = models.ForeignKey(PrescriptionItem, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["delivery", "prescription"], name="unique_delivery_item"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="positive_delivery_quantity"),
        ]
