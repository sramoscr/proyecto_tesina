"""Datos ficticios y pasos reutilizables para las pruebas de la API."""

from datetime import date
from io import BytesIO

from django.urls import reverse
from django.utils import timezone
from PIL import Image
from pypdf import PdfWriter
from rest_framework.test import APIClient

from clinic.models import MEDICAL_ROLES, Patient, Role, User


PASSWORD = "Suelo-Lima-QApruebas-43!"
PATIENT = {
    "first_name": "Lucía Elena", "last_name": "Vera Ramos", "birth_date": "1995-05-15",
    "sex": "female", "nationality": "Peruana", "education": "Superior",
    "address": "Av. Ficticia 100", "phone": "900000000", "email": "lucia@example.invalid",
    "coverage": "SIS", "document_type": "DNI", "document_number": "00000001",
}
CONSULTATION = {
    "anamnesis": "Consulta de demostración. Refiere congestión y malestar.",
    "diagnoses": ["J00"], "treatment": "Seguimiento según indicación del médico.",
    "medications": [{"name": "Medicamento de demostración", "directions": "Indicación ficticia", "quantity": 10}],
    "rest_days": 1,
}


def user_factory(role, username=None):
    name = username or role
    return User.objects.create_user(
        username=name, password=PASSWORD, email=f"{name}@example.invalid",
        role=role, first_name="Ficticio", last_name="Villa Norte", birth_date=date(1985, 4, 3),
        nationality="Peruana", education="Superior", address="Dirección de prueba", phone="900000000",
        specialty=str(role) if role in MEDICAL_ROLES else "", cmp="12345" if role in MEDICAL_ROLES else "",
    )


def clients_for(users):
    """Prepara un cliente de API autenticado para cada rol de prueba."""

    clients = {}
    for role, user in users.items():
        clients[role] = APIClient()
        clients[role].force_authenticate(user)
    return clients


def patient_factory(author, **changes):
    return Patient.objects.create(created_by=author, **{**PATIENT, **changes})


def triage_payload():
    return {
        "measured_at": timezone.now().isoformat(),
        "systolic": 118, "diastolic": 74, "pulse": 72, "respiratory_rate": 16,
        "temperature": "36.5", "oxygen_saturation": "98.0", "weight": "62.50", "height": "163.0",
    }


def pdf_fixture():
    stream = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=250, height=300)
    pdf.write(stream)
    return stream.getvalue()


def png_fixture():
    stream = BytesIO()
    Image.new("RGB", (48, 32), color="#000060").save(stream, "PNG")
    return stream.getvalue()


def open_at(clients, patient_id):
    """Confirma una nueva visita sobre la revisión que se acaba de consultar."""
    from uuid import uuid4
    client = clients[Role.ADMISSION]
    history = client.get(reverse("admission-encounters", args=[patient_id]))
    return client.post(reverse("encounters"), {
        "patient_id": str(patient_id), "request_id": str(uuid4()),
        "opening_revision": history.data["opening_revision"], "confirm_new_visit": True,
    }, format="json")


def take_triage(clients, encounter_id):
    return clients[Role.TRIAGE].post(reverse("triage", args=[encounter_id]), triage_payload(), format="json")


def draft(client, encounter_id, **changes):
    return client.put(reverse("draft", args=[encounter_id]), {**CONSULTATION, **changes}, format="json")


def sign(client, encounter_id):
    return client.post(reverse("clinical-notes", args=[encounter_id]), {"confirm_signature": True}, format="json")
