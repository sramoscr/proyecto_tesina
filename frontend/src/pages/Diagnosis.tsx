// Buscador CIE-10. La API devuelve solo los códigos activos.
import { useState } from 'react'
import type { Code } from '../contracts'
import { Heading, Panel, Results, Search, usePage } from '../ui'

export function DiagnosisPicker({ onPick, selected = [] }: { onPick?: (code: string) => void; selected?: string[] }) {
  const [query, setQuery] = useState('')
  const result = usePage<Code>('diagnosis-codes/', { q: query })
  return <div className="details">
    <Search label="Buscar código o descripción CIE-10" onSearch={value => { setQuery(value); result.setPage(1) }} />
    <Results result={{ ...result, data: result.data && { ...result.data, results: result.data.results.map(code => ({ ...code, id: code.code })) } }}
      columns={['Código', 'Descripción', ...(onPick ? ['Acción'] : [])]}
      render={entry => [entry.code, entry.description, ...(onPick ? [<button type="button" className="secondary" disabled={selected.includes(entry.code)}
        onClick={() => onPick(entry.code)}>{selected.includes(entry.code) ? 'Añadido' : 'Añadir ' + entry.code}</button>] : [])]} />
  </div>
}

export default function Diagnosis() {
  return <><Heading title="Catálogo CIE-10" description="Consulta los códigos de diagnóstico vigentes del Ministerio de Salud." />
    <Panel title="Buscar diagnósticos"><DiagnosisPicker /></Panel></>
}
