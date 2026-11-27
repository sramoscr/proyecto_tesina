# Informe de QA

## Entorno y criterio

Verificación de la demo académica el 25 de noviembre de 2026 en Windows, Python 3.12,
Django 5.2 y PostgreSQL 18 en una base aislada. El navegador consumirá este contrato en
una fase posterior. Las pruebas de esta entrega usan exclusivamente datos ficticios.

**Resultado de la regresión:** 15 pruebas aprobadas en PostgreSQL. OpenAPI pasó la validación
estricta sin advertencias y Django no encontró migraciones pendientes. Por HTTP local se
comprobó la carga de Swagger y su JavaScript, el inicio de sesión JWT y una búsqueda de
«neurológicas» en el catálogo oficial, que devolvió seis coincidencias.

Para cerrar la entrega deben pasar los escenarios críticos de autenticación, confidencialidad,
unicidad, trazabilidad y recorrido asistencial. Los defectos críticos y altos deben estar
corregidos y verificados. El tiempo operativo de un minuto para localizar una HCE y los
indicadores de disponibilidad y completitud de la tesina se medirán en el piloto con interfaz.

## Matriz de trazabilidad

| ID | Requisito | Prueba y evidencia |
|---|---|---|
| QA-01 | Administración de usuarios y JWT | `AuthTests` comprueba cambio obligatorio, hash de contraseña, creación de otro administrador, baja, rotación, revocación y cierre de sesión. |
| QA-02 | Admisión y filiación | `AdmissionTests` comprueba alta provisional, documento posterior, coincidencia sugerida y decisión auditada. `ConcurrencyTests` confirma que dos altas con el mismo DNI producen un solo paciente. |
| QA-03 | Triaje, HCE y diagnóstico | `WorkflowTests` completa una atención directa y otra con exámenes, conserva triaje y diagnóstico histórico, y comprueba el rango de descanso. La búsqueda oficial se comprueba contra el catálogo importado. |
| QA-04 | Órdenes y adjuntos | `WorkflowTests` cubre laboratorio, radiología y ecografía, médico de turno, formatos y tamaños rechazados, acceso entre áreas y descarga autorizada. |
| QA-05 | Firma y farmacia | `WorkflowTests` verifica la huella, las versiones, los límites de saldo y la entrega completa tras una parcial. `ConcurrencyTests` confirma que dos entregas simultáneas no exceden la receta. |
| QA-06 | Permisos, auditoría y rollback | `PermissionAndContractTests` cruza los nueve roles con siete rutas de lectura. `AdmissionTests` prueba reversión íntegra tras un fallo y redacción de datos en los logs. `WorkflowTests` comprueba confidencialidad del triaje, documentos y descargas. |
| QA-07 | Swagger y CIE-10 | Validación estricta del esquema OpenAPI, prueba del contrato de la API e importación de 15.037 códigos oficiales. La importación aplicó los 20 ceses de la RM 447-2024. |
| QA-08 | PDFs | Extracción de texto y revisión visual con Poppler de ficha de atención, descanso y comprobante. Los tres incluyen la leyenda de firma de prueba. Las evidencias se generan en `.qa/evidence/`. |
| QA-09 | Interoperabilidad | `WorkflowTests` comprueba los tipos de recursos, las referencias y el tipo de medio FHIR. La validación externa y sus resultados se registran en este informe. |
| QA-10 | Reportes | `WorkflowTests` comprueba totales y diagnósticos de una atención, y `PermissionAndContractTests` verifica que el permiso de jefatura solo da acceso a agregados. |
| QA-11 | Carga y restauración | `qa_probe` reproduce la carga en PostgreSQL y verifica que los conteos y hashes coinciden en una restauración nueva. |

## FHIR, rendimiento, restauración y duplicados

El esquema JSON oficial R4 y el validador HL7 7.0.6, con FHIR 4.0.1 y CorePE 0.1,
validaron los tres paquetes ficticios sin errores. Se usó `-tx n/a` para mantener la
validación de terminología en modo local.

| Paquete | Errores | Advertencias |
|---|---:|---:|
| Atención sin exámenes | 0 | 25 |
| Atención con exámenes y dispensación | 0 | 54 |
| Alta provisional | 0 | 3 |

Las advertencias incluyen recomendaciones de narrativa humana, comprobaciones de terminología
limitadas al modo local, el ValueSet peruano `CIE10VS` que no pudo resolver el validador
y los enlaces a adjuntos privados que el validador no descargó. El catálogo CIE-10 y la
descarga autenticada se verificaron por separado. La evidencia completa se guardó en
`.qa/evidence/hl7.json`.

El ensayo de carga ejecutó 100 solicitudes con ocho hilos y 2.056 pacientes ficticios al final.
Usó el cliente interno de Django sobre PostgreSQL real. La medición incluye la ejecución de la API
y la base de datos, con el transporte HTTP fuera de esta medición.

| Operación | Solicitudes | Errores | p50 | p95 | Máximo |
|---|---:|---:|---:|---:|---:|
| Búsqueda | 50 | 0 | 701,20 ms | 1.272,48 ms | 1.578,11 ms |
| Registro | 50 | 0 | 553,57 ms | 1.155,97 ms | 1.318,25 ms |

Se restauró un volcado en una base vacía. Coincidieron los conteos de pacientes, atenciones,
notas y eventos del caso. También coincidió la huella SHA-256 de la nota y de un adjunto de
431 bytes, que se volvió a descargar correctamente por la API.

El detector se evaluó con nueve casos etiquetados. Obtuvo cinco verdaderos positivos, dos
verdaderos negativos, un falso positivo y un falso negativo. El falso positivo fue un homónimo
con idéntica fecha de nacimiento. El falso negativo fue una fecha mal digitada con un mes de
diferencia. La evaluación describe el comportamiento con estas muestras sintéticas.

## Registro de defectos

| ID | Severidad | Reproducción e impacto | Resultado |
|---|---|---|---|
| D-01 | Alta | Consultar la lista de atenciones desde admisión tras registrar triaje. La lista podía mostrar signos vitales. | Corregido. La prueba verifica que la lista y el detalle devuelven `triage: null` para admisión. |
| D-02 | Alta | Solicitar una descarga con `Accept: application/pdf` o una exportación con `Accept: application/fhir+json`. La negociación predeterminada podía devolver HTTP 406. | Corregido con negociación de archivos y un renderizador FHIR específico. |
| D-03 | Media | Inspeccionar el esquema de la nota clínica. La propiedad de medicamentos se infería como cadena. | Corregido con esquema explícito y validación estricta de OpenAPI. |
| D-04 | Media | Ejecutar el benchmark mientras los registros nuevos comparten el identificador del lote de búsqueda. El conteo de la prueba incluía altas nuevas. | Corregido. Segundo ensayo completado con 100 respuestas esperadas. |
| D-05 | Media | Comparar un homónimo con la misma fecha o un paciente cuyo mes de nacimiento se digitó mal. | Límite documentado. La coincidencia es una ayuda de revisión. La decisión de alta y la unicidad exacta se probaron por separado. |
| D-06 | Media | Ejecutar el validador HL7 con CorePE en modo local. Emite las advertencias indicadas arriba. | Advertencias abiertas para la demo. Los tres paquetes aprobaron la validación sin errores. |

Se cumple el criterio de salida de la demo. Los casos críticos pasaron y los defectos de
severidad alta detectados durante QA fueron corregidos y verificados.

## Reproducción

Usa la configuración local indicada en el README. Para guardar las evidencias, crea la carpeta y
ejecuta la suite en una base de pruebas.

```powershell
New-Item -ItemType Directory -Force .qa/evidence | Out-Null
$env:QA_EVIDENCE_DIR = ".qa/evidence"
.\.venv\Scripts\python.exe manage.py test --noinput --verbosity 2
.\.venv\Scripts\python.exe manage.py spectacular --file .qa/openapi.yaml --validate --fail-on-warn
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Para repetir FHIR, usa Java, el JAR del validador de HL7 y el paquete de la guía peruana.
La opción `-tx n/a` desactiva el servidor de terminología remoto. Los paquetes de definiciones
deben estar disponibles en la caché de FHIR o descargarse al ejecutar la herramienta.
[Validador HL7](https://hl7.org/fhir/validator/) · [Paquete publicado por MINSA](https://dyaku.minsa.gob.pe/guides/package.tgz)

```powershell
java -jar validator_cli.jar .qa/evidence/sin-examenes.json .qa/evidence/con-examenes.json .qa/evidence/provisional.json -version 4.0.1 -ig corepe.tgz -tx n/a -output .qa/evidence/hl7.json
pdftoppm -scale-to 880 -png .qa/evidence/atencion.pdf .qa/evidence/atencion
pdftoppm -scale-to 880 -png .qa/evidence/descanso.pdf .qa/evidence/descanso
pdftoppm -scale-to 880 -png .qa/evidence/dispensacion.pdf .qa/evidence/dispensacion
```

Para carga y restauración, exporta en PowerShell los mismos valores `PGHOST`, `PGPORT`, `PGUSER`,
`PGPASSWORD` y `PGDATABASE` que usa Django en tu base de QA. Ejecuta estos pasos en una base destinada
a añadir datos ficticios, con el catálogo previamente importado y `seed_demo` ejecutado.

```powershell
.\.venv\Scripts\python.exe manage.py qa_probe benchmark --workers 8 --operations 100 --patients 1000
.\.venv\Scripts\python.exe manage.py qa_probe prepare-backup | Set-Content .qa/origen.json -Encoding utf8
pg_dump -Fc -f .qa/posta.dump
$qaRestoreName = "posta_restore_" + [guid]::NewGuid().ToString("N").Substring(0, 8)
createdb $qaRestoreName
pg_restore --exit-on-error -d $qaRestoreName .qa/posta.dump
$qaSourceName = $env:PGDATABASE
$env:PGDATABASE = $qaRestoreName
.\.venv\Scripts\python.exe manage.py qa_probe verify-backup | Set-Content .qa/restaurada.json -Encoding utf8
$env:PGDATABASE = $qaSourceName
Compare-Object (Get-Content .qa/origen.json) (Get-Content .qa/restaurada.json)
```
