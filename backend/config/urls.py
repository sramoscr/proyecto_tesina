"""Rutas de la API de demostración y acceso a Swagger."""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from clinic import admission, auth, consultation, documents, encounters, exams, fhir_export, pharmacy, reports


api_patterns = [
    path("auth/token/", auth.Login.as_view(), name="token"),
    path("auth/refresh/", auth.Refresh.as_view(), name="refresh"),
    path("auth/logout/", auth.Logout.as_view(), name="logout"),
    path("auth/password/", auth.PasswordChange.as_view(), name="password-change"),
    path("auth/me/", auth.Me.as_view(), name="me"),
    path("users/", auth.Users.as_view(), name="users"),
    path("users/<int:pk>/", auth.UserDetail.as_view(), name="user-detail"),
    path("patients/", admission.Patients.as_view(), name="patients"),
    path("patients/duplicates/", admission.Matches.as_view(), name="patient-duplicates"),
    path("patients/<uuid:pk>/", admission.PatientDetail.as_view(), name="patient-detail"),
    path("patients/<uuid:patient_id>/admission-encounters/", encounters.AdmissionHistory.as_view(), name="admission-encounters"),
    path("patients/<uuid:patient_id>/encounter-requests/", encounters.AdmissionRequests.as_view(), name="admission-requests"),
    path("patients/<uuid:patient_id>/encounter-requests/<uuid:request_id>/", encounters.AdmissionRequestDetail.as_view(), name="admission-request-detail"),
    path("encounters/<uuid:pk>/administrative-action/", encounters.AdmissionAction.as_view(), name="admission-action"),
    path("encounters/", encounters.Encounters.as_view(), name="encounters"),
    path("encounters/<uuid:pk>/", encounters.EncounterDetail.as_view(), name="encounter-detail"),
    path("encounters/<uuid:pk>/triage/", encounters.RecordTriage.as_view(), name="triage"),
    path("encounters/<uuid:pk>/draft/", consultation.DraftView.as_view(), name="draft"),
    path("encounters/<uuid:pk>/notes/", consultation.ClinicalNotes.as_view(), name="clinical-notes"),
    path("encounters/<uuid:pk>/orders/", exams.EncounterOrders.as_view(), name="encounter-orders"),
    path("encounters/<uuid:pk>/fhir/", fhir_export.FHIRExport.as_view(), name="fhir-export"),
    path("diagnosis-codes/", encounters.DiagnosisCodes.as_view(), name="diagnosis-codes"),
    path("notes/<uuid:pk>/", consultation.NoteDetail.as_view(), name="note-detail"),
    path("notes/<uuid:pk>/documents/<str:kind>/", documents.NoteDocument.as_view(), name="note-document"),
    path("orders/", exams.ExamWorklist.as_view(), name="exam-worklist"),
    path("orders/<uuid:pk>/results/", exams.ExamResults.as_view(), name="exam-results"),
    path("attachments/<uuid:pk>/", exams.AttachmentDownload.as_view(), name="attachment-download"),
    path("prescriptions/", pharmacy.Prescriptions.as_view(), name="prescriptions"),
    path("prescriptions/<uuid:pk>/", pharmacy.PrescriptionDetail.as_view(), name="prescription"),
    path("prescriptions/<uuid:pk>/deliveries/", pharmacy.Deliveries.as_view(), name="deliveries"),
    path("deliveries/<uuid:pk>/document/", documents.DeliveryDocument.as_view(), name="delivery-document"),
    path("reports/encounters/", reports.Reports.as_view(), name="encounter-report"),
]

urlpatterns = [
    path("api/v1/", include(api_patterns)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger"),
]
