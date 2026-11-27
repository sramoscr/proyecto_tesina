// Acceso y cambio de contraseña. Los campos conservan el texto literal.
import { useState } from 'react'
import { api, signIn, signOut } from './session'
import { validUsername } from './policy'
import { ApiError, json } from '../api'
import { Field, Modal, Notice, useAction, valuesOf } from '../ui'
import minsa from '../assets/minsa.png'
import punche from '../assets/ponle-punche.jpg'

const registration = 'Para solicitar credenciales, ponerse en contacto con el departamento de sistemas. Muchas gracias. Jefatura - Centro de Salud Villa del Norte'

export function Login({ change = false }: { change?: boolean }) {
  const [visible, setVisible] = useState(false)
  const [register, setRegister] = useState(false)
  const action = useAction()
  return <main className="login">
    <aside className="login-brand">
      <div className="brand-top"><strong className="mark" aria-hidden="true">+</strong><img className="punche-login" src={punche} alt="Ponle Punche Perú" /></div>
      <div className="brand-title"><p>Centro de Salud<br />Villa del Norte</p><span />
        <small>Sistema de historias clínicas electrónicas</small></div>
      <img className="minsa" src={minsa} alt="Ministerio de Salud del Perú" />
      <p className="demo">Entorno de demostración. Usa datos ficticios.</p>
    </aside>
    <div className="login-main">
      <section className="login-panel" aria-labelledby="login-title">
        <h1 id="login-title">{change ? 'Cambiar contraseña' : 'Iniciar sesión'}</h1>
        <p className="muted">{change ? 'Actualiza tu contraseña inicial para acceder a la plataforma.' : 'Accede con tu cuenta de personal de salud.'}</p>
        <form className="form-stack" onSubmit={event => {
          const data = valuesOf(event)
          void action.run(async () => {
            if (change) {
              if (data.new_password !== data.confirmation) throw new Error('Las contraseñas nuevas deben coincidir.')
              await api('auth/password/', json('POST', { current_password: data.password, new_password: data.new_password }))
              signOut()
              return
            }
            if (!validUsername(data.username)) throw new Error('Usa letras, números o los símbolos @ . + - _ para el usuario.')
            try { await signIn(data.username, data.password) } catch (error) {
              if (error instanceof ApiError && error.status === 401) throw new Error('Usuario o contraseña incorrectos.')
              throw error
            }
          })
        }}>
          {!change && <Field name="username" label="Usuario" placeholder="Escribe tu usuario" autoComplete="username" required maxLength={150} />}
          <div className="password">
            <Field name="password" label={change ? 'Contraseña actual' : 'Contraseña'} placeholder="Escribe tu contraseña"
              type={visible ? 'text' : 'password'} autoComplete="current-password" maxLength={128} required />
            <button type="button" className="show-password" aria-pressed={visible}
              onClick={() => setVisible(!visible)}>{visible ? 'Ocultar' : 'Mostrar'}</button>
          </div>
          {change && <>
            <Field name="new_password" label="Contraseña nueva" type="password" autoComplete="new-password" maxLength={128} required />
            <Field name="confirmation" label="Confirmar contraseña nueva" type="password" autoComplete="new-password" maxLength={128} required />
          </>}
          <Notice error={action.error} />
          <button className="primary" disabled={action.busy}>{change ? 'Cambiar contraseña' : 'Ingresar'}</button>
          {change
            ? <button type="button" className="secondary" onClick={() => signOut()}>Cerrar sesión</button>
            : <button type="button" className="primary" onClick={() => setRegister(true)}>Registrarse</button>}
        </form>
      </section>
    </div>
    {register && <Modal title="Solicitar credenciales" onClose={() => setRegister(false)}>
      <p>{registration}</p><button className="primary" onClick={() => setRegister(false)}>Cerrar</button>
    </Modal>}
  </main>
}
