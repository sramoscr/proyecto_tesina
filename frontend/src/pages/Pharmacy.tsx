// Dispensación de recetas vigentes, saldos, versiones firmadas y comprobantes.
import { useState } from 'react'
import { json } from '../api'
import { api, download } from '../auth/session'
import type { Prescription, Signed } from '../contracts'
import { Badge, Field, Heading, Metrics, Notice, Panel, Results, Search, dateText, shortId, useAction, usePage, valuesOf } from '../ui'

const status = { pending: 'Pendiente', partial: 'Parcial', complete: 'Completa' }

function PrescriptionDetail({ row, revision, reload }: { row: Prescription; revision: number; reload: () => void }) {
  const deliveries = usePage<Signed>('prescriptions/' + row.id + '/deliveries/', {}, revision)
  const action = useAction()
  const submit = useAction()
  const dispense = row.medications.some(item => item.remaining > 0)
  return <>
    <Panel title="Detalle de receta" className="detail-panel">
      <h3>{row.patient.name}</h3><p className="muted">{row.patient.chart_number}</p>
      <Badge>{status[row.status]}</Badge>
      <form className="form-stack" onSubmit={event => {
        const form = event.currentTarget
        const data = valuesOf(event)
        void submit.run(async () => {
          if (!data.confirm_signature) throw new Error('Confirma la firma de prueba.')
          const items = row.medications.map(med => ({ prescription_item_id: med.id, quantity: Number(data[med.id] || 0) }))
            .filter(item => item.quantity > 0)
          if (!items.length) throw new Error('Indica una cantidad para entregar.')
          await api('prescriptions/' + row.id + '/deliveries/', json('POST', { confirm_signature: true, items }))
          form.reset(); reload()
        }, 'Entrega registrada.')
      }}>
        <ul className="record-list">{row.medications.map(item => <li key={item.id}>
          <strong>{item.name}</strong><span>{item.directions}</span>
          <span>Saldo: {item.remaining} de {item.quantity} · Entregadas: {item.dispensed}</span>
          {item.remaining > 0 && <Field label={'Cantidad a entregar · ' + item.name} name={item.id} type="number"
            min={0} max={item.remaining} defaultValue={0} />}
        </li>)}</ul>
        {dispense && <><label className="check"><input type="checkbox" name="confirm_signature" required />Confirmar firma de prueba</label>
          <button className="primary" disabled={submit.busy}>Registrar entrega</button></>}
        <Notice error={submit.error} message={submit.message} />
      </form>
    </Panel>
    <Panel title="Historial de entregas">
      <Notice error={action.error} />
      <Results result={deliveries} columns={['Entrega', 'Firmada', 'Comprobante']} render={delivery => [
        shortId(delivery.id), dateText(delivery.signed_at),
        <button className="secondary" onClick={() => void action.run(() => download('deliveries/' + delivery.id + '/document/', 'entrega.pdf', 'application/pdf'))}>Descargar PDF</button>,
      ]} />
    </Panel>
  </>
}

export default function Pharmacy() {
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState<Prescription>()
  const [search, setSearch] = useState('')
  const result = usePage<Prescription>('prescriptions/', {}, revision)
  const rows = result.data?.results.filter(r => [r.patient.name, r.patient.chart_number, r.id].join(' ').toLocaleLowerCase().includes(search.toLocaleLowerCase()))
  const row = rows?.find(record => record.id === selected?.id) ?? rows?.[0] ?? (result.loading ? selected : undefined)
  return <>
    <Heading title="Dispensación de medicamentos" description="Consulta las recetas vigentes y registra las entregas según su saldo." />
    <Metrics values={[[ 'Recetas vigentes', result.data?.count ?? '—' ], ['Pendientes en la página', rows?.filter(r => r.status === 'pending').length ?? '—'],
      ['Completas en la página', rows?.filter(r => r.status === 'complete').length ?? '—']]} />
    <div className="split"><Panel title="Recetas vigentes">
      <Search label="Buscar en la página por paciente o receta" onSearch={value => { setSearch(value); setSelected(undefined) }} />
      <Results result={{ ...result, data: result.data && { ...result.data, results: rows ?? [] } }} columns={['Paciente', 'Receta', 'Saldo', 'Estado']}
        select={setSelected} selected={row?.id} render={item => [item.patient.name, shortId(item.id),
          item.medications.reduce((sum, med) => sum + med.remaining, 0),
          <Badge tone={item.status === 'complete' ? 'positive' : 'attention'}>{status[item.status]}</Badge>]} />
    </Panel><div className="details">{row ? <PrescriptionDetail key={row.id} row={row} revision={revision} reload={() => {
      setSelected(row); setRevision(v => v + 1)
    }} /> : <Panel title="Detalle de receta"><p className="muted">Selecciona una receta.</p></Panel>}</div></div>
  </>
}
