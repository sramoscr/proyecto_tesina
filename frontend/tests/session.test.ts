// Verifica la rotación, la persistencia mínima y el cierre local aunque falle la red.
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activity, api, currentSession, lastActivity, signIn, signOut } from '../src/auth/session'
import { LOCK_MS, WARNING_MS } from '../src/auth/policy'

const response = (data: unknown) => new Response(JSON.stringify(data), { headers: { 'Content-Type': 'application/json' } })
const fetch = vi.fn()
beforeEach(() => {
  vi.useFakeTimers()
  vi.setSystemTime(new Date('2026-11-25T13:00:00Z'))
  fetch.mockReset()
  vi.stubGlobal('fetch', fetch)
  Object.defineProperty(navigator, 'locks', { configurable: true, value: { request: (_name: string, run: () => Promise<string>) => run() } })
})
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

it('renueva una sola vez para solicitudes en paralelo', async () => {
  fetch.mockResolvedValueOnce(response({ access: 'access-1', refresh: 'refresh-1', must_change_password: false }))
    .mockResolvedValueOnce(response({ access: 'access-2', refresh: 'refresh-2' }))
    .mockImplementation(() => Promise.resolve(response({ role: 'doctor' })))
  await signIn('doctor', 'ficticia')
  vi.advanceTimersByTime(10 * 60_000)
  await Promise.all([api('auth/me/'), api('auth/me/')])
  expect(fetch.mock.calls.filter(([url]) => url.pathname.endsWith('/refresh/'))).toHaveLength(1)
  expect(currentSession()?.refresh).toBe('refresh-2')
  expect(JSON.stringify(localStorage)).not.toContain('access-2')
})
it('exige confirmación durante el aviso y limpia el estado si la red falla al cerrar', async () => {
  fetch.mockResolvedValueOnce(response({ access: 'a', refresh: 'r', must_change_password: false }))
    .mockRejectedValueOnce(new TypeError('offline'))
  await signIn('doctor', 'ficticia')
  const session = currentSession()!
  vi.advanceTimersByTime(WARNING_MS)
  activity()
  expect(lastActivity(session)).toBe(session.startedAt)
  activity(true)
  expect(lastActivity(session)).toBe(session.startedAt + WARNING_MS)
  vi.advanceTimersByTime(LOCK_MS)
  signOut()
  expect(currentSession()).toBeNull()
  expect(fetch.mock.calls.at(-1)?.[0].pathname).toContain('/auth/logout/')
})
