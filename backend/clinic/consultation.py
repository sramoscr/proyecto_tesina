"""Borradores médicos, notas firmadas y recetas asociadas a la consulta."""

from datetime import timedelta
import json

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.response import Response

from .admission import patient_snapshot
from .common import Conflict, Detail, RoleView, audit, canonical, output, signed_fields
from .encounter_actions import ADMINISTRATIVE_STATUSES
from .encounters import TriageSerializer, get_encounter
from .models import ClinicalDraft, ClinicalNote, DiagnosisCode, Encounter, PrescriptionItem, Role


class TestSignature(serializers.Serializer):
    confirm_signature = serializers.BooleanField(help_text="Confirma la firma de prueba de esta versión.")

    def validate_confirm_signature(self, value):
        if not value:
            raise serializers.ValidationError("Debes confirmar la firma de prueba.")
        return value


class MedicationInput(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    directions = serializers.CharField(max_length=500)
    quantity = serializers.IntegerField(min_value=1, max_value=100000)


class ConsultationInput(serializers.Serializer):
    anamnesis = serializers.CharField(max_length=8000)
    diagnoses = serializers.ListField(
        child=serializers.RegexField(r"^[A-Za-z][A-Za-z0-9.]{2,15}$", max_length=16),
        min_length=1, max_length=20, help_text="Lista de códigos CIE-10. El primero es el diagnóstico principal.",
    )
    treatment = serializers.CharField(max_length=5000, allow_blank=True, default="")
    medications = MedicationInput(many=True, max_length=30, default=list)
    rest_days = serializers.IntegerField(min_value=1, max_value=30, allow_null=True, default=None)

    def validate_diagnoses(self, values):
        codes = [value.upper().replace(".", "") for value in values]
        if len(codes) != len(set(codes)):
            raise serializers.ValidationError("Hay diagnósticos repetidos.")
        return codes


class DraftOutput(serializers.Serializer):
    author_id = serializers.IntegerField()
    updated_at = serializers.DateTimeField()
    content = ConsultationInput()


class SignedOutput(serializers.Serializer):
    signer_id = serializers.IntegerField()
    signed_at = serializers.DateTimeField()
    snapshot = serializers.DictField()
    digest = serializers.CharField()


class PrescriptionOutput(serializers.ModelSerializer):
    remaining = serializers.SerializerMethodField()

    def get_remaining(self, obj) -> int:
        return obj.quantity - obj.dispensed

    class Meta:
        model = PrescriptionItem
        fields = ("id", "name", "directions", "quantity", "dispensed", "remaining")


def current_note(encounter):
    return encounter.notes.select_related("prescription_origin").order_by("-version").first()


def prescription_for(note):
    """Resuelve qué versión de la nota conserva la receta y sus saldos."""

    return note.prescription_origin or note


class NoteOutput(SignedOutput):
    id = serializers.UUIDField()
    version = serializers.IntegerField()
    encounter_id = serializers.UUIDField()
    prescription_id = serializers.SerializerMethodField()
    medications = serializers.SerializerMethodField()

    def get_prescription_id(self, note) -> str:
        return str(prescription_for(note).pk)

    @extend_schema_field(PrescriptionOutput(many=True))
    def get_medications(self, note):
        return PrescriptionOutput(prescription_for(note).medications.all(), many=True).data


class DraftView(RoleView):
    roles = (Role.DOCTOR,)
    serializer_class = DraftOutput

    @extend_schema(
        tags=["Consulta clínica"],
        summary="Consultar borrador clínico",
        description="El personal médico consulta el borrador guardado de la atención.",
    )
    def get(self, request, pk):
        draft = get_object_or_404(ClinicalDraft, encounter_id=pk)
        audit(request.user, "clinical.draft_read", pk)
        return output(DraftOutput, draft)

    @extend_schema(
        tags=["Consulta clínica"],
        summary="Guardar borrador clínico",
        description=(
            "El personal médico envía los datos de la consulta para crear o reemplazar el borrador después del "
            "triaje."
        ),
        request=ConsultationInput, responses=DraftOutput,
    )
    @transaction.atomic
    def put(self, request, pk):
        encounter = get_encounter(pk, locked=True)
        if encounter.status in ADMINISTRATIVE_STATUSES:
            raise Conflict("La atención fue cerrada o anulada por Admisión.")
        if encounter.status == Encounter.Status.TRIAGE:
            raise Conflict("El triaje debe estar registrado.")
        data = self.input(ConsultationInput)
        draft, _ = ClinicalDraft.objects.update_or_create(
            encounter=encounter,
            defaults={"author": request.user, "content": json.loads(canonical(data))},
        )
        audit(request.user, "clinical.draft_saved", pk)
        return output(DraftOutput, draft)


class ClinicalNotes(RoleView):
    roles = (Role.DOCTOR,)
    serializer_class = NoteOutput

    @extend_schema(
        tags=["Consulta clínica"],
        summary="Listar versiones de la nota clínica",
        description=(
            "El personal médico consulta las versiones firmadas de una atención, ordenadas de la más reciente a "
            "la más antigua."
        ),
        responses=NoteOutput(many=True),
    )
    def get(self, request, pk):
        encounter = get_encounter(pk)
        audit(request.user, "clinical.notes_read", pk)
        return self.collection(encounter.notes.select_related("prescription_origin").order_by("-version"))

    @extend_schema(
        tags=["Consulta clínica"],
        summary="Firmar nota clínica",
        description=(
            "El personal médico confirma la firma de demostración de su borrador. Si el triaje está registrado y "
            "las órdenes tienen resultados, se crea una versión firmada y se finaliza la atención."
        ),
        request=TestSignature, responses={201: NoteOutput, 409: Detail},
    )
    @transaction.atomic
    def post(self, request, pk):
        self.input(TestSignature)
        encounter = get_encounter(pk, locked=True)
        if encounter.status in ADMINISTRATIVE_STATUSES:
            raise Conflict("La atención fue cerrada o anulada por Admisión.")
        if encounter.status == Encounter.Status.TRIAGE:
            raise Conflict("El triaje debe estar registrado.")
        draft = getattr(encounter, "draft", None)
        if draft is None or draft.author_id != request.user.pk:
            raise Conflict("Guarda el borrador con tu usuario antes de firmar.")
        if encounter.orders.filter(results__isnull=True).exists():
            raise Conflict("Hay órdenes sin resultados. La atención permanece pendiente.")

        previous = current_note(encounter)
        # Conserva la descripción y edición que se firmaron para los diagnósticos previos.
        previous_diagnoses = {item["code"]: item for item in previous.snapshot["diagnoses"]} if previous else {}
        data = draft.content
        selected = DiagnosisCode.objects.in_bulk(data["diagnoses"])
        diagnoses = []
        for code in data["diagnoses"]:
            if code in previous_diagnoses:
                diagnoses.append(previous_diagnoses[code])
            elif code in selected and selected[code].active:
                diagnosis = selected[code]
                diagnoses.append({"code": code, "description": diagnosis.description, "edition": diagnosis.edition})
            else:
                raise serializers.ValidationError({"diagnoses": f"Código inactivo o inexistente: {code}."})

        version = previous.version + 1 if previous else 1
        origin = prescription_for(previous) if previous else None
        # Una receta con entregas conserva sus medicamentos y el saldo ya dispensado.
        if origin and origin.deliveries.exists():
            if origin.snapshot["medications"] != data["medications"]:
                raise Conflict("La receta ya tiene entregas. Conserva los medicamentos al corregir la atención.")
        else:
            origin = None
        today = timezone.localdate()
        days = data["rest_days"]
        rest = {"days": days, "start": today, "end": today + timedelta(days=days - 1)} if days else None
        results = [
            {"id": result.pk, "order_id": result.order_id, "version": result.version, "digest": result.digest}
            for order in encounter.orders.prefetch_related("results").order_by("created_at")
            if (result := max(order.results.all(), key=lambda item: item.version, default=None))
        ]
        snapshot = {
            "encounter_id": encounter.pk, "patient": patient_snapshot(encounter.patient), "version": version,
            "anamnesis": data["anamnesis"], "diagnoses": diagnoses, "treatment": data["treatment"],
            "medications": data["medications"], "rest": rest, "results": results,
            "triage": TriageSerializer(encounter.triage).data,
            "prescription_origin": origin.pk if origin else None,
        }
        note = ClinicalNote.objects.create(
            encounter=encounter, version=version, prescription_origin=origin,
            **signed_fields(request.user, snapshot),
        )
        if origin is None:
            PrescriptionItem.objects.bulk_create([
                PrescriptionItem(note=note, position=position, **item)
                for position, item in enumerate(data["medications"], start=1)
            ])
        draft.delete()
        encounter.doctor = request.user
        encounter.status = Encounter.Status.FINISHED
        encounter.finished_at = note.signed_at
        encounter.save(update_fields=["doctor", "status", "finished_at"])
        audit(request.user, "clinical.signed", note.pk, encounter=str(pk), version=version, digest=note.digest)
        return output(NoteOutput, note, code=201)


class NoteDetail(RoleView):
    roles = (Role.DOCTOR,)
    serializer_class = NoteOutput

    @extend_schema(
        tags=["Consulta clínica"],
        summary="Consultar nota clínica firmada",
        description="El personal médico consulta una versión firmada de la nota por su identificador.",
    )
    def get(self, request, pk):
        note = get_object_or_404(ClinicalNote.objects.select_related("prescription_origin"), pk=pk)
        audit(request.user, "clinical.note_read", pk)
        return Response(NoteOutput(note).data)
