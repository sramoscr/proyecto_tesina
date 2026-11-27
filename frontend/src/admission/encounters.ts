// Presenta las decisiones del servidor sin volver a calcular permisos ni antigüedad.
import { encounterStatuses } from '../contracts'
import type { AdmissionCommand, AdmissionHistory, AdmissionRequest, AdministrativeEncounter, EncounterStatus } from '../contracts'

export const actionLabels: Record<AdmissionCommand['action'], string> = {
  open: 'Abrir atención', close_old: 'Cerrar por antigüedad', cancel_duplicate: 'Anular duplicado',
}

export const administrativeReasons = {
  close_old: 'Atención abierta por mucho tiempo', cancel_duplicate: 'Error - duplicidad',
}

export function getAdmissionActions(history: AdmissionHistory | undefined) {
  return { canOpen: Boolean(history && history.open_encounters.length === 0), blocking: history?.open_encounters ?? [] }
}

export function retainedCandidates(open: AdministrativeEncounter[], finished: AdministrativeEncounter[], duplicateId: string) {
  return [...open, ...finished].filter(row => row.id !== duplicateId && !isAdministrativeTerminal(row.status))
}

export function getRequestFeedback(result?: AdmissionRequest, state = result?.current_status) {
  return {
    outcome: result ? (result.outcome === 'applied' ? 'Aplicada' : 'Rechazada') : 'Resultado sin confirmar',
    state: state ? encounterStatuses[state] : 'Por confirmar',
  }
}

export function isAdministrativeTerminal(status: EncounterStatus) {
  return status === 'closed_old' || status === 'cancelled_duplicate'
}
