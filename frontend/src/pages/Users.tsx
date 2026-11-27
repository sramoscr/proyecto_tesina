// Administración de cuentas con alta por rol y confirmación de desactivación.
import { useState } from 'react'
import { json } from '../api'
import { api } from '../auth/session'
import { roles } from '../contracts'
import type { Profile, Role } from '../contracts'
import { Badge, Field, Heading, Metrics, Modal, Notice, Panel, Results, Search, Select, useAction, usePage, valuesOf } from '../ui'

const roleOptions: [string, string][] = Object.entries(roles)
const medical = new Set<Role>(['doctor', 'radiology', 'ultrasound'])

function UserForm({ close, onCreated }: { close: () => void; onCreated: (user: Profile) => void }) {
  const [role, setRole] = useState<Role>('admission')
  const action = useAction()
  return <Modal title="Crear usuario" onClose={close}>
    <form className="form-stack" onSubmit={event => {
      const data = valuesOf(event)
      void action.run(async () => { onCreated(await api<Profile>('users/', json('POST', data))) })
    }}>
      <div className="form-grid">
        <Field label="Usuario" name="username" required maxLength={150} />
        <Select label="Rol" name="role" options={roleOptions} value={role} onChange={value => setRole(value as Role)} />
        <Field label="Nombres" name="first_name" required maxLength={150} />
        <Field label="Apellidos" name="last_name" required maxLength={150} />
        <Field label="Fecha de nacimiento" name="birth_date" type="date" required />
        <Field label="Nacionalidad" name="nationality" required />
        <Field label="Nivel educativo" name="education" required />
        <Field label="Dirección" name="address" required />
        <Field label="Teléfono" name="phone" type="tel" required />
        <Field label="Correo electrónico" name="email" type="email" required />
        {medical.has(role) && <>
          <Field label="Especialidad" name="specialty" required />
          <Field label="CMP" name="cmp" inputMode="numeric" pattern="[0-9]{1,16}" required />
        </>}
        <Field label="Contraseña inicial" name="password" type="password" autoComplete="new-password" required maxLength={128} />
      </div>
      <Notice error={action.error} />
      <div className="actions"><button className="primary" disabled={action.busy}>Guardar usuario</button><button type="button" className="secondary" onClick={close}>Cancelar</button></div>
    </form>
  </Modal>
}

export default function Users({ profile }: { profile: Profile }) {
  const [revision, setRevision] = useState(0)
  const [selected, setSelected] = useState<Profile>()
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [create, setCreate] = useState(false)
  const [disable, setDisable] = useState(false)
  const action = useAction()
  const result = usePage<Profile>('users/', {}, revision)
  const records = result.data?.results ?? []
  const filtered = records.filter(row => (!filter || row.role === filter) &&
    [row.username, row.first_name, row.last_name].join(' ').toLocaleLowerCase().includes(search.toLocaleLowerCase()))
  const current = selected ?? filtered[0]
  return <>
    <Heading title="Administrar usuarios" description="Gestiona las cuentas del personal y sus permisos de acceso."
      action={<button className="primary" onClick={() => setCreate(true)}>Crear usuario</button>} />
    <Metrics values={[[ 'Cuentas del personal', result.data?.count ?? '—' ], ['Activas en la página', records.filter(r => r.is_active).length], ['Desactivadas en la página', records.filter(r => !r.is_active).length]]} />
    <Notice message={action.message} error={!disable ? action.error : undefined} />
    <div className="split">
      <Panel title="Cuentas del personal">
        <div className="filters"><Search label="Buscar en esta página por nombre o usuario" onSearch={value => { setSearch(value); setSelected(undefined) }} />
          <Select label="Rol" value={filter} onChange={value => { setFilter(value); setSelected(undefined) }} options={[[ '', 'Todos los roles' ], ...roleOptions]} /></div>
        <Results result={{ ...result, data: result.data && { ...result.data, results: filtered } }} columns={['Usuario', 'Nombre', 'Rol', 'Estado']}
          render={u => [u.username, u.first_name + ' ' + u.last_name, roles[u.role], <Badge tone={u.is_active ? 'positive' : 'neutral'}>{u.is_active ? 'Activa' : 'Desactivada'}</Badge>]}
          selected={current?.id} select={setSelected} />
      </Panel>
      <Panel title="Perfil de cuenta" className="detail-panel">{current ? <>
        <h3>{current.first_name} {current.last_name}</h3>
        <dl className="metadata"><dt>Usuario</dt><dd>{current.username}</dd><dt>Rol</dt><dd>{roles[current.role]}</dd>
          <dt>Correo</dt><dd>{current.email}</dd><dt>Contraseña inicial</dt><dd>{current.must_change_password ? 'Cambio pendiente' : 'Actualizada'}</dd></dl>
        {current.is_active && current.id !== profile.id && <button className="danger" onClick={() => { action.clear(); setDisable(true) }}>Desactivar cuenta</button>}
      </> : <p className="muted">Selecciona una cuenta.</p>}</Panel>
    </div>
    {create && <UserForm close={() => setCreate(false)} onCreated={user => { setCreate(false); setSelected(user); setRevision(v => v + 1) }} />}
    {disable && current && <Modal title="Desactivar cuenta" onClose={() => setDisable(false)}>
      <p>¿Desactivar la cuenta de {current.username}? Se conservará su autoría en los registros.</p>
      <Notice error={action.error} />
      <div className="actions"><button className="danger" disabled={action.busy} onClick={() => void action.run(async () => {
        await api('users/' + current.id + '/', { method: 'DELETE' })
        setSelected({ ...current, is_active: false }); setDisable(false); setRevision(v => v + 1)
      }, 'Cuenta desactivada.')}>Confirmar desactivación</button><button className="secondary" onClick={() => setDisable(false)}>Cancelar</button></div>
    </Modal>}
  </>
}

