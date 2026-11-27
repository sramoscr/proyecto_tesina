// Restaura el perfil antes de habilitar las rutas y aplica los plazos de inactividad.
import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Login } from './auth/Login'
import { activity, api, currentSession, lastActivity, onSessionChange, signOut } from './auth/session'
import { inactivity } from './auth/policy'
import { Modal, Notice, Panel } from './ui'
import { navigation, Shell } from './Shell'
import { roles } from './contracts'
import type { Profile } from './contracts'

const Users = lazy(() => import('./pages/Users'))
const Patients = lazy(() => import('./pages/Patients'))
const Encounters = lazy(() => import('./pages/Encounters'))
const Diagnosis = lazy(() => import('./pages/Diagnosis'))
const Exams = lazy(() => import('./pages/Exams'))
const Pharmacy = lazy(() => import('./pages/Pharmacy'))
const Reports = lazy(() => import('./pages/Reports'))

function useSessionClock() {
  const [, render] = useState(0)
  useEffect(() => {
    function check() {
      const session = currentSession()
      if (session && inactivity(lastActivity(session)).phase === 'expired') signOut(session.id)
      render(count => count + 1)
    }
    const mark = () => { if (!document.hidden) activity() }
    const events = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const
    events.forEach(event => window.addEventListener(event, mark, { passive: true }))
    const leave = onSessionChange(check)
    const timer = window.setInterval(check, 1000)
    document.addEventListener('visibilitychange', check)
    window.addEventListener('pageshow', check)
    check()
    return () => {
      events.forEach(event => window.removeEventListener(event, mark))
      leave()
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', check)
      window.removeEventListener('pageshow', check)
    }
  }, [])
  const session = currentSession()
  return { session, clock: session ? inactivity(lastActivity(session)) : null }
}

function RoleRoutes({ profile, blocked }: { profile: Profile; blocked: boolean }) {
  const role = profile.role
  return <Shell profile={profile} blocked={blocked}><Suspense fallback={<p role="status">Cargando vista…</p>}><Routes>
    {role === 'admin' && <Route path="/usuarios" element={<Users profile={profile} />} />}
    {(role === 'admission' || role === 'doctor') && <Route path="/pacientes" element={<Patients canEdit={role === 'admission'} />} />}
    {role === 'admission' && <Route path="/atenciones" element={<Encounters mode="admission" />} />}
    {role === 'triage' && <Route path="/triaje" element={<Encounters mode="triage" />} />}
    {role === 'doctor' && <>
      <Route path="/consulta" element={<Encounters mode="doctor" />} />
      <Route path="/diagnosticos" element={<Diagnosis />} />
    </>}
    {role === 'lab' && <Route path="/laboratorio" element={<Exams kind="lab" />} />}
    {role === 'radiology' && <Route path="/radiologia" element={<Exams kind="radiology" />} />}
    {role === 'ultrasound' && <Route path="/ecografia" element={<Exams kind="ultrasound" />} />}
    {role === 'pharmacy' && <Route path="/farmacia" element={<Pharmacy />} />}
    {role === 'reports' && <Route path="/reportes" element={<Reports />} />}
    <Route path="/perfil" element={<Panel title="Mi perfil"><p>{profile.first_name} {profile.last_name}</p>
      <p>{profile.username} · {roles[role]}</p><p>{profile.email}</p></Panel>} />
    <Route path="/" element={<Navigate to={'/' + navigation[role][0][0]} replace />} />
    <Route path="*" element={<Panel title="Vista no disponible"><p>Esta ruta no existe o tu rol no tiene acceso.</p>
      <a href={'/' + navigation[role][0][0]}>Volver a mi área</a></Panel>} />
  </Routes></Suspense></Shell>
}

function ProtectedSession({ blocked }: { blocked: boolean }) {
  const [profile, setProfile] = useState<Profile>()
  const [error, setError] = useState<unknown>()
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    if (blocked || profile) return
    let live = true
    const controller = new AbortController()
    api<Profile>('auth/me/', { signal: controller.signal }).then(value => {
      if (live) setProfile(value)
    }, failure => { if (live) setError(failure) })
    return () => { live = false; controller.abort() }
  }, [blocked, retry, profile])
  if (!profile) return blocked ? null : <main className="session-state">
    {error ? <><Notice error={error} /><button className="primary" onClick={() => { setError(null); setRetry(v => v + 1) }}>Reintentar</button>
      <button className="secondary" onClick={() => signOut()}>Cerrar sesión</button></> : <p role="status">Restaurando sesión…</p>}
  </main>
  return <div className={blocked ? 'protected-hidden' : ''} aria-hidden={blocked || undefined}><RoleRoutes profile={profile} blocked={blocked} /></div>
}

export default function App() {
  const { session, clock } = useSessionClock()
  if (!session || clock?.phase === 'expired') return <Login />
  const warning = clock?.phase === 'warning'
  return <BrowserRouter>
    {session.mustChange ? <div className={warning ? 'protected-hidden' : ''}><Login key={session.id} change /></div>
      : <ProtectedSession key={session.id} blocked={warning} />}
    {warning && <Modal title="¿Estás ahí?">
      <p>Por inactividad, tu sesión se cerrará en <strong>{Math.floor(clock.seconds / 60)}:{String(clock.seconds % 60).padStart(2, '0')}</strong>.</p>
      <div className="actions"><button className="primary" onClick={() => activity(true)}>Continuar sesión</button>
        <button className="secondary" onClick={() => signOut()}>Cerrar sesión</button></div>
    </Modal>}
  </BrowserRouter>
}
