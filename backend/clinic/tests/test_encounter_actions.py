"""Verifica el contrato y las transiciones administrativas de Admisión."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from clinic.encounter_actions import can_close_by_age, is_open
from clinic.models import Audit, Encounter, Role, Triage

from .factories import PATIENT, clients_for, draft, patient_factory, sign, take_triage, user_factory


class EncounterActionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {role: user_factory(role) for role in Role}
        cls.patient = patient_factory(cls.users[Role.ADMISSION])

    def setUp(self):
        self.clients = clients_for(self.users)
        self.admission = self.clients[Role.ADMISSION]
        self.history = f"/api/v1/patients/{self.patient.pk}/admission-encounters/"
        self.requests = f"/api/v1/patients/{self.patient.pk}/encounter-requests/"

    def opening(self, revision=0, request_id=None):
        return {
            "patient_id": str(self.patient.pk), "request_id": str(request_id or uuid4()),
            "opening_revision": revision, "confirm_new_visit": True,
        }

    def encounter(self, state=Encounter.Status.TRIAGE, age=timedelta()):
        value = Encounter.objects.create(patient=self.patient, opened_by=self.users[Role.ADMISSION], status=state)
        if age:
            Encounter.objects.filter(pk=value.pk).update(created_at=timezone.now() - age)
            value.refresh_from_db()
        return value

    def action(self, target, action="close_old", **values):
        return self.admission.post(
            f"/api/v1/encounters/{target.pk}/administrative-action/",
            {"request_id": str(uuid4()), "action": action, **values}, format="json",
        )

    def test_opening_replay_survives_finalization_and_a_new_visit(self):
        payload = self.opening()
        self.assertEqual(self.admission.post(reverse("encounters"), {"patient_id": payload["patient_id"]}, format="json").status_code, 400)
        first = self.admission.post(reverse("encounters"), payload, format="json")
        self.assertEqual(first.status_code, 201)
        encounter_id = first.data["id"]
        self.assertEqual(take_triage(self.clients, encounter_id).status_code, 201)
        Encounter.objects.filter(pk=encounter_id).update(status=Encounter.Status.FINISHED)
        replay = self.admission.post(reverse("encounters"), payload, format="json")
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.data["id"], encounter_id)
        self.assertIsNone(replay.data["triage"])
        self.assertEqual(Encounter.objects.count(), 1)
        status = self.admission.get(self.requests + payload["request_id"] + "/")
        self.assertEqual(status.data["outcome"], "applied")
        self.assertEqual(status.data["current_status"], "finished")
        self.assertEqual(status.data["encounter_id"], encounter_id)
        self.assertEqual(self.admission.post(reverse("encounters"), self.opening(), format="json").status_code, 409)
        revision = self.admission.get(self.history).data["opening_revision"]
        self.assertEqual(self.admission.post(reverse("encounters"), self.opening(revision), format="json").status_code, 201)

    def test_opening_conflict_and_request_ownership(self):
        existing = self.encounter()
        payload = self.opening()
        response = self.admission.post(reverse("encounters"), payload, format="json")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["blocking_encounters"][0]["id"], str(existing.pk))
        endpoint = self.requests + payload["request_id"] + "/"
        self.assertEqual(self.admission.get(endpoint).data["outcome"], "rejected")
        self.assertEqual(len(self.admission.get(self.requests).data["results"]), 1)
        other = user_factory(Role.ADMISSION, "otra_admision")
        other_client = clients_for({Role.ADMISSION: other})[Role.ADMISSION]
        self.assertEqual(other_client.get(endpoint).status_code, 404)
        self.assertEqual(other_client.get(self.requests).data["count"], 0)
        self.assertEqual(other_client.post(reverse("encounters"), payload, format="json").status_code, 409)
        changed = self.admission.post(reverse("encounters"), {**payload, "opening_revision": 1}, format="json")
        self.assertEqual(changed.status_code, 409)
        self.assertEqual(changed.data["code"], "request_reference_conflict")
        other_history = patient_factory(self.users[Role.ADMISSION], document_type="", document_number="")
        detail = reverse("admission-request-detail", args=[other_history.pk, payload["request_id"]])
        self.assertEqual(self.admission.get(detail).status_code, 404)
        action = reverse("admission-action", args=[existing.pk])
        for role, client in self.clients.items():
            if role == Role.ADMISSION:
                continue
            with self.subTest(role=role):
                self.assertEqual(client.post(reverse("encounters"), payload, format="json").status_code, 403)
                self.assertEqual(client.post(action, {"request_id": str(uuid4()), "action": "close_old"}, format="json").status_code, 403)
                self.assertEqual(client.get(self.history).status_code, 403)
                self.assertEqual(client.get(self.requests).status_code, 403)
                self.assertEqual(client.get(endpoint).status_code, 403)

    def test_history_and_fixed_close_reason(self):
        old = self.encounter(age=timedelta(hours=25))
        young = self.encounter(age=timedelta(hours=2))
        snapshot = self.admission.get(self.history)
        self.assertEqual(snapshot.status_code, 200)
        self.assertEqual(set(snapshot.data), {"patient_id", "opening_revision", "checked_at", "open_encounters", "history"})
        self.assertEqual({entry["id"] for entry in snapshot.data["open_encounters"]}, {str(old.pk), str(young.pk)})
        self.assertNotIn("triage", snapshot.data["open_encounters"][0])
        self.assertEqual(self.clients[Role.DOCTOR].get(self.history).status_code, 403)
        unavailable = self.action(young)
        self.assertEqual(unavailable.status_code, 409)
        self.assertEqual(unavailable.data["current_status"], "triage")
        self.assertEqual(self.action(old, reason="Motivo ajeno al catálogo").status_code, 400)
        endpoint = f"/api/v1/encounters/{old.pk}/administrative-action/"
        payload = {"request_id": str(uuid4()), "action": "close_old"}
        self.assertEqual(self.clients[Role.TRIAGE].post(endpoint, payload, format="json").status_code, 403)
        self.assertEqual(self.admission.post(endpoint, payload, format="json").status_code, 200)
        self.assertEqual(self.admission.post(endpoint, payload, format="json").status_code, 200)
        old.refresh_from_db()
        self.assertEqual(old.status, "closed_old")
        self.assertIsNone(old.finished_at)
        self.assertEqual(Audit.objects.filter(event="encounter.closed_old", target=old.pk).count(), 1)
        terminal = self.admission.get(self.history).data["history"]["results"][0]
        self.assertEqual(terminal["reason"], "Atención abierta por mucho tiempo")
        self.assertTrue(terminal["administrative_action_at"])
        rejected = take_triage(self.clients, old.pk)
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.data["code"], "encounter_state_changed")
        self.assertEqual(rejected.data["current_status"], "closed_old")
        self.assertFalse(Triage.objects.filter(encounter=old).exists())
        queue = self.clients[Role.TRIAGE].get(reverse("encounters")).data["results"]
        self.assertNotIn(str(old.pk), [entry["id"] for entry in queue])
        self.assertEqual(draft(self.clients[Role.DOCTOR], old.pk).status_code, 409)
        self.assertEqual(sign(self.clients[Role.DOCTOR], old.pk).status_code, 409)
        bundle = self.clients[Role.DOCTOR].get(reverse("fhir-export", args=[old.pk]), HTTP_ACCEPT="application/fhir+json")
        self.assertEqual(bundle.status_code, 200)
        status = next(item["resource"]["status"] for item in bundle.data["entry"] if item["resource"]["resourceType"] == "Encounter")
        self.assertEqual(status, "cancelled")

    def test_cancellation_keeps_a_distinct_valid_reference(self):
        target = self.encounter()
        retained = self.encounter(Encounter.Status.FINISHED)
        params = {"retained_encounter_id": str(retained.pk), "confirm_same_visit": True}
        self.assertEqual(self.action(target, "cancel_duplicate", retained_encounter_id=str(target.pk), confirm_same_visit=True).status_code, 409)
        self.assertEqual(self.action(target, "cancel_duplicate", retained_encounter_id=str(retained.pk), confirm_same_visit=False).status_code, 400)
        other_history = patient_factory(self.users[Role.ADMISSION], document_type="", document_number="")
        other_reference = Encounter.objects.create(patient=other_history, opened_by=self.users[Role.ADMISSION])
        for invalid in (other_reference, self.encounter(Encounter.Status.CLOSED_OLD)):
            with self.subTest(reference=invalid.status):
                rejected = self.action(target, "cancel_duplicate", retained_encounter_id=str(invalid.pk), confirm_same_visit=True)
                self.assertEqual(rejected.status_code, 409)
                self.assertEqual(rejected.data["code"], "invalid_retained")
        endpoint = reverse("admission-action", args=[target.pk])
        payload = {"request_id": str(uuid4()), "action": "cancel_duplicate", **params}
        self.assertEqual(self.admission.post(endpoint, payload, format="json").status_code, 200)
        self.assertEqual(self.admission.post(endpoint, payload, format="json").status_code, 200)
        self.assertEqual(Audit.objects.filter(event="encounter.cancelled_duplicate", target=target.pk).count(), 1)
        target.refresh_from_db()
        retained.refresh_from_db()
        self.assertEqual(target.status, "cancelled_duplicate")
        self.assertEqual(retained.status, Encounter.Status.FINISHED)
        remaining = self.encounter()
        self.assertEqual(self.action(remaining, "cancel_duplicate", retained_encounter_id=str(target.pk), confirm_same_visit=True).status_code, 409)
        history = self.admission.get(self.history).data["history"]["results"]
        cancelled = next(entry for entry in history if entry["id"] == str(target.pk))
        self.assertEqual(cancelled["retained_encounter_id"], str(retained.pk))
        self.assertEqual(cancelled["reason"], "Error - duplicidad")
        self.assertEqual(len(self.admission.get(self.history, {"terminal_status": "finished"}).data["history"]["results"]), 1)
        self.assertEqual(take_triage(self.clients, target.pk).data["current_status"], "cancelled_duplicate")
        self.assertEqual(draft(self.clients[Role.DOCTOR], target.pk).status_code, 409)
        self.assertEqual(sign(self.clients[Role.DOCTOR], target.pk).status_code, 409)
        bundle = self.clients[Role.DOCTOR].get(reverse("fhir-export", args=[target.pk]), HTTP_ACCEPT="application/fhir+json")
        self.assertEqual(bundle.status_code, 200)
        status = next(item["resource"]["status"] for item in bundle.data["entry"] if item["resource"]["resourceType"] == "Encounter")
        self.assertEqual(status, "entered-in-error")


    def test_administrative_actions_keep_current_reporting_calculation(self):
        old = self.encounter(age=timedelta(hours=25))
        report = self.clients[Role.REPORTS]
        today = timezone.localdate()
        period = {"start": (today - timedelta(days=2)).isoformat(), "end": today.isoformat()}
        before = report.get(reverse("encounter-report"), period)
        self.assertEqual(before.status_code, 200)
        self.assertEqual(self.action(old).status_code, 200)
        self.assertEqual(report.get(reverse("encounter-report"), period).data, before.data)


class AdmissionPolicyTests(SimpleTestCase):
    def test_age_boundary_and_status(self):
        opened = datetime(2026, 11, 26, 4, 0, tzinfo=UTC)
        just_before = opened + timedelta(hours=24, seconds=-1)
        exact = opened + timedelta(hours=24)
        self.assertFalse(can_close_by_age(Encounter.Status.TRIAGE, False, opened, just_before))
        self.assertTrue(can_close_by_age(Encounter.Status.TRIAGE, False, opened, exact))
        self.assertFalse(can_close_by_age(Encounter.Status.TRIAGE, True, opened, exact))
        for state in Encounter.Status.values:
            self.assertEqual(is_open(state), state in ("triage", "consultation", "pending_results"))
            if state != Encounter.Status.TRIAGE:
                self.assertFalse(can_close_by_age(state, False, opened, exact))


class AdmissionMigrationTests(TransactionTestCase):
    def test_preserves_legacy_duplicate_identifiers_and_statuses(self):
        actor = user_factory(Role.ADMISSION)
        previous = ("clinic", "0002_unaccent")
        target = ("clinic", "0003_admission_encounter_requests")
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([previous])
            old = executor.loader.project_state([previous]).apps
            patient = old.get_model("clinic", "Patient").objects.create(created_by_id=actor.pk, **PATIENT)
            encounter = old.get_model("clinic", "Encounter")
            rows = [encounter.objects.create(patient_id=patient.pk, opened_by_id=actor.pk) for _ in range(2)]
            executor = MigrationExecutor(connection)
            executor.migrate([target])
            current = executor.loader.project_state([target]).apps
            migrated = current.get_model("clinic", "Patient").objects.get(pk=patient.pk)
            self.assertEqual(migrated.opening_revision, 0)
            statuses = dict(current.get_model("clinic", "Encounter").objects.filter(
                patient_id=patient.pk,
            ).values_list("pk", "status"))
            self.assertEqual(statuses, {row.pk: "triage" for row in rows})
        finally:
            MigrationExecutor(connection).migrate(latest)
