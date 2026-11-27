"""Apertura de atenciones, registro de triaje y búsqueda de diagnósticos."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_field
from rest_framework import serializers
from rest_framework.response import Response

from .common import Conflict, Detail, RoleView, audit, output
from .encounter_actions import (
    ADMINISTRATIVE_STATUSES, CLOSE_DELAY, OPEN_STATUSES, REASONS, RESULT_MESSAGES,
    apply_request, awaiting_triage, can_close_by_age,
)
from .models import DiagnosisCode, Encounter, EncounterRequest, Patient, Role, Triage


def get_encounter(pk, *, locked=False):
    """Recupera la atención y, si se solicita, bloquea su fila durante la transacción."""

    queryset = Encounter.objects.select_related("patient")
    if locked:
        queryset = queryset.select_for_update(of=("self",))
    return get_object_or_404(queryset, pk=pk)


class TriageSerializer(serializers.ModelSerializer):
    author_id = serializers.IntegerField(read_only=True)
    systolic = serializers.IntegerField(min_value=20, max_value=350, help_text="mmHg")
    diastolic = serializers.IntegerField(min_value=10, max_value=250, help_text="mmHg")
    pulse = serializers.IntegerField(min_value=10, max_value=350, help_text="latidos/min")
    respiratory_rate = serializers.IntegerField(min_value=1, max_value=150, help_text="respiraciones/min")
    temperature = serializers.DecimalField(max_digits=4, decimal_places=1, min_value=Decimal("20"), max_value=Decimal("50"), help_text="°C")
    oxygen_saturation = serializers.DecimalField(max_digits=4, decimal_places=1, min_value=Decimal("0"), max_value=Decimal("100"), help_text="%")
    weight = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.05"), max_value=Decimal("750"), help_text="kg")
    height = serializers.DecimalField(max_digits=5, decimal_places=1, min_value=Decimal("5"), max_value=Decimal("300"), help_text="cm")

    class Meta:
        model = Triage
        fields = (
            "id", "author_id", "measured_at", "systolic", "diastolic", "pulse", "respiratory_rate",
            "temperature", "oxygen_saturation", "weight", "height",
        )
        read_only_fields = ("id",)

    def validate(self, data):
        if data["systolic"] <= data["diastolic"]:
            raise serializers.ValidationError("La presión sistólica debe superar la diastólica.")
        if data["measured_at"] > timezone.now() + timedelta(minutes=5):
            raise serializers.ValidationError({"measured_at": "La medición no puede estar en el futuro."})
        return data


class EncounterSummary(serializers.ModelSerializer):
    patient_id = serializers.UUIDField(read_only=True)
    chart_number = serializers.CharField(source="patient.chart_number")
    patient_name = serializers.SerializerMethodField()
    doctor_id = serializers.IntegerField(read_only=True, allow_null=True)
    triage = serializers.SerializerMethodField()

    def get_patient_name(self, obj) -> str:
        return f"{obj.patient.first_name} {obj.patient.last_name}"

    @extend_schema_field(TriageSerializer(allow_null=True))
    def get_triage(self, obj):
        request = self.context.get("request")
        if request and request.user.role == Role.ADMISSION:
            return None
        value = getattr(obj, "triage", None)
        return TriageSerializer(value).data if value else None

    class Meta:
        model = Encounter
        fields = ("id", "patient_id", "chart_number", "patient_name", "status", "created_at", "doctor_id", "finished_at", "triage")


class StrictEncounterInput(serializers.Serializer):
    """Rechaza campos que no pertenecen al contrato administrativo."""

    def to_internal_value(self, data):
        if isinstance(data, dict) and set(data) - set(self.fields):
            raise serializers.ValidationError({"non_field_errors": ["La solicitud incluye campos ajenos a esta operación."]})
        return super().to_internal_value(data)


class EncounterOpen(StrictEncounterInput):
    patient_id = serializers.UUIDField()
    request_id = serializers.UUIDField()
    opening_revision = serializers.IntegerField(min_value=0, max_value=9223372036854775807)
    confirm_new_visit = serializers.BooleanField()

    def validate_confirm_new_visit(self, value):
        if not value:
            raise serializers.ValidationError("Confirma que se trata de una nueva visita.")
        return value


class EncounterFilters(serializers.Serializer):
    patient_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Encounter.Status.choices, required=False)


class AdministrativeEncounter(serializers.Serializer):
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    status = serializers.ChoiceField(choices=Encounter.Status.choices)
    can_close = serializers.BooleanField()
    can_cancel = serializers.BooleanField()
    close_available_at = serializers.DateTimeField(allow_null=True)
    administrative_action_at = serializers.DateTimeField(allow_null=True)
    reason = serializers.CharField(allow_null=True)
    retained_encounter_id = serializers.UUIDField(allow_null=True)


class AdministrativeHistoryPage(serializers.Serializer):
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = AdministrativeEncounter(many=True)


class AdmissionHistoryOutput(serializers.Serializer):
    patient_id = serializers.UUIDField()
    opening_revision = serializers.IntegerField()
    checked_at = serializers.DateTimeField()
    open_encounters = AdministrativeEncounter(many=True)
    history = AdministrativeHistoryPage()


class EncounterRequestOutput(serializers.ModelSerializer):
    request_id = serializers.UUIDField(source="pk", read_only=True)
    encounter_id = serializers.UUIDField(read_only=True, allow_null=True)
    retained_encounter_id = serializers.UUIDField(read_only=True, allow_null=True)
    current_status = serializers.ChoiceField(
        source="encounter.status", choices=Encounter.Status.choices, read_only=True, default=None, allow_null=True,
    )

    class Meta:
        model = EncounterRequest
        fields = (
            "request_id", "action", "outcome", "code", "resolved_at",
            "encounter_id", "retained_encounter_id", "current_status",
        )


class EncounterActionError(serializers.Serializer):
    detail = serializers.CharField()
    code = serializers.CharField(required=False)
    request_id = serializers.UUIDField(required=False)
    current_status = serializers.ChoiceField(choices=Encounter.Status.choices, required=False)
    blocking_encounters = AdministrativeEncounter(many=True, required=False)


class AdmissionActionInput(StrictEncounterInput):
    request_id = serializers.UUIDField()
    action = serializers.ChoiceField(choices=[EncounterRequest.Action.CLOSE, EncounterRequest.Action.CANCEL])
    retained_encounter_id = serializers.UUIDField(required=False)
    confirm_same_visit = serializers.BooleanField(required=False)

    def validate(self, attrs):
        if attrs["action"] == EncounterRequest.Action.CANCEL:
            if "retained_encounter_id" not in attrs or not attrs.get("confirm_same_visit"):
                raise serializers.ValidationError("Elige la atención válida y confirma que corresponde a la misma visita.")
        elif "retained_encounter_id" in attrs or "confirm_same_visit" in attrs:
            raise serializers.ValidationError("El cierre por antigüedad no usa otra atención.")
        return attrs


def administrative_row(row, checked_at, can_retain=False, action=None):
    """Expone únicamente datos administrativos y disponibilidad de acciones."""
    close = can_close_by_age(row.status, row.has_triage, row.created_at, checked_at)
    awaiting = awaiting_triage(row.status, row.has_triage)
    return {
        "id": row.pk, "created_at": row.created_at, "status": row.status,
        "can_close": close, "can_cancel": awaiting and can_retain,
        "close_available_at": row.created_at + CLOSE_DELAY if awaiting and not close else None,
        "administrative_action_at": action.resolved_at if action else None,
        "reason": REASONS[action.action] if action else None,
        "retained_encounter_id": action.retained_encounter_id if action else None,
    }


def administrative_encounters(patient_id):
    return Encounter.objects.filter(patient_id=patient_id).annotate(
        has_triage=Exists(Triage.objects.filter(encounter_id=OuterRef("pk"))),
    ).order_by("-created_at", "id")


def request_conflict(result):
    data = {"request_id": str(result.pk), "code": result.code, "detail": RESULT_MESSAGES[result.code]}
    if result.encounter_id:
        data["current_status"] = result.encounter.status
    if result.code == "open_encounters":
        current = administrative_encounters(result.patient_id).filter(status__in=OPEN_STATUSES)
        data["blocking_encounters"] = AdministrativeEncounter(
            [administrative_row(row, timezone.now()) for row in current], many=True,
        ).data
    return Response(data, status=409)


class AdmissionHistory(RoleView):
    roles = (Role.ADMISSION,)
    serializer_class = AdmissionHistoryOutput

    @extend_schema(
        tags=["Pacientes y admisión"], summary="Consultar historial administrativo de atenciones",
        description="Admisión consulta las atenciones abiertas y el historial terminal de una historia clínica.",
        parameters=[
            OpenApiParameter("page", int), OpenApiParameter("page_size", int),
            OpenApiParameter("terminal_status", str, enum=[Encounter.Status.FINISHED]),
        ],
        responses={
            200: AdmissionHistoryOutput, 400: OpenApiResponse(description="Filtro de atenciones terminales inválido."),
            403: Detail, 404: Detail,
        },
    )
    @transaction.atomic
    def get(self, request, patient_id):
        patient = get_object_or_404(Patient.objects.select_for_update(no_key=True), pk=patient_id)
        rows = administrative_encounters(patient.pk)
        checked_at = timezone.now()
        opened = list(rows.filter(status__in=OPEN_STATUSES))
        references = len(opened) + rows.filter(status=Encounter.Status.FINISHED).count()
        terminal = rows.exclude(status__in=OPEN_STATUSES)
        terminal_status = request.query_params.get("terminal_status")
        if terminal_status:
            if terminal_status != Encounter.Status.FINISHED:
                raise serializers.ValidationError({"terminal_status": "El filtro admite solo atenciones finalizadas."})
            terminal = terminal.filter(status=terminal_status)
        page = self.paginate_queryset(terminal)
        actions = {
            result.encounter_id: result
            for result in EncounterRequest.objects.filter(
                encounter_id__in=[row.pk for row in page],
                outcome=EncounterRequest.Outcome.APPLIED, action__in=REASONS,
            )
        }
        history = self.get_paginated_response(AdministrativeEncounter(
            [administrative_row(row, checked_at, action=actions.get(row.pk)) for row in page], many=True,
        ).data).data
        return Response(AdmissionHistoryOutput({
            "patient_id": patient.pk, "opening_revision": patient.opening_revision, "checked_at": checked_at,
            "open_encounters": [administrative_row(row, checked_at, references > 1) for row in opened],
            "history": history,
        }).data)


class AdmissionAction(RoleView):
    roles = (Role.ADMISSION,)
    serializer_class = AdmissionActionInput

    @extend_schema(
        tags=["Pacientes y admisión"], summary="Cerrar o anular una atención",
        description="Admisión confirma un cierre por antigüedad o una anulación por duplicidad con motivo fijo.",
        responses={
            200: EncounterRequestOutput, 400: OpenApiResponse(description="Acción o datos de confirmación inválidos."),
            403: Detail, 404: Detail, 409: EncounterActionError,
        },
    )
    def post(self, request, pk):
        target = get_object_or_404(Encounter, pk=pk)
        data = self.input()
        action = data["action"]
        parameters = {"encounter_id": str(target.pk)}
        if action == EncounterRequest.Action.CANCEL:
            parameters.update(retained_encounter_id=str(data["retained_encounter_id"]), confirm_same_visit=True)
        result, _ = apply_request(request.user, target.patient_id, data["request_id"], action, parameters)
        if result.code:
            return request_conflict(result)
        return Response(EncounterRequestOutput(result).data)


class AdmissionRequests(RoleView):
    roles = (Role.ADMISSION,)
    serializer_class = EncounterRequestOutput

    @extend_schema(
        tags=["Pacientes y admisión"], summary="Listar solicitudes de una historia",
        description="Admisión consulta sus propias confirmaciones y el estado actual de la atención.",
        responses={200: EncounterRequestOutput(many=True), 403: Detail, 404: Detail},
    )
    def get(self, request, patient_id):
        get_object_or_404(Patient, pk=patient_id)
        return self.collection(own_requests(request.user, patient_id))


class AdmissionRequestDetail(RoleView):
    roles = (Role.ADMISSION,)
    serializer_class = EncounterRequestOutput

    @extend_schema(
        tags=["Pacientes y admisión"], summary="Consultar el resultado de una solicitud",
        description="Admisión recupera el resultado original de una confirmación por su referencia.",
        responses={200: EncounterRequestOutput, 403: Detail, 404: Detail},
    )
    def get(self, request, patient_id, request_id):
        result = get_object_or_404(own_requests(request.user, patient_id), pk=request_id)
        return Response(self.get_serializer(result).data)


def own_requests(actor, patient_id):
    return EncounterRequest.objects.filter(
        actor=actor, patient_id=patient_id, resolved_at__isnull=False,
    ).select_related("encounter").order_by("-resolved_at", "id")

class Encounters(RoleView):
    roles = (Role.ADMISSION, Role.TRIAGE, Role.DOCTOR)
    serializer_class = EncounterSummary

    @extend_schema(
        tags=["Atenciones y triaje"],
        summary="Listar atenciones",
        description=(
            "Admisión, triaje y personal médico pueden listar y filtrar atenciones. Triaje solo ve las que están "
            "pendientes de su evaluación."
        ),
        parameters=[EncounterFilters], responses=EncounterSummary(many=True),
    )
    def get(self, request):
        filters = EncounterFilters(data=request.query_params)
        filters.is_valid(raise_exception=True)
        queryset = Encounter.objects.select_related("patient", "triage").order_by("-created_at", "id")
        queryset = queryset.filter(**filters.validated_data)
        if request.user.role == Role.TRIAGE:
            queryset = queryset.filter(status=Encounter.Status.TRIAGE)
        audit(request.user, "encounter.list", "encounters")
        return self.collection(queryset)

    @extend_schema(
        tags=["Atenciones y triaje"],
        summary="Abrir atención",
        description="Admisión confirma una nueva visita con una referencia única y la revisión consultada de la historia.",
        request=EncounterOpen,
        responses={
            201: EncounterSummary, 200: EncounterSummary, 400: OpenApiResponse(description="Datos de apertura inválidos."),
            403: Detail, 404: Detail, 409: EncounterActionError,
        },
    )
    def post(self, request):
        from .admission import assert_admission
        assert_admission(request)
        data = self.input(EncounterOpen)
        result, created = apply_request(
            request.user, data["patient_id"], data["request_id"], EncounterRequest.Action.OPEN,
            {"opening_revision": data["opening_revision"], "confirm_new_visit": True},
        )
        if result.code:
            return request_conflict(result)
        # Un reenvío puede encontrar la atención en consulta. Admisión conserva su proyección sin signos vitales.
        return Response(self.get_serializer(result.encounter).data, status=201 if created else 200)


class EncounterDetail(RoleView):
    roles = Encounters.roles
    serializer_class = EncounterSummary

    @extend_schema(
        tags=["Atenciones y triaje"],
        summary="Consultar atención",
        description=(
            "Admisión, triaje y personal médico pueden consultar una atención por su identificador. Los datos "
            "visibles dependen del rol."
        ),
    )
    def get(self, request, pk):
        queryset = Encounter.objects.select_related("patient", "triage")
        if request.user.role == Role.TRIAGE:
            queryset = queryset.filter(status=Encounter.Status.TRIAGE)
        encounter = get_object_or_404(queryset, pk=pk)
        audit(request.user, "encounter.read", pk)
        return Response(self.get_serializer(encounter).data)


class RecordTriage(RoleView):
    roles = (Role.TRIAGE,)
    serializer_class = TriageSerializer

    @extend_schema(
        tags=["Atenciones y triaje"],
        summary="Registrar triaje",
        description=(
            "El personal de triaje registra las mediciones de la atención. Al guardarlas, la atención pasa a "
            "consulta."
        ),
        responses={201: TriageSerializer, 409: EncounterActionError},
    )
    @transaction.atomic
    def post(self, request, pk):
        data = self.input()
        encounter = get_encounter(pk, locked=True)
        if encounter.status in ADMINISTRATIVE_STATUSES:
            raise Conflict(
                "La atención salió de la cola de triaje.",
                extra={"code": "encounter_state_changed", "current_status": encounter.status},
            )
        if encounter.status != Encounter.Status.TRIAGE:
            raise Conflict("La atención ya pasó por triaje.")
        if data["measured_at"] < encounter.created_at - timedelta(minutes=5):
            raise serializers.ValidationError({"measured_at": "La medición debe corresponder a esta atención."})
        triage = Triage.objects.create(encounter=encounter, author=request.user, **data)
        encounter.status = Encounter.Status.CONSULTATION
        encounter.save(update_fields=["status"])
        audit(request.user, "triage.recorded", pk)
        return output(TriageSerializer, triage, code=201)


class CodeOutput(serializers.ModelSerializer):
    class Meta:
        model = DiagnosisCode
        fields = ("code", "description", "edition", "active")


class DiagnosisCodes(RoleView):
    roles = (Role.DOCTOR,)
    serializer_class = CodeOutput

    @extend_schema(
        tags=["Catálogo CIE-10"],
        summary="Buscar diagnósticos CIE-10",
        description=(
            "El personal médico consulta el catálogo activo. Usa el parámetro q para buscar por código o por "
            "palabras de la descripción."
        ),
        parameters=[OpenApiParameter("q", str, description="Código CIE-10 o palabras de la descripción")],
        responses=CodeOutput(many=True),
    )
    def get(self, request):
        value = request.query_params.get("q", "").strip()[:100]
        queryset = DiagnosisCode.objects.filter(active=True).order_by("code")
        for term in value.split()[:8]:
            queryset = queryset.filter(Q(code__icontains=term.replace(".", "")) | Q(description__unaccent__icontains=term))
        return self.collection(queryset)
