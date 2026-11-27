// Reporte agregado para Jefatura. La API aplica el rango inclusivo.
import { useState } from 'react'
import { pathWith } from '../api'
import { Field, Heading, Metrics, Notice, Panel, ScrollableTable, limaDate, useData, valuesOf } from '../ui'

type Report = { start: string; end: string; encounters: number; finished: number; diagnoses: { code: string; count: number }[] }

export default function Reports() {
  const now = limaDate()
  const [period, setPeriod] = useState({ start: now.slice(0, 8) + '01', end: now })
  const [revision, setRevision] = useState(0)
  const report = useData<Report>(pathWith('reports/encounters/', period), revision)
  const { data } = report
  const maximum = Math.max(1, ...(data?.diagnoses.map(d => d.count) ?? []))
  return <>
    <Heading title="Reporte de atenciones" description="Consulta indicadores agregados de actividad y diagnósticos por periodo." />
    <Metrics values={[[ 'Atenciones del periodo', data?.encounters ?? '—' ], ['Atenciones finalizadas', data?.finished ?? '—'],
      ['Porcentaje finalizado', data ? (data.encounters ? Math.round(data.finished / data.encounters * 100) : 0) + ' %' : '—']]} />
    <div className="split"><Panel title="Diagnósticos registrados">
      <form className="filters" onSubmit={event => {
        const { start, end } = valuesOf(event)
        setPeriod({ start, end }); setRevision(n => n + 1)
      }}>
        <Field label="Desde" name="start" type="date" defaultValue={period.start} required />
        <Field label="Hasta" name="end" type="date" defaultValue={period.end} required />
        <button className="primary">Aplicar periodo</button>
      </form>
      <Notice error={report.error} />
      {report.loading && <p role="status">Cargando reporte…</p>}
      {data && (data.diagnoses.length ? <ScrollableTable label="Diagnósticos registrados"><table><thead><tr><th scope="col">Código CIE-10</th><th scope="col">Conteo</th></tr></thead>
        <tbody>{data.diagnoses.map(d => <tr key={d.code}><td>{d.code}</td><td><div className="flex items-center gap-3">
          <meter min={0} max={maximum} value={d.count} aria-label={'Conteo de ' + d.code} />{d.count}</div></td></tr>)}</tbody></table></ScrollableTable>
        : <p className="muted">El periodo no tiene diagnósticos registrados.</p>)}
    </Panel><Panel title="Lectura del reporte" className="detail-panel">
      <p className="muted">Periodo inclusivo · Hora de Lima</p>
      {data && <dl className="metadata">
        <dt>Atenciones finalizadas</dt><dd>{data.finished}</dd><dt>Otras atenciones</dt><dd>{data.encounters - data.finished}</dd>
        <dt>Total de atenciones</dt><dd>{data.encounters}</dd>
      </dl>}
      <p>El conteo de diagnósticos usa la última nota firmada de cada atención.</p>
    </Panel></div>
  </>
}
