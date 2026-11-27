// Recorridos de navegador con cuentas de prueba y la API real de Django.
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

const demoPassword = 'Suelo-Lima-QApruebas-43!'
async function login(page: Page, user: string, password = demoPassword) {
  await page.goto('/')
  await page.getByLabel('Usuario', { exact: true }).fill(user)
  await page.getByLabel('Contraseña', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Ingresar' }).click()
}
async function logout(page: Page) {
  const trigger = page.getByRole('button', { name: 'Abrir menú' })
  if (await trigger.isVisible() && await trigger.getAttribute('aria-expanded') === 'false') await trigger.click()
  const revoked = page.waitForResponse(response => response.url().endsWith('/auth/logout/'))
  await page.getByRole('button', { name: 'Cerrar sesión', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  expect((await revoked).ok()).toBe(true)
}

test('cada rol abre su vista y respeta el acceso de otras áreas', async ({ page }, info) => {
  const roles = [
    ['admin', 'Administrar usuarios'], ['admission', 'Pacientes y admisión'], ['triage', 'Cola de triaje'],
    ['doctor', 'Consulta médica'], ['lab', 'Órdenes de laboratorio'], ['radiology', 'Órdenes de radiología'],
    ['ultrasound', 'Órdenes de ecografía'], ['pharmacy', 'Dispensación de medicamentos'], ['reports', 'Reporte de atenciones'],
  ]
  await page.goto('/')
  await page.screenshot({ path: info.outputPath('login.png'), fullPage: true })
  for (const [user, heading] of roles) {
    await login(page, user)
    await expect(page.getByRole('heading', { name: heading, exact: true })).toBeVisible()
    await expect(page.getByRole('link', { name: 'DIRIS Lima Norte' })).toHaveAttribute('href', 'https://www.gob.pe/dirislimanorte')
    if (user === 'admin') {
      await expect(page.getByRole('cell', { name: 'Administrador de usuarios', exact: true })).toBeVisible()
    }
    await expect(page.getByText('Cargando…', { exact: true }).first()).toBeHidden()
    await page.screenshot({ path: info.outputPath(user + '.png'), fullPage: true })
    if (user === 'doctor') {
      await page.goto('/usuarios')
      await expect(page.getByRole('heading', { name: 'Vista no disponible' })).toBeVisible()
    }
    const desktopLinks = await page.getByRole('navigation', { name: 'Menú principal' }).getByRole('link').allTextContents()
    await page.setViewportSize({ width: 390, height: 844 })
    await page.getByRole('button', { name: 'Abrir menú' }).click()
    const menu = page.getByRole('dialog', { name: 'Menú de navegación' })
    await expect(menu.getByRole('link')).toHaveText(desktopLinks)
    await logout(page)
    await page.setViewportSize({ width: 1280, height: 720 })
  }
})

test('cambio obligatorio de contraseña antes de ingresar al área', async ({ page }) => {
  await login(page, 'cambio_obligatorio')
  await expect(page.getByRole('heading', { name: 'Cambiar contraseña' })).toBeVisible()
  const nueva = 'QA-Cambio-53-Peru!'
  await page.getByLabel('Contraseña actual').fill(demoPassword)
  await page.getByLabel('Contraseña nueva', { exact: true }).fill(nueva)
  await page.getByLabel('Confirmar contraseña nueva').fill(nueva)
  await page.getByRole('button', { name: 'Cambiar contraseña' }).click()
  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  await login(page, 'cambio_obligatorio', nueva)
  await expect(page.getByRole('heading', { name: 'Pacientes y admisión' })).toBeVisible()
})

test('mantiene la sesión al recargar y coordina la renovación y el cierre entre pestañas', async ({ page, context }) => {
  await login(page, 'admission')
  await expect(page.getByRole('heading', { name: 'Pacientes y admisión' })).toBeVisible()
  const expected = page.getByRole('heading', { name: 'Pacientes y admisión' })
  const second = await context.newPage()
  const used = new Set<string>()
  const repeats: boolean[] = []
  context.on('request', request => {
    if (!request.url().endsWith('/auth/refresh/')) return
    const token = String(request.postDataJSON().refresh)
    repeats.push(used.has(token))
    used.add(token)
  })
  await Promise.all([page.reload(), second.goto('/')])
  await expect(expected).toBeVisible()
  await expect(second.getByRole('heading', { name: 'Pacientes y admisión' })).toBeVisible()
  expect(repeats).toEqual([false, false])

  // Playwright comparte un solo reloj entre todas las páginas del contexto.
  await page.clock.install()
  await page.clock.fastForward(10 * 60_000)
  await second.getByRole('link', { name: 'Mi perfil' }).click()
  await page.clock.fastForward(19 * 60_000)
  await expect(page.getByRole('dialog', { name: '¿Estás ahí?' })).toBeHidden()
  await expect(expected).toBeVisible()
  await page.clock.fastForward(61_000)
  const warning = page.getByRole('dialog', { name: '¿Estás ahí?' })
  await expect(warning).toBeVisible()
  await warning.getByRole('button', { name: 'Continuar sesión' }).click()
  await expect(warning).toBeHidden()
  await page.clock.fastForward(22 * 60_000)
  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  await expect(second.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
})

test('admisión registra, triaje mide y medicina firma una atención con CIE-10', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admission')
  await page.getByRole('button', { name: 'Registrar paciente' }).click()
  const form = page.getByRole('dialog', { name: 'Registrar paciente' })
  await form.getByLabel('Nombres').fill('Rosa QA')
  await form.getByLabel('Apellidos').fill('Paredes Prueba')
  await form.getByLabel('Fecha de nacimiento').fill('1993-04-03')
  await form.getByLabel('Sexo').selectOption('female')
  await form.getByLabel('Nacionalidad').fill('Peruana')
  await form.getByLabel('Dirección').fill('Av. Ficticia 200')
  await form.getByRole('button', { name: 'Revisar duplicados' }).click()
  await expect(form.getByRole('status')).toHaveText('No se encontraron coincidencias.')
  await form.getByRole('button', { name: 'Guardar paciente' }).click()
  await expect(form).toBeHidden()
  await page.getByRole('button', { name: 'Abrir atención' }).click()
  await page.getByRole('button', { name: 'Confirmar atención' }).click()
  await expect(page.getByText('Atención abierta y enviada a triaje.')).toBeVisible()
  await logout(page)

  await login(page, 'triage')
  await page.getByRole('button', { name: 'Rosa QA Paredes Prueba' }).click()
  for (const [label, value] of [['Presión sistólica', '120'], ['Presión diastólica', '78'], ['Frecuencia cardiaca', '71'],
    ['Frecuencia respiratoria', '16'], ['Temperatura', '36.6'], ['Saturación de oxígeno', '98'], ['Peso', '62.5'], ['Talla', '163']]) {
    await page.getByLabel(label).fill(value)
  }
  await page.getByRole('button', { name: 'Guardar triaje' }).click()
  await expect(page.getByText('Triaje guardado. La atención pasó a consulta.')).toBeVisible()
  await logout(page)

  await login(page, 'doctor')
  await page.getByRole('button', { name: 'Rosa QA Paredes Prueba' }).click()
  await page.getByRole('button', { name: 'Abrir consulta' }).click()
  await page.getByLabel('Anamnesis').fill('Consulta ficticia para prueba de integración.')
  await page.getByRole('button', { name: 'Buscar diagnóstico CIE-10' }).click()
  await page.getByRole('button', { name: 'Añadir J00' }).click()
  await page.getByRole('button', { name: 'Usar diagnósticos' }).click()
  await page.getByRole('button', { name: 'Añadir medicamento' }).click()
  await page.getByLabel('Medicamento', { exact: true }).fill('Medicamento de demostración')
  await page.getByLabel('Indicaciones', { exact: true }).fill('Indicación ficticia.')
  await page.getByRole('button', { name: 'Guardar borrador' }).click()
  await expect(page.getByText('Borrador guardado.')).toBeVisible()
  await page.getByLabel('Examen solicitado').fill('Hemograma ficticio')
  await page.getByRole('button', { name: 'Solicitar examen' }).click()
  await expect(page.getByText('Examen solicitado.')).toBeVisible()
  await logout(page)

  await login(page, 'lab')
  await expect(page.getByRole('heading', { name: 'Hemograma ficticio' })).toBeVisible()
  await page.getByLabel('Archivos del resultado').setInputFiles({
    name: 'resultado-ficticio.png', mimeType: 'image/png', buffer: Buffer.from(
      'iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGMMrEhjwAaYsIoOWgkA8U0BP6mHEBgAAAAASUVORK5CYII=', 'base64',
    ),
  })
  await page.getByLabel('Confirmar firma de prueba').check()
  await page.getByRole('button', { name: 'Registrar resultado' }).click()
  await expect(page.getByText('Resultado registrado.')).toBeVisible()
  await logout(page)

  await login(page, 'doctor')
  await page.getByRole('button', { name: 'Rosa QA Paredes Prueba' }).click()
  await page.getByRole('button', { name: 'Abrir consulta' }).click()
  await page.getByRole('button', { name: 'Firmar nota' }).click()
  await page.getByRole('button', { name: 'Confirmar firma', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Versión 1' })).toBeVisible()
  const fhir = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Exportar FHIR' }).click()
  expect((await fhir).suggestedFilename()).toMatch(/\.json$/)
  await logout(page)

  await login(page, 'pharmacy')
  await page.getByRole('button', { name: 'Rosa QA Paredes Prueba' }).click()
  await page.getByLabel('Cantidad a entregar · Medicamento de demostración').fill('1')
  await page.getByLabel('Confirmar firma de prueba').check()
  await page.getByRole('button', { name: 'Registrar entrega' }).click()
  await expect(page.getByText('Entrega registrada.')).toBeVisible()
  const pdf = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Descargar PDF' }).click()
  expect((await pdf).suggestedFilename()).toBe('entrega.pdf')
  await logout(page)

  await login(page, 'reports')
  await expect(page.getByRole('cell', { name: 'J00' })).toBeVisible()
})
