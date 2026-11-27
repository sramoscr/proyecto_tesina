"""Registro de pacientes y revisión de posibles coincidencias de identidad."""

from datetime import timedelta
import re
import unicodedata
from uuid import UUID

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rapidfuzz import fuzz
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .common import Conflict, Detail, RoleView, age_on, audit, output, transaction_lock, validate_birth_date
from .models import Patient, Role


def normalize_name(value):
    ascii_name = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().casefold()
    return " ".join(re.findall(r"[a-z]+", ascii_name))


def phonetic(value):
    """Simplifica variantes ortográficas para comparar cómo suenan los nombres."""

    name = normalize_name(value)
    for original, replacement in (("qu", "k"), ("ce", "se"), ("ci", "si"), ("ll", "y"), ("v", "b"), ("z", "s"), ("h", "")):
        name = name.replace(original, replacement)
    return " ".join(sorted(name.split()))


PATIENT_FIELDS = (
    "first_name", "last_name", "birth_date", "sex", "nationality", "education", "address",
    "phone", "email", "coverage", "document_type", "document_number",
)


class PatientOutput(serializers.ModelSerializer):
    chart_number = serializers.CharField(read_only=True)
    age = serializers.SerializerMethodField()

    def get_age(self, obj) -> int:
        return age_on(obj.birth_date)

    class Meta:
        model = Patient
        fields = ("id", "chart_number", "age", *PATIENT_FIELDS)
        read_only_fields = fields


class IdentityInput(serializers.Serializer):
    first_name = serializers.CharField(max_length=120)
    last_name = serializers.CharField(max_length=120)
    birth_date = serializers.DateField(validators=[validate_birth_date])
    document_type = serializers.ChoiceField(choices=Patient.Document.choices, allow_blank=True, required=False)
    document_number = serializers.CharField(max_length=24, allow_blank=True, required=False)

    def validate(self, data):
        old = self.instance
        kind = data.get("document_type", old.document_type if old else "")
        number = data.get("document_number", old.document_number if old else "")
        number = re.sub(r"[-\s]", "", number).upper()
        if bool(kind) != bool(number):
            raise serializers.ValidationError("Especifica tipo y número de documento juntos.")
        if kind == Patient.Document.DNI and not re.fullmatch(r"[0-9]{8}", number):
            raise serializers.ValidationError({"document_number": "El DNI debe contener ocho dígitos."})
        if kind == Patient.Document.CE and not re.fullmatch(r"[A-Z0-9]{1,20}", number):
            raise serializers.ValidationError({"document_number": "El CE debe ser alfanumérico."})
        return {**data, "document_type": kind, "document_number": number}


class PatientInput(IdentityInput):
    sex = serializers.ChoiceField(choices=Patient.Sex.choices)
    nationality = serializers.CharField(max_length=80)
    education = serializers.CharField(max_length=80, required=False, allow_blank=True)
    address = serializers.CharField(max_length=250)
    phone = serializers.CharField(max_length=25, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    coverage = serializers.ChoiceField(choices=Patient.Coverage.choices)
    duplicate_reason = serializers.CharField(max_length=500, required=False)


class Candidate(serializers.Serializer):
    id = serializers.UUIDField()
    chart_number = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    birth_date = serializers.DateField()
    exact_document = serializers.BooleanField()
    score = serializers.FloatField()
    reasons = serializers.ListField(child=serializers.CharField())


class DuplicateConflict(Detail):
    candidates = Candidate(many=True, required=False)


def find_matches(identity, exclude=None):
    """Busca documentos exactos y candidatos por fecha de nacimiento y similitud de nombres."""

    birth = identity["birth_date"]
    document = identity.get("document_number")
    same_document = (
        Q(document_type=identity["document_type"], document_number=document) if document else Q(pk__in=[])
    )
    # Incluye un día de margen para detectar errores al digitar la fecha.
    window = Q(birth_date__range=(birth - timedelta(days=1), birth + timedelta(days=1)))
    candidates = Patient.objects.filter(same_document | window).exclude(pk=exclude).only(
        "id", "first_name", "last_name", "birth_date", "document_type", "document_number"
    )
    first, last = (normalize_name(identity[field]) for field in ("first_name", "last_name"))
    matches = []
    for patient in candidates.iterator():
        exact = (
            bool(document) and document == patient.document_number
            and patient.document_type == identity["document_type"]
        )
        first_score = fuzz.token_sort_ratio(first, normalize_name(patient.first_name))
        last_score = fuzz.token_sort_ratio(last, normalize_name(patient.last_name))
        names_sound_alike = bool(first and last) and (
            phonetic(first) == phonetic(patient.first_name) and phonetic(last) == phonetic(patient.last_name)
        )
        same_birth = birth == patient.birth_date
        score = 100 if exact else (first_score * .35 + last_score * .45 + (20 if same_birth else 8))
        if not exact and not names_sound_alike and (first_score < 65 or last_score < 70 or score < 83):
            continue
        reasons = ["documento exacto"] if exact else ["nombres fonéticamente compatibles" if names_sound_alike else "nombres similares"]
        reasons.append("fecha de nacimiento igual" if same_birth else "fecha de nacimiento diferente")
        matches.append({
            "id": patient.pk, "chart_number": patient.chart_number, "first_name": patient.first_name,
            "last_name": patient.last_name, "birth_date": patient.birth_date, "exact_document": exact,
            "score": round(score, 2), "reasons": reasons,
        })
    return sorted(matches, key=lambda match: (-match["score"], not match["exact_document"], str(match["id"])))[:10]


def save_patient(user, data, patient=None):
    """Aplica las reglas de duplicados y audita las excepciones justificadas."""

    identity = {field: data.get(field, getattr(patient, field, None)) for field in IdentityInput().fields}
    identity_changed = patient is None or any(identity[field] != getattr(patient, field) for field in identity)
    reason = data.pop("duplicate_reason", "")
    matches = find_matches(identity, exclude=getattr(patient, "pk", None)) if identity_changed else []
    if any(candidate["exact_document"] for candidate in matches):
        raise Conflict("Ya existe una historia con ese documento.")
    if matches and not reason:
        raise Conflict(
            "Revisa las coincidencias e indica el motivo si decides continuar.",
            extra={"candidates": Candidate(matches, many=True).data},
        )
    if patient is None:
        patient = Patient.objects.create(**data, created_by=user)
        action = "patient.created"
    else:
        for field, value in data.items():
            setattr(patient, field, value)
        patient.save(update_fields=list(data))
        action = "patient.updated"
    audit(user, action, patient.pk, provisional=not patient.document_number)
    if matches:
        audit(user, "patient.duplicate_override", patient.pk, reason=reason, candidates=[str(m["id"]) for m in matches])
    return patient


class Matches(RoleView):
    roles = (Role.ADMISSION,)
    serializer_class = IdentityInput

    @extend_schema(
        tags=["Pacientes y admisión"],
        summary="Buscar posibles duplicados",
        description=(
            "Admisión envía nombres, apellidos y fecha de nacimiento, además del documento si está disponible, "
            "para revisar posibles coincidencias."
        ),
        responses=Candidate(many=True),
    )
    def post(self, request):
        matches = find_matches(self.input())
        audit(request.user, "patient.duplicate_review", "patients", candidate_count=len(matches))
        return Response(Candidate(matches, many=True).data)


class Patients(RoleView):
    roles = (Role.ADMISSION, Role.DOCTOR)
    serializer_class = PatientOutput

    @extend_schema(
        tags=["Pacientes y admisión"],
        summary="Buscar pacientes",
        description=(
            "Lista pacientes para admisión y personal médico. Usa el parámetro de búsqueda para localizar un "
            "registro."
        ),
        parameters=[OpenApiParameter("q", str, description="Nombre, apellido, documento o código HC")],
        responses=PatientOutput(many=True),
    )
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        patients = Patient.objects.order_by("last_name", "first_name", "id")
        if query.upper().startswith("HC-"):
            try:
                patients = patients.filter(pk=UUID(query[3:]))
            except ValueError:
                patients = patients.none()
        elif query:
            for term in query.split()[:8]:
                patients = patients.filter(
                    Q(first_name__unaccent__icontains=term)
                    | Q(last_name__unaccent__icontains=term)
                    | Q(document_number__iexact=term)
                )
        audit(request.user, "patient.search", "patients")
        return self.collection(patients)

    @extend_schema(
        tags=["Pacientes y admisión"],
        summary="Registrar paciente",
        description=(
            "Admisión registra los datos del paciente. Se permite un alta provisional sin documento. Una "
            "coincidencia aproximada requiere una justificación para continuar."
        ),
        request=PatientInput, responses={201: PatientOutput, 409: DuplicateConflict},
        examples=[OpenApiExample("Alta provisional ficticia", request_only=True, value={
            "first_name": "Elena", "last_name": "Vera Ramos", "birth_date": "1995-05-15",
            "sex": "female", "nationality": "Peruana", "address": "Av. Ficticia 100", "coverage": "SIS",
        })],
    )
    @transaction.atomic
    def post(self, request):
        assert_admission(request)
        # Coordina la búsqueda y el alta con las actualizaciones de identidad.
        transaction_lock(4002)
        return output(PatientOutput, save_patient(request.user, self.input(PatientInput)), code=201)


def assert_admission(request):
    if request.user.role != Role.ADMISSION:
        raise PermissionDenied("Solo admisión puede registrar o actualizar pacientes.")


class PatientDetail(RoleView):
    roles = Patients.roles
    serializer_class = PatientOutput

    @extend_schema(
        tags=["Pacientes y admisión"],
        summary="Consultar paciente",
        description="Admisión y personal médico pueden consultar la ficha del paciente por su identificador.",
    )
    def get(self, request, pk):
        patient = get_object_or_404(Patient, pk=pk)
        audit(request.user, "patient.read", pk)
        return output(PatientOutput, patient)

    @extend_schema(
        tags=["Pacientes y admisión"],
        summary="Actualizar datos de un paciente",
        description=(
            "Admisión envía los campos que desea modificar. Si cambia la identidad, se vuelven a comprobar las "
            "coincidencias."
        ),
        request=PatientInput, responses={200: PatientOutput, 409: DuplicateConflict},
    )
    @transaction.atomic
    def patch(self, request, pk):
        assert_admission(request)
        transaction_lock(4002)
        patient = get_object_or_404(Patient.objects.select_for_update(), pk=pk)
        data = self.input(PatientInput, instance=patient, partial=True)
        return output(PatientOutput, save_patient(request.user, data, patient))


def patient_snapshot(patient):
    """Captura los datos del paciente que se conservarán en el registro firmado."""

    return {
        "id": patient.pk,
        "chart_number": patient.chart_number,
        "name": f"{patient.first_name} {patient.last_name}",
        "birth_date": patient.birth_date,
        "document_type": patient.document_type,
        "document_number": patient.document_number,
    }
