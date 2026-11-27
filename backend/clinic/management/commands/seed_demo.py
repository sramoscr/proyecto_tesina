"""Carga repetible de cuentas y datos ficticios para la demo local."""

from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from clinic.common import transaction_lock
from clinic.models import MEDICAL_ROLES, Patient, Role, User


DEMO_PASSWORD = "Ficticio-Villa-Norte-2026!"


class Command(BaseCommand):
    help = "Crea cuentas por rol y un paciente ficticio para la demostración local."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.ALLOW_DEMO_DATA:
            raise CommandError("Habilita DJANGO_DEBUG=1 y ALLOW_DEMO_DATA=1 solo en la base local de demo.")
        transaction_lock(4001)
        for username, role in [(role.value, role) for role in Role] + [("doctor_turno", Role.DOCTOR)]:
            if User.objects.filter(username=username).exists():
                continue
            User.objects.create_user(
                username=username, role=role, password="admin" if role == Role.ADMIN else DEMO_PASSWORD,
                must_change_password=role == Role.ADMIN, email=f"{username}@example.invalid",
                first_name="Demo", last_name=Role(role).label, birth_date=date(1985, 1, 1),
                nationality="Peruana", education="Superior", address="Dirección ficticia",
                phone="900000000", specialty=Role(role).label if role in MEDICAL_ROLES else "",
                cmp=str(99000 + len(username)) if role in MEDICAL_ROLES else "",
            )
        transaction_lock(4002)
        Patient.objects.get_or_create(
            document_type=Patient.Document.DNI, document_number="00000001",
            defaults={
                "first_name": "Lucía", "last_name": "Vera Ramos", "birth_date": date(1995, 5, 15),
                "sex": Patient.Sex.FEMALE, "nationality": "Peruana", "education": "Superior",
                "address": "Dirección ficticia", "coverage": Patient.Coverage.SIS,
                "created_by": User.objects.get(username="admission", role=Role.ADMISSION),
            },
        )
        self.stdout.write(self.style.SUCCESS("Datos ficticios disponibles. Las cuentas existentes se conservaron."))
