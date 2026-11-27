"""Sondas de QA para respaldos, restauración y rendimiento."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO
import json
from math import ceil
from time import perf_counter
from uuid import uuid4

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfWriter
from rest_framework.test import APIClient

from clinic.models import AttachmentContent, Audit, ClinicalNote, Encounter, Patient, Role, User


PROBE_FILE = "qa-respaldo.pdf"


def client_for(role):
    user = User.objects.get(username=role, role=role, is_active=True)
    client = APIClient(HTTP_HOST="localhost")
    client.force_authenticate(user)
    return client


def check(response, expected):
    if response.status_code != expected:
        raise CommandError(f"El escenario esperaba HTTP {expected} y obtuvo {response.status_code}.")
    return response.data


def backup_probe():
    if AttachmentContent.objects.filter(attachment__filename=PROBE_FILE).exists():
        return
    patient = Patient.objects.get(document_number="00000001", document_type="DNI")
    admission, triage, doctor, lab = [client_for(role) for role in (Role.ADMISSION, Role.TRIAGE, Role.DOCTOR, Role.LAB)]
    visit = check(admission.post(reverse("encounters"), {"patient_id": str(patient.pk)}, format="json"), 201)["id"]
    check(triage.post(reverse("triage", args=[visit]), {
        "measured_at": timezone.now().isoformat(), "systolic": 118, "diastolic": 74, "pulse": 72,
        "respiratory_rate": 16, "temperature": "36.5", "oxygen_saturation": "98.0", "weight": "62.50", "height": "163.0",
    }, format="json"), 201)
    order = check(doctor.post(reverse("encounter-orders", args=[visit]), {
        "kind": "lab", "description": "Examen ficticio para verificación de respaldo",
    }, format="json"), 201)["id"]
    stream = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=250, height=300)
    pdf.write(stream)
    check(lab.post(reverse("exam-results", args=[order]), {
        "confirm_signature": True, "interpretation": "Resultado ficticio del escenario de respaldo",
        "files": [SimpleUploadedFile(PROBE_FILE, stream.getvalue(), "application/pdf")],
    }, format="multipart"), 201)
    check(doctor.put(reverse("draft", args=[visit]), {
        "anamnesis": "Escenario ficticio de restauración.", "diagnoses": ["J00"], "treatment": "Observación de prueba.",
    }, format="json"), 200)
    check(doctor.post(reverse("clinical-notes", args=[visit]), {"confirm_signature": True}, format="json"), 201)


def backup_state():
    asset = AttachmentContent.objects.select_related("attachment__result__order").get(attachment__filename=PROBE_FILE)
    listed = sha256(bytes(asset.data)).hexdigest()
    doctor = client_for(Role.DOCTOR)
    response = doctor.get(reverse("attachment-download", args=[asset.pk]))
    if response.status_code != 200:
        raise CommandError("El adjunto restaurado no se puede descargar.")
    if listed != asset.attachment.digest or listed != sha256(b"".join(response.streaming_content)).hexdigest():
        raise CommandError("La huella del adjunto no coincide con los datos restaurados.")
    encounter_id = asset.attachment.result.order.encounter_id
    note = ClinicalNote.objects.get(encounter_id=encounter_id, version=1)
    return {
        "patients": Patient.objects.count(), "encounters": Encounter.objects.count(),
        "notes": ClinicalNote.objects.count(), "case_audit_events": Audit.objects.filter(target=str(encounter_id)).count(),
        "attachment_bytes": asset.attachment.size, "attachment_sha256": listed, "note_sha256": note.digest,
    }


def benchmark(workers, operations, size):
    admission = User.objects.get(username=Role.ADMISSION, role=Role.ADMISSION)
    base = date(1970, 1, 1)
    source = uuid4().hex[:8]
    Patient.objects.bulk_create([
        Patient(
            first_name="Persona de carga", last_name=f"Ficticia {source} {index}", birth_date=base + timedelta(days=index % 17000),
            sex=Patient.Sex.UNKNOWN, nationality="Peruana", address="Dirección ficticia",
            coverage=Patient.Coverage.PRIVATE, created_by=admission,
        )
        for index in range(size)
    ], batch_size=500)

    def invoke(index):
        try:
            client = APIClient(HTTP_HOST="localhost")
            client.force_authenticate(admission)
            start = perf_counter()
            if index % 2 == 0:
                response = client.get(reverse("patients"), {"q": f"Ficticia {source}"})
                status = 200
                if response.status_code == status and response.data["count"] != size:
                    raise CommandError("La búsqueda no recuperó el conjunto de carga esperado.")
                action = "search"
            else:
                response = client.post(reverse("patients"), {
                    "first_name": "Persona de registro", "last_name": f"Lote ficticio {source} {index}",
                    "birth_date": (date(2020, 1, 1) + timedelta(days=index)).isoformat(),
                    "sex": "unknown", "nationality": "Peruana", "address": "Dirección ficticia",
                    "coverage": "PARTICULAR", "duplicate_reason": "Registro sintético del ensayo de carga.",
                }, format="json")
                status = 201
                action = "create"
            elapsed = (perf_counter() - start) * 1000
            return action, elapsed, response.status_code == status
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        answers = list(pool.map(invoke, range(operations)))
    result = {"workers": workers, "operations": operations, "new_seed_patients": size, "total_patients": Patient.objects.count()}
    for action in ("search", "create"):
        rows = [(ms, ok) for key, ms, ok in answers if key == action]
        values = sorted(ms for ms, _ in rows)
        result[action] = {
            "requests": len(values), "errors": sum(not ok for _, ok in rows),
            "p50_ms": round(values[ceil(len(values) * .50) - 1], 2),
            "p95_ms": round(values[ceil(len(values) * .95) - 1], 2), "max_ms": round(values[-1], 2),
        }
    if any(result[action]["errors"] for action in ("search", "create")):
        raise CommandError(json.dumps(result))
    return result


class Command(BaseCommand):
    help = "Pruebas reproducibles de carga y respaldo en una base de demostración."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["prepare-backup", "verify-backup", "benchmark"])
        parser.add_argument("--workers", type=int, default=8)
        parser.add_argument("--operations", type=int, default=100)
        parser.add_argument("--patients", type=int, default=1000)

    def handle(self, *args, **options):
        if not settings.ALLOW_DEMO_DATA:
            raise CommandError("Usa una base de QA con ALLOW_DEMO_DATA habilitado y datos ficticios.")
        action = options["action"]
        if action == "benchmark":
            workers, operations, patients = (options[key] for key in ("workers", "operations", "patients"))
            if not (1 <= workers <= 32 and 2 <= operations <= 500 and 1 <= patients <= 10000):
                raise CommandError("Usa 1–32 hilos concurrentes, 2–500 solicitudes y 1–10000 pacientes.")
            result = benchmark(workers, operations, patients)
        else:
            if action == "prepare-backup":
                backup_probe()
            result = backup_state()
        self.stdout.write(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
