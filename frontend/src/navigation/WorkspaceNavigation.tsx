// Presenta la misma navegación autorizada en la barra fija y en el panel plegable.
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { Modal, limaDate } from '../ui'
import { resolveNavigationTransition } from './layout'
import type { NavigationEvent, Panel, Resource } from './layout'
import punche from '../assets/ponle-punche.jpg'

export type Menu = [string, string][]
type SidebarResource = 'logo' | Resource
const resources: SidebarResource[] = ['logo', 'calendar', 'links', 'clock']
const resourceLabels = { calendar: 'Calendario', clock: 'Hora de Lima', links: 'Enlaces institucionales' }
const institutional = [
  ['Ministerio de Salud - Minsa', 'https://www.gob.pe/minsa'],
  ['DIRIS Lima Norte', 'https://www.gob.pe/dirislimanorte'],
  ['Seguro Integral de Salud - SIS', 'https://www.gob.pe/sis'],
  ['SUSALUD', 'https://www.gob.pe/susalud'],
]

function Calendar({ now }: { now: Date }) {
  const [year, month, today] = limaDate(now).split('-').map(Number)
  const start = new Date(Date.UTC(year, month - 1, 1))
  const offset = (start.getUTCDay() + 6) % 7
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const title = new Intl.DateTimeFormat('es-PE', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(start)
  return <section className="sidebar-section" aria-label="Calendario">
    <h2 className="first-letter:uppercase">{title}</h2>
    <div className="calendar" aria-hidden="true">
      {['L', 'M', 'X', 'J', 'V', 'S', 'D'].map(day => <b key={day}>{day}</b>)}
      {Array.from({ length: offset + days }, (_, i) => {
        const day = i - offset + 1
        return <span key={i} className={day === today ? 'today' : undefined}>{day > 0 ? day : ''}</span>
      })}
    </div>
  </section>
}

function ResourceContent({ resource, now }: { resource: Resource; now: Date }) {
  if (resource === 'calendar') return <Calendar now={now} />
  if (resource === 'clock') return <section className="sidebar-section">
    <h2>Hora de Lima</h2>
    <time className="lima-time">{new Intl.DateTimeFormat('es-PE', { timeZone: 'America/Lima', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(now)}</time>
  </section>
  return <section className="sidebar-section">
    <h2>Enlaces institucionales</h2>
    {institutional.map(([name, url]) => <a key={url} href={url} target="_blank" rel="noopener noreferrer">{name}<span aria-hidden="true">↗</span></a>)}
  </section>
}

export function useLimaTime() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return now
}

function MenuLinks({ menu, onSelect }: { menu: Menu; onSelect?: (path: string) => void }) {
  return <nav aria-label="Menú principal">{menu.map(([key, text]) =>
    <NavLink key={key} to={'/' + key} end onClick={() => onSelect?.('/' + key)}>{text}</NavLink>
  )}</nav>
}

function Sidebar({ menu, visible, now }: { menu: Menu; visible: SidebarResource[]; now: Date }) {
  return <aside className="sidebar">
    <div className="sidebar-brand"><strong className="mark" aria-hidden="true">+</strong><span>Centro de Salud<br />Villa del Norte</span></div>
    <MenuLinks menu={menu} />
    {(['calendar', 'clock', 'links'] as const).filter(item => visible.includes(item)).map(item =>
      <ResourceContent key={item} resource={item} now={now} />)}
    {visible.includes('logo') && <img className="sidebar-logo" width="3143" height="2073" src={punche} alt="Ponle Punche Perú" />}
    <p className="sidebar-foot">Demo · Datos ficticios</p>
  </aside>
}

export function SidebarSamples({ menu, now }: { menu: Menu; now: Date }) {
  return Array.from({ length: 5 }, (_, index) => <Sidebar key={index} menu={menu} now={now} visible={resources.slice(index)} />)
}

type Props = {
  menu: Menu; mode: 'fixed' | 'collapsed'; visible: SidebarResource[]; suspended: boolean; now: Date
  onSignOut: () => void; onNavigate: (path?: string) => void; children: (trigger: ReactNode) => ReactNode
}

export function WorkspaceNavigation({ menu, mode, visible, suspended, now, onSignOut, onNavigate, children }: Props) {
  const [panel, setPanel] = useState<Panel>('closed')
  const trigger = useRef<HTMLButtonElement>(null)
  const sidebar = useRef<HTMLDivElement>(null)
  const content = useRef<HTMLDivElement>(null)
  const previousMode = useRef(mode)
  const focus = useRef<ReturnType<typeof resolveNavigationTransition>['focus']>(undefined)
  const lastPanelFocus = useRef<HTMLElement | null>(null)
  const suspendedFocus = useRef<HTMLElement | null>(null)
  const sidebarHadFocus = useRef(false)

  function transition(event: NavigationEvent, hasTarget = true, path?: string) {
    const next = resolveNavigationTransition(panel, event, hasTarget)
    focus.current = next.focus
    setPanel(next.panel)
    if (next.focus === 'heading') onNavigate(path)
  }

  // Conserva la ruta mientras cambia solamente la presentación del menú.
  useLayoutEffect(() => {
    if (previousMode.current === mode) return
    previousMode.current = mode
    if (mode === 'fixed') {
      const active = sidebar.current?.querySelector<HTMLElement>('nav a[aria-current="page"]')
      transition('fixed', Boolean(active))
      if (!suspended && panel !== 'closed' && active) active.focus()
    } else {
      transition('collapsed', sidebarHadFocus.current)
      if (!suspended && sidebarHadFocus.current) trigger.current?.focus()
    }
  })

  useEffect(() => {
    if (suspended) {
      suspendedFocus.current = lastPanelFocus.current
      return
    }
    if (panel === 'closed' && focus.current === 'trigger') trigger.current?.focus()
    const root = content.current
    if (panel !== 'closed' && root) {
      const saved = suspendedFocus.current ?? lastPanelFocus.current
      const first = root.querySelector<HTMLElement>('nav a, [data-nav-focus="back"]')
      let target = first
      if (focus.current === 'back') {
        target = root.querySelector<HTMLElement>('[data-nav-focus="back"]')
      } else if (focus.current && ['calendar', 'clock', 'links'].includes(focus.current)) {
        target = root.querySelector<HTMLElement>('[data-nav-focus="' + focus.current + '"]')
      } else if (!focus.current && saved?.isConnected && root.contains(saved)) {
        target = saved
      }
      target?.focus()
    }
    suspendedFocus.current = null
    focus.current = undefined
  }, [panel, suspended, mode])

  const menuButton = mode === 'collapsed' && <button ref={trigger} type="button" className="secondary menu-trigger"
    aria-label="Abrir menú" aria-expanded={panel !== 'closed'} onClick={() => transition('open')}><span aria-hidden="true">☰</span></button>
  const currentResource = panel === 'closed' || panel === 'list' ? null : panel
  return <>
    {mode === 'fixed' && <div className="sidebar-position" ref={sidebar}
      onFocusCapture={() => { sidebarHadFocus.current = true }}
      onBlurCapture={event => { if (event.relatedTarget) sidebarHadFocus.current = false }}>
      <Sidebar menu={menu} visible={visible} now={now} />
    </div>}
    {children(menuButton)}
    {mode === 'collapsed' && panel !== 'closed' && <Modal title={currentResource ? resourceLabels[currentResource] : 'Menú de navegación'}
      className="navigation-dialog" active={!suspended} onClose={() => transition('close')}>
      <div ref={content} className="sidebar navigation-content" onFocusCapture={event => { lastPanelFocus.current = event.target }}>
        <button type="button" className="secondary" onClick={() => transition('close')}>Cerrar menú</button>
        {currentResource ? <>
          <button type="button" className="secondary" data-nav-focus="back" onClick={() => transition('back')}>Volver al menú</button>
          <ResourceContent resource={currentResource} now={now} />
        </> : <>
          <MenuLinks menu={menu} onSelect={path => transition('navigate', true, path)} />
          {(Object.keys(resourceLabels) as Resource[]).map(item => <button type="button" key={item}
            data-nav-focus={item} className="secondary" onClick={() => transition(item)}>{resourceLabels[item]}</button>)}
          <button type="button" className="secondary" onClick={onSignOut}>Cerrar sesión</button>
        </>}
      </div>
    </Modal>}
  </>
}
