"""Pruebas de autenticación, admisión, permisos y contrato OpenAPI."""

import json
import logging
from pathlib import Path
from unittest.mock import patch
import os

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from clinic.models import Audit, Patient, Role, User
from config.logging import PrivacyFilter

from .factories import PASSWORD, PATIENT, clients_for, patient_factory, user_factory


class AuthTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = user_factory(Role.ADMIN)
        self.doctor = user_factory(Role.DOCTOR)

    def login(self, username, password=PASSWORD):
        response = APIClient().post(reverse("token"), {"username": username, "password": password}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return client, response.data

    def test_admin_creates_admin_and_disables_doctor_with_jwt(self):
        admin, _ = self.login(self.admin.username)
        doctor, tokens = self.login(self.doctor.username)
        self.assertEqual(doctor.get(reverse("patients")).status_code, 200)
        self.assertEqual(admin.get(reverse("patients")).status_code, 403)
        self.assertEqual(admin.get(reverse("encounters")).status_code, 403)
        self.assertEqual(admin.get(reverse("diagnosis-codes")).status_code, 403)
        self.assertEqual(doctor.get(reverse("users")).status_code, 403)
        profile = {
            "username": "admin2", "role": Role.ADMIN, "email": "admin2@example.invalid",
            "first_name": "Segunda", "last_name": "Cuenta", "birth_date": "1980-05-31",
            "nationality": "Peruana", "education": "Superior", "address": "Dirección ficticia",
            "phone": "900000000", "password": PASSWORD, "is_superuser": True,
        }
        response = admin.post(reverse("users"), profile, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("password", response.data)
        second = User.objects.get(pk=response.data["id"])
        self.assertFalse(second.is_superuser)
        self.assertNotEqual(second.password, PASSWORD)
        self.assertTrue(second.check_password(PASSWORD))
        self.assertEqual(
            admin.post(reverse("users"), {**profile, "username": "newdoc", "role": Role.DOCTOR}, format="json").status_code, 400,
        )
        admin2, second_tokens = self.login(second.username)
        self.assertTrue(second_tokens["must_change_password"])
        self.assertEqual(admin2.get(reverse("users")).status_code, 403)
        url = reverse("user-detail", args=[self.doctor.pk])
        self.assertEqual(admin.delete(url).status_code, 204)
        self.assertEqual(doctor.get(reverse("patients")).status_code, 401)
        self.assertEqual(APIClient().post(reverse("refresh"), {"refresh": tokens["refresh"]}, format="json").status_code, 401)
        self.assertTrue(Audit.objects.filter(event="user.disabled", actor=self.admin, target=self.doctor.pk).exists())

    @override_settings(ALLOW_DEMO_DATA=True)
    def test_demo_account_must_rotate_password(self):
        self.admin.delete()
        call_command("seed_demo")
        admin, initial = self.login("admin", "admin")
        self.assertTrue(initial["must_change_password"])
        self.assertEqual(admin.get(reverse("users")).status_code, 403)
        self.assertEqual(admin.post(reverse("password-change"), {
            "current_password": "admin", "new_password": PASSWORD,
        }, format="json").status_code, 200)
        self.assertEqual(admin.get(reverse("users")).status_code, 401)
        self.assertEqual(APIClient().post(reverse("refresh"), {"refresh": initial["refresh"]}, format="json").status_code, 401)
        admin, tokens = self.login("admin")
        self.assertFalse(tokens["must_change_password"])
        self.assertEqual(admin.get(reverse("users")).status_code, 200)
        call_command("seed_demo")
        self.assertTrue(User.objects.get(username="admin").check_password(PASSWORD))

    def test_refresh_rotation_and_logout(self):
        _, tokens = self.login(self.doctor.username)
        client = APIClient()
        refreshed = client.post(reverse("refresh"), {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(refreshed.status_code, 200, refreshed.data)
        self.assertEqual(client.post(reverse("refresh"), {"refresh": tokens["refresh"]}, format="json").status_code, 401)
        self.assertEqual(client.post(reverse("logout"), {"refresh": refreshed.data["refresh"]}, format="json").status_code, 200)
        self.assertEqual(client.post(reverse("refresh"), {"refresh": refreshed.data["refresh"]}, format="json").status_code, 401)


class AdmissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = user_factory(Role.ADMISSION)

    def setUp(self):
        self.client = clients_for({Role.ADMISSION: self.user})[Role.ADMISSION]

    def test_provisional_candidate_decision_and_document_conflict(self):
        self.assertEqual(self.client.post(reverse("patients"), PATIENT, format="json").status_code, 201)
        provisional = {
            **PATIENT, "first_name": "Lucia Elenna", "last_name": "Ramos Vera",
            "document_type": "", "document_number": "",
        }
        matches = self.client.post(reverse("patient-duplicates"), provisional, format="json")
        self.assertEqual(matches.status_code, 200)
        self.assertEqual(len(matches.data), 1)
        self.assertFalse(matches.data[0]["exact_document"])
        conflict = self.client.post(reverse("patients"), provisional, format="json")
        self.assertEqual(conflict.status_code, 409)
        self.assertIs(conflict.data["candidates"][0]["exact_document"], False)
        result = self.client.post(reverse("patients"), {**provisional, "duplicate_reason": "Identidad verificada en admisión."}, format="json")
        self.assertEqual(result.status_code, 201, result.data)
        key = result.data["id"]
        direct = self.client.get(reverse("patients"), {"q": result.data["chart_number"]})
        self.assertEqual(direct.data["count"], 1)
        self.assertEqual(direct.data["results"][0]["id"], key)
        url = reverse("patient-detail", args=[key])
        self.assertEqual(self.client.patch(url, {"document_type": "DNI", "document_number": "00-000001"}, format="json").status_code, 409)
        upgraded = self.client.patch(url, {
            "document_type": "DNI", "document_number": "00000002", "duplicate_reason": "Documento verificado.",
        }, format="json")
        self.assertEqual(upgraded.status_code, 200)
        self.assertEqual(upgraded.data["chart_number"], result.data["chart_number"])
        self.assertEqual(upgraded.data["document_number"], "00000002")
        self.assertTrue(Audit.objects.filter(target=key, event="patient.duplicate_override").exists())

    def test_duplicate_detector_measurement_labeled(self):
        patient = patient_factory(self.user)
        cases = [
            ("tildes", "Lucia Elena", "Vera Ramos", "1995-05-15", True),
            ("errata", "Lucá Elena", "Vera Ramos", "1995-05-15", True),
            ("apellidos invertidos", "Lucía Elena", "Ramos Vera", "1995-05-15", True),
            ("fonética", "Lusia Elena", "Bera Ramos", "1995-05-15", True),
            ("fecha digitada a un día", "Lucía Elena", "Vera Ramos", "1995-05-16", True),
            ("homónimo con fecha diferente", "Lucía Elena", "Vera Ramos", "1995-06-15", False),
            ("homónimo con fecha idéntica", "Lucía Elena", "Vera Ramos", "1995-05-15", False),
            ("persona diferente", "Zoila", "Núñez Campos", "1995-05-15", False),
            ("fecha de nacimiento errada por mes", "Lucia Elena", "Vera Ramos", "1995-04-15", True),
        ]
        counts = {"TP": 0, "TN": 0, "FP": 0, "FN": 0}
        observed = {}
        for label, first_name, last_name, birth_date, expected in cases:
            response = self.client.post(reverse("patient-duplicates"), {
                "first_name": first_name, "last_name": last_name, "birth_date": birth_date,
            }, format="json")
            self.assertEqual(response.status_code, 200)
            hit = any(str(row["id"]) == str(patient.pk) for row in response.data)
            result = "TP" if hit and expected else "FP" if hit else "FN" if expected else "TN"
            counts[result] += 1
            observed[label] = result
        self.assertEqual(counts, {"TP": 5, "TN": 2, "FP": 1, "FN": 1})
        if folder := os.getenv("QA_EVIDENCE_DIR"):
            destination = Path(folder)
            destination.mkdir(parents=True, exist_ok=True)
            (destination / "coincidencias.json").write_text(
                json.dumps({"counts": counts, "cases": observed}, ensure_ascii=False, indent=2), encoding="utf-8",
            )

    @override_settings(DEBUG=False)
    def test_partial_failure_rolls_back_and_does_not_log_clinical_payload(self):
        self.client.raise_request_exception = False
        secret_marker = "Marca privada de prueba"
        with self.assertLogs("django.request", "ERROR") as logs:
            with patch("clinic.admission.audit", side_effect=RuntimeError("fallo de pruebas")):
                response = self.client.post(
                    reverse("patients"), {**PATIENT, "address": secret_marker}, format="json",
                    HTTP_AUTHORIZATION="Bearer credencial-ficticia",
                )
        self.assertEqual(response.status_code, 500)
        self.assertFalse(Patient.objects.exists())
        self.assertNotIn(secret_marker, "\n".join(logs.output))
        self.assertNotIn("credencial-ficticia", "\n".join(logs.output))

    def test_access_log_removes_query(self):
        log = logging.LogRecord(
            "django.server", logging.INFO, "", 0, '"%s" %s %s',
            ("GET /api/v1/patients/?q=12345678 HTTP/1.1", "200", 650), None,
        )
        self.assertTrue(PrivacyFilter().filter(log))
        self.assertEqual(log.getMessage(), '"GET /api/v1/patients/ HTTP/1.1" 200 650')


class PermissionAndContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {role: user_factory(role) for role in Role}

    def test_all_roles_lists_and_swagger_contract(self):
        today = timezone.localdate().isoformat()
        matrix = {
            "users": {Role.ADMIN},
            "patients": {Role.ADMISSION, Role.DOCTOR},
            "encounters": {Role.ADMISSION, Role.TRIAGE, Role.DOCTOR},
            "diagnosis-codes": {Role.DOCTOR},
            "exam-worklist": {Role.DOCTOR, Role.LAB, Role.RADIOLOGY, Role.ULTRASOUND},
            "prescriptions": {Role.PHARMACY},
            "encounter-report": {Role.REPORTS},
        }
        for role, client in clients_for(self.users).items():
            for route, allowed in matrix.items():
                with self.subTest(role=role, route=route):
                    params = {"start": today, "end": today} if route == "encounter-report" else {}
                    response = client.get(reverse(route), params)
                    self.assertEqual(response.status_code, 200 if role in allowed else 403)
                    if route == "encounter-report" and role in allowed:
                        self.assertEqual(set(response.data), {"start", "end", "encounters", "finished", "diagnoses"})
        anonymous = APIClient()
        self.assertEqual(anonymous.get(reverse("patients")).status_code, 401)
        self.assertContains(anonymous.get(reverse("swagger")), "swagger-ui")
        schema = anonymous.get(reverse("schema"), HTTP_ACCEPT="application/vnd.oai.openapi+json").json()
        self.assertEqual(schema["components"]["securitySchemes"]["jwtAuth"]["scheme"], "bearer")
        self.assertIn("201", schema["paths"][reverse("patients")]["post"]["responses"])
        self.assertIn("application/fhir+json", schema["paths"]["/api/v1/encounters/{id}/fhir/"]["get"]["responses"]["200"]["content"])
