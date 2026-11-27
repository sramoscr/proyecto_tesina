"""Reglas y transacciones de las operaciones administrativas sobre atenciones."""

from datetime import timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .common import Conflict, audit
from .models import Encounter, EncounterRequest, Patient, Triage


OPEN_STATUSES = (Encounter.Status.TRIAGE, Encounter.Status.CONSULTATION, Encounter.Status.PENDING)
ADMINISTRATIVE_STATUSES = (Encounter.Status.CLOSED_OLD, Encounter.Status.CANCELLED_DUPLICATE)
REFERENCE_STATUSES = (*OPEN_STATUSES, Encounter.Status.FINISHED)
CLOSE_DELAY = timedelta(hours=24)
REASONS = {
    EncounterRequest.Action.CLOSE: "Atención abierta por mucho tiempo",
    EncounterRequest.Action.CANCEL: "Error - duplicidad",
}
RESULT_MESSAGES = {
    "open_encounters": "Existe una atención abierta en esta historia.",
    "stale_revision": "La historia cambió. Actualiza las atenciones antes de confirmar otra visita.",
    "close_ineligible": "La atención debe estar pendiente de triaje, sin signos vitales y tener al menos 24 horas.",
    "duplicate_ineligible": "Solo puede anularse una atención pendiente de triaje y sin signos vitales.",
    "invalid_retained": "La atención que se conserva debe estar abierta o finalizada y pertenecer a la misma historia.",
}


def is_open(state):
    """Identifica los estados que bloquean otra visita."""
    return state in OPEN_STATUSES


def can_open_encounter(has_open, opening_revision, current_revision):
    """Devuelve el impedimento de apertura o una cadena vacía."""
    if has_open:
        return "open_encounters"
    return "stale_revision" if opening_revision != current_revision else ""


def awaiting_triage(state, has_triage):
    return state == Encounter.Status.TRIAGE and not has_triage


def can_close_by_age(state, has_triage, opened_at, checked_at):
    """Aplica 24 horas de tiempo transcurrido al estado vigente."""
    return awaiting_triage(state, has_triage) and checked_at - opened_at >= CLOSE_DELAY


def can_cancel_duplicate(target, retained, has_triage, confirm_same_visit):
    """La elección de la atención válida pertenece a Admisión."""
    if not awaiting_triage(target.status, has_triage):
        return "duplicate_ineligible"
    if (
        not confirm_same_visit or retained is None or retained.pk == target.pk
        or retained.patient_id != target.patient_id or retained.status not in REFERENCE_STATUSES
    ):
        return "invalid_retained"
    return ""


@transaction.atomic
def apply_request(actor, patient_id, request_id, action, parameters):
    """Serializa las confirmaciones y conserva también los rechazos de dominio."""
    request, created = EncounterRequest.objects.get_or_create(
        pk=request_id, defaults={"actor": actor, "patient_id": patient_id, "action": action, "parameters": parameters},
    )
    if not created:
        if (request.actor_id, request.patient_id, request.action, request.parameters) != (
            actor.pk, patient_id, action, parameters,
        ):
            raise Conflict("La referencia ya corresponde a otra solicitud.", extra={"code": "request_reference_conflict"})
        return request, False

    # El orden fijo evita que dos operaciones se bloqueen entre sí al conservar referencias cruzadas.
    patient = get_object_or_404(Patient.objects.select_for_update(no_key=True), pk=patient_id)
    if action == EncounterRequest.Action.OPEN:
        request.code = can_open_encounter(
            patient.encounters.filter(status__in=OPEN_STATUSES).exists(),
            parameters["opening_revision"], patient.opening_revision,
        )
        if not request.code:
            request.encounter = Encounter.objects.create(patient=patient, opened_by=actor)
            patient.opening_revision += 1
            patient.save(update_fields=["opening_revision"])
    else:
        target_id = parameters["encounter_id"]
        retained_id = parameters.get("retained_encounter_id")
        ids = [target_id, retained_id] if retained_id else [target_id]
        locked = {
            str(row.pk): row for row in patient.encounters.filter(pk__in=ids).order_by("pk").select_for_update()
        }
        target = locked[target_id]
        retained = locked.get(retained_id)
        request.encounter = target
        has_triage = Triage.objects.filter(encounter_id=target.pk).exists()
        if action == EncounterRequest.Action.CLOSE:
            if can_close_by_age(target.status, has_triage, target.created_at, timezone.now()):
                target.status = Encounter.Status.CLOSED_OLD
            else:
                request.code = "close_ineligible"
        else:
            request.code = can_cancel_duplicate(target, retained, has_triage, parameters["confirm_same_visit"])
            if not request.code:
                request.retained_encounter = retained
                target.status = Encounter.Status.CANCELLED_DUPLICATE
        if not request.code:
            target.save(update_fields=["status"])

    request.outcome = EncounterRequest.Outcome.REJECTED if request.code else EncounterRequest.Outcome.APPLIED
    request.resolved_at = timezone.now()
    request.save(update_fields=["encounter", "retained_encounter", "outcome", "code", "resolved_at"])
    if request.outcome == EncounterRequest.Outcome.APPLIED:
        event = "encounter.opened" if action == EncounterRequest.Action.OPEN else "encounter." + request.encounter.status
        details = {"request_id": str(request.pk)}
        if action in REASONS:
            details["reason"] = REASONS[action]
        if request.retained_encounter_id:
            details["retained_encounter_id"] = str(request.retained_encounter_id)
        audit(actor, event, request.encounter_id, **details)
    return request, True
