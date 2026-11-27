// Comprueba el diálogo institucional y el envío de credenciales como texto literal.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { Login } from '../src/auth/Login'

afterEach(() => vi.unstubAllGlobals())

it('muestra el mensaje de Jefatura en un diálogo accesible', () => {
  render(<Login />)
  fireEvent.click(screen.getByRole('button', { name: 'Registrarse' }))
  expect(screen.getByRole('dialog')).toHaveTextContent('Para solicitar credenciales, ponerse en contacto con el departamento de sistemas. Muchas gracias. Jefatura - Centro de Salud Villa del Norte')
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})
it('rechaza un usuario con HTML sin contactar a la API', async () => {
  const fetch = vi.fn()
  vi.stubGlobal('fetch', fetch)
  render(<Login />)
  fireEvent.change(screen.getByLabelText('Usuario'), { target: { value: '<script>test</script>' } })
  fireEvent.change(screen.getByLabelText('Contraseña'), { target: { value: 'abc123' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Usa letras')
  expect(fetch).not.toHaveBeenCalled()
})
it('envía la contraseña intacta en JSON y muestra el error de red', async () => {
  const fetch = vi.fn().mockRejectedValue(new TypeError('offline'))
  vi.stubGlobal('fetch', fetch)
  render(<Login />)
  fireEvent.change(screen.getByLabelText('Usuario'), { target: { value: 'doctor' } })
  fireEvent.change(screen.getByLabelText('Contraseña'), { target: { value: ' <b>; & prueba! ' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ingresar' }))
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(1))
  const [, options] = fetch.mock.calls[0]
  expect(JSON.parse(options.body)).toEqual({ username: 'doctor', password: ' <b>; & prueba! ' })
  expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar')
})
