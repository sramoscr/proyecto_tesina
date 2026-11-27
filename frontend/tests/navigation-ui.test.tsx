// Comprueba los nombres accesibles, los permisos y el retorno del foco.
import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, it, vi } from 'vitest'
import { WorkspaceNavigation } from '../src/navigation/WorkspaceNavigation'
import { Field, Modal } from '../src/ui'

it.each(['Calendario', 'Hora de Lima', 'Enlaces institucionales'])('abre %s y devuelve el foco', label => {
  render(<MemoryRouter><WorkspaceNavigation menu={[[ 'pacientes', 'Pacientes' ]]} mode="collapsed"
    visible={[]} suspended={false} now={new Date()} onSignOut={vi.fn()} onNavigate={vi.fn()}>
    {button => <header>{button}</header>}
  </WorkspaceNavigation></MemoryRouter>)
  const trigger = screen.getByRole('button', { name: 'Abrir menú' })
  expect(trigger).toHaveAttribute('aria-expanded', 'false')
  fireEvent.click(trigger)
  const menu = screen.getByRole('dialog')
  expect(within(menu).getByRole('link', { name: 'Pacientes' })).toHaveFocus()
  expect(within(menu).queryByRole('link', { name: 'Usuarios' })).toBeNull()
  fireEvent.click(within(menu).getByRole('button', { name: label }))
  expect(within(menu).getByRole('button', { name: 'Volver al menú' })).toHaveFocus()
  expect(within(menu).queryByRole('link', { name: 'Pacientes' })).toBeNull()
  fireEvent.click(within(menu).getByRole('button', { name: 'Volver al menú' }))
  expect(within(menu).getByRole('button', { name: label })).toHaveFocus()
  fireEvent.click(within(menu).getByRole('button', { name: 'Cerrar menú' }))
  expect(trigger).toHaveFocus()
})
it('expone el mensaje de error asociado al campo en un diálogo', () => {
  render(<Modal title="Editar ficha"><Field label="Nombre" aria-invalid aria-describedby="name-error" />
    <p id="name-error">Escribe un nombre.</p></Modal>)
  expect(within(screen.getByRole('dialog')).getByRole('textbox')).toHaveAccessibleDescription('Escribe un nombre.')
})
