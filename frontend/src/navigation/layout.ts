// La decisión usa medidas recibidas y puede probarse fuera de la interfaz.
const MIN_FIXED_WIDTH = 1024
const removalOrder = ['logo', 'calendar', 'links', 'clock'] as const

type SidebarHeights = Readonly<{
  full: number
  withoutLogo: number
  withoutCalendar: number
  withoutLinks: number
  navigationOnly: number
}>

type NavigationLayout = {
  mode: 'fixed' | 'collapsed'
  // Estos recursos corresponden a la barra fija.
  visibleResources: (typeof removalOrder)[number][]
}

export function chooseNavigationLayout(width: number, height: number, sidebar: SidebarHeights): NavigationLayout {
  if (width < MIN_FIXED_WIDTH) {
    return { mode: 'collapsed', visibleResources: [] }
  }

  // Cada altura corresponde a retirar un recurso más en el orden acordado.
  const heights = [sidebar.full, sidebar.withoutLogo, sidebar.withoutCalendar, sidebar.withoutLinks, sidebar.navigationOnly]
  const removedCount = heights.findIndex(requiredHeight => requiredHeight <= height)
  if (removedCount === -1) {
    return { mode: 'collapsed', visibleResources: [] }
  }

  return { mode: 'fixed', visibleResources: removalOrder.slice(removedCount) }
}

export type Resource = 'calendar' | 'links' | 'clock'
export type Panel = 'closed' | 'list' | Resource
export type NavigationEvent = 'open' | 'back' | 'close' | 'navigate' | 'fixed' | 'collapsed' | 'expired' | Resource

// Calcula el nuevo panel y el destino del foco sin acceder al navegador.
export function resolveNavigationTransition(panel: Panel, event: NavigationEvent, hasTarget = true): {
  panel: Panel; focus?: 'trigger' | 'first' | 'back' | 'heading' | 'active' | Resource
} {
  switch (event) {
    case 'open': return { panel: 'list', focus: 'first' }
    case 'back': return { panel: 'list', focus: panel === 'closed' || panel === 'list' ? 'first' : panel }
    case 'close': return { panel: 'closed', focus: 'trigger' }
    case 'navigate': return { panel: 'closed', focus: 'heading' }
    case 'fixed': return panel === 'closed' ? { panel } : { panel: 'closed', focus: hasTarget ? 'active' : 'heading' }
    case 'collapsed': return { panel: 'closed', focus: hasTarget ? 'trigger' : undefined }
    case 'expired': return { panel: 'closed' }
    default: return { panel: event, focus: 'back' }
  }
}
