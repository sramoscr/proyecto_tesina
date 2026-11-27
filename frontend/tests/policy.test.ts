// Comprueba los límites exactos del aviso y el cierre por inactividad.
import { expect, it } from 'vitest'
import { inactivity, LOCK_MS, validUsername, WARNING_MS } from '../src/auth/policy'

it('mantiene la sesión hasta 20 minutos y la cierra a los 22 sin confirmación', () => {
  const start = 42_000
  expect(inactivity(start, start + WARNING_MS - 1).phase).toBe('active')
  expect(inactivity(start, start + WARNING_MS)).toEqual({ phase: 'warning', seconds: 120 })
  expect(inactivity(start, start + LOCK_MS - 1)).toEqual({ phase: 'warning', seconds: 1 })
  expect(inactivity(start, start + LOCK_MS)).toEqual({ phase: 'expired', seconds: 0 })
})

it('admite nombres de usuario válidos y rechaza etiquetas y metacaracteres ajenos al formato', () => {
  expect(validUsername('médico.turno+1')).toBe(true)
  expect(validUsername('<script>')).toBe(false)
  expect(validUsername('admin; whoami')).toBe(false)
  expect(validUsername('usuario con espacios')).toBe(false)
})
