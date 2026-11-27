// Comprueba la presentación administrativa y el aislamiento entre historias.
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import type { AdmissionHistory, AdministrativeEncounter, AdmissionRequest } from '../src/contracts'
import { AdmissionEncounters } from '../src/admission/AdmissionEncounters'
import { getAdmissionActions, getRequestFeedback, retainedCandidates } from '../src/admission/encounters'
import { useAdmissionEncounters } from '../src/admission/useAdmissionEncounters'
import { api } from '../src/auth/session'
import { ApiError } from '../src/api'

vi.mock('../src/auth/session', () => ({ api: vi.fn() }))

const old: AdministrativeEncounter = {
  id: 'antigua', created_at: '2026-11-25T10:00:00Z', status: 'triage', can_close: true, can_cancel: false,
  close_available_at: null, administrative_action_at: null, reason: null, retained_encounter_id: null,
}

function history(id: string, open: AdministrativeEncounter[] = []): AdmissionHistory {
  return { patient_id: id, opening_revision: 0, checked_at: '2026-11-26T12:00:00Z', open_encounters: open,
    history: { count: 0, next: null, previous: null, results: [] } }
}

const emptyPage = { count: 0, next: null, previous: null, results: [] }

function View({ id = 'historia-a', onChanged }: { id?: string; onChanged?: () => void }) {
  const controller = useAdmissionEncounters(id, onChanged)
  return <AdmissionEncounters key={id} patientId={id} chartNumber={id} controller={controller} />
}

beforeEach(() => { vi.mocked(api).mockReset() })

it('distingue el bloqueo por historia y el resultado incierto del estado actual', () => {
  expect(getAdmissionActions(undefined).canOpen).toBe(false)
  expect(getAdmissionActions(history('a', [old])).canOpen).toBe(false)
  expect(getAdmissionActions(history('a')).canOpen).toBe(true)
  expect(getRequestFeedback(undefined, 'finished')).toEqual({ outcome: 'Resultado sin confirmar', state: 'Finalizada' })
})

it('excluye la duplicada y las referencias administrativas terminales', () => {
  const opened = { ...old, id: 'abierta' }
  const finished = { ...old, id: 'finalizada', status: 'finished' } as const
  expect(retainedCandidates([old, opened], [
    finished, { ...old, id: 'cerrada', status: 'closed_old' },
    { ...old, id: 'anulada', status: 'cancelled_duplicate' },
  ], old.id)).toEqual([opened, finished])
})

it('muestra motivo fijo y descarta el cierre si se cancela el diálogo', async () => {
  vi.mocked(api).mockImplementation(async path => path.includes('admission-encounters') ? history('historia-a', [old]) : emptyPage)
  render(<View />)
  fireEvent.click(await screen.findByRole('button', { name: /Cerrar por antigüedad/ }))
  const dialog = screen.getByRole('dialog', { name: 'Cerrar por antigüedad' })
  expect(within(dialog).getByText('Atención abierta por mucho tiempo')).toBeVisible()
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(vi.mocked(api).mock.calls.every(([, options]) => options?.method !== 'POST')).toBe(true)
})

it('devuelve el foco a la consulta de atenciones al confirmar un cierre', async () => {
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === 'POST') return {
      action: 'close_old', outcome: 'applied', current_status: 'closed_old', encounter_id: old.id,
    }
    return path.includes('admission-encounters') ? history('historia-a', [old]) : emptyPage
  })
  render(<View />)
  const opener = await screen.findByRole('button', { name: 'Cerrar por antigüedad' })
  opener.focus()
  fireEvent.click(opener)
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Confirmar cierre' }))
  await screen.findByText('Aplicada', { exact: true })
  expect(screen.getByRole('button', { name: 'Actualizar atenciones' })).toHaveFocus()
})

it('conserva la referencia elegida al paginar las atenciones finalizadas', async () => {
  const target = { ...old, can_cancel: true }
  const first = { ...old, id: 'ref-primera', status: 'finished', can_close: false } as const
  const second = { ...first, id: 'ref-segunda' }
  vi.mocked(api).mockImplementation(async path => {
    if (!path.includes('admission-encounters')) return emptyPage
    if (!path.includes('terminal_status=finished')) return history('historia-a', [target])
    const lastPage = path.includes('page=2')
    return { ...history('historia-a', [target]), history: {
      count: 2, next: lastPage ? null : 'pagina-2', previous: lastPage ? 'pagina-1' : null,
      results: [lastPage ? second : first],
    } }
  })
  render(<View />)
  fireEvent.click(await screen.findByRole('button', { name: 'Anular duplicado' }))
  const dialog = within(screen.getByRole('dialog'))
  fireEvent.click(await dialog.findByRole('radio', { name: /REF-PRIM/ }))
  fireEvent.click(dialog.getByRole('checkbox'))
  fireEvent.click(dialog.getByRole('button', { name: 'Siguiente' }))
  expect(await dialog.findByRole('radio', { name: /REF-SEGU/ })).toBeVisible()
  expect(dialog.getByText(/Se conservará la atención REF-PRIM/)).toBeVisible()
  expect(dialog.getByRole('button', { name: 'Confirmar anulación' })).toBeEnabled()
})

it('mantiene una lectura tardía en su historia de origen', async () => {
  let resolvePrevious!: (value: AdmissionHistory) => void
  const pending = new Promise<AdmissionHistory>(resolve => { resolvePrevious = resolve })
  vi.mocked(api).mockImplementation(async path => {
    if (!path.includes('admission-encounters')) return emptyPage
    return path.includes('historia-a') ? pending : history('historia-b')
  })
  const { rerender } = render(<View />)
  expect(screen.getByText('Consultando atenciones…')).toBeVisible()
  rerender(<View id="historia-b" />)
  expect(await screen.findByText('No hay atenciones abiertas.')).toBeVisible()
  await act(async () => resolvePrevious(history('historia-a', [old])))
  expect(screen.getByText('No hay atenciones abiertas.')).toBeVisible()
  expect(screen.queryByRole('button', { name: /Cerrar por antigüedad/ })).toBeNull()
})

it('descarta una confirmación sin enviar al cambiar de historia', async () => {
  vi.mocked(api).mockImplementation(async path => path.includes('admission-encounters')
    ? history(path.includes('historia-a') ? 'historia-a' : 'historia-b') : emptyPage)
  const { rerender } = render(<View />)
  await screen.findByText('No hay atenciones abiertas.')
  fireEvent.click(screen.getByRole('button', { name: 'Abrir atención' }))
  expect(screen.getByRole('dialog')).toBeVisible()
  rerender(<View id="historia-b" />)
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(vi.mocked(api).mock.calls.every(([, options]) => options?.method !== 'POST')).toBe(true)
})

it('bloquea la apertura si falla la consulta y permite actualizarla', async () => {
  let failing = true
  vi.mocked(api).mockImplementation(async path => {
    if (!path.includes('admission-encounters')) return emptyPage
    if (failing) throw new Error('No se pudo consultar esta historia.')
    return history('historia-a')
  })
  render(<View />)
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo consultar esta historia.')
  expect(screen.getByRole('button', { name: 'Abrir atención' })).toBeDisabled()
  failing = false
  fireEvent.click(screen.getByRole('button', { name: 'Actualizar atenciones' }))
  expect(await screen.findByText('No hay atenciones abiertas.')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Abrir atención' })).toBeEnabled()
})

it('consulta el resultado antes de reenviar el mismo contenido y referencia', async () => {
  const bodies: string[] = []
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === 'POST') {
      bodies.push(String(options.body))
      if (bodies.length === 1) throw new Error('Respuesta perdida')
      return { id: 'atencion-1', status: 'triage' }
    }
    if (path.includes('admission-encounters')) return history('historia-a')
    if (!path.includes('?')) throw new ApiError(404, null)
    return emptyPage
  })
  render(<View />)
  await screen.findByText('No hay atenciones abiertas.')
  fireEvent.click(screen.getByRole('button', { name: 'Abrir atención' }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar atención' }))
  expect(await screen.findByText('Resultado sin confirmar', { exact: true })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Reenviar la misma solicitud' }))
  expect(await screen.findByText('Aplicada', { exact: true })).toBeVisible()
  expect(bodies).toHaveLength(2)
  expect(bodies[0]).toEqual(bodies[1])
})

it('habilita una visita distinta y conserva la referencia del intento sin confirmar', async () => {
  const sent: { request_id: string; confirm_new_visit: boolean }[] = []
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === 'POST') {
      sent.push(JSON.parse(String(options.body)))
      if (sent.length === 1) throw new Error('Respuesta perdida')
      return { id: 'nueva-atencion', status: 'triage' }
    }
    if (path.includes('admission-encounters')) return history('historia-a')
    return emptyPage
  })
  render(<View />)
  await screen.findByText('No hay atenciones abiertas.')
  fireEvent.click(screen.getByRole('button', { name: 'Abrir atención' }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar atención' }))
  await screen.findByText('Resultado sin confirmar', { exact: true })
  fireEvent.click(await screen.findByRole('button', { name: 'Abrir otra visita' }))
  const dialog = screen.getByRole('dialog')
  expect(within(dialog).getByText(/Confirma que se trata de otra visita/)).toBeVisible()
  expect(sent).toHaveLength(1)
  fireEvent.click(within(dialog).getByRole('button', { name: 'Confirmar atención' }))
  await screen.findByText('Aplicada', { exact: true })
  expect(sent).toHaveLength(2)
  expect(sent[0].request_id).not.toBe(sent[1].request_id)
  expect(sent.every(payload => payload.confirm_new_visit)).toBe(true)
  expect(screen.getByText(`Referencia ${sent[0].request_id}`)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Consultar resultado' })).toBeVisible()
})

it('actualiza la cola al recuperar una acción aplicada con otra respuesta de estado', async () => {
  const onChanged = vi.fn()
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === 'POST') throw new Error('Respuesta perdida')
    if (path.includes('admission-encounters')) return history('historia-a')
    if (path.includes('?')) return emptyPage
    const requestId = path.split('/').at(-2)!
    return {
      request_id: requestId, action: 'open', outcome: 'applied', code: '', resolved_at: null,
      encounter_id: 'atencion-original', retained_encounter_id: null, current_status: 'consultation',
    } satisfies AdmissionRequest
  })
  render(<View onChanged={onChanged} />)
  await screen.findByText('No hay atenciones abiertas.')
  fireEvent.click(screen.getByRole('button', { name: 'Abrir atención' }))
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar atención' }))
  await screen.findByText('Resultado sin confirmar', { exact: true })
  expect(onChanged).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Consultar resultado' }))
  await screen.findByText('Estado actual · En consulta')
  expect(screen.getByText('Aplicada', { exact: true })).toBeVisible()
  expect(onChanged).toHaveBeenCalledOnce()
})
