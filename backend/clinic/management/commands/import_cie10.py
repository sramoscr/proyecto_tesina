"""Carga del catálogo oficial del MINSA y aplicación de ceses."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from urllib.error import URLError
from urllib.request import urlopen
from zipfile import BadZipFile

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from clinic.common import transaction_lock
from clinic.models import DiagnosisCode


MINSA_XLSX = "https://files.minsa.gob.pe/s/szimSEZTwFrQR25/download"
EDITION = "MINSA REUNIS / RM 447-2024"
REMOVED = {
    "I840", "I841", "I842", "I843", "I844", "I845", "I846", "I847", "I848", "I849",
    "F640", "F641", "F642", "F648", "F649", "F651", "F661", "A90X", "A91X", "U069",
}
ROW = re.compile(r"^\s*([A-Z][0-9]{2}[A-Z0-9]{0,7})\s*[-–]\s*(.+)$")
MAX_WORKBOOK = 10 * 1024 * 1024


def read_catalog(raw):
    """Extrae los códigos de la hoja vigente y comprueba que el catálogo esté completo."""

    workbook = load_workbook(BytesIO(raw), read_only=True, data_only=True)
    try:
        sheet = workbook["VOLUMEN VIGENTE"]
        rows = {}
        for cell, *_ in sheet.values:
            if match := ROW.fullmatch(" ".join(str(cell).split())):
                code, description = match.groups()
                if code in rows and description != rows[code]:
                    raise CommandError(f"El catálogo contiene descripciones contradictorias para {code}.")
                rows[code] = description
        if not {"A0090", "A09X3", "J00", "E114"} <= rows.keys() or len(rows) < 10000:
            raise CommandError("El archivo no parece ser el catálogo oficial completo con las adiciones.")
        return rows
    finally:
        workbook.close()


class Command(BaseCommand):
    help = "Importa el catálogo CIE-10 vigente de REUNIS y aplica los ceses de la RM 447-2024."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, help="Copia local de CIE10_MINSA_OFICIAL.xlsx.")

    def handle(self, *args, **options):
        try:
            if path := options["file"]:
                with path.open("rb") as stream:
                    raw = stream.read(MAX_WORKBOOK + 1)
            else:
                with urlopen(MINSA_XLSX, timeout=30) as stream:
                    raw = stream.read(MAX_WORKBOOK + 1)
            if len(raw) > MAX_WORKBOOK:
                raise CommandError("El catálogo supera el tamaño esperado.")
            codes = read_catalog(raw)
        except (OSError, URLError, KeyError, BadZipFile, InvalidFileException) as exc:
            raise CommandError(f"No se pudo leer el Excel oficial del MINSA: {exc}") from exc

        with transaction.atomic():
            transaction_lock(4003)
            DiagnosisCode.objects.bulk_create(
                [
                    DiagnosisCode(code=code, description=description, active=code not in REMOVED, edition=EDITION)
                    for code, description in codes.items()
                ],
                update_conflicts=True,
                update_fields=["description", "active", "edition"],
                unique_fields=["code"],
                batch_size=1000,
            )
            DiagnosisCode.objects.exclude(pk__in=codes).filter(active=True).update(active=False)
        self.stdout.write(self.style.SUCCESS(
            f"{len(codes)} códigos importados; {len(REMOVED)} ceses aplicados. SHA-256: {sha256(raw).hexdigest()}"
        ))
