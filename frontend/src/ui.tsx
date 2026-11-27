// Componentes compartidos para formularios, tablas, alertas y consultas cancelables.
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent, InputHTMLAttributes, ReactNode } from 'react'
import { api } from './auth/session'
import type { Page } from './contracts'
import { pathWith } from './api'

export const errorText = (e: unknown) => e instanceof Error ? e.message : 'Ocurrió un error. Inténtalo de nuevo.'
export const dateText = (value: string) => new Date(value).toLocaleString('es-PE', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Lima' })
export const shortId = (id: string) => id.slice(0, 8).toUpperCase()
export const limaDate = (date = new Date()) => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Lima', year: 'numeric', month: '2-digit', day: '2-digit' }).format(date)

export function useData<T>(path: string | null, revision = 0) {
  const [result, setResult] = useState<{ path: string; revision: number; data?: T; error?: unknown }>()
  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setResult({ path, revision, data }) },
      error => { if (!controller.signal.aborted) setResult({ path, revision, error }) },
    )
    return () => controller.abort()
  }, [path, revision])
  const current = result && result.path === path && result.revision === revision ? result : undefined
  return { data: current?.data, error: current?.error, loading: Boolean(path) && !current }
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>()
  const [message, setMessage] = useState('')
  const running = useRef(false)
  async function run(task: () => Promise<unknown>, success = '') {
    if (running.current) return
    running.current = true
    setBusy(true)
    setError(undefined)
    setMessage('')
    try { await task(); setMessage(success) } catch (failure) { setError(failure) } finally {
      running.current = false
      setBusy(false)
    }
  }
  return { busy, error, message, run, clear: () => { setError(undefined); setMessage('') } }
}

export function Notice({ error, message }: { error?: unknown; message?: string }) {
  if (error) return <p className="notice error" role="alert">{errorText(error)}</p>
  return message ? <p className="notice" role="status">{message}</p> : null
}

export function Field({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return <label className="field"><span>{label}</span><input {...props} /></label>
}
export function Select({ label, name, options, defaultValue, value, onChange, required }: {
  label: string; name?: string; options: [string, string][]; defaultValue?: string; value?: string
  onChange?: (value: string) => void; required?: boolean
}) {
  return <label className="field"><span>{label}</span><select name={name} required={required} defaultValue={defaultValue}
    value={value} onChange={onChange && (e => onChange(e.target.value))}>
    {options.map(([key, text]) => <option value={key} key={key}>{text}</option>)}
  </select></label>
}
export function TextArea({ label, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  return <label className="field"><span>{label}</span><textarea rows={3} {...props} /></label>
}
export function Panel({ title, children, className = '' }: { title: string; children: ReactNode; className?: string }) {
  return <section className={'panel ' + className}><h2>{title}</h2>{children}</section>
}
export function Heading({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <header className="page-heading"><div><h1>{title}</h1><p>{description}</p></div>{action}</header>
}
export function Metrics({ values }: { values: [string, ReactNode][] }) {
  return <dl className="metrics">{values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'positive' | 'attention' | 'neutral' }) {
  return <span className={'badge ' + tone}>{children}</span>
}

// El diálogo nativo contiene el foco y proporciona semántica para lectores de pantalla.
export function Modal({ title, children, onClose, active = true, className }: {
  title: string; children: ReactNode; onClose?: () => void; active?: boolean; className?: string
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  useLayoutEffect(() => {
    const dialog = ref.current
    if (!active || !dialog) return
    const viewport = window.visualViewport
    const opener = document.activeElement
    function update() {
      if (!viewport) return
      dialog?.style.setProperty('--dialog-height', viewport.height + 'px')
      dialog?.style.setProperty('--dialog-top', viewport.offsetTop + 'px')
      dialog?.style.setProperty('--dialog-width', viewport.width + 'px')
      dialog?.style.setProperty('--dialog-left', viewport.offsetLeft + 'px')
    }
    update()
    viewport?.addEventListener('resize', update)
    viewport?.addEventListener('scroll', update)
    dialog.showModal()
    return () => {
      viewport?.removeEventListener('resize', update)
      viewport?.removeEventListener('scroll', update)
      dialog.close()
      if (opener instanceof HTMLElement && opener !== document.body && opener.isConnected) {
        opener.focus({ preventScroll: true })
      }
    }
  }, [active])
  return <dialog ref={ref} className={className} aria-labelledby={titleId} onCancel={event => { event.preventDefault(); onClose?.() }}>
    <h2 id={titleId}>{title}</h2>{children}
  </dialog>
}
export function valuesOf(event: FormEvent<HTMLFormElement>) {
  event.preventDefault()
  return Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>
}
export function Search({ label, onSearch }: { label: string; onSearch: (value: string) => void }) {
  return <form className="search" onSubmit={e => onSearch(valuesOf(e).search.trim())}>
    <input name="search" aria-label={label} placeholder={label} maxLength={150} />
    <button className="secondary">Buscar</button>
  </form>
}
export function usePage<T>(path: string, params: Record<string, string> = {}, revision = 0) {
  const [page, setPage] = useState(1)
  const result = useData<Page<T>>(pathWith(path, { ...params, page }), revision)
  return { ...result, page, setPage }
}
// Mantiene la tabla semántica y permite enfocar su región de desplazamiento.
export function ScrollableTable({ children, label }: { children: ReactNode; label: string }) {
  return <div className="table-scroll" role="region" aria-label={label} tabIndex={0}>{children}</div>
}

export function Results<T extends { id: string | number }>({ result, columns, render, selected, select }: {
  result: ReturnType<typeof usePage<T>>; columns: string[]; render: (row: T) => ReactNode[];
  selected?: string | number; select?: (row: T) => void
}) {
  if (result.loading) return <p role="status">Cargando…</p>
  if (result.error) return <Notice error={result.error} />
  if (!result.data) return <p className="muted">No hay registros para mostrar.</p>
  return <>
    {!result.data.results.length ? <p className="muted">No hay registros para mostrar.</p> :
      <ScrollableTable label={'Tabla · ' + columns.join(', ')}><table><thead><tr>{columns.map(column => <th scope="col" key={column}>{column}</th>)}</tr></thead>
      <tbody>{result.data.results.map(row => <tr key={row.id} className={selected === row.id ? 'selected' : ''}>
        {render(row).map((cell, index) => <td key={index}>{index === 0 && select ? <button type="button" className="row-button"
          aria-pressed={selected === row.id} onClick={() => select(row)}>{cell}</button> : cell}</td>)}
      </tr>)}</tbody>
    </table></ScrollableTable>}
    <footer className="pagination"><span>{result.data.count} registros</span><div>
      <button className="secondary" disabled={!result.data.previous} onClick={() => result.setPage(result.page - 1)}>Anterior</button>
      <button className="secondary" disabled={!result.data.next} onClick={() => result.setPage(result.page + 1)}>Siguiente</button>
    </div></footer>
  </>
}
