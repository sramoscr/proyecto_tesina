# MEMORY.md — Backend de historias clínicas digitales

Memoria del proyecto entre sesiones. Máximo ~50 líneas: resume o elimina lo que ya no aporte.

## Estado actual

- Demo académica para el Centro de Salud Villa del Norte. Backend en Python 3.12, Django, DRF y PostgreSQL.
- API con permisos por rol, admisión y HCE, triaje, consulta, exámenes, farmacia, reportes, PDFs y exportación FHIR R4.
- La regresión de Admisión 002 pasó 26 pruebas sobre PostgreSQL. La migración `0003_admission_encounter_requests` conservó los duplicados heredados. `makemigrations --check --dry-run` indicó que no faltan migraciones.
- El Excel oficial del MINSA está en `cie10/CIE10_MINSA_OFICIAL.xlsx`. La base local tiene 15.037 diagnósticos activos. Usa `import_cie10 --file` con esa ruta para importar sin descargar.
- Context7 y Chrome DevTools MCP están configurados en `.codex/config.toml` del proyecto.
- Swagger documenta 42 operaciones en español y conserva las 11 etiquetas funcionales. OpenAPI pasó `spectacular --validate --fail-on-warn`. Admisión añadió cuatro operaciones y conservó las 38 rutas existentes.
- `README.md` documenta la instalación, importación local y pruebas en PowerShell. `AGENTS.md` registra la ruta del Excel y el comando de importación.

## Decisiones (y por qué)

- Usar solo datos ficticios en la demo. Django almacena contraseñas con hash y JWT autentica la API. El administrador gestiona cuentas sin acceso clínico y la baja conserva la autoría.
- Aplicar unicidad al DNI o CE normalizado. Permitir altas provisionales y dejar la decisión sobre coincidencias aproximadas en admisión, con registro de la justificación.
- Conservar versiones firmadas mediante autor, fecha y huella SHA-256. La firma es de prueba y los adjuntos privados se respaldan junto con PostgreSQL.
- Exportar FHIR R4 4.0.1 con perfiles peruanos cuando corresponda. Los estados administrativos se exportan como `cancelled` y `entered-in-error`. Las dos exportaciones ficticias pasaron el esquema JSON y el validador HL7 con CorePE 0.1, con cero errores y tres advertencias por paquete.
- Registrar resultado y auditoría una sola vez por solicitud. Bloquear la historia al abrir y comprobar su revisión para rechazar una apertura simultánea aunque la primera atención ya haya finalizado.

## Aprendizajes y errores a evitar

- Probar permisos en listados, detalles y descargas. Admisión no debe recibir signos vitales y farmacia solo debe ver la información necesaria para dispensar.
- Probar los encabezados `Accept: application/pdf` y `Accept: application/fhir+json`. La negociación predeterminada provocaba HTTP 406.
- Ejecutar concurrencia sobre PostgreSQL real. Cubrir altas simultáneas con el mismo documento y entregas que compiten por el mismo saldo.
- El detector obtuvo un falso positivo por homónimo con la misma fecha y un falso negativo por un mes mal digitado en nueve casos de prueba. Mantener la revisión humana.
- Mantener contraseñas, tokens, datos reales y artefactos locales de QA fuera de la memoria y de los commits.
- Mantener `StatusEnum` en OpenAPI para que el estado común tenga un solo nombre. `POST /api/v1/encounters/` exige `request_id`, `opening_revision` y `confirm_new_visit` además de `patient_id`. La forma anterior devuelve `400`.

## Próximos pasos

- Aplicar `python manage.py migrate` en la base de trabajo antes de habilitar 002. La migración se comprobó en bases temporales.
- En Swagger, un 401 al crear usuarios se diagnostica revisando el token `access` en Authorize. La cuenta autenticada requiere rol administrador y debe completar el cambio inicial de contraseña si está pendiente.
- Conservar el cálculo vigente de Jefatura hasta que se acuerde cómo contabilizar los dos estados administrativos.
