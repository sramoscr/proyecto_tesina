"""Pruebas de flujos clínicos, farmacia y documentos."""

from io import BytesIO
import json
import os
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from pypdf import PdfReader

from clinic.common import canonical, digest
from clinic.models import AttachmentContent, Audit, ClinicalNote, DiagnosisCode, Encounter, Role

from .factories import PATIENT, clients_for, draft, open_at, pdf_fixture, png_fixture, sign, take_triage, user_factory


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {role: user_factory(role) for role in Role}
        cls.users["on_call"] = user_factory(Role.DOCTOR, "on_call")
        DiagnosisCode.objects.bulk_create([
            DiagnosisCode(code="J00", description="Rinofaringitis aguda", edition="QA"),
            DiagnosisCode(code="E114", description="Diabetes con complicaciones neurológicas", edition="QA"),
            DiagnosisCode(code="I840", description="Inactivo de prueba", active=False, edition="QA"),
        ])

    def setUp(self):
        self.clients = clients_for(self.users)
        self.doctor = self.clients[Role.DOCTOR]
        self.admission = self.clients[Role.ADMISSION]
        self.pharmacy = self.clients[Role.PHARMACY]

    def create_patient(self, **updates):
        response = self.admission.post(reverse("patients"), {**PATIENT, **updates}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        return response.data["id"]

    def encounter(self, patient=None, triage=True):
        response = open_at(self.clients, patient or self.create_patient())
        self.assertEqual(response.status_code, 201, response.data)
        key = response.data["id"]
        if triage:
            result = take_triage(self.clients, key)
            self.assertEqual(result.status_code, 201, result.data)
        return key

    def validate_export(self, encounter, filename, types):
        response = self.doctor.get(reverse("fhir-export", args=[encounter]), HTTP_ACCEPT="application/fhir+json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response["Content-Type"], "application/fhir+json")
        bundle = response.json()
        entries = bundle["entry"]
        ids = {entry["fullUrl"] for entry in entries}
        self.assertEqual(len(ids), len(entries))
        self.assertTrue(types <= {entry["resource"]["resourceType"] for entry in entries})

        def verify_refs(item):
            if isinstance(item, dict):
                if str(item.get("reference", "")).startswith("urn:uuid:"):
                    self.assertIn(item["reference"], ids)
                for value in item.values():
                    verify_refs(value)
            elif isinstance(item, list):
                for value in item:
                    verify_refs(value)

        verify_refs(entries)
        self.save_evidence(filename, json.dumps(bundle, ensure_ascii=False, indent=2).encode("utf-8"))
        return bundle

    def save_evidence(self, name, raw):
        if folder := os.getenv("QA_EVIDENCE_DIR"):
            path = Path(folder)
            path.mkdir(parents=True, exist_ok=True)
            (path / name).write_bytes(raw)

    def assert_pdf(self, response, expected, filename):
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        raw = b"".join(response.streaming_content)
        text = "".join(page.extract_text() for page in PdfReader(BytesIO(raw)).pages)
        self.assertIn("Firma de prueba · sin validez legal", text)
        self.assertIn(expected, text)
        self.save_evidence(filename, raw)

    def test_direct_visit_pdf_and_fhir(self):
        encounter = self.encounter()
        self.assertEqual(draft(self.doctor, encounter).status_code, 200)
        signed = sign(self.doctor, encounter)
        self.assertEqual(signed.status_code, 201, signed.data)
        note = signed.data["id"]
        self.assertEqual(digest(canonical(signed.data["snapshot"])), signed.data["digest"])
        self.assert_pdf(self.doctor.get(reverse("note-document", args=[note, "care"]), HTTP_ACCEPT="application/pdf"), "Rinofaringitis aguda", "atencion.pdf")
        self.assert_pdf(self.doctor.get(reverse("note-document", args=[note, "leave"])), "Duración: 1", "descanso.pdf")
        self.assertEqual(self.admission.get(reverse("note-detail", args=[note])).status_code, 403)
        self.assertIsNone(self.admission.get(reverse("encounter-detail", args=[encounter])).data["triage"])
        self.assertIsNone(self.admission.get(reverse("encounters")).data["results"][0]["triage"])
        self.assertEqual(self.clients[Role.TRIAGE].get(reverse("encounter-detail", args=[encounter])).status_code, 404)
        bundle = self.validate_export(
            encounter, "sin-examenes.json", {"Patient", "Encounter", "Observation", "Condition", "MedicationRequest", "Composition"},
        )
        self.assertNotIn("DiagnosticReport", {row["resource"]["resourceType"] for row in bundle["entry"]})

    def test_provisional_fhir_has_local_identifier_and_no_claimed_patient_profile(self):
        key = self.create_patient(document_type="", document_number="")
        encounter = self.encounter(patient=key, triage=False)
        bundle = self.validate_export(encounter, "provisional.json", {"Patient", "Encounter"})
        patient = next(entry["resource"] for entry in bundle["entry"] if entry["resource"]["resourceType"] == "Patient")
        self.assertTrue(patient["identifier"][0]["value"].startswith("HC-"))
        self.assertNotIn("meta", patient)

    def test_orders_three_services_other_doctor_and_signed_dispensing(self):
        encounter = self.encounter()
        self.assertEqual(draft(self.doctor, encounter, rest_days=30).status_code, 200)
        order_keys = {}
        for kind in (Role.LAB, Role.RADIOLOGY, Role.ULTRASOUND):
            created = self.doctor.post(reverse("encounter-orders", args=[encounter]),
                                       {"kind": kind, "description": f"Orden ficticia {kind}"}, format="json")
            self.assertEqual(created.status_code, 201)
            order_keys[kind] = created.data["id"]
        self.assertEqual(sign(self.doctor, encounter).status_code, 409)
        self.assertEqual(Encounter.objects.get(pk=encounter).status, Encounter.Status.PENDING)
        self.assertEqual(self.clients[Role.LAB].get(reverse("exam-worklist")).data["count"], 1)
        self.assertEqual(self.clients[Role.RADIOLOGY].get(reverse("exam-results", args=[order_keys[Role.LAB]])).status_code, 404)
        for kind, key in order_keys.items():
            name, raw, mime = ("laboratorio.pdf", pdf_fixture(), "application/pdf") if kind == Role.LAB else (
                "resultado.png", png_fixture(), "image/png"
            )
            result = self.clients[kind].post(
                reverse("exam-results", args=[key]),
                {"confirm_signature": True, "interpretation": "Resultado ficticio", "files": [SimpleUploadedFile(name, raw, mime)]},
                format="multipart",
            )
            self.assertEqual(result.status_code, 201, result.data)
            asset = result.data["attachments"][0]
            self.assertEqual(asset["digest"], digest(raw))
            self.assertEqual(bytes(AttachmentContent.objects.get(pk=asset["id"]).data), raw)
            url = reverse("attachment-download", args=[asset["id"]])
            self.assertEqual(self.clients[Role.ADMIN].get(url).status_code, 403)
            if kind != Role.LAB:
                self.assertEqual(self.clients[Role.LAB].get(url).status_code, 404)
            downloaded = self.clients["on_call"].get(url, HTTP_ACCEPT=mime)
            self.assertEqual(downloaded["Content-Type"], mime)
            self.assertEqual(b"".join(downloaded.streaming_content), raw)
        self.assertEqual(Encounter.objects.get(pk=encounter).status, Encounter.Status.CONSULTATION)
        on_call = self.clients["on_call"]
        self.assertEqual(sign(on_call, encounter).status_code, 409)
        self.assertEqual(on_call.get(reverse("draft", args=[encounter])).status_code, 200)
        self.assertEqual(draft(on_call, encounter, rest_days=30).status_code, 200)
        note = sign(on_call, encounter)
        self.assertEqual(note.status_code, 201, note.data)
        self.assertEqual(note.data["snapshot"]["rest"]["days"], 30)
        self.assertEqual(note.data["signer_id"], self.users["on_call"].pk)
        self.assertEqual(len(note.data["snapshot"]["results"]), 3)
        identifier = note.data["id"]
        item = note.data["medications"][0]["id"]
        url = reverse("deliveries", args=[identifier])
        self.assertEqual(self.pharmacy.get(reverse("prescriptions")).data["count"], 1)
        for amount, expected in ((4, 201), (7, 409), (6, 201)):
            delivery = self.pharmacy.post(url, {
                "confirm_signature": True, "items": [{"prescription_item_id": str(item), "quantity": amount}],
            }, format="json")
            self.assertEqual(delivery.status_code, expected, delivery.data)
        self.assertTrue(delivery.data["snapshot"]["complete"])
        url = reverse("delivery-document", args=[delivery.data["id"]])
        self.assert_pdf(self.pharmacy.get(url), "Entregado: 6", "dispensacion.pdf")
        self.assertEqual(self.admission.get(url).status_code, 403)
        self.validate_export(encounter, "con-examenes.json", {
            "DiagnosticReport", "DocumentReference", "ServiceRequest", "MedicationDispense", "Provenance",
        })
        today = timezone.localdate().isoformat()
        report = self.clients[Role.REPORTS].get(reverse("encounter-report"), {"start": today, "end": today})
        self.assertEqual(report.status_code, 200, report.data)
        self.assertEqual(report.data["encounters"], 1)
        self.assertEqual(report.data["finished"], 1)
        self.assertEqual(report.data["diagnoses"], [{"code": "J00", "count": 1}])
        self.assertEqual(draft(on_call, encounter, treatment="Corrección posterior a farmacia").status_code, 200)
        amended = sign(on_call, encounter)
        self.assertEqual(amended.status_code, 201, amended.data)
        self.assertEqual(amended.data["prescription_id"], identifier)
        self.assertEqual(amended.data["medications"][0]["remaining"], 0)

    def test_bounds_and_historical_diagnosis_preserved(self):
        encounter = self.encounter()
        for days in (0, 31):
            self.assertEqual(draft(self.doctor, encounter, rest_days=days).status_code, 400)
        self.assertEqual(draft(self.doctor, encounter, diagnoses=["I84.0"]).status_code, 200)
        self.assertEqual(sign(self.doctor, encounter).status_code, 400)
        self.assertEqual(ClinicalNote.objects.count(), 0)
        self.assertEqual(draft(self.doctor, encounter).status_code, 200)
        one = sign(self.doctor, encounter).data
        DiagnosisCode.objects.filter(pk="J00").update(active=False, description="Cambió la descripción")
        self.assertEqual(self.doctor.get(reverse("diagnosis-codes"), {"q": "J00"}).data["count"], 0)
        self.assertEqual(self.doctor.get(reverse("diagnosis-codes"), {"q": "neurologicas"}).data["count"], 1)
        self.assertEqual(draft(self.doctor, encounter, treatment="Corrección de prueba").status_code, 200)
        two = sign(self.doctor, encounter)
        self.assertEqual(two.status_code, 201, two.data)
        self.assertEqual(two.data["version"], 2)
        self.assertEqual(one["snapshot"]["diagnoses"], two.data["snapshot"]["diagnoses"])
        restored = self.doctor.get(reverse("note-detail", args=[one["id"]])).data
        self.assertEqual(restored["snapshot"], one["snapshot"])
        self.assertEqual(restored["digest"], one["digest"])
        self.assertEqual(Audit.objects.filter(event="clinical.signed", details__encounter=encounter).count(), 2)

    def test_upload_rejects_invalid_type_oversize_and_missing_interpretation(self):
        encounter = self.encounter()
        result = self.doctor.post(reverse("encounter-orders", args=[encounter]),
                                  {"kind": Role.RADIOLOGY, "description": "Imagen"}, format="json")
        url = reverse("exam-results", args=[result.data["id"]])
        radiology = self.clients[Role.RADIOLOGY]
        for name, data, interpretation in (
            ("imagen.pdf", pdf_fixture(), "Radiografía"),
            ("imagen.png", b"contenido no valido", "Radiografía"),
            ("imagen.png", png_fixture(), ""),
            ("imagen.png", b"x" * (8 * 1024 * 1024 + 1), "Radiografía"),
        ):
            response = radiology.post(url, {
                "confirm_signature": True, "interpretation": interpretation,
                "files": [SimpleUploadedFile(name, data)],
            }, format="multipart")
            self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(radiology.get(url).data["count"], 0)
        self.assertEqual(AttachmentContent.objects.count(), 0)
