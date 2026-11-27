// Lanza las pruebas de navegador a través del entorno virtual de Django.
import { spawnSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const defaultPython = fileURLToPath(new URL('../../backend/.venv/Scripts/python.exe', import.meta.url))
const harness = fileURLToPath(new URL('./run-django.py', import.meta.url))
const result = spawnSync(process.env.DJANGO_PYTHON ?? defaultPython, [harness, process.execPath, ...process.argv.slice(2)], { stdio: 'inherit' })
if (result.error) console.error('No se pudo ejecutar Django para las pruebas.', result.error.message)
process.exitCode = result.status ?? 1
