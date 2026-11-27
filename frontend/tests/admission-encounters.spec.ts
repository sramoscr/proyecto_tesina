// Recorre las operaciones de Admisión sobre Django y PostgreSQL de prueba.
import { expect, test } from '@playwright/test'
import type { Page } from '@playwright/test'

async function login(page: Page, role: 'admission' | 'triage') {
  await page.goto('/')
  await page.getByLabel('Usuario', { exact: true }).fill(role)
  await page.getByLabel('Contraseña', { exact: true }).fill('Suelo-Lima-QApruebas-43!')
  await page.getByRole('button', { name: 'Ingresar' }).click()
  await expect(page.getByRole('heading', { name: role === 'admission' ? 'Pacientes y admisión' : 'Cola de triaje' })).toBeVisible({ timeout: 15000 })
}

async function selectPatient(page: Page, name: string) {
  await page.getByRole('button', { name: `${name} Prueba 002`, exact: true }).click()
}

async function openVisit(page: Page) {
  await page.getByRole('button', { name: 'Abrir atención', exact: true }).click()
  await page.getByRole('button', { name: 'Confirmar atención' }).click()
}

async function closeOld(page: Page) {
  await page.getByRole('button', { name: 'Cerrar por antigüedad' }).click()
  const dialog = page.getByRole('dialog', { name: 'Cerrar por antigüedad' })
  await expect(dialog.getByText('Atención abierta por mucho tiempo')).toBeVisible()
  await dialog.getByRole('button', { name: 'Confirmar cierre' }).click()
}

async function fillTriage(page: Page) {
  for (const [label, value] of [['Presión sistólica', '120'], ['Presión diastólica', '78'], ['Frecuencia cardiaca', '71'],
    ['Frecuencia respiratoria', '16'], ['Temperatura', '36.6'], ['Saturación de oxígeno', '98'], ['Peso', '62.5'], ['Talla', '163']]) {
    await page.getByLabel(label).fill(value)
  }
}

test('bloquea la apertura, cierra la atención antigua y permite una visita distinta', async ({ page }) => {
  await login(page, 'admission')
  await selectPatient(page, 'Cierre')
  await expect(page.getByText('La apertura está bloqueada por las atenciones abiertas de esta historia.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Abrir atención', exact: true })).toBeDisabled()
  await page.setViewportSize({ width: 390, height: 844 })
  // Abrir usando el teclado comprueba el acceso a la acción dentro de la tabla.
  const opener = page.getByRole('button', { name: 'Cerrar por antigüedad' })
  await opener.focus()
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Cerrar por antigüedad' })
  await expect(dialog.getByText('Atención abierta por mucho tiempo')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(opener).toBeFocused()
  await closeOld(page)
  await expect(page.getByRole('button', { name: 'Actualizar atenciones' })).toBeFocused()
  const history = page.getByRole('region', { name: 'Historial administrativo' })
  await expect(history.getByText('Cerrada por antigüedad')).toBeVisible()
  await expect(page.getByText('No hay atenciones abiertas.')).toBeVisible()
  await page.getByRole('button', { name: 'Abrir atención', exact: true }).click()
  let submissions = 0
  page.on('request', request => {
    if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/encounters/') submissions++
  })
  await page.getByRole('button', { name: 'Confirmar atención' }).dblclick()
  await expect(page.getByText('Atención abierta y enviada a triaje.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Atenciones abiertas' }).getByRole('row')).toHaveCount(2)
  expect(submissions).toBe(1)
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})

test('anula únicamente el duplicado y conserva la referencia de la visita', async ({ browser, page, baseURL }) => {
  await login(page, 'admission')
  await selectPatient(page, 'Duplicado')
  const opened = page.getByRole('region', { name: 'Atenciones abiertas' })
  await expect(opened.getByRole('row')).toHaveCount(3)
  const cancelled = await opened.getByRole('row').nth(1).getByRole('cell').first().innerText()
  const retained = await opened.getByRole('row').nth(2).getByRole('cell').first().innerText()
  await opened.getByRole('button', { name: 'Anular duplicado' }).first().click()
  const dialog = page.getByRole('dialog', { name: 'Anular duplicado' })
  await expect(dialog.getByText('Error - duplicidad')).toBeVisible()
  const confirm = dialog.getByRole('button', { name: 'Confirmar anulación' })
  await expect(confirm).toBeDisabled()
  await dialog.getByRole('radio', { name: new RegExp(retained) }).check()
  await dialog.getByRole('checkbox', { name: /ambas atenciones corresponden/ }).check()
  await confirm.click()
  await expect(opened.getByRole('row')).toHaveCount(2)
  await expect(opened.getByText(retained)).toBeVisible()
  const history = page.getByRole('region', { name: 'Historial administrativo' })
  await expect(history.getByText('Anulada por duplicidad')).toBeVisible()
  await expect(history.getByText(`Se conservó la atención ${retained}.`)).toBeVisible()
  const triageContext = await browser.newContext({ baseURL })
  try {
    const triage = await triageContext.newPage()
    await login(triage, 'triage')
    await expect(triage.getByRole('row').filter({ hasText: 'Duplicado Prueba 002' })).toHaveCount(1)
    await expect(triage.getByRole('cell', { name: retained, exact: true })).toBeVisible()
    await expect(triage.getByRole('cell', { name: cancelled, exact: true })).toHaveCount(0)
  } finally {
    await triageContext.close()
  }
})

test('recupera la apertura original después del reenvío y de un cambio en Triaje', async ({ browser, page, baseURL }) => {
  await login(page, 'admission')
  await selectPatient(page, 'Sinrespuesta')
  await page.route('**/api/v1/encounters/', async route => {
    const response = await route.fetch()
    expect(response.status()).toBe(201)
    const replay = await route.fetch()
    expect(replay.status()).toBe(200)
    expect((await replay.json()).id).toBe((await response.json()).id)
    await route.abort()
  }, { times: 1 })
  await openVisit(page)
  await expect(page.getByText('Resultado sin confirmar', { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Atenciones abiertas' }).getByRole('row')).toHaveCount(2)

  const triageContext = await browser.newContext({ baseURL })
  try {
    const triage = await triageContext.newPage()
    await login(triage, 'triage')
    await selectPatient(triage, 'Sinrespuesta')
    await fillTriage(triage)
    await triage.getByRole('button', { name: 'Guardar triaje' }).click()
    await expect(triage.getByRole('button', { name: 'Sinrespuesta Prueba 002', exact: true })).toHaveCount(0)
  } finally {
    await triageContext.close()
  }
  await page.getByRole('button', { name: 'Consultar resultado', exact: true }).click()
  await expect(page.getByText('Aplicada', { exact: true })).toBeVisible()
  await expect(page.getByText('Estado actual · En consulta', { exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Atenciones abiertas' }).getByRole('row')).toHaveCount(2)
})

test('mantiene el resultado tardío en su historia original', async ({ page }) => {
  await login(page, 'admission')
  await selectPatient(page, 'Cambio')
  await page.getByRole('button', { name: 'Abrir atención', exact: true }).click()
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click()
  await selectPatient(page, 'Destino')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await selectPatient(page, 'Cambio')
  let resume!: () => void
  const pending = new Promise<void>(resolve => { resume = resolve })
  await page.route('**/api/v1/encounters/', async route => {
    await pending
    await route.continue()
  }, { times: 1 })
  try {
    await openVisit(page)
    await expect(page.getByText('Enviando solicitud…')).toBeVisible()
    await selectPatient(page, 'Destino')
  } finally {
    resume()
  }
  await expect(page.getByText('No hay atenciones abiertas.')).toBeVisible()
  await expect(page.getByText('Aplicada', { exact: true })).toHaveCount(0)
  await selectPatient(page, 'Cambio')
  await expect(page.getByText('Aplicada', { exact: true })).toBeVisible()
})

test('Triaje rechaza el formulario abierto antes del cierre administrativo', async ({ browser, page, baseURL }) => {
  const triageContext = await browser.newContext({ baseURL })
  try {
    const triage = await triageContext.newPage()
    await login(triage, 'triage')
    await selectPatient(triage, 'Conflicto')
    await fillTriage(triage)
    await login(page, 'admission')
    await selectPatient(page, 'Conflicto')
    await closeOld(page)
    await expect(page.getByRole('region', { name: 'Historial administrativo' }).getByText('Cerrada por antigüedad')).toBeVisible()
    await triage.getByRole('button', { name: 'Guardar triaje' }).click()
    await expect(triage.getByRole('alert')).toHaveText('La atención salió de la cola de triaje.')
    await expect(triage.getByRole('button', { name: 'Conflicto Prueba 002', exact: true })).toHaveCount(0)
  } finally {
    await triageContext.close()
  }
})

test('permite alcanzar las acciones y cerrar el diálogo con tacto en pantalla estrecha', async ({ browser, baseURL }) => {
  const context = await browser.newContext({ baseURL, hasTouch: true, isMobile: true, viewport: { width: 320, height: 568 } })
  try {
    const page = await context.newPage()
    await login(page, 'admission')
    await selectPatient(page, 'Duplicado')
    const table = page.getByRole('region', { name: 'Atenciones abiertas' })
    await table.scrollIntoViewIfNeeded()
    const bounds = (await table.boundingBox())!
    const device = await context.newCDPSession(page)
    const y = bounds.y + 20
    // El deslizamiento se envía como una secuencia táctil, igual que en un celular.
    for (let swipe = 0; swipe < 2; swipe++) {
      await device.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: bounds.x + bounds.width - 20, y }] })
      for (const offset of [195, 155, 115, 75, 35]) {
        await device.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: bounds.x + offset, y }] })
      }
      await device.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
    }
    await expect.poll(() => table.evaluate(element => element.scrollLeft)).toBeGreaterThan(0)
    const action = table.getByRole('button', { name: 'Anular duplicado' }).first()
    await action.tap()
    const dialog = page.getByRole('dialog', { name: 'Anular duplicado' })
    await dialog.getByRole('radio', { name: /Finalizada/ }).tap()
    await dialog.getByRole('checkbox', { name: /ambas atenciones corresponden/ }).tap()
    await expect(dialog.getByRole('button', { name: 'Confirmar anulación' })).toBeEnabled()
    await dialog.getByRole('button', { name: 'Cancelar' }).tap()
    await expect(dialog).toBeHidden()
    await expect(action).toBeFocused()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  } finally {
    await context.close()
  }
})
