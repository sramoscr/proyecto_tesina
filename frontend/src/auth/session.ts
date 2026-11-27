// Coordina la sesión con Django. El token de acceso se conserva solo en memoria.
import { ApiError, json, raw } from '../api'
import { inactivity } from './policy'

const SESSION = 'villa-norte:session'
const ACTIVITY = 'villa-norte:activity'
const CLOSED = 'villa-norte:closed-session'
type Session = { id: string; refresh: string; mustChange: boolean; startedAt: number }
type Tokens = { access: string; refresh: string; must_change_password: boolean }
type Activity = { id: string; time: number }
let access: { id: string; token: string; until: number } | null = null
let pending: { id: string; renewal: Promise<string> } | null = null

function read<T>(key: string): T | null {
  try { return JSON.parse(localStorage.getItem(key) ?? 'null') as T | null } catch { return null }
}
function write(key: string, value: unknown) {
  localStorage.setItem(key, JSON.stringify(value))
  window.dispatchEvent(new Event('villa-session'))
}
export function onSessionChange(fn: () => void) {
  function notify() {
    if (access?.id !== currentSession()?.id) access = null
    fn()
  }
  window.addEventListener('villa-session', notify)
  window.addEventListener('storage', notify)
  return () => {
    window.removeEventListener('villa-session', notify)
    window.removeEventListener('storage', notify)
  }
}
export function currentSession(): Session | null {
  const value = read<Session>(SESSION)
  return value && typeof value.id === 'string' && typeof value.refresh === 'string' &&
    typeof value.mustChange === 'boolean' && Number.isFinite(value.startedAt) &&
    value.id !== read<string>(CLOSED) ? value : null
}
export function lastActivity(session: Session) {
  const value = read<Activity>(ACTIVITY)
  return value?.id === session.id && Number.isFinite(value.time) ? Math.max(session.startedAt, value.time) : session.startedAt
}
export function activity(confirmation = false) {
  const session = currentSession()
  if (!session) return
  const last = lastActivity(session)
  const { phase } = inactivity(last)
  if (phase === 'expired' || (phase === 'warning' && !confirmation)) return
  if (confirmation || Date.now() - last >= 500) write(ACTIVITY, { id: session.id, time: Date.now() })
}
function rememberAccess(session: Session, token: string) {
  // El servidor conserva la autoridad sobre la validez del JWT.
  access = { id: session.id, token, until: Date.now() + 9 * 60_000 }
}
export async function signIn(username: string, password: string) {
  const tokens: Tokens = await (await raw('auth/token/', json('POST', { username, password }))).json()
  const session = { id: crypto.randomUUID(), refresh: tokens.refresh, mustChange: tokens.must_change_password, startedAt: Date.now() }
  try {
    rememberAccess(session, tokens.access)
    write(SESSION, session)
  } catch {
    access = null
    void revoke(tokens.refresh)
    throw new Error('Habilita el almacenamiento del navegador para iniciar sesión.')
  }
}
async function revoke(refresh: string) {
  await raw('auth/logout/', { ...json('POST', { refresh }), keepalive: true }).catch(() => undefined)
}
export function signOut(expectedId?: string) {
  const session = currentSession()
  if (!session || (expectedId && expectedId !== session.id)) return
  access = null
  // La marca impide que una respuesta de renovación tardía reabra la sesión.
  localStorage.setItem(CLOSED, JSON.stringify(session.id))
  localStorage.removeItem(SESSION)
  localStorage.removeItem(ACTIVITY)
  window.dispatchEvent(new Event('villa-session'))
  void revoke(session.refresh)
}

async function rotate(expectedId: string, rejected?: string) {
  const run = async () => {
    const session = currentSession()
    if (!session || session.id !== expectedId || inactivity(lastActivity(session)).phase === 'expired') throw new ApiError(401, null)
    if (access?.id === session.id && access.until > Date.now() && access.token !== rejected) return access.token
    try {
      const tokens: Tokens = await (await raw('auth/refresh/', json('POST', { refresh: session.refresh }))).json()
      const latest = currentSession()
      if (latest?.id !== session.id || inactivity(lastActivity(latest)).phase === 'expired') {
        void revoke(tokens.refresh)
        throw new ApiError(401, null)
      }
      rememberAccess(latest, tokens.access)
      write(SESSION, { ...latest, refresh: tokens.refresh })
      if (currentSession()?.id !== session.id) {
        if (read<Session>(SESSION)?.id === session.id) localStorage.removeItem(SESSION)
        access = null
        void revoke(tokens.refresh)
        throw new ApiError(401, null)
      }
      return tokens.access
    } catch (error) {
      if (error instanceof ApiError && [400, 401].includes(error.status)) signOut(expectedId)
      throw error
    }
  }
  // Web Locks evita que dos pestañas gasten el mismo token de renovación.
  if (!navigator.locks) throw new Error('Abre la plataforma en un navegador compatible con sesiones entre pestañas.')
  return navigator.locks.request('villa-norte:jwt', run)
}
async function accessToken(rejected?: string) {
  const session = currentSession()
  if (!session) throw new ApiError(401, null)
  if (inactivity(lastActivity(session)).phase === 'expired') {
    signOut(session.id)
    throw new ApiError(401, null)
  }
  if (access?.id === session.id && access.until > Date.now() && access.token !== rejected) return access.token
  if (pending?.id === session.id) return pending.renewal
  const request = { id: session.id, renewal: rotate(session.id, rejected) }
  pending = request
  try { return await request.renewal } finally { if (pending === request) pending = null }
}

export async function authorized(path: string, options?: RequestInit) {
  const session = currentSession()
  const token = await accessToken()
  if (!session || currentSession()?.id !== session.id) throw new ApiError(401, null)
  try {
    const response = await raw(path, options, token)
    if (currentSession()?.id !== session.id) throw new ApiError(401, null)
    return response
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401 || currentSession()?.id !== session.id || options?.signal?.aborted) throw error
    const retry = await accessToken(token)
    const response = await raw(path, options, retry)
    if (currentSession()?.id !== session.id) throw new ApiError(401, null)
    return response
  }
}
export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await authorized(path, options)
  return response.status === 204 ? undefined as T : response.json()
}
export async function download(path: string, filename: string, accept = '*/*') {
  const response = await authorized(path, { headers: { Accept: accept } })
  const objectUrl = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = objectUrl
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}
