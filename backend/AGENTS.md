# Guía del repositorio

## Estructura del proyecto

El backend de demostración del Centro de Salud Villa del Norte usa Django REST Framework y PostgreSQL. `config/` contiene la configuración, los registros técnicos y las rutas. `clinic/` reúne los modelos y módulos de admisión, triaje, consulta, exámenes, farmacia, reportes, generación de PDF y exportación FHIR. Ubica las migraciones en `clinic/migrations/`, los comandos de gestión en `clinic/management/commands/` y las pruebas y sus generadores de datos en `clinic/tests/`. Consulta `README.md` para la instalación y `docs/QA.md` para las verificaciones de entrega.

## Comandos de desarrollo

Usa Python 3.12 en un entorno virtual y configura PostgreSQL local a partir de `.env.example`. Ejecuta los comandos desde la raíz del repositorio en PowerShell con el entorno activo. El Excel oficial de CIE-10 está en `cie10/CIE10_MINSA_OFICIAL.xlsx`. Usa la copia local con `--file`.

| Comando | Propósito |
|---|---|
| `python -m pip install -r requirements.txt` | Instala las dependencias del backend. |
| `python manage.py migrate` | Aplica las migraciones, incluida la que habilita `unaccent`. |
| `python manage.py import_cie10 --file ".\cie10\CIE10_MINSA_OFICIAL.xlsx"` | Importa el catálogo oficial de diagnósticos del MINSA desde el Excel local. |
| `python manage.py seed_demo` | Carga cuentas y pacientes ficticios en la demo local habilitada. |
| `python manage.py runserver 127.0.0.1:8000` | Inicia el servidor local con Swagger en `/api/docs/`. |
| `python manage.py makemigrations --check --dry-run` | Comprueba si faltan migraciones. |
| `python manage.py spectacular --validate --fail-on-warn` | Valida el contrato OpenAPI. |

## Estilo de código y pruebas

Usa cuatro espacios de sangría, `snake_case` para funciones y módulos, y `PascalCase` para clases. Sigue la organización por módulos funcionales y los patrones existentes de serializadores DRF, permisos por rol y actualizaciones transaccionales. Actualiza las anotaciones de Swagger si cambia el contrato de la API.

Ejecuta `python manage.py test` sobre PostgreSQL con un rol que pueda crear la base de pruebas. Nombra los módulos `test_*.py` y los métodos `test_*`. Usa las herramientas de prueba de Django y DRF, y `TransactionTestCase` para concurrencia. Cuando corresponda, cubre accesos permitidos y denegados, transiciones de estado, reversión de transacciones y versiones de registros firmados. Usa datos ficticios y excluye secretos y evidencias de QA de los commits.

## Memoria
- Al empezar, lee `MEMORY.md` para conocer el estado del proyecto y las decisiones tomadas.
- Al terminar una tarea, actualízalo: estado actual, decisiones importantes (con su porqué) y errores a evitar.
- Mantenlo breve (máximo ~50 líneas): resume o elimina lo que ya no aporte.
- Si algo se convierte en una regla permanente, propón moverlo a `AGENTS.md` en lugar de dejarlo en la memoria.
- No guardes nunca datos sensibles (claves, tokens, datos personales).

## Commits y solicitudes de cambio

Al terminar cada tarea, actualiza `MEMORY.md` con los cambios, decisiones, aprendizajes y pendientes relevantes. Mantén la memoria en unas 50 líneas y resume o elimina lo obsoleto.

Usa títulos de commit breves y en imperativo, como `Valida las cantidades dispensadas`. En cada pull request, explica el cambio de comportamiento, enlaza las incidencias relacionadas e indica los comandos de verificación y sus resultados. Señala las migraciones, los cambios de permisos y el impacto en la compatibilidad de la API. Incluye muestras renderizadas si modificas el diseño de los PDF.
