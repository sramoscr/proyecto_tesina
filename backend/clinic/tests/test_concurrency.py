"""Pruebas de operaciones concurrentes sobre PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

from django.db import close_old_connections, connections, transaction
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from clinic.models import Audit, DiagnosisCode, Dispense, Encounter, EncounterRequest, Patient, PrescriptionItem, Role, Triage

from .factories import PATIENT, clients_for, draft, open_at, patient_factory, sign, take_triage, triage_payload, user_factory


class ConcurrencyTests(TransactionTestCase):
    def post(self, user, url, payload):
        return clients_for({user.role: user})[user.role].post(url, payload, format="json")

    def race_operations(self, *operations):
        barrier = Barrier(len(operations), timeout=10)

        def submit(operation):
            close_old_connections()
            try:
                barrier.wait()
                return self.post(*operation)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as executor:
            jobs = [executor.submit(submit, operation) for operation in operations]
            return [job.result(timeout=20) for job in jobs]

    def race(self, user, endpoint, payload):
        return sorted(response.status_code for response in self.race_operations(
            (user, endpoint, payload), (user, endpoint, payload),
        ))

    def test_simultaneous_exact_document_has_one_winner(self):
        user = user_factory(Role.ADMISSION)
        self.assertEqual(self.race(user, reverse("patients"), PATIENT), [201, 409])
        self.assertEqual(Patient.objects.filter(document_number=PATIENT["document_number"]).count(), 1)

    def test_simultaneous_delivery_never_exceeds_prescription(self):
        users = {role: user_factory(role) for role in (Role.ADMISSION, Role.TRIAGE, Role.DOCTOR, Role.PHARMACY)}
        clients = clients_for(users)
        DiagnosisCode.objects.create(code="J00", description="Rinofaringitis", edition="QA")
        patient = patient_factory(users[Role.ADMISSION])
        encounter = open_at(clients, patient.pk).data["id"]
        self.assertEqual(take_triage(clients, encounter).status_code, 201)
        self.assertEqual(draft(clients[Role.DOCTOR], encounter).status_code, 200)
        note = sign(clients[Role.DOCTOR], encounter).data
        item = note["medications"][0]
        url = reverse("deliveries", args=[note["id"]])
        self.assertEqual(self.race(users[Role.PHARMACY], url, {
            "confirm_signature": True, "items": [{"prescription_item_id": str(item["id"]), "quantity": 6}],
        }), [201, 409])
        self.assertEqual(Dispense.objects.count(), 1)

    def test_same_revision_has_one_winner_even_after_finalization(self):
        first = user_factory(Role.ADMISSION)
        second = user_factory(Role.ADMISSION, "admision_otra")
        patient = patient_factory(first)
        opening = {"patient_id": str(patient.pk), "opening_revision": 0, "confirm_new_visit": True}
        url = reverse("encounters")
        responses = self.race_operations(
            (first, url, {**opening, "request_id": str(uuid4())}),
            (second, url, {**opening, "request_id": str(uuid4())}),
        )
        self.assertEqual(sorted(result.status_code for result in responses), [201, 409])
        self.assertEqual(patient.encounters.count(), 1)
        patient.encounters.update(status=Encounter.Status.FINISHED)
        stale = self.post(second, url, {**opening, "request_id": str(uuid4())})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.data["code"], "stale_revision")
        self.assertEqual(patient.encounters.count(), 1)

    def test_simultaneous_replay_creates_one_request_and_one_audit(self):
        first = user_factory(Role.ADMISSION)
        patient = patient_factory(first)
        request_id = str(uuid4())
        payload = {"patient_id": str(patient.pk), "opening_revision": 0, "confirm_new_visit": True, "request_id": request_id}
        self.assertEqual(self.race(first, reverse("encounters"), payload), [200, 201])
        self.assertEqual(patient.encounters.count(), 1)
        self.assertEqual(EncounterRequest.objects.filter(pk=request_id).count(), 1)
        self.assertEqual(Audit.objects.filter(event="encounter.opened").count(), 1)

    def legacy_encounter(self, patient, actor):
        record = Encounter.objects.create(patient=patient, opened_by=actor)
        Encounter.objects.filter(pk=record.pk).update(created_at=timezone.now() - timedelta(hours=25))
        return record

    def administrative(self, actor, target, retained=None):
        payload = {"request_id": str(uuid4()), "action": "close_old"}
        if retained:
            payload.update(action="cancel_duplicate", retained_encounter_id=str(retained.pk), confirm_same_visit=True)
        return actor, reverse("admission-action", args=[target.pk]), payload

    def test_races_on_same_target_and_crossed_cancellations(self):
        first = user_factory(Role.ADMISSION)
        second = user_factory(Role.ADMISSION, "admision_otra")
        patient = patient_factory(first)
        for left, right in [(False, False), (True, True), (False, True)]:
            with self.subTest(left=left, right=right):
                target = self.legacy_encounter(patient, first)
                retained = self.legacy_encounter(patient, first)
                results = self.race_operations(
                    self.administrative(first, target, retained if left else None),
                    self.administrative(second, target, retained if right else None),
                )
                self.assertEqual(sorted(result.status_code for result in results), [200, 409])
                self.assertEqual(EncounterRequest.objects.filter(encounter=target, outcome="applied").count(), 1)
                self.assertEqual(EncounterRequest.objects.filter(encounter=target, outcome="rejected").count(), 1)
                self.assertEqual(Audit.objects.filter(target=str(target.pk), event__in=(
                    "encounter.closed_old", "encounter.cancelled_duplicate",
                )).count(), 1)
        left = self.legacy_encounter(patient, first)
        right = self.legacy_encounter(patient, first)
        results = self.race_operations(self.administrative(first, left, right), self.administrative(second, right, left))
        self.assertEqual(sorted(result.status_code for result in results), [200, 409])
        self.assertIn("invalid_retained", [result.data["code"] for result in results])
        self.assertEqual(patient.encounters.filter(pk__in=(left.pk, right.pk), status="triage").count(), 1)

    def test_admission_and_triage_in_both_orders(self):
        admission = user_factory(Role.ADMISSION)
        triage = user_factory(Role.TRIAGE)
        patient = patient_factory(admission)

        def post_other(operation):
            close_old_connections()
            try:
                return self.post(*operation)
            finally:
                connections.close_all()

        for admission_first in (True, False):
            for cancellation in (False, True):
                with self.subTest(admission_first=admission_first, cancellation=cancellation):
                    target = self.legacy_encounter(patient, admission)
                    retained = self.legacy_encounter(patient, admission) if cancellation else None
                    admin_operation = self.administrative(admission, target, retained)
                    triage_operation = triage, reverse("triage", args=[target.pk]), triage_payload()
                    first, other = (admin_operation, triage_operation) if admission_first else (triage_operation, admin_operation)
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        with transaction.atomic():
                            if admission_first:
                                Patient.objects.select_for_update(no_key=True).get(pk=patient.pk)
                            Encounter.objects.select_for_update().get(pk=target.pk)
                            future = executor.submit(post_other, other)
                            winner = self.post(*first)
                        loser = future.result(timeout=20)
                    self.assertEqual(winner.status_code, 200 if admission_first else 201)
                    self.assertEqual(loser.status_code, 409)
                    self.assertEqual(Triage.objects.filter(encounter=target).exists(), not admission_first)
