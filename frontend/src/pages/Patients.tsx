// Directorio y registro de pacientes. Django decide qué coincidencias bloquean el alta.
import { useState } from 'react'
import { AdmissionEncounters } from '../admission/AdmissionEncounters'
import { useAdmissionEncounters } from '../admission/useAdmissionEncounters'
import { ApiError, json } from '../api'
import { api } from '../auth/session'
import type { Candidate, Encounter, Patient } from '../contracts'
import { Badge, Field, Heading, Metrics, Modal, Notice, Panel, Results, Search, Select, TextArea, useAction, usePage, valuesOf } from '../ui'

function PatientForm({ existing, close, done }: { existing?: Patient; close: () => void; done: (patient: Patient) => void }) {
  const [matches, setMatches] = useState<Candidate[]>([])
  const [reviewed, setReviewed] = useState(false)
  const action = useAction()
  function invalidate() { if (reviewed) { setReviewed(false); setMatches([]) } }
  return <Modal title={existing ? 'Editar paciente' : 'Registrar paciente'} onClose={close}>
    <form className="form-stack" onSubmit={event => {
      const review = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'review'
      const data = valuesOf(event)
      void action.run(async () => {
        if (review) {
          const candidates = await api<Candidate[]>('patients/duplicates/', json('POST', {
            first_name: data.first_name, last_name: data.last_name, birth_date: data.birth_date,
            document_type: data.document_type, document_number: data.document_number,
          }))
          setMatches(candidates); setReviewed(true); return
        }
        if (!data.duplicate_reason) delete data.duplicate_reason
        try {
          const path = existing ? 'patients/' + existing.id + '/' : 'patients/'
          const patient = await api<Patient>(path, json(existing ? 'PATCH' : 'POST', data))
          done(patient)
        } catch (error) {
          if (error instanceof ApiError && error.status === 409 && error.data && typeof error.data === 'object' && 'candidates' in error.data && Array.isArray(error.data.candidates)) {
            setMatches(error.data.candidates as Candidate[]); setReviewed(true)
          }
          throw error
        }
      })
    }}>
      <div className="form-grid">
        <Field label="Nombres" name="first_name" defaultValue={existing?.first_name} onChange={invalidate} required />
        <Field label="Apellidos" name="last_name" defaultValue={existing?.last_name} onChange={invalidate} required />
        <Field label="Fecha de nacimiento" name="birth_date" type="date" defaultValue={existing?.birth_date} onChange={invalidate} required />
        <Select label="Sexo" name="sex" defaultValue={existing?.sex ?? 'unknown'} options={[[ 'female', 'Femenino' ], ['male', 'Masculino'], ['other', 'Otro'], ['unknown', 'Desconocido']]} />
        <Select label="Tipo de documento" name="document_type" defaultValue={existing?.document_type} onChange={invalidate} options={[[ '', 'Sin documento' ], ['DNI', 'DNI'], ['CE', 'Carné de extranjería']]} />
        <Field label="Número de documento" name="document_number" defaultValue={existing?.document_number} onChange={invalidate} maxLength={24} />
        <Field label="Nacionalidad" name="nationality" defaultValue={existing?.nationality} required />
        <Select label="Cobertura" name="coverage" defaultValue={existing?.coverage} options={[[ 'SIS', 'SIS' ], ['PARTICULAR', 'Particular']]} />
        <Field label="Dirección" name="address" defaultValue={existing?.address} required />
        <Field label="Nivel educativo" name="education" defaultValue={existing?.education} />
        <Field label="Teléfono" name="phone" type="tel" defaultValue={existing?.phone} />
        <Field label="Correo electrónico" name="email" type="email" defaultValue={existing?.email} />
      </div>
      {reviewed && (matches.length ? <>
        <h3>Posibles coincidencias</h3>
        <ul className="record-list">{matches.map(match => <li key={match.id}>
          <strong>{match.first_name} {match.last_name}</strong>
          <span>{match.chart_number} · {match.birth_date}</span><span>{match.reasons.join(', ')}</span>
        </li>)}</ul>
        {!matches.some(match => match.exact_document) && <TextArea label="Justificación para continuar" name="duplicate_reason" maxLength={500} required />}
      </> : <Notice message="No se encontraron coincidencias." />)}
      <Notice error={action.error} />
      <div className="actions">
        <button className="primary" disabled={action.busy || matches.some(match => match.exact_document)}>Guardar paciente</button>
        {!existing && <button className="secondary" value="review" formNoValidate disabled={action.busy}>Revisar duplicados</button>}
        <button type="button" className="secondary" onClick={close}>Cancelar</button></div>
    </form>
  </Modal>
}

export default function Patients({ canEdit }: { canEdit: boolean }) {
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<Patient>()
  const [form, setForm] = useState<'create' | 'edit'>()
  const [revision, setRevision] = useState(0)
  const [queueRevision, setQueueRevision] = useState(0)
  const result = usePage<Patient>('patients/', { q: search }, revision)
  const queue = usePage<Encounter>('encounters/', { status: 'triage' }, queueRevision)
  const current = selected ?? result.data?.results[0]
  const admission = useAdmissionEncounters(canEdit ? current?.id ?? null : null, () => setQueueRevision(value => value + 1))
  return <>
    <Heading title={canEdit ? 'Pacientes y admisión' : 'Pacientes'} description="Busca una historia clínica o consulta los datos de filiación."
      action={canEdit && <button className="primary" onClick={() => setForm('create')}>Registrar paciente</button>} />
    <Metrics values={[['Historias encontradas', result.data?.count ?? '—'], ['Atenciones en triaje', queue.data?.count ?? '—'],
      ['Provisionales en la página', result.data?.results.filter(r => !r.document_number).length ?? '—']]} />
    <div className="split">
      <Panel title="Directorio de pacientes">
        <Search label="Buscar por nombre, documento o historia" onSearch={value => { setSearch(value); result.setPage(1); setSelected(undefined) }} />
        <Results result={result} columns={['Paciente', 'Historia clínica', 'Documento', 'Registro']} selected={current?.id} select={setSelected}
          render={p => [p.first_name + ' ' + p.last_name, p.chart_number, p.document_number || 'Sin documento',
            <Badge tone={p.document_number ? 'positive' : 'attention'}>{p.document_number ? 'Completo' : 'Provisional'}</Badge>]} />
      </Panel>
      <div className="grid min-w-0 content-start gap-4">
        <Panel title={canEdit ? 'Ficha de admisión' : 'Ficha del paciente'} className="detail-panel">
          {current ? <>
            <h3>{current.first_name} {current.last_name}</h3><p className="muted">{current.chart_number}</p>
            <dl className="metadata"><dt>Documento</dt><dd>{current.document_type} {current.document_number || 'Sin documento'}</dd>
              <dt>Fecha de nacimiento</dt><dd>{current.birth_date}</dd><dt>Cobertura</dt><dd>{current.coverage}</dd>
              <dt>Dirección</dt><dd>{current.address}</dd></dl>
            {canEdit && <div className="actions"><button className="secondary" onClick={() => setForm('edit')}>Editar ficha</button></div>}
          </> : <p className="muted">Selecciona a un paciente.</p>}
        </Panel>
        {canEdit && current && <AdmissionEncounters key={current.id} patientId={current.id} chartNumber={current.chart_number} controller={admission} />}
      </div>
    </div>
    {form && <PatientForm existing={form === 'edit' ? current : undefined} close={() => setForm(undefined)} done={p => {
      setSelected(p); setForm(undefined); setRevision(n => n + 1)
    }} />}
  </>
}
