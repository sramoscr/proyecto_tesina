// Tipos usados en los módulos de la API v1 y etiquetas visibles en español.
export const roles = {
  admin: 'Administrador de usuarios', admission: 'Admisión', triage: 'Triaje', doctor: 'Médico',
  lab: 'Laboratorio', radiology: 'Radiología', ultrasound: 'Ecografía', pharmacy: 'Farmacia', reports: 'Jefatura',
} as const
export type Role = keyof typeof roles
export type Profile = {
  id: number; username: string; first_name: string; last_name: string; role: Role;
  is_active: boolean; must_change_password: boolean; email: string
}
export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] }
export type Patient = {
  id: string; chart_number: string; first_name: string; last_name: string; birth_date: string; sex: string;
  nationality: string; address: string; coverage: string; document_type: string; document_number: string;
  email: string; phone: string; education: string; age: number
}
export type Candidate = Pick<Patient, 'id' | 'chart_number' | 'first_name' | 'last_name' | 'birth_date'> & {
  exact_document: boolean; score: number; reasons: string[]
}
export const encounterStatuses = {
  triage: 'En triaje', consultation: 'En consulta', pending_results: 'Resultados pendientes', finished: 'Finalizada',
  closed_old: 'Cerrada por antigüedad', cancelled_duplicate: 'Anulada por duplicidad',
}
export type EncounterStatus = keyof typeof encounterStatuses
export type Triage = {
  measured_at: string; systolic: number; diastolic: number; pulse: number; respiratory_rate: number;
  temperature: string; oxygen_saturation: string; weight: string; height: string
}
export type Encounter = {
  id: string; patient_id: string; chart_number: string; patient_name: string;
  status: EncounterStatus; created_at: string; triage: Triage | null
}
export type AdministrativeEncounter = Pick<Encounter, 'id' | 'status' | 'created_at'> & {
  can_close: boolean; can_cancel: boolean; close_available_at: string | null
  administrative_action_at: string | null; reason: string | null; retained_encounter_id: string | null
}
export type AdmissionHistory = {
  patient_id: string; opening_revision: number; checked_at: string
  open_encounters: AdministrativeEncounter[]; history: Page<AdministrativeEncounter>
}
export type AdmissionCommand = { patientId: string; requestId: string } & (
  { action: 'open'; openingRevision: number } |
  { action: 'close_old'; encounterId: string } |
  { action: 'cancel_duplicate'; encounterId: string; retainedId: string }
)
export type AdmissionRequest = {
  request_id: string; action: AdmissionCommand['action']; outcome: 'applied' | 'rejected'
  code: string; resolved_at: string | null; encounter_id: string | null
  retained_encounter_id: string | null; current_status: EncounterStatus | null
}
export type Code = { code: string; description: string }
export type Medication = { name: string; directions: string; quantity: number }
export type Draft = { anamnesis: string; diagnoses: string[]; treatment: string; medications: Medication[]; rest_days: number | null }
export type Signed = { id: string; signed_at: string; snapshot: Record<string, unknown>; digest: string }
export type Note = Signed & { version: number }
export type Order = {
  id: string; encounter_id: string; chart_number: string; kind: 'lab' | 'radiology' | 'ultrasound';
  description: string; instructions: string; status: 'requested' | 'completed'; created_at: string
}
export type ExamResult = Signed & { version: number; attachments: { id: string; filename: string; content_type: string }[] }
export type Prescription = {
  id: string; patient: { name: string; chart_number: string }; status: 'pending' | 'partial' | 'complete';
  medications: (Medication & { id: string; remaining: number; dispensed: number })[]
}
