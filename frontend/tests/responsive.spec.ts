// Comprueba medidas reales y conserva los flujos existentes al cambiar de tamaño.
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

async function login(page: Page, role: string) {
  await page.goto('/')
  await page.getByLabel('Usuario', { exact: true }).fill(role)
  await page.getByLabel('Contraseña', { exact: true }).fill('Suelo-Lima-QApruebas-43!')
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.locator('.workspace')).toBeVisible({ timeout: 15_000 })
}

test('elige el menú por ancho y altura y mantiene fija la barra', async ({ page }) => {
  await login(page, 'admin')
  const workspace = page.locator('.workspace')
  for (const [width, height, mode] of [
    [320, 568, 'collapsed'], [568, 320, 'collapsed'], [768, 1024, 'collapsed'],
    [1023, 900, 'collapsed'], [1024, 768, 'fixed'], [1280, 720, 'fixed'],
    [1280, 130, 'collapsed'], [1280, 1000, 'fixed'],
  ] as const) {
    await page.setViewportSize({ width, height })
    await expect(workspace).toHaveAttribute('data-layout', mode)
  }
  await expect(page.locator('.sidebar-position').getByAltText('Ponle Punche Perú')).toBeVisible()
  await page.setViewportSize({ width: 1280, height: 540 })
  const sidebar = page.locator('.sidebar-position')
  await expect(sidebar.getByAltText('Ponle Punche Perú')).toHaveCount(0)
  await expect(sidebar.getByRole('link', { name: 'Mi perfil' })).toBeVisible()
  await expect(page.getByRole('row').last()).toBeVisible()
  await page.evaluate(() => window.scrollTo(0, 260))
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(0)
  await expect.poll(async () => Math.round((await sidebar.boundingBox())?.y ?? -1)).toBe(0)
  await page.setViewportSize({ width: 320, height: 568 })
  const table = page.getByRole('region', { name: /Tabla/ }).first()
  await table.focus()
  await page.keyboard.press('ArrowRight')
  await expect.poll(() => table.evaluate(element => element.scrollLeft)).toBeGreaterThan(0)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await table.evaluate(element => { element.scrollLeft = element.scrollWidth })
  await expect(page.getByRole('columnheader', { name: 'Estado' })).toBeInViewport()

  // La tabla actual no tiene un menú de fila. Se añade un control ficticio para verificar el recorte.
  await table.evaluate(region => {
    const cell = region.querySelector('tbody tr:last-child td:last-child')!
    const button = document.createElement('button')
    button.textContent = 'Abrir opciones de prueba'
    const popup = document.createElement('dialog')
    popup.setAttribute('aria-label', 'Opciones de la fila')
    const close = document.createElement('button')
    close.textContent = 'Cerrar opciones'
    close.onclick = () => popup.close()
    popup.append(close)
    button.onclick = () => popup.showModal()
    cell.append(button, popup)
  })
  await page.getByRole('button', { name: 'Abrir opciones de prueba' }).click()
  await expect(page.getByRole('dialog', { name: 'Opciones de la fila' }).getByRole('button')).toBeInViewport()
  await page.getByRole('button', { name: 'Cerrar opciones' }).click()
})

test('mantiene el foco y los valores al alternar disposiciones y prioriza el cierre de sesión', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admission')
  const trigger = page.getByRole('button', { name: 'Abrir menú' })
  await trigger.click()
  const menu = page.getByRole('dialog', { name: 'Menú de navegación' })
  await expect(menu.getByRole('link', { name: 'Pacientes' })).toBeFocused()
  await menu.getByRole('button', { name: 'Enlaces institucionales' }).click()
  await expect(page.getByRole('button', { name: 'Volver al menú' })).toBeFocused()
  await expect(page.getByRole('link', { name: 'DIRIS Lima Norte' })).toBeVisible()
  await page.getByRole('button', { name: 'Volver al menú' }).click()
  await expect(menu.getByRole('button', { name: 'Enlaces institucionales' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(trigger).toBeFocused()
  await trigger.click()
  await menu.getByRole('link', { name: 'Atenciones' }).click()
  await expect(page.getByRole('heading', { name: 'Atenciones de admisión' })).toBeFocused()
  await trigger.click()
  await menu.getByRole('link', { name: 'Pacientes' }).click()
  await expect(page.getByRole('heading', { name: 'Pacientes y admisión' })).toBeFocused()
  await trigger.click()
  await menu.getByRole('button', { name: 'Calendario' }).click()
  await page.setViewportSize({ width: 1280, height: 720 })
  await expect(page.getByRole('navigation', { name: 'Menú principal' }).getByRole('link', { name: 'Pacientes' })).toBeFocused()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(trigger).toBeFocused()

  await page.getByRole('button', { name: 'Registrar paciente' }).click()
  const form = page.getByRole('dialog', { name: 'Registrar paciente' })
  await form.getByLabel('Nombres').fill('Prueba adaptable')
  await form.getByRole('button', { name: 'Revisar duplicados' }).click()
  const error = form.getByRole('alert')
  await expect(error).toBeVisible()
  const message = await error.textContent()
  await page.setViewportSize({ width: 320, height: 320 })
  await expect(form.getByLabel('Nombres')).toHaveValue('Prueba adaptable')
  await expect(error).toHaveText(message ?? '')
  await expect(form.getByRole('button', { name: 'Cancelar' })).toBeVisible()
  await form.getByRole('button', { name: 'Cancelar' }).click()

  await page.clock.install()
  await trigger.click()
  await menu.getByRole('button', { name: 'Hora de Lima' }).click()
  await page.clock.fastForward(20 * 60_000 + 1000)
  const warning = page.getByRole('dialog', { name: '¿Estás ahí?' })
  await expect(warning.getByRole('button', { name: 'Continuar sesión' })).toBeFocused()
  await warning.getByRole('button', { name: 'Continuar sesión' }).click()
  await expect(page.getByRole('button', { name: 'Volver al menú' })).toBeFocused()
  await page.clock.fastForward(22 * 60_000 + 1000)
  await page.setViewportSize({ width: 1280, height: 720 })
  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  await expect(page.locator('.workspace')).toHaveCount(0)
})

test('RF-9 enfoca el encabezado al continuar si el aviso coincidió con el cambio a barra fija', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admission')
  const heading = page.getByRole('heading', { name: 'Pacientes y admisión' })
  await expect(heading).toBeVisible()
  await page.clock.install()
  await page.getByRole('button', { name: 'Abrir menú' }).click()
  await page.getByRole('button', { name: 'Hora de Lima' }).click()
  await expect(page.getByRole('button', { name: 'Volver al menú' })).toBeFocused()

  await page.clock.fastForward(20 * 60_000 + 1000)
  const warning = page.getByRole('dialog', { name: '¿Estás ahí?' })
  const resume = warning.getByRole('button', { name: 'Continuar sesión' })
  await expect(resume).toBeFocused()
  await page.setViewportSize({ width: 1280, height: 720 })
  await expect(page.locator('.workspace')).toHaveAttribute('data-layout', 'fixed')
  await expect(resume).toBeFocused()

  await page.keyboard.press('Enter')
  await expect(warning).toBeHidden()
  await expect(page).toHaveURL(/\/pacientes$/)
  await expect(heading).toBeFocused()
})

// Provoca un error de validación sin guardar un paciente.
async function openPatientFormWithError(page: Page) {
  await page.getByRole('button', { name: 'Registrar paciente' }).click()
  const form = page.getByRole('dialog', { name: 'Registrar paciente' })
  const name = form.getByLabel('Nombres', { exact: true })
  await name.fill('Borrador de prueba')
  await form.getByRole('button', { name: 'Revisar duplicados' }).click()
  const error = form.getByRole('alert')
  await expect(error).toBeVisible()
  await name.focus()
  await expect(name).toBeFocused()
  return { form, name, error }
}

test('RF-9 conserva el foco, el valor y el error del formulario al continuar la sesión', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admission')
  await page.clock.install()
  const { name, error } = await openPatientFormWithError(page)
  const message = await error.innerText()

  await page.clock.fastForward(20 * 60_000 + 1000)
  const warning = page.getByRole('dialog', { name: '¿Estás ahí?' })
  const resume = warning.getByRole('button', { name: 'Continuar sesión' })
  await expect(resume).toBeFocused()
  await resume.click()

  await expect(warning).toBeHidden()
  await expect(name).toBeFocused()
  await expect(name).toHaveValue('Borrador de prueba')
  await expect(error).toBeVisible()
  await expect(error).toHaveText(message)
})

test('RF-9 descarta el formulario al vencer la sesión durante el cambio de tamaño', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, 'admission')
  await page.clock.install()
  const { form } = await openPatientFormWithError(page)

  await page.clock.fastForward(20 * 60_000 + 1000)
  const warning = page.getByRole('dialog', { name: '¿Estás ahí?' })
  await expect(warning.getByRole('button', { name: 'Continuar sesión' })).toBeFocused()
  await page.setViewportSize({ width: 1280, height: 720 })
  await page.clock.fastForward(2 * 60_000)

  await expect(page.getByRole('heading', { name: 'Iniciar sesión' })).toBeVisible()
  await expect(page.locator('.workspace')).toHaveCount(0)
  await expect(form).toHaveCount(0)
  await login(page, 'admission')
  await page.getByRole('button', { name: 'Registrar paciente' }).click()
  await expect(form.getByLabel('Nombres', { exact: true })).toHaveValue('')
  await expect(form.getByRole('alert')).toHaveCount(0)
})

test('revisa el recorrido táctil en un celular emulado', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 } })
  try {
    const page = await context.newPage()
    await login(page, 'admin')
    const trigger = page.getByRole('button', { name: 'Abrir menú' })
    await trigger.tap()
    await page.getByRole('button', { name: 'Hora de Lima' }).tap()
    await expect(page.getByRole('dialog', { name: 'Hora de Lima' })).toBeVisible()
    await page.getByRole('button', { name: 'Cerrar menú' }).tap()
    const table = page.getByRole('region', { name: /Tabla/ }).first()
    await table.scrollIntoViewIfNeeded()
    const bounds = (await table.boundingBox())!
    // Envía el deslizamiento al navegador con eventos táctiles reales de la emulación.
    const device = await context.newCDPSession(page)
    const y = bounds.y + 25
    await device.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: bounds.x + 275, y }] })
    for (const x of [240, 190, 140, 90, 50]) {
      await device.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: bounds.x + x, y }] })
    }
    await device.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
    await expect.poll(() => table.evaluate(region => region.scrollLeft)).toBeGreaterThan(0)
    await page.getByRole('button', { name: 'Crear usuario' }).tap()
    const form = page.getByRole('dialog', { name: 'Crear usuario' })
    await form.getByLabel('Usuario', { exact: true }).fill('prueba_responsive')
    await page.setViewportSize({ width: 568, height: 320 })
    await expect(form.getByLabel('Usuario', { exact: true })).toHaveValue('prueba_responsive')
    await form.getByRole('button', { name: 'Cancelar' }).tap()
    await expect(form).toBeHidden()
  } finally {
    await context.close()
  }
})
