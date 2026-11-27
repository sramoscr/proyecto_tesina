// Comprueba la disposición con medidas ficticias, sin depender del navegador.
import { expect, it } from 'vitest'
import { chooseNavigationLayout, resolveNavigationTransition } from '../src/navigation/layout'

const sidebarHeights = {
  full: 880,
  withoutLogo: 760,
  withoutCalendar: 590,
  withoutLinks: 420,
  navigationOnly: 310,
} as const

it('usa el menú plegable a 1023 px aunque la barra completa quepa en altura', () => {
  expect(chooseNavigationLayout(1023, 900, sidebarHeights)).toEqual({
    mode: 'collapsed',
    visibleResources: [],
  })
})

it('usa la barra fija a 1024 px cuando cabe exactamente en altura', () => {
  expect(chooseNavigationLayout(1024, 880, sidebarHeights)).toEqual({
    mode: 'fixed',
    visibleResources: ['logo', 'calendar', 'links', 'clock'],
  })
})

it.each([
  { height: 879, resources: ['calendar', 'links', 'clock'] },
  { height: 759, resources: ['links', 'clock'] },
  { height: 589, resources: ['clock'] },
  { height: 419, resources: [] },
  { height: 310, resources: [] },
])('oculta solo los recursos necesarios con $height px de alto', ({ height, resources }) => {
  expect(chooseNavigationLayout(1280, height, sidebarHeights)).toEqual({
    mode: 'fixed',
    visibleResources: resources,
  })
})

it('usa el menú plegable si las opciones del rol no caben aun sin recursos', () => {
  expect(chooseNavigationLayout(1280, 309, sidebarHeights)).toEqual({
    mode: 'collapsed',
    visibleResources: [],
  })
})

it('recupera los recursos en orden inverso al aumentar la altura', () => {
  const heights = [310, 420, 590, 760, 880]
  expect(heights.map(height => chooseNavigationLayout(1024, height, sidebarHeights).visibleResources.length)).toEqual([0, 1, 2, 3, 4])
})

it.each([
  ['closed', 'open', true, 'list', 'first'],
  ['list', 'calendar', true, 'calendar', 'back'],
  ['calendar', 'back', true, 'list', 'calendar'],
  ['clock', 'close', true, 'closed', 'trigger'],
  ['list', 'navigate', true, 'closed', 'heading'],
  ['links', 'fixed', true, 'closed', 'active'],
  ['links', 'fixed', false, 'closed', 'heading'],
  ['closed', 'collapsed', true, 'closed', 'trigger'],
  ['links', 'expired', true, 'closed', undefined],
] as const)('resuelve %s ante %s', (panel, event, hasTarget, nextPanel, focus) => {
  expect(resolveNavigationTransition(panel, event, hasTarget)).toEqual({ panel: nextPanel, focus })
})
