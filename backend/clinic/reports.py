"""Indicadores agregados de las atenciones por intervalo de fechas."""

from collections import Counter

from django.db.models import OuterRef, Subquery
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response

from .common import RoleView, audit
from .models import ClinicalNote, Encounter, Role


class Period(serializers.Serializer):
    start = serializers.DateField()
    end = serializers.DateField()

    def validate(self, values):
        days = (values["end"] - values["start"]).days
        if not 0 <= days <= 365:
            raise serializers.ValidationError("Usa un rango inclusivo de hasta 366 días.")
        return values


class DiagnosisCount(serializers.Serializer):
    code = serializers.CharField()
    count = serializers.IntegerField()


class ReportOutput(Period):
    encounters = serializers.IntegerField()
    finished = serializers.IntegerField()
    diagnoses = DiagnosisCount(many=True)


class Reports(RoleView):
    roles = (Role.REPORTS,)
    serializer_class = ReportOutput

    @extend_schema(
        tags=["Reportes"],
        summary="Consultar reporte de atenciones",
        description=(
            "El rol de reportes consulta los totales de atenciones, las finalizadas y los diagnósticos por "
            "código entre las fechas start y end."
        ),
        parameters=[Period], responses=ReportOutput,
    )
    def get(self, request):
        period = Period(data=request.query_params)
        period.is_valid(raise_exception=True)
        start, end = (period.validated_data[key] for key in ("start", "end"))
        encounters = Encounter.objects.filter(created_at__date__range=(start, end))
        # Cuenta solo la última versión para que las correcciones no dupliquen diagnósticos.
        latest = ClinicalNote.objects.filter(encounter_id=OuterRef("encounter_id")).order_by("-version")
        diagnoses = ClinicalNote.objects.filter(
            encounter__in=encounters, pk=Subquery(latest.values("pk")[:1])
        ).values_list("snapshot__diagnoses", flat=True).iterator()
        counts = Counter(item["code"] for group in diagnoses for item in group)
        audit(request.user, "report.read", "encounters")
        return Response(ReportOutput({
            "start": start, "end": end, "encounters": encounters.count(),
            "finished": encounters.filter(status=Encounter.Status.FINISHED).count(),
            "diagnoses": [{"code": code, "count": count} for code, count in sorted(counts.items())],
        }).data)
