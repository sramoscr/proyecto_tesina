// Cola de atenciones y registro de signos vitales para el traspaso a consulta.
import { lazy, Suspense, useState } from 'react'
import { ApiError, json } from '../api'
import { isAdministrativeTerminal } from '../admission/encounters'
import { api } from '../auth/session'
import { encounterStatuses } from '../contracts'
import type { Encounter, Triage } from '../contracts'
import { Badge, Field, Heading, Metrics, Notice, Panel, Results, Select, dateText, shortId, useAction, usePage, valuesOf } from '../ui'

const Consultation = lazy(() => import('./Consultation'))
const labels = {
  admission: ['Atenciones de admisión', 'Consulta el estado de las atenciones abiertas en el establecimiento.'],
  triage: ['Cola de triaje', 'Registra signos vitales para pasar la atención a consulta médica.'],
  doctor: ['Consulta médica', 'Revisa el triaje, registra el diagnóstico y firma la nota de atención.'],
}

function TriageForm({ encounter, done, onConflict }: { encounter: Encounter; done: () => void; onConflict: (message: string) => void }) {
  const action = useAction()
  return <form className="form-stack" onSubmit={event => {
    const data = valuesOf(event)
    void action.run(async () => {
      if (Number(data.systolic) <= Number(data.diastolic)) throw new Error('La presión sistólica debe superar la diastólica.')
      // El momento del registro se envía en ISO 8601 y se muestra en horario de Lima.
      const body: Triage = {
        measured_at: new Date().toISOString(), systolic: Number(data.systolic), diastolic: Number(data.diastolic),
        pulse: Number(data.pulse), respiratory_rate: Number(data.respiratory_rate), temperature: data.temperature,
        oxygen_saturation: data.oxygen_saturation, weight: data.weight, height: data.height,
      }
      try {
        await api('encounters/' + encounter.id + '/triage/', json('POST', body))
      } catch (error) {
        const data = error instanceof ApiError ? error.data as { code?: string; detail?: string } | null : null
        if (data?.code !== 'encounter_state_changed') throw error
        onConflict(data.detail ?? 'La atención salió de la cola de triaje.')
        return
      }
      done()
    })
  }}>
    <div className="form-grid">
      <Field label="Presión sistólica (mmHg)" name="systolic" type="number" min={20} max={350} required />
      <Field label="Presión diastólica (mmHg)" name="diastolic" type="number" min={10} max={250} required />
      <Field label="Frecuencia cardiaca (lpm)" name="pulse" type="number" min={10} max={350} required />
      <Field label="Frecuencia respiratoria (rpm)" name="respiratory_rate" type="number" min={1} max={150} required />
      <Field label="Temperatura (°C)" name="temperature" type="number" min={20} max={50} step="0.1" required />
      <Field label="Saturación de oxígeno (%)" name="oxygen_saturation" type="number" min={0} max={100} step="0.1" required />
      <Field label="Peso (kg)" name="weight" type="number" min={0.05} max={750} step="0.01" required />
      <Field label="Talla (cm)" name="height" type="number" min={5} max={300} step="0.1" required />
    </div><Notice error={action.error} />
    <button className="primary" disabled={action.busy}>Guardar triaje</button>
  </form>
}

export default function Encounters({ mode }: { mode: keyof typeof labels }) {
  const [status, setStatus] = useState(mode === 'triage' ? 'triage' : '')
  const [selected, setSelected] = useState<Encounter>()
  const [open, setOpen] = useState(false)
  const [notice, setNotice] = useState('')
  const [conflict, setConflict] = useState<Error>()
  const [revision, setRevision] = useState(0)
  const result = usePage<Encounter>('encounters/', { status }, revision)
  const rows = result.data?.results ?? []
  const current = rows.find(row => row.id === selected?.id) ?? selected ?? rows[0]
  const reload = () => setRevision(v => v + 1)
  return <>
    <Heading title={labels[mode][0]} description={labels[mode][1]} />
    <Metrics values={[[ mode === 'triage' ? 'En espera' : 'Atenciones filtradas', result.data?.count ?? '—' ],
      ['En consulta en la página', rows.filter(row => row.status === 'consultation').length],
      ['Finalizadas en la página', rows.filter(row => row.status === 'finished').length]]} />
    <Notice error={conflict} message={notice} />
    <div className="split">
      <Panel title={mode === 'triage' ? 'Atenciones pendientes' : 'Atenciones'}>
        {mode !== 'triage' && <Select label="Estado" value={status} onChange={value => {
          setStatus(value); setOpen(false); setSelected(undefined); result.setPage(1)
        }} options={[[ '', 'Todos los estados' ], ...Object.entries(encounterStatuses)]} />}
        <Results result={result} columns={['Paciente', 'Atención', 'Llegada', 'Estado']} render={record =>
          [record.patient_name, shortId(record.id), dateText(record.created_at), <Badge tone={record.status === 'finished' ? 'positive' : 'attention'}>{encounterStatuses[record.status]}</Badge>]}
          select={row => { setSelected(row); setNotice(''); setConflict(undefined); setOpen(false) }} selected={current?.id} />
      </Panel>
      <Panel title={mode === 'triage' ? 'Registrar signos vitales' : mode === 'doctor' ? 'Resumen de la consulta' : 'Detalle de atención'} className="detail-panel">
        {current ? <>
          <h3>{current.patient_name}</h3><p className="muted">Atención {shortId(current.id)} · {dateText(current.created_at)}</p>
          <p>{current.chart_number}</p><Badge>{encounterStatuses[current.status]}</Badge>
          {mode === 'triage' && <TriageForm key={current.id} encounter={current} onConflict={message => {
            setConflict(new Error(message)); setSelected(undefined); reload()
          }} done={() => {
            setConflict(undefined)
            setNotice('Triaje guardado. La atención pasó a consulta.'); setSelected(undefined); reload()
          }} />}
          {mode === 'doctor' && <button className="primary" disabled={isAdministrativeTerminal(current.status)} onClick={() => { setSelected(current); setOpen(true) }}>Abrir consulta</button>}
        </> : <p className="muted">Selecciona una atención.</p>}
      </Panel>
    </div>
    {mode === 'doctor' && open && current && !isAdministrativeTerminal(current.status) && <Suspense fallback={<p role="status">Cargando consulta…</p>}>
      <Consultation key={current.id} encounter={current} reload={reload} />
    </Suspense>}
  </>
}
