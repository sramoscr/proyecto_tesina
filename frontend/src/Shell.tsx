// Mantiene montada la ruta al cambiar de disposición.
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router-dom'
import { roles } from './contracts'
import type { Profile, Role } from './contracts'
import { signOut } from './auth/session'
import { SidebarSamples, WorkspaceNavigation, useLimaTime } from './navigation/WorkspaceNavigation'
import { useNavigationLayout } from './navigation/useNavigationLayout'

export const navigation: Record<Role, [string, string][]> = {
  admin: [['usuarios', 'Usuarios']],
  admission: [['pacientes', 'Pacientes'], ['atenciones', 'Atenciones']],
  triage: [['triaje', 'Cola de triaje']],
  doctor: [['consulta', 'Atenciones'], ['pacientes', 'Pacientes'], ['diagnosticos', 'Catálogo CIE-10']],
  lab: [['laboratorio', 'Órdenes de laboratorio']],
  radiology: [['radiologia', 'Órdenes de radiología']],
  ultrasound: [['ecografia', 'Órdenes de ecografía']],
  pharmacy: [['farmacia', 'Recetas']],
  reports: [['reportes', 'Reportes']],
}

export function Shell({ profile, children, blocked = false }: { profile: Profile; children: ReactNode; blocked?: boolean }) {
  const location = useLocation()
  const { reference, layout } = useNavigationLayout()
  const now = useLimaTime()
  const workspace = useRef<HTMLDivElement>(null)
  const main = useRef<HTMLElement>(null)
  const lastFocusedControl = useRef<HTMLElement>(null)
  const wasBlocked = useRef(blocked)
  const [focusDestination, setFocusDestination] = useState<{ path?: string }>()
  const menu: [string, string][] = [...navigation[profile.role], ['perfil', 'Mi perfil']]
  const section = menu.find(([key]) => location.pathname === '/' + key)?.[1]

  // Recupera el foco después de cerrar el aviso y volver a mostrar la vista.
  useEffect(() => {
    const resumed = wasBlocked.current && !blocked
    wasBlocked.current = blocked
    if (!resumed) return

    const area = workspace.current
    const previous = lastFocusedControl.current
    if (previous && area?.contains(previous) && !previous.matches(':disabled, [aria-disabled="true"]')) {
      previous.focus({ preventScroll: true })
      if (document.activeElement === previous) return
    }
    // El menú recupera su propio foco y cualquier diálogo abierto lo mantiene dentro.
    if (!area?.querySelector('dialog[open]')) setFocusDestination({})
  }, [blocked])

  // Espera al encabezado de las páginas cargadas de forma diferida.
  useEffect(() => {
    const area = main.current
    if (!focusDestination || !area || blocked || (focusDestination.path && focusDestination.path !== location.pathname)) return
    function focusHeading() {
      const heading = area?.querySelector<HTMLElement>('h1, h2')
      if (!heading) return false
      heading.tabIndex = -1
      heading.focus()
      setFocusDestination(undefined)
      return true
    }
    if (focusHeading()) return
    const observer = new MutationObserver(focusHeading)
    observer.observe(area, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [focusDestination, location.pathname, blocked])

  return <div ref={workspace} className={'workspace role-' + profile.role} data-layout={layout.mode}
    onFocusCapture={event => {
      if (!blocked && !wasBlocked.current && event.target instanceof HTMLElement) lastFocusedControl.current = event.target
    }}>
    <div ref={reference} inert aria-hidden="true" className="sidebar-samples"><SidebarSamples menu={menu} now={now} /></div>
    <WorkspaceNavigation menu={menu} mode={layout.mode} visible={layout.visibleResources} suspended={blocked} now={now}
      onSignOut={() => signOut()} onNavigate={path => setFocusDestination({ path })}>
      {trigger => <div className="workspace-content">
        <header className="topbar"><div>{trigger}<span>{section}</span></div><div><span className="role-chip">{roles[profile.role]}</span>
          {layout.mode === 'fixed' && <button type="button" className="text-button" onClick={() => signOut()}>Cerrar sesión</button>}</div></header>
        <main ref={main} className="area" id="contenido">{children}</main>
      </div>}
    </WorkspaceNavigation>
  </div>
}
