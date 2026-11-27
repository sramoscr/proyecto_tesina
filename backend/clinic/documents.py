"""Generación y descarga de PDF a partir de registros firmados."""

from io import BytesIO
from xml.sax.saxutils import escape

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, A5
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from .common import FileView, audit
from .models import ClinicalNote, Dispense, Role


SIGNATURE_LABEL = "Firma de prueba · sin validez legal"
FACILITY = "Centro de Salud Villa del Norte"


def build_pdf(record, kind):
    """Renderiza el documento con los datos preservados en la versión firmada."""

    data = record.snapshot
    page_size = A5 if kind == "delivery" else A4
    margin = 36 if kind == "delivery" else 48
    styles = getSampleStyleSheet()
    styles["Normal"].leading = 14
    styles["Normal"].spaceAfter = 6
    styles["Heading1"].textColor = colors.HexColor("#144C55")
    styles["Code"].leftIndent = 0
    styles["Code"].fontSize = 7
    titles = {"care": "Ficha de atención y receta", "leave": "Descanso médico", "delivery": "Comprobante de dispensación"}
    story = []

    def add(text, style="Normal"):
        story.append(Paragraph(escape(str(text)).replace("\n", "<br/>"), styles[style]))

    add(FACILITY)
    add(titles[kind], "Heading1")
    add(SIGNATURE_LABEL)
    patient = data["patient"]
    add(f"Paciente: {patient['name']}")
    add(f"Historia clínica: {patient['chart_number']}")
    add(f"Fecha de nacimiento: {patient['birth_date']}")
    if patient["document_number"]:
        add(f"{patient['document_type']}: {patient['document_number']}")
    add(f"Atención: {data['encounter_id']}")
    add(f"Firmado el {timezone.localtime(record.signed_at):%Y-%m-%d %H:%M} (Lima) · {data['signer']['name']}")
    if data["signer"]["cmp"]:
        add(f"CMP: {data['signer']['cmp']}")
    story.append(Spacer(1, 10))

    if kind == "care":
        add("Signos vitales", "Heading2")
        vitals = data["triage"]
        add(
            f"PA {vitals['systolic']}/{vitals['diastolic']} mmHg · Pulso {vitals['pulse']} lat/min · "
            f"Respiración {vitals['respiratory_rate']} resp/min · Temperatura {vitals['temperature']} °C · "
            f"SpO2 {vitals['oxygen_saturation']} % · Peso {vitals['weight']} kg · Talla {vitals['height']} cm"
        )
        add("Anamnesis", "Heading2")
        add(data["anamnesis"])
        add("Diagnósticos CIE-10", "Heading2")
        for diagnosis in data["diagnoses"]:
            add(f"{diagnosis['code']} · {diagnosis['description']}")
        add("Tratamiento y receta", "Heading2")
        if data["treatment"]:
            add(data["treatment"])
        for item in data["medications"]:
            add(f"{item['name']} · Cantidad: {item['quantity']} · {item['directions']}")
        if not data["treatment"] and not data["medications"]:
            add("Sin tratamiento o receta registrados.")
        if data["results"]:
            add("Resultados asociados", "Heading2")
            for result in data["results"]:
                add(f"{result['id']} · Versión {result['version']}")
        add(f"Versión de la atención: {data['version']}")
    elif kind == "leave":
        leave = data["rest"]
        add(f"Duración: {leave['days']} día(s)")
        add(f"Período: {leave['start']} al {leave['end']} (inclusive)")
        add(f"Versión de la atención: {data['version']}")
    else:
        add("Entrega completa" if data["complete"] else "Entrega parcial", "Heading2")
        for item in data["items"]:
            add(f"{item['name']} · Entregado: {item['quantity']} · Saldo: {item['remaining']}")
            add(item["directions"])
    add(f"Huella SHA-256: {record.digest}", "Code")

    def footer(canvas, document):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#35515C"))
        canvas.drawString(margin, 30, SIGNATURE_LABEL)
        canvas.drawRightString(page_size[0] - margin, 30, f"Página {document.page}")

    stream = BytesIO()
    SimpleDocTemplate(
        stream, pagesize=page_size, rightMargin=margin, leftMargin=margin, topMargin=46, bottomMargin=50,
        title=titles[kind], author=FACILITY,
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    stream.seek(0)
    return stream


def pdf_response(user, record, kind):
    pdf = build_pdf(record, kind)
    audit(user, f"document.{kind}_downloaded", record.pk)
    response = FileResponse(pdf, as_attachment=True, filename=f"{kind}-{record.pk}.pdf", content_type="application/pdf")
    response["Cache-Control"] = "private, no-store"
    return response


class NoteDocument(FileView):
    roles = (Role.DOCTOR,)

    @extend_schema(
        tags=["Documentos PDF"],
        summary="Descargar PDF de una nota clínica",
        description=(
            "El personal médico descarga la constancia de atención con care o el descanso con leave cuando la "
            "nota firmada lo incluye."
        ),
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk, kind):
        note = get_object_or_404(ClinicalNote, pk=pk)
        if kind not in ("care", "leave") or (kind == "leave" and not note.snapshot["rest"]):
            raise Http404("Documento no disponible.")
        return pdf_response(request.user, note, kind)


class DeliveryDocument(FileView):
    roles = (Role.PHARMACY,)

    @extend_schema(
        tags=["Documentos PDF"],
        summary="Descargar comprobante de entrega",
        description="Farmacia descarga el comprobante PDF por el identificador de la entrega firmada.",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request, pk):
        return pdf_response(request.user, get_object_or_404(Dispense, pk=pk), "delivery")
