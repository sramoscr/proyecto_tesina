"""Órdenes de exámenes, resultados versionados y adjuntos privados."""

from io import BytesIO
from pathlib import PurePosixPath
import re
from uuid import uuid4

from django.db import transaction
from django.db.models import Exists, OuterRef
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from rest_framework import serializers
from rest_framework.parsers import MultiPartParser

from .admission import patient_snapshot
from .common import Conflict, FileView, RoleView, audit, digest, output, signed_fields
from .consultation import SignedOutput, TestSignature
from .encounters import get_encounter
from .models import Attachment, AttachmentContent, Encounter, ExamOrder, ExamResult, Role


EXAM_ROLES = (Role.LAB, Role.RADIOLOGY, Role.ULTRASOUND)
MAX_ATTACHMENT_BYTES = 8 * 1024 * 1024


class ExamOrderInput(serializers.ModelSerializer):
    class Meta:
        model = ExamOrder
        fields = ("kind", "description", "instructions")


class ExamOrderOutput(serializers.ModelSerializer):
    encounter_id = serializers.UUIDField()
    ordered_by_id = serializers.IntegerField()
    status = serializers.SerializerMethodField()
    chart_number = serializers.CharField(source="encounter.patient.chart_number")

    def get_status(self, obj) -> str:
        done = getattr(obj, "has_result", None)
        if done is None:
            done = obj.results.exists()
        return "completed" if done else "requested"

    class Meta:
        model = ExamOrder
        fields = ("id", "encounter_id", "chart_number", "kind", "description", "instructions", "status", "ordered_by_id", "created_at")


def allowed_orders(user):
    """Limita las órdenes al tipo de examen del área que las consulta."""

    queryset = ExamOrder.objects.select_related("encounter__patient").annotate(
        has_result=Exists(ExamResult.objects.filter(order_id=OuterRef("pk")))
    ).order_by("-created_at", "id")
    if user.role in EXAM_ROLES:
        queryset = queryset.filter(kind=user.role)
    return queryset


class EncounterOrders(RoleView):
    roles = (Role.DOCTOR,)
    serializer_class = ExamOrderOutput

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Listar órdenes de una atención",
        description="El personal médico consulta las órdenes de exámenes registradas para una atención.",
        responses=ExamOrderOutput(many=True),
    )
    def get(self, request, pk):
        get_encounter(pk)
        audit(request.user, "exam.orders_read", pk)
        return self.collection(allowed_orders(request.user).filter(encounter_id=pk))

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Solicitar examen",
        description=(
            "El personal médico envía el tipo y la descripción del examen durante una consulta o atención "
            "pendiente. La atención queda pendiente de resultados."
        ),
        request=ExamOrderInput, responses={201: ExamOrderOutput},
    )
    @transaction.atomic
    def post(self, request, pk):
        encounter = get_encounter(pk, locked=True)
        if encounter.status not in (Encounter.Status.CONSULTATION, Encounter.Status.PENDING):
            raise Conflict("Solo puedes añadir órdenes a una atención en consulta o pendiente.")
        order = ExamOrder.objects.create(encounter=encounter, ordered_by=request.user, **self.input(ExamOrderInput))
        encounter.status = Encounter.Status.PENDING
        encounter.save(update_fields=["status"])
        audit(request.user, "exam.ordered", order.pk, encounter=str(pk), kind=order.kind)
        return output(ExamOrderOutput, order, code=201)


class ExamWorklist(RoleView):
    roles = (Role.DOCTOR, *EXAM_ROLES)
    serializer_class = ExamOrderOutput

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Consultar lista de trabajo de exámenes",
        description=(
            "El personal médico ve las órdenes de examen. Laboratorio, radiología y ecografía ven las de su "
            "área. Puedes filtrar por estado con el parámetro status."
        ),
        parameters=[OpenApiParameter("status", str, enum=["requested", "completed"])],
        responses=ExamOrderOutput(many=True),
    )
    def get(self, request):
        queryset = allowed_orders(request.user)
        state = request.query_params.get("status")
        if state:
            if state not in ("requested", "completed"):
                raise serializers.ValidationError({"status": "Usa requested o completed."})
            queryset = queryset.filter(has_result=state == "completed")
        audit(request.user, "exam.worklist_read", "exams")
        return self.collection(queryset)


class AttachmentOutput(serializers.ModelSerializer):
    class Meta:
        model = Attachment
        fields = ("id", "filename", "content_type", "size", "digest")


class ExamResultOutput(SignedOutput):
    id = serializers.UUIDField()
    order_id = serializers.UUIDField()
    version = serializers.IntegerField()
    attachments = AttachmentOutput(many=True)


class ExamResultInput(TestSignature):
    interpretation = serializers.CharField(max_length=8000, allow_blank=True, default="")
    files = serializers.ListField(child=serializers.FileField(max_length=150), min_length=1, max_length=5)


def validate_attachment(upload, kind):
    """Valida el contenido del archivo y prepara los metadatos para el resultado."""

    if upload.size > MAX_ATTACHMENT_BYTES:
        raise serializers.ValidationError({"files": "Máximo 8 MiB por adjunto."})
    raw = upload.read(MAX_ATTACHMENT_BYTES + 1)
    if len(raw) > MAX_ATTACHMENT_BYTES:
        raise serializers.ValidationError({"files": "Máximo 8 MiB por adjunto."})
    name = PurePosixPath(upload.name.replace("\\", "/")).name
    extension = PurePosixPath(name).suffix.lower()
    try:
        if extension == ".pdf" and kind == ExamOrder.Kind.LAB and raw.startswith(b"%PDF-"):
            pdf = PdfReader(BytesIO(raw), strict=True)
            if pdf.is_encrypted or not pdf.pages:
                raise ValueError("PDF sin páginas o cifrado")
            content_type = "application/pdf"
        elif extension in (".jpg", ".jpeg", ".png"):
            with Image.open(BytesIO(raw)) as image:
                expected = "PNG" if extension == ".png" else "JPEG"
                if image.format != expected or image.width * image.height > 24_000_000:
                    raise ValueError("Formato o dimensiones incorrectos")
                image.verify()
            with Image.open(BytesIO(raw)) as image:
                image.load()
            content_type = "image/png" if extension == ".png" else "image/jpeg"
        else:
            raise ValueError("Tipo no admitido")
    except (ValueError, OSError, SyntaxError, PdfReadError, Image.DecompressionBombError) as exc:
        raise serializers.ValidationError({"files": "Adjunto inválido. Usa imágenes JPEG/PNG o PDF para laboratorio."}) from exc
    safe_stem = re.sub(r"[^\w .-]", "_", PurePosixPath(name).stem).strip(" .") or "adjunto"
    return {
        "id": uuid4(), "filename": safe_stem[:100] + extension, "content_type": content_type,
        "size": len(raw), "digest": digest(raw),
    }, raw


class ExamResults(RoleView):
    roles = (Role.DOCTOR, *EXAM_ROLES)
    parser_classes = [MultiPartParser]
    serializer_class = ExamResultOutput

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Listar resultados de un examen",
        description=(
            "El personal médico y el área de exámenes correspondiente consultan las versiones de resultados y "
            "los datos de sus adjuntos."
        ),
        responses=ExamResultOutput(many=True),
    )
    def get(self, request, pk):
        order = get_object_or_404(allowed_orders(request.user), pk=pk)
        audit(request.user, "exam.results_read", pk)
        return self.collection(order.results.prefetch_related("attachments").order_by("-version"))

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Registrar resultado de examen",
        description=(
            "El área responsable envía los archivos y la confirmación de firma de demostración como formulario "
            "multipart. Los estudios de imagen requieren interpretación. Se guarda una nueva versión."
        ),
        request={"multipart/form-data": ExamResultInput}, responses={201: ExamResultOutput},
    )
    @transaction.atomic
    def post(self, request, pk):
        available_orders = allowed_orders(request.user).filter(kind=request.user.role)
        order = get_object_or_404(available_orders, pk=pk)
        data = self.input(ExamResultInput)
        if order.kind != ExamOrder.Kind.LAB and not data["interpretation"]:
            raise serializers.ValidationError({"interpretation": "La interpretación es obligatoria."})
        attachments = [validate_attachment(upload, order.kind) for upload in data["files"]]
        encounter = get_encounter(order.encounter_id, locked=True)
        # El bloqueo de la atención evita asignar la misma versión a dos resultados simultáneos.
        previous = order.results.order_by("-version").first()
        version = previous.version + 1 if previous else 1
        snapshot = {
            "patient": patient_snapshot(encounter.patient), "order_id": order.pk, "version": version,
            "description": order.description, "interpretation": data["interpretation"],
            "attachments": [metadata for metadata, _ in attachments],
        }
        result = ExamResult.objects.create(
            order=order, version=version, **signed_fields(request.user, snapshot)
        )
        for metadata, raw in attachments:
            attachment = Attachment.objects.create(result=result, **metadata)
            AttachmentContent.objects.create(attachment=attachment, data=raw)
        if encounter.status == Encounter.Status.PENDING and not encounter.orders.filter(results__isnull=True).exists():
            encounter.status = Encounter.Status.CONSULTATION
            encounter.save(update_fields=["status"])
        audit(request.user, "exam.result_signed", result.pk, order=str(pk), version=version, digest=result.digest)
        return output(ExamResultOutput, result, code=201)


class AttachmentDownload(FileView):
    roles = (Role.DOCTOR, *EXAM_ROLES)

    @extend_schema(
        tags=["Exámenes y resultados"],
        summary="Descargar adjunto de examen",
        description=(
            "El personal médico y el área responsable del examen pueden descargar el archivo por el "
            "identificador del adjunto."
        ),
        responses={(200, "application/octet-stream"): OpenApiResponse(OpenApiTypes.BINARY)},
    )
    def get(self, request, pk):
        attachments = Attachment.objects.all()
        if request.user.role in EXAM_ROLES:
            attachments = attachments.filter(result__order__kind=request.user.role)
        attachment = get_object_or_404(attachments, pk=pk)
        data = get_object_or_404(AttachmentContent, attachment=attachment).data
        audit(request.user, "exam.attachment_read", pk)
        response = FileResponse(
            BytesIO(data), as_attachment=True, filename=attachment.filename, content_type=attachment.content_type,
        )
        response["Cache-Control"] = "private, no-store"
        return response
