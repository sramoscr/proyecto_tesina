// Bandejas de exámenes, versiones de resultados y adjuntos privados.
import { useState } from 'react'
import { api, download } from '../auth/session'
import type { ExamResult, Order } from '../contracts'
import { roles } from '../contracts'
import { Badge, Heading, Metrics, Notice, Panel, Results, Search, Select, TextArea, dateText, shortId, useAction, usePage } from '../ui'

export function ExamHistory({ order, revision = 0 }: { order: Order; revision?: number }) {
  const results = usePage<ExamResult>('orders/' + order.id + '/results/', {}, revision)
  const action = useAction()
  return <div className="details">
    <Notice error={action.error} />
    <Results result={results} columns={['Versión', 'Fecha', 'Archivos']} render={result => [
      result.version, dateText(result.signed_at), <div className="actions">{result.attachments.map(file =>
        <button key={file.id} type="button" className="secondary" onClick={() => void action.run(() => download('attachments/' + file.id + '/', file.filename))}>
          {file.filename}</button>)}</div>,
    ]} />
    {results.data?.results[0] && typeof results.data.results[0].snapshot.interpretation === 'string' &&
      <p className="muted">{results.data.results[0].snapshot.interpretation}</p>}
  </div>
}
function ResultForm({ order, reload }: { order: Order; reload: () => void }) {
  const action = useAction()
  return <form className="form-stack" onSubmit={event => {
    event.preventDefault()
    const form = event.currentTarget
    const body = new FormData(form)
    void action.run(async () => {
      if (!body.has('confirm_signature')) throw new Error('Confirma la firma de prueba.')
      const files = body.getAll('files').filter(file => file instanceof File && file.size > 0) as File[]
      if (files.length < 1 || files.length > 5 || files.some(file => file.size > 8 * 1024 * 1024)) {
        throw new Error('Adjunta entre uno y cinco archivos de hasta 8 MiB cada uno.')
      }
      body.set('confirm_signature', 'true')
      await api('orders/' + order.id + '/results/', { method: 'POST', body })
      form.reset()
      reload()
    }, 'Resultado registrado.')
  }}>
    <label className="field"><span>Archivos del resultado</span><input name="files" type="file"
      accept={order.kind === 'lab' ? '.pdf,.png,.jpg,.jpeg' : '.png,.jpg,.jpeg'} multiple required /></label>
    <TextArea label="Interpretación" name="interpretation" maxLength={8000} required={order.kind !== 'lab'} />
    <label className="check"><input type="checkbox" name="confirm_signature" required />Confirmar firma de prueba</label>
    <Notice error={action.error} message={action.message} />
    <button className="primary" disabled={action.busy}>Registrar resultado</button>
  </form>
}

export default function Exams({ kind }: { kind: Order['kind'] }) {
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<Order>()
  const [revision, setRevision] = useState(0)
  const result = usePage<Order>('orders/', { status }, revision)
  const requested = usePage<Order>('orders/', { status: 'requested' }, revision)
  const completed = usePage<Order>('orders/', { status: 'completed' }, revision)
  const rows = result.data?.results.filter(order => [order.description, order.chart_number, order.id].join(' ').toLocaleLowerCase().includes(search.toLocaleLowerCase()))
  const current = rows?.find(row => row.id === selected?.id) ?? rows?.[0] ?? selected
  return <>
    <Heading title={'Órdenes de ' + roles[kind].toLowerCase()} description="Revisa las solicitudes de tu área y registra sus resultados." />
    <Metrics values={[[ 'Solicitadas', requested.data?.count ?? '—' ], ['Completadas', completed.data?.count ?? '—'],
      ['Órdenes del área', requested.data && completed.data ? requested.data.count + completed.data.count : '—']]} />
    <div className="split"><Panel title="Bandeja de órdenes">
      <div className="filters"><Search label="Buscar en la página por historia o examen" onSearch={value => { setSearch(value); setSelected(undefined) }} />
        <Select label="Estado" value={status} onChange={value => { setStatus(value); setSelected(undefined); result.setPage(1) }}
          options={[[ '', 'Todos los estados' ], ['requested', 'Solicitadas'], ['completed', 'Completadas']]} /></div>
      <Results result={{ ...result, data: result.data && { ...result.data, results: rows ?? [] } }}
        columns={['Orden', 'Historia clínica', 'Examen solicitado', 'Estado']}
        render={o => [shortId(o.id), o.chart_number, o.description,
          <Badge tone={o.status === 'completed' ? 'positive' : 'attention'}>{o.status === 'completed' ? 'Completada' : 'Solicitada'}</Badge>]}
        selected={current?.id} select={setSelected} />
    </Panel><Panel title="Preparar resultado" className="detail-panel">{current ? <>
      <h3>{current.description}</h3><p className="muted">{current.chart_number}</p>
      {current.instructions && <p>{current.instructions}</p>}
      <ResultForm key={current.id} order={current} reload={() => { setSelected(current); setRevision(v => v + 1) }} />
    </> : <p className="muted">Selecciona una orden.</p>}</Panel></div>
    {current && <Panel title="Versiones del resultado"><ExamHistory key={current.id} order={current} revision={revision} /></Panel>}
  </>
}
