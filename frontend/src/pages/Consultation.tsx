// Trabajo clínico de la consulta: signos vitales, borradores, firma y exámenes.
import { useState } from 'react'
import { ApiError, json } from '../api'
import { api, download } from '../auth/session'
import type { Draft, Encounter, Medication, Note, Order } from '../contracts'
import { encounterStatuses } from '../contracts'
import { Badge, Field, Modal, Notice, Panel, Results, Select, TextArea, dateText, shortId, useAction, useData, usePage, valuesOf } from '../ui'
import { DiagnosisPicker } from './Diagnosis'
import { ExamHistory } from './Exams'

const blank: Draft = { anamnesis: '', diagnoses: [], treatment: '', medications: [], rest_days: null }
const examTypes: [string, string][] = [['lab', 'Laboratorio'], ['radiology', 'Radiología'], ['ultrasound', 'Ecografía']]

function DraftEditor({ initial, prefix, onSaved }: { initial: Draft; prefix: string; onSaved: () => void }) {
  const [diagnoses, setDiagnoses] = useState(initial.diagnoses)
  const [medications, setMedications] = useState<Medication[]>(initial.medications)
  const [pick, setPick] = useState(false)
  const action = useAction()
  function setMedication(index: number, changes: Partial<Medication>) {
    setMedications(rows => rows.map((row, i) => i === index ? { ...row, ...changes } : row))
  }
  return <>
    <form className="form-stack" onSubmit={event => {
      const data = valuesOf(event)
      void action.run(async () => {
        if (!diagnoses.length) throw new Error('Añade al menos un diagnóstico del catálogo CIE-10.')
        const draft: Draft = { anamnesis: data.anamnesis, diagnoses, treatment: data.treatment, medications, rest_days: data.rest_days ? Number(data.rest_days) : null }
        await api(prefix + 'draft/', json('PUT', draft))
        onSaved()
      }, 'Borrador guardado.')
    }}>
      <TextArea label="Anamnesis" name="anamnesis" maxLength={8000} defaultValue={initial.anamnesis} required />
      <div className="actions"><button type="button" className="secondary" onClick={() => setPick(true)}>Buscar diagnóstico CIE-10</button>
        {diagnoses.map(code => <button key={code} type="button" className="secondary" aria-label={'Quitar diagnóstico ' + code}
          onClick={() => setDiagnoses(list => list.filter(item => item !== code))}>{code} ×</button>)}</div>
      <TextArea label="Tratamiento" name="treatment" maxLength={5000} defaultValue={initial.treatment} />
      <Field label="Días de descanso (opcional)" name="rest_days" type="number" min={1} max={30} defaultValue={initial.rest_days ?? ''} />
      <h3>Receta</h3>
      {medications.map((medication, i) => <fieldset key={i} className="panel border! border-[#dce7e1]!">
        <legend className="font-semibold">Medicamento {i + 1}</legend>
        <div className="form-grid">
          <Field label="Medicamento" required maxLength={200} value={medication.name} onChange={e => setMedication(i, { name: e.target.value })} />
          <Field label="Cantidad" required type="number" min={1} max={100000} value={medication.quantity}
            onChange={e => setMedication(i, { quantity: Number(e.target.value) })} />
          <Field label="Indicaciones" required maxLength={500} value={medication.directions} onChange={e => setMedication(i, { directions: e.target.value })} />
        </div><button type="button" className="secondary" onClick={() => setMedications(list => list.filter((_, index) => i !== index))}>Quitar medicamento</button>
      </fieldset>)}
      <div className="actions">
        <button type="button" className="secondary" disabled={medications.length >= 30}
          onClick={() => setMedications(rows => [...rows, { name: '', quantity: 1, directions: '' }])}>Añadir medicamento</button>
        <button className="primary" disabled={action.busy}>Guardar borrador</button>
      </div>
      <Notice error={action.error} message={action.message} />
    </form>
    {pick && <Modal title="Seleccionar diagnósticos" onClose={() => setPick(false)}>
      <DiagnosisPicker selected={diagnoses} onPick={code => setDiagnoses(list => list.length >= 20 ? list : [...list, code])} />
      <button className="primary mt-4" onClick={() => setPick(false)}>Usar diagnósticos</button>
    </Modal>}
  </>
}

function Orders({ prefix, mayOrder, reload }: { prefix: string; mayOrder: boolean; reload: () => void }) {
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState<Order>()
  const result = usePage<Order>(prefix + 'orders/', {}, revision)
  const action = useAction()
  return <Panel title="Órdenes y resultados">
    {mayOrder && <form className="form-stack" onSubmit={event => {
      const form = event.currentTarget
      const data = valuesOf(event)
      void action.run(async () => {
        await api(prefix + 'orders/', json('POST', data)); form.reset(); setRevision(v => v + 1); reload()
      }, 'Examen solicitado.')
    }}>
      <div className="form-grid"><Select label="Área del examen" name="kind" options={examTypes} />
        <Field label="Examen solicitado" name="description" maxLength={300} required /></div>
      <TextArea label="Indicaciones del examen" name="instructions" />
      <button className="secondary" disabled={action.busy}>Solicitar examen</button>
    </form>}
    <Notice error={action.error} message={action.message} />
    <Results result={result} columns={['Orden', 'Examen', 'Estado']} select={setSelected} selected={selected?.id}
      render={o => [shortId(o.id), o.description, <Badge>{o.status === 'completed' ? 'Completada' : 'Pendiente'}</Badge>]} />
    {selected && <div className="details"><h3>Resultados · {selected.description}</h3><ExamHistory key={selected.id} order={selected} /></div>}
  </Panel>
}

export default function Consultation({ encounter, reload }: { encounter: Encounter; reload: () => void }) {
  const prefix = 'encounters/' + encounter.id + '/'
  const [version, setVersion] = useState(0)
  const draft = useData<{ content: Draft }>(prefix + 'draft/', version)
  const notes = usePage<Note>(prefix + 'notes/', {}, version)
  const [sign, setSign] = useState(false)
  const [selectNote, setSelectNote] = useState<Note>()
  const [saved, setSaved] = useState(false)
  const [correction, setCorrection] = useState(false)
  const action = useAction()
  const latest = notes.data?.results[0]
  const note = selectNote ?? latest
  // Un 404 en el borrador corresponde a una atención todavía sin borrador.
  const draftError = draft.error instanceof ApiError && draft.error.status === 404 ? undefined : draft.error
  const snapshot = latest?.snapshot
  const previous: Draft | undefined = snapshot && Array.isArray(snapshot.diagnoses) ? {
    anamnesis: String(snapshot.anamnesis ?? ''), treatment: String(snapshot.treatment ?? ''),
    diagnoses: snapshot.diagnoses.map(item => String(item.code)),
    medications: Array.isArray(snapshot.medications) ? snapshot.medications as Medication[] : [],
    rest_days: snapshot.rest && typeof snapshot.rest === 'object' && 'days' in snapshot.rest ? Number(snapshot.rest.days) : null,
  } : undefined
  const signs = encounter.triage
  return <div className="details">
    <Panel title={'Consulta · ' + encounter.patient_name}>
      <p className="muted">{encounter.chart_number} · {encounterStatuses[encounter.status]}</p>
      {signs && <dl className="metadata"><dt>Signos vitales</dt><dd>Presión {signs.systolic}/{signs.diastolic} mmHg · Pulso {signs.pulse} lpm · Respiración {signs.respiratory_rate} rpm · Temperatura {signs.temperature} °C · Saturación {signs.oxygen_saturation}% · Peso {signs.weight} kg · Talla {signs.height} cm</dd></dl>}
      <div className="actions">
        <button className="secondary" onClick={() => void action.run(() => download(prefix + 'fhir/', 'atencion-' + shortId(encounter.id) + '.json', 'application/fhir+json'))}>Exportar FHIR</button>
      </div>
      <Notice error={action.error} message={action.message} />
    </Panel>
    {encounter.status !== 'triage' && <Panel title="Nota clínica">
      <Notice error={draftError} />
      {encounter.status === 'finished' && !correction && !draft.data
        ? <button className="secondary" disabled={notes.loading || draft.loading || !latest} onClick={() => setCorrection(true)}>Preparar corrección</button>
        : !draftError && !draft.loading &&
          <DraftEditor key={version} initial={draft.data?.content ?? (correction ? previous : undefined) ?? blank} prefix={prefix} onSaved={() => setSaved(true)} />}
      {(saved || draft.data) && <button className="primary" onClick={() => { action.clear(); setSign(true) }}>Firmar nota</button>}
    </Panel>}
    <Orders prefix={prefix} mayOrder={encounter.status === 'consultation' || encounter.status === 'pending_results'} reload={reload} />
    <Panel title="Notas firmadas">
      <Results result={notes} columns={['Versión', 'Firmada el']} selected={note?.id} select={setSelectNote}
        render={item => ['Versión ' + item.version, dateText(item.signed_at)]} />
      {note && <>
        {typeof note.snapshot.anamnesis === 'string' && <p><strong>Anamnesis </strong>{note.snapshot.anamnesis}</p>}
        {typeof note.snapshot.treatment === 'string' && note.snapshot.treatment && <p><strong>Tratamiento </strong>{note.snapshot.treatment}</p>}
        <div className="actions">
          <button className="secondary" onClick={() => void action.run(() => download('notes/' + note.id + '/documents/care/', 'constancia.pdf', 'application/pdf'))}>Descargar constancia PDF</button>
          {Boolean(note.snapshot.rest) && <button className="secondary" onClick={() => void action.run(() => download('notes/' + note.id + '/documents/leave/', 'descanso.pdf', 'application/pdf'))}>Descargar descanso PDF</button>}
        </div>
      </>}
    </Panel>
    {sign && <Modal title="Confirmar firma de prueba" onClose={() => setSign(false)}>
      <p>Se firmará el último borrador guardado. Verifica su contenido antes de continuar.</p>
      <Notice error={action.error} />
      <div className="actions"><button className="primary" disabled={action.busy} onClick={() => void action.run(async () => {
        const signed = await api<Note>(prefix + 'notes/', json('POST', { confirm_signature: true }))
        setSign(false); setSaved(false); setCorrection(false); setSelectNote(signed); setVersion(v => v + 1); reload()
      }, 'Nota firmada.')}>Confirmar firma</button><button className="secondary" onClick={() => setSign(false)}>Cancelar</button></div>
    </Modal>}
  </div>
}
