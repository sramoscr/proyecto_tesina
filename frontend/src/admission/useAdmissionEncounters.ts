// Mantiene las confirmaciones en memoria y las agrupa por su historia de origen.
import { useRef, useState } from 'react'
import { ApiError, json, pathWith } from '../api'
import { api } from '../auth/session'
import type { AdmissionCommand, AdmissionHistory, AdmissionRequest, Encounter, Page } from '../contracts'
import { useData } from '../ui'

type Attempt = {
  patientId: string; requestId: string; command?: AdmissionCommand; sending?: boolean
  result?: AdmissionRequest; detail?: string
}

type PageSelection = { patientId: string | null; page: number }
const historyPath = (id: string) => `patients/${id}/admission-encounters/`
const requestsPath = (id: string) => `patients/${id}/encounter-requests/`

async function send(command: AdmissionCommand): Promise<AdmissionRequest> {
  if (command.action === 'open') {
    const encounter = await api<Encounter>('encounters/', json('POST', {
      patient_id: command.patientId, request_id: command.requestId,
      opening_revision: command.openingRevision, confirm_new_visit: true,
    }))
    return { request_id: command.requestId, action: 'open', outcome: 'applied', code: '', resolved_at: null,
      encounter_id: encounter.id, retained_encounter_id: null, current_status: encounter.status }
  }
  return api<AdmissionRequest>(`encounters/${command.encounterId}/administrative-action/`, json('POST', {
    request_id: command.requestId, action: command.action,
    ...(command.action === 'cancel_duplicate' && { retained_encounter_id: command.retainedId, confirm_same_visit: true }),
  }))
}

export function useAdmissionEncounters(patientId: string | null, onChanged?: () => void) {
  const [selection, setSelection] = useState({ patientId, version: 0 })
  const [historyPages, setHistoryPage] = useState<PageSelection>({ patientId, page: 1 })
  const [requestPages, setRequestPage] = useState<PageSelection>({ patientId, page: 1 })
  const [revisions, setRevisions] = useState<Record<string, number>>({})
  const [requestRevisions, setRequestRevisions] = useState<Record<string, number>>({})
  const [attempts, setAttempts] = useState<Record<string, Attempt>>({})
  const inFlight = useRef(new Set<string>())

  // Volver a la misma ficha también requiere una lectura nueva.
  if (selection.patientId !== patientId) setSelection({ patientId, version: selection.version + 1 })
  const historyPage = historyPages.patientId === patientId ? historyPages.page : 1
  const requestPage = requestPages.patientId === patientId ? requestPages.page : 1
  const history = useData<AdmissionHistory>(patientId ? pathWith(historyPath(patientId), { page: historyPage }) : null,
    selection.version + (patientId ? revisions[patientId] ?? 0 : 0))
  const requests = useData<Page<AdmissionRequest>>(patientId ? pathWith(requestsPath(patientId), { page: requestPage }) : null,
    selection.version + (patientId ? requestRevisions[patientId] ?? 0 : 0))

  function refresh(id: string) {
    setRevisions(current => ({ ...current, [id]: (current[id] ?? 0) + 1 }))
  }

  function refreshRequests(id: string) {
    setRequestRevisions(current => ({ ...current, [id]: (current[id] ?? 0) + 1 }))
  }

  function remember(attempt: Attempt) {
    setAttempts(current => ({ ...current, [attempt.requestId]: attempt }))
  }

  async function submit(command: AdmissionCommand) {
    if (inFlight.current.has(command.requestId)) return
    inFlight.current.add(command.requestId)
    const base = { patientId: command.patientId, requestId: command.requestId, command }
    remember({ ...base, sending: true })
    try {
      const result = await send(command)
      remember({ ...base, result, detail: command.action === 'open' ? 'Atención abierta y enviada a triaje.' : undefined })
      refreshRequests(command.patientId)
      onChanged?.()
    } catch (error) {
      if (error instanceof ApiError && [400, 403, 404, 409].includes(error.status)) {
        const data = error.data as { code?: string; detail?: string; current_status?: Encounter['status'] } | null
        remember({ ...base, detail: data?.detail ?? error.message, result: {
          request_id: command.requestId, action: command.action, outcome: 'rejected', code: data?.code ?? '',
          resolved_at: null, encounter_id: command.action === 'open' ? null : command.encounterId,
          retained_encounter_id: null, current_status: data?.current_status ?? null,
        } })
      } else {
        remember(base)
      }
    } finally {
      inFlight.current.delete(command.requestId)
      refresh(command.patientId)
    }
  }

  async function consult(id: string, reference: string) {
    const requestId = reference.toLowerCase()
    if (inFlight.current.has(requestId)) return
    const previous = attempts[requestId]
    const base = { patientId: id, requestId, command: previous?.patientId === id ? previous.command : undefined }
    inFlight.current.add(requestId)
    try {
      const result = await api<AdmissionRequest>(requestsPath(id) + encodeURIComponent(requestId) + '/')
      remember({ ...base, result })
      refreshRequests(id)
      if (result.outcome === 'applied' && previous?.result?.outcome !== 'applied') onChanged?.()
      return 'found'
    } catch (error) {
      if (!previous || previous.patientId === id) {
        remember({ ...base, result: previous?.result, detail: 'No se pudo consultar el resultado ahora.' })
      }
      return error instanceof ApiError && error.status === 404 ? 'missing' : 'unknown'
    } finally {
      inFlight.current.delete(requestId)
      refresh(id)
    }
  }

  async function retry(command: AdmissionCommand) {
    const result = await consult(command.patientId, command.requestId)
    if (result === 'missing') await submit(command)
  }

  const byReference = new Map<string, Attempt>()
  if (patientId) {
    for (const result of requests.data?.results ?? []) {
      byReference.set(result.request_id, { patientId, requestId: result.request_id, result })
    }
    for (const attempt of Object.values(attempts).reverse()) {
      if (attempt.patientId !== patientId) continue
      const known = byReference.get(attempt.requestId)
      byReference.set(attempt.requestId, { ...attempt, result: known?.result ?? attempt.result })
    }
  }
  return {
    history, historyPage, setHistoryPage: (page: number) => setHistoryPage({ patientId, page }),
    requests, requestPage, setRequestPage: (page: number) => setRequestPage({ patientId, page }),
    attempts: Array.from(byReference.values()), submit, consult, retry, refresh: (id: string) => {
      refresh(id)
      refreshRequests(id)
    },
  }
}

export type AdmissionController = ReturnType<typeof useAdmissionEncounters>
export { historyPath }
