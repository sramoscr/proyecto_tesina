"""Construcción y exportación de paquetes FHIR R4 por atención."""

from html import escape
from uuid import NAMESPACE_URL, uuid5

from django.db import transaction
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from fhir.resources.bundle import Bundle
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .common import RoleView, audit
from .consultation import current_note, prescription_for
from .documents import FACILITY
from .encounters import get_encounter
from .models import Encounter, Role


PE = "https://www.gob.pe/minsa/RENHICE/fhir"
LOCAL = "https://villa-del-norte.example.invalid/fhir"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"
FHIR_JSON = "application/fhir+json"


def resource_id(key):
    return str(uuid5(NAMESPACE_URL, f"{LOCAL}/{key}"))


def coding(system, code, display=None):
    value = {"system": system, "code": code}
    if display:
        value["display"] = display
    return value


def concept(system, code, display=None):
    return {"coding": [coding(system, code, display)]}


def profile(name):
    return {"profile": [f"{PE}/StructureDefinition/{name}"]}


def narrative(text):
    return {"status": "additional", "div": f'<div xmlns="http://www.w3.org/1999/xhtml">{escape(text)}</div>'}


class EncounterBundle:
    """Reúne recursos de la atención y enlaza sus referencias dentro del paquete."""

    def __init__(self, encounter, attachment_url):
        self.encounter = encounter
        self.attachment_url = attachment_url
        self.entries = {}
        self.patient = self.add_patient(encounter.patient)
        organization = self.add("Organization", "villa-del-norte", active=True, name=FACILITY)
        period = {"start": encounter.created_at.isoformat()}
        if encounter.finished_at:
            period["end"] = encounter.finished_at.isoformat()
        status = {
            Encounter.Status.TRIAGE: "arrived",
            Encounter.Status.CONSULTATION: "in-progress",
            Encounter.Status.PENDING: "onleave",
            Encounter.Status.FINISHED: "finished",
            Encounter.Status.CLOSED_OLD: "cancelled",
            Encounter.Status.CANCELLED_DUPLICATE: "entered-in-error",
        }[encounter.status]
        self.visit = self.add(
            "Encounter", encounter.pk, status=status,
            **{"class": coding("http://terminology.hl7.org/CodeSystem/v3-ActCode", "AMB")},
            subject=self.patient, period=period, serviceProvider=organization,
        )
        self.add_vitals()
        for order in encounter.orders.select_related("ordered_by").prefetch_related("results__signer", "results__attachments"):
            self.add_exam(order)
        if note := current_note(encounter):
            self.add_note(note)

    def add(self, kind, key, **content):
        """Asigna una referencia estable al recurso y la devuelve para enlazar otras entradas."""

        identifier = resource_id(f"{kind}/{key}")
        url = f"urn:uuid:{identifier}"
        self.entries[url] = {"fullUrl": url, "resource": {"resourceType": kind, "id": identifier, **content}}
        return {"reference": url}

    def add_patient(self, patient):
        content = {
            "active": True, "gender": patient.sex, "birthDate": patient.birth_date.isoformat(),
            "name": [{"family": patient.last_name, "given": patient.first_name.split()}],
            "address": [{"text": patient.address}],
        }
        telecom = [{"system": key, "value": value} for key, value in (("phone", patient.phone), ("email", patient.email)) if value]
        if telecom:
            content["telecom"] = telecom
        if patient.document_number:
            kind = concept(f"{PE}/CodeSystem/IdspersonaPeru", "1" if patient.document_type == "DNI" else "2")
            kind["extension"] = [{
                "url": f"{PE}/StructureDefinition/pe-pais",
                "valueCodeableConcept": concept(f"{PE}/CodeSystem/PaisesCS", "PER"),
            }]
            content["identifier"] = [{"type": kind, "value": patient.document_number}]
            content["meta"] = profile("PacientePe")
        else:
            content["identifier"] = [{"system": f"{LOCAL}/history", "value": patient.chart_number}]
        return self.add("Patient", patient.pk, **content)

    def practitioner(self, user):
        content = {
            "identifier": [{"system": f"{LOCAL}/staff", "value": str(user.pk)}],
            "name": [{"family": user.last_name, "given": user.first_name.split()}],
        }
        if user.cmp:
            content["qualification"] = [{
                "identifier": [{"system": f"{LOCAL}/cmp", "value": user.cmp}],
                "code": {"text": user.specialty},
            }]
        return self.add("Practitioner", user.pk, **content)

    def add_vitals(self):
        if not (triage := getattr(self.encounter, "triage", None)):
            return
        common = {
            "status": "final",
            "category": [concept("http://terminology.hl7.org/CodeSystem/observation-category", "vital-signs")],
            "subject": self.patient, "encounter": self.visit,
            "effectiveDateTime": triage.measured_at.isoformat(), "performer": [self.practitioner(triage.author)],
        }

        def quantity(value, unit, label):
            return {"value": float(value), "unit": label, "system": UCUM, "code": unit}

        for field, code, unit, label in (
            ("pulse", "8867-4", "/min", "lat/min"),
            ("respiratory_rate", "9279-1", "/min", "resp/min"),
            ("temperature", "8310-5", "Cel", "°C"),
            ("oxygen_saturation", "2708-6", "%", "%"),
            ("weight", "29463-7", "kg", "kg"),
            ("height", "8302-2", "cm", "cm"),
        ):
            self.add(
                "Observation", f"{triage.pk}/{field}", code=concept(LOINC, code),
                valueQuantity=quantity(getattr(triage, field), unit, label), **common,
            )
        self.add(
            "Observation", f"{triage.pk}/bp", code=concept(LOINC, "85354-9"),
            component=[
                {"code": concept(LOINC, code), "valueQuantity": quantity(value, "mm[Hg]", "mmHg")}
                for code, value in (("8480-6", triage.systolic), ("8462-4", triage.diastolic))
            ], **common,
        )

    def add_exam(self, order):
        results = sorted(order.results.all(), key=lambda row: row.version)
        service = self.add(
            "ServiceRequest", order.pk, status="completed" if results else "active", intent="order",
            code={"text": order.description}, subject=self.patient, encounter=self.visit,
            authoredOn=order.created_at.isoformat(), requester=self.practitioner(order.ordered_by),
            **({"note": [{"text": order.instructions}]} if order.instructions else {}),
        )
        for result in results:
            performer = self.practitioner(result.signer)
            reference = self.add(
                "DiagnosticReport", result.pk,
                status=("amended" if result.version > 1 else "final"),
                meta={"versionId": str(result.version)}, code={"text": order.description},
                subject=self.patient, basedOn=[service], encounter=self.visit, performer=[performer],
                issued=result.signed_at.isoformat(),
                **({"conclusion": result.snapshot["interpretation"]} if result.snapshot["interpretation"] else {}),
            )
            for attachment in result.attachments.all():
                self.add(
                    "DocumentReference", attachment.pk, status="current" if result == results[-1] else "superseded",
                    docStatus="final", subject=self.patient, date=result.signed_at.isoformat(), author=[performer],
                    context={"encounter": [self.visit], "related": [reference]},
                    content=[{"attachment": {
                        "contentType": attachment.content_type, "title": attachment.filename,
                        "size": attachment.size, "url": self.attachment_url(attachment.pk),
                    }}],
                )
            self.add_provenance(result, reference)

    def add_note(self, note):
        author = self.practitioner(note.signer)
        timestamp = note.signed_at.isoformat()
        conditions = []
        for row in note.snapshot["diagnoses"]:
            code = row["code"]
            standard = len(code) <= 4 and not code.endswith("X")
            values = concept("http://hl7.org/fhir/sid/icd-10", code if len(code) == 3 else f"{code[:3]}.{code[3:]}") if standard else concept(f"{LOCAL}/cie10-minsa", code)
            values["coding"][0]["display"] = row["description"]
            values["text"] = row["description"]
            conditions.append(self.add(
                "Condition", f"{note.pk}/{code}", code=values, subject=self.patient, encounter=self.visit,
                recorder=author, recordedDate=timestamp,
                **({"meta": profile("ConditionPe")} if self.encounter.patient.document_number else {}),
            ))
        visit = self.entries[self.visit["reference"]]["resource"]
        visit["diagnosis"] = [{"condition": ref, "rank": i} for i, ref in enumerate(conditions, start=1)]
        medications = self.add_medicines(prescription_for(note))
        sections = [
            {"title": "Anamnesis", "text": narrative(note.snapshot["anamnesis"])},
            {"title": "Diagnósticos", "entry": conditions},
        ]
        if note.snapshot["treatment"]:
            sections.append({"title": "Tratamiento", "text": narrative(note.snapshot["treatment"])})
        if medications:
            sections.append({"title": "Receta", "entry": medications})
        if leave := note.snapshot["rest"]:
            sections.append({
                "title": "Descanso médico",
                "text": narrative(f"{leave['days']} día(s), del {leave['start']} al {leave['end']}. Firma de prueba."),
            })
        for result in note.snapshot["results"]:
            reference = f"urn:uuid:{resource_id('DiagnosticReport/' + result['id'])}"
            sections.append({"title": "Resultado revisado", "entry": [{"reference": reference}]})
        composition = self.add(
            "Composition", note.pk, status="amended" if note.version > 1 else "final",
            type=concept(LOINC, "34109-9"), title="Ficha de atención", date=timestamp, author=[author],
            subject=self.patient, encounter=self.visit, section=sections,
        )
        self.add_provenance(note, composition)

    def add_medicines(self, note):
        requests = {}
        for item in note.medications.all():
            requests[item.pk] = self.add(
                "MedicationRequest", item.pk, status="completed" if item.dispensed == item.quantity else "active",
                intent="order", medicationCodeableConcept={"text": item.name},
                subject=self.patient, encounter=self.visit, requester=self.practitioner(note.signer),
                authoredOn=note.signed_at.isoformat(), dosageInstruction=[{"text": item.directions}],
                dispenseRequest={"quantity": {"value": item.quantity}},
            )
        for delivery in note.deliveries.select_related("signer").prefetch_related("items__prescription"):
            for item in delivery.items.all():
                medication = self.add(
                    "MedicationDispense", f"{delivery.pk}/{item.pk}", status="completed",
                    medicationCodeableConcept={"text": item.prescription.name}, subject=self.patient, context=self.visit,
                    performer=[{"actor": self.practitioner(delivery.signer)}],
                    authorizingPrescription=[requests[item.prescription_id]],
                    quantity={"value": item.quantity}, whenHandedOver=delivery.signed_at.isoformat(),
                )
                self.add_provenance(delivery, medication, key=item.pk)
        return list(requests.values())

    def add_provenance(self, record, reference, *, key=""):
        self.add(
            "Provenance", f"{record.pk}/{key}", target=[reference], recorded=record.signed_at.isoformat(),
            activity={"text": "Firma de prueba"}, agent=[{"who": self.practitioner(record.signer)}],
        )

    def export(self):
        """Valida la estructura FHIR antes de entregar el paquete."""

        bundle = {
            "resourceType": "Bundle", "id": resource_id(f"Bundle/{self.encounter.pk}"),
            "type": "collection", "entry": list(self.entries.values()),
        }
        Bundle.parse_obj(bundle)
        return bundle


class FHIRRenderer(JSONRenderer):
    media_type = FHIR_JSON
    format = "fhir"


class FHIRExport(RoleView):
    roles = (Role.DOCTOR,)
    renderer_classes = [FHIRRenderer, JSONRenderer]

    @extend_schema(
        tags=["Exportación FHIR"],
        summary="Exportar atención en FHIR R4",
        description="El personal médico obtiene la atención como un Bundle FHIR R4 con los datos clínicos disponibles.",
        responses={(200, FHIR_JSON): OpenApiTypes.OBJECT},
    )
    @transaction.atomic
    def get(self, request, pk):
        from django.urls import reverse
        # El bloqueo coordina la lectura con las escrituras clínicas de la atención.
        encounter = get_encounter(pk, locked=True)
        bundle = EncounterBundle(
            encounter, lambda key: request.build_absolute_uri(reverse("attachment-download", args=[key])),
        ).export()
        audit(request.user, "fhir.exported", pk)
        response = Response(bundle, content_type=FHIR_JSON)
        response["Cache-Control"] = "private, no-store"
        return response
