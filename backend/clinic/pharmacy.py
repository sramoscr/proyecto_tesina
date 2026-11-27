"""Consulta de recetas y registro de entregas parciales o completas."""

from django.db import transaction
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers

from .common import Conflict, Detail, RoleView, audit, output, signed_fields
from .consultation import PrescriptionOutput, SignedOutput, TestSignature, current_note, prescription_for
from .encounters import get_encounter
from .models import ClinicalNote, Dispense, DispenseItem, PrescriptionItem, Role


class PharmacyPrescription(serializers.Serializer):
    id = serializers.UUIDField()
    encounter_id = serializers.UUIDField()
    patient = serializers.SerializerMethodField()
    signed_at = serializers.DateTimeField()
    medications = PrescriptionOutput(many=True)
    status = serializers.SerializerMethodField()

    def get_patient(self, obj) -> dict[str, str]:
        patient = obj.snapshot["patient"]
        return {key: patient[key] for key in ("name", "chart_number")}

    def get_status(self, obj) -> str:
        items = list(obj.medications.all())
        if all(item.dispensed == item.quantity for item in items):
            return "complete"
        return "partial" if any(item.dispensed for item in items) else "pending"


def pharmacy_prescriptions():
    """Identifica las recetas vigentes a partir de la última nota de cada atención."""

    latest = ClinicalNote.objects.filter(encounter_id=OuterRef("encounter_id")).order_by("-version")
    return ClinicalNote.objects.filter(
        Exists(PrescriptionItem.objects.filter(note_id=OuterRef("pk")))
    ).annotate(
        latest_id=Subquery(latest.values("pk")[:1]),
        latest_origin=Subquery(latest.values("prescription_origin_id")[:1]),
    ).filter(
        # Una nota corregida puede conservar la receta original y su historial de entregas.
        Q(latest_origin=F("pk")) | Q(latest_id=F("pk"), latest_origin__isnull=True)
    ).prefetch_related("medications").order_by("-signed_at", "id")


class Prescriptions(RoleView):
    roles = (Role.PHARMACY,)
    serializer_class = PharmacyPrescription

    @extend_schema(
        tags=["Farmacia"],
        summary="Listar recetas",
        description=(
            "Farmacia consulta las recetas vigentes con su estado de dispensación y los saldos de los "
            "medicamentos."
        ),
        responses=PharmacyPrescription(many=True),
    )
    def get(self, request):
        audit(request.user, "pharmacy.prescriptions_read", "prescriptions")
        return self.collection(pharmacy_prescriptions())


class PrescriptionDetail(RoleView):
    roles = Prescriptions.roles
    serializer_class = PharmacyPrescription

    @extend_schema(
        tags=["Farmacia"],
        summary="Consultar receta",
        description="Farmacia consulta una receta vigente por su identificador, con sus medicamentos y saldos.",
    )
    def get(self, request, pk):
        note = get_object_or_404(pharmacy_prescriptions(), pk=pk)
        audit(request.user, "pharmacy.prescription_read", pk)
        return output(PharmacyPrescription, note)


class DeliveryItemInput(serializers.Serializer):
    prescription_item_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, max_value=100000)


class DeliveryInput(TestSignature):
    items = DeliveryItemInput(many=True, min_length=1, max_length=30)

    def validate_items(self, values):
        ids = {item["prescription_item_id"] for item in values}
        if len(values) != len(ids):
            raise serializers.ValidationError("Un medicamento aparece más de una vez.")
        return values


class DeliveryOutput(SignedOutput):
    id = serializers.UUIDField()
    note_id = serializers.UUIDField()


class Deliveries(RoleView):
    roles = (Role.PHARMACY,)
    serializer_class = DeliveryOutput

    @extend_schema(
        tags=["Farmacia"],
        summary="Listar entregas de una receta",
        description="Farmacia consulta el historial de entregas firmadas de la receta indicada.",
        responses=DeliveryOutput(many=True),
    )
    def get(self, request, pk):
        note = get_object_or_404(pharmacy_prescriptions(), pk=pk)
        audit(request.user, "pharmacy.deliveries_read", pk)
        return self.collection(note.deliveries.order_by("-signed_at", "id"))

    @extend_schema(
        tags=["Farmacia"],
        summary="Registrar entrega de medicamentos",
        description=(
            "Farmacia envía los identificadores de los medicamentos, las cantidades y la confirmación de firma "
            "de demostración. La entrega reduce el saldo de la receta vigente."
        ),
        request=DeliveryInput, responses={201: DeliveryOutput, 409: Detail},
    )
    @transaction.atomic
    def post(self, request, pk):
        data = self.input(DeliveryInput)
        note = get_object_or_404(ClinicalNote.objects.only("encounter_id"), pk=pk)
        # Comparte el bloqueo con las correcciones de notas para proteger la receta y su saldo.
        encounter = get_encounter(note.encounter_id, locked=True)
        active = prescription_for(current_note(encounter))
        if active.pk != pk:
            raise Conflict("La receta fue sustituida.")
        items = {item.pk: item for item in active.medications.all()}
        pending = []
        for row in data["items"]:
            item = items.get(row["prescription_item_id"])
            if item is None:
                raise serializers.ValidationError({"items": "El medicamento no pertenece a esta receta."})
            if item.dispensed + row["quantity"] > item.quantity:
                raise Conflict("La cantidad excede el saldo de la receta.")
            item.dispensed += row["quantity"]
            pending.append((item, row["quantity"]))
        complete = all(item.dispensed == item.quantity for item in items.values())
        snapshot = {
            "prescription_id": active.pk, "encounter_id": encounter.pk,
            "patient": active.snapshot["patient"], "complete": complete,
            "items": [
                {"id": item.pk, "name": item.name, "directions": item.directions, "quantity": quantity,
                 "remaining": item.quantity - item.dispensed}
                for item, quantity in pending
            ],
        }
        delivery = Dispense.objects.create(note=active, **signed_fields(request.user, snapshot))
        DispenseItem.objects.bulk_create([
            DispenseItem(delivery=delivery, prescription=item, quantity=quantity)
            for item, quantity in pending
        ])
        PrescriptionItem.objects.bulk_update([item for item, _ in pending], ["dispensed"])
        audit(request.user, "pharmacy.dispense_signed", delivery.pk, prescription=str(pk), digest=delivery.digest)
        return output(DeliveryOutput, delivery, code=201)
