// Presenta el historial y las confirmaciones de la historia seleccionada.
import { useLayoutEffect, useRef, useState } from 'react'
import { pathWith } from '../api'
import { encounterStatuses } from '../contracts'
import type { AdmissionCommand, AdmissionHistory, AdministrativeEncounter, Page } from '../contracts'
import { Badge, Field, Modal, Notice, Panel, ScrollableTable, dateText, shortId, useData } from '../ui'
import { actionLabels, administrativeReasons, getAdmissionActions, getRequestFeedback, retainedCandidates } from './encounters'
import { historyPath } from './useAdmissionEncounters'
import type { AdmissionController } from './useAdmissionEncounters'

type Confirmation = { requestId: string } & (
  { action: 'open'; openingRevision: number; unresolved: boolean } |
  { action: 'close_old' | 'cancel_duplicate'; row: AdministrativeEncounter }
)

function PageButtons({ data, page, setPage }: { data?: Page<unknown>; page: number; setPage: (page: number) => void }) {
  if (!data?.next && !data?.previous) return null
  return <div className="actions">
    <button type="button" className="secondary" disabled={!data.previous} onClick={() => setPage(page - 1)}>Anterior</button>
    <button type="button" className="secondary" disabled={!data.next} onClick={() => setPage(page + 1)}>Siguiente</button>
  </div>
}

function HistoryTable({ rows, label, onAction, busy = false }: {
  rows: AdministrativeEncounter[]; label: string; onAction?: (action: 'close_old' | 'cancel_duplicate', row: AdministrativeEncounter) => void
  busy?: boolean
}) {
  return <ScrollableTable label={label}><table>
    <thead><tr><th scope="col">Atención</th><th scope="col">Apertura</th><th scope="col">Estado</th>
      <th scope="col">{onAction ? 'Acciones' : 'Acción administrativa'}</th></tr></thead>
    <tbody>{rows.map(row => <tr key={row.id}>
      <td>{shortId(row.id)}</td><td>{dateText(row.created_at)}</td><td><Badge>{encounterStatuses[row.status]}</Badge></td>
      <td>{onAction ? <div className="actions">
        {row.can_close && <button type="button" className="secondary" disabled={busy} onClick={() => onAction('close_old', row)}>Cerrar por antigüedad</button>}
        {row.can_cancel && <button type="button" className="secondary" disabled={busy} onClick={() => onAction('cancel_duplicate', row)}>Anular duplicado</button>}
        {row.close_available_at && <small>Cierre disponible desde {dateText(row.close_available_at)}.</small>}
      </div> : row.reason ? <>
        <p>{row.reason}</p>{row.administrative_action_at && <p>{dateText(row.administrative_action_at)}</p>}
        {row.retained_encounter_id && <p>Se conservó la atención {shortId(row.retained_encounter_id)}.</p>}
      </> : '—'}</td>
    </tr>)}</tbody>
  </table></ScrollableTable>
}

function DuplicatePicker({ patientId, target, opened, confirm }: {
  patientId: string; target: AdministrativeEncounter; opened: AdministrativeEncounter[]; confirm: (id: string) => void
}) {
  const [page, setPage] = useState(1)
  const [retained, setRetained] = useState<AdministrativeEncounter>()
  const [sameVisit, setSameVisit] = useState(false)
  const finished = useData<AdmissionHistory>(pathWith(historyPath(patientId), { terminal_status: 'finished', page }))
  const candidates = retainedCandidates(opened, finished.data?.history.results ?? [], target.id)
  return <div className="form-stack">
    <fieldset><legend>Atención válida que se conservará</legend>
      {candidates.map(candidate => <label key={candidate.id} className="block my-2">
        <input type="radio" name="retained-encounter" checked={retained?.id === candidate.id} onChange={() => {
          setRetained(candidate)
          setSameVisit(false)
        }} />{' '}{shortId(candidate.id)} · {dateText(candidate.created_at)} · {encounterStatuses[candidate.status]}
      </label>)}
    </fieldset>
    {finished.loading && <p role="status">Consultando atenciones finalizadas…</p>}
    <Notice error={finished.error} />
    <PageButtons data={finished.data?.history} page={page} setPage={setPage} />
    {retained && <p>Se conservará la atención {shortId(retained.id)} · {dateText(retained.created_at)}.</p>}
    <label><input type="checkbox" checked={sameVisit} disabled={!retained} onChange={e => setSameVisit(e.target.checked)} />{' '}
      Confirmo que ambas atenciones corresponden a la misma visita.
    </label>
    <button type="button" className="primary" disabled={!retained || !sameVisit} onClick={() => retained && confirm(retained.id)}>Confirmar anulación</button>
  </div>
}

function Requests({ patientId, controller }: { patientId: string; controller: AdmissionController }) {
  const [reference, setReference] = useState('')
  const currentRows = [...(controller.history.data?.open_encounters ?? []), ...(controller.history.data?.history.results ?? [])]
  return <section className="panel" aria-label="Solicitudes de esta historia">
    <h2>Solicitudes de esta historia</h2>
    <form className="form-stack" onSubmit={event => { event.preventDefault(); void controller.consult(patientId, reference.trim()) }}>
      <Field label="Referencia de solicitud" value={reference} onChange={event => setReference(event.target.value)}
        required pattern="[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}" />
      <button className="secondary">Consultar resultado por referencia</button>
    </form>
    {controller.requests.loading && <p role="status">Consultando solicitudes…</p>}
    <Notice error={controller.requests.error} />
    {controller.attempts.length === 0 && !controller.requests.loading && !controller.requests.error && <p>No hay solicitudes registradas.</p>}
    <ul className="record-list">{controller.attempts.map(attempt => {
      const command = attempt.command
      const encounterId = attempt.result?.encounter_id ?? (command && command.action !== 'open' ? command.encounterId : null)
      const state = currentRows.find(row => row.id === encounterId)?.status ?? attempt.result?.current_status
      const feedback = getRequestFeedback(attempt.result, state)
      const action = attempt.result?.action ?? command?.action
      return <li key={attempt.requestId}>
        <strong>{action ? actionLabels[action] : 'Solicitud'}</strong><span className="break-all">Referencia {attempt.requestId}</span>
        {encounterId && <p>Atención {shortId(encounterId)}</p>}
        <p role="status">{attempt.sending ? 'Enviando solicitud…' : feedback.outcome}</p><p>Estado actual · {feedback.state}</p>
        {attempt.detail && <Notice message={attempt.detail} />}
        {!attempt.result && !attempt.sending && <div className="actions">
          <button type="button" className="secondary" onClick={() => void controller.consult(patientId, attempt.requestId)}>Consultar resultado</button>
          {command && <button type="button" className="secondary" onClick={() => void controller.retry(command)}>Reenviar la misma solicitud</button>}
        </div>}
      </li>
    })}</ul>
    <PageButtons data={controller.requests.data} page={controller.requestPage} setPage={controller.setRequestPage} />
  </section>
}

export function AdmissionEncounters({ patientId, chartNumber, controller }: {
  patientId: string; chartNumber: string; controller: AdmissionController
}) {
  const [confirmation, setConfirmation] = useState<Confirmation>()
  const refreshButton = useRef<HTMLButtonElement>(null)
  const restoreAfterSubmit = useRef(false)
  const { data, error, loading } = controller.history
  const { canOpen, blocking } = getAdmissionActions(data)
  const busy = controller.attempts.some(attempt => attempt.sending)
  const unresolved = controller.attempts.some(attempt => !attempt.result && attempt.command?.action === 'open')

  // Al enviar, el control de origen puede quedar deshabilitado o salir de la tabla.
  useLayoutEffect(() => {
    if (confirmation || !restoreAfterSubmit.current) return
    restoreAfterSubmit.current = false
    refreshButton.current?.focus()
  }, [confirmation])

  function confirm(retainedId?: string) {
    if (!confirmation) return
    const base = { patientId, requestId: confirmation.requestId }
    if (confirmation.action === 'open') {
      if (!canOpen) return
      void controller.submit({ ...base, action: 'open', openingRevision: confirmation.openingRevision })
    } else if (confirmation.action === 'close_old') {
      void controller.submit({ ...base, action: 'close_old', encounterId: confirmation.row.id })
    } else if (retainedId) {
      void controller.submit({ ...base, action: 'cancel_duplicate', encounterId: confirmation.row.id, retainedId })
    } else return
    restoreAfterSubmit.current = true
    setConfirmation(undefined)
  }

  return <>
    <Panel title="Atenciones de la historia">
      <h3>Atenciones abiertas</h3>
      <div className="actions"><button ref={refreshButton} type="button" className="secondary" onClick={() => controller.refresh(patientId)}>Actualizar atenciones</button>
        <button type="button" className="primary" disabled={!canOpen || busy} onClick={() => data && setConfirmation({
          requestId: crypto.randomUUID(), action: 'open', openingRevision: data.opening_revision, unresolved,
        })}>{unresolved ? 'Abrir otra visita' : 'Abrir atención'}</button></div>
      {loading && <p role="status">Consultando atenciones…</p>}
      <Notice error={error} />
      {data && (blocking.length ? <>
        <p>La apertura está bloqueada por las atenciones abiertas de esta historia.</p>
        <HistoryTable rows={blocking} label="Atenciones abiertas" busy={busy} onAction={(action, row) => setConfirmation({ action, row, requestId: crypto.randomUUID() })} />
      </> : <p>No hay atenciones abiertas.</p>)}
      <h3>Historial administrativo</h3>
      {data && (data.history.results.length ? <HistoryTable rows={data.history.results} label="Historial administrativo" /> : <p>No hay atenciones en el historial.</p>)}
      <PageButtons data={data?.history} page={controller.historyPage} setPage={controller.setHistoryPage} />
    </Panel>
    <Requests patientId={patientId} controller={controller} />
    {confirmation && <Modal title={actionLabels[confirmation.action]} onClose={() => setConfirmation(undefined)}>
      <p>Historia clínica {chartNumber}</p>
      {confirmation.action === 'open' ? <>
        <p>{confirmation.unresolved ? 'Hay una solicitud sin confirmar. Confirma que se trata de otra visita.' : 'Confirma que esta apertura corresponde a una nueva visita. La atención se enviará a Triaje.'}</p>
        <button type="button" className="primary" disabled={!canOpen || busy} onClick={() => confirm()}>Confirmar atención</button>
      </> : <>
        <p>Atención {shortId(confirmation.row.id)} · {dateText(confirmation.row.created_at)} · {encounterStatuses[confirmation.row.status]}</p>
        <p>{administrativeReasons[confirmation.action]}</p>
        {confirmation.action === 'close_old'
          ? <button type="button" className="primary" disabled={busy} onClick={() => confirm()}>Confirmar cierre</button>
          : <DuplicatePicker patientId={patientId} target={confirmation.row} opened={blocking} confirm={confirm} />}
      </>}
      <button type="button" className="secondary" onClick={() => setConfirmation(undefined)}>Cancelar</button>
    </Modal>}
  </>
}
