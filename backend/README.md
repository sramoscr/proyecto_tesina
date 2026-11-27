# Centro de Salud Villa del Norte

Tener las carpetas hermanas frontend y backend.

Backend de demostración para gestionar historias clínicas electrónicas. Incluye API REST,
PostgreSQL, autenticación JWT, catálogo CIE-10 del MINSA, firma de prueba, documentos
imprimibles, reportes agregados y exportación HL7 FHIR R4.

Usar Python 3.12, crear en PostgreSQL la base posta con un usuario que pueda habilitar unaccent.

No olvidar configurar todo con el entorno virtual activado.

## Arranque local en Git Bash

Crea el entorno virtual:

```bash
python -m venv .venv
```

Activa el entorno virtual:

```bash
source .venv/Scripts/activate
```

Instala las dependencias:

```bash
pip install -r requirements.txt
# o
python -m pip install -r requirements.txt
```

## Creación de la Base de Datos en PostgreSQL

Crea una base de datos de forma manual en PostgreSQL con el nombre `posta`.

Crea un archivo en el proyecto con el nombre `.env` y pega dentro de él el contenido de `.env.example`.

Crea la `DJANGO_SECRET_KEY`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Edita `.env` y configura `DJANGO_SECRET_KEY` con la clave generada. Revisa las propiedades de tu
Base de Datos y también completa `PGUSER`, `PGPASSWORD`, `PGHOST` y `PGPORT`:

```bash
PGDATABASE=posta
PGUSER=replace
PGPASSWORD=replace-with-a-local-password
PGHOST=replace
PGPORT=replace
```

Aplica las migraciones incluidas y comprueba su estado. Recuerda que migrate habilita `unaccent` automáticamente si la extensión está disponible y el usuario tiene permiso `CREATE` sobre posta.

```bash
python manage.py migrate
python manage.py showmigrations
```

### Importar el catálogo CIE-10

El Excel oficial se guarda en [`cie10/CIE10_MINSA_OFICIAL.xlsx`](cie10/CIE10_MINSA_OFICIAL.xlsx),
a partir de la raíz del backend. Si el archivo no está en tu copia del proyecto, descárgalo de REUNIS
y guárdalo en esa ruta. [Catálogo de REUNIS](https://www.minsa.gob.pe/Reunis/?niv=1&op=3)

Si ya tienes el archivo excel en la ruta `cie10/CIE10_MINSA_OFICIAL.xlsx`, ejecuta el siguiente comando:

```bash
python manage.py import_cie10 --file "./cie10/CIE10_MINSA_OFICIAL.xlsx"
```

`--file` usa la copia local y evita la descarga automática. El importador comprueba el contenido
del Excel, aplica los ceses y muestra el total procesado y el SHA-256 del archivo.
[RM 447-2024-MINSA](https://www.gob.pe/institucion/minsa/normas-legales/5689118-447-2024-minsa)

### Iniciar la demo y abrir Swagger

Al ejecutar `seed_demo` se crean usuarios de prueba por cada perfil.

```bash
python manage.py seed_demo
python manage.py runserver
```

Abre [Swagger UI](http://127.0.0.1:8000/api/docs/) o consulta el
[esquema OpenAPI](http://127.0.0.1:8000/api/schema/).

Para comprobar el catálogo, inicia sesión con la cuenta de demo `doctor`, coloca su token de acceso
en **Authorize** y abre **Catálogo CIE-10 → Buscar diagnósticos CIE-10**. Ejecuta
`GET /api/v1/diagnosis-codes/?q=J00`. La respuesta esperada es `200 OK` con el código `J00`.

## Cuentas y operación

`seed_demo` requiere `DJANGO_DEBUG=1` y `ALLOW_DEMO_DATA=1`. Crea al paciente ficticio Lucía Vera Ramos
y las cuentas `admin`, `admission`, `triage`, `doctor`, `doctor_turno`, `lab`, `radiology`,
`ultrasound`, `pharmacy` y `reports`. La contraseña inicial de `admin` es `admin`. El resto usa
`Ficticio-Villa-Norte-2026!`. Ejecutar la carga otra vez conserva las cuentas y sus contraseñas actuales.

En Swagger, empieza con `POST /api/v1/auth/token/` y coloca el token de acceso en **Authorize**.
Si la respuesta indica `must_change_password: true`, llama primero a `POST /api/v1/auth/password/`,
vuelve a iniciar sesión y reemplaza el token. Las cuentas nuevas también requieren cambiar su
contraseña inicial. La desactivación conserva la autoría y revoca el acceso de la cuenta.

| Paso              | Operación bajo `/api/v1/`                                                                                                                                                                                                                                                                              |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Usuarios          | `POST users/` crea. `DELETE users/{id}/` desactiva.                                                                                                                                                                                                                                                    |
| Admisión          | `POST encounters/` abre una atención. `POST patients/duplicates/` sugiere coincidencias. `POST patients/` registra. Si hay una coincidencia aproximada, revisa los candidatos y envía `duplicate_reason` para confirmar un alta separada. También puedes abrir una atención con la historia existente. |
| Triaje            | `GET encounters/?status=triage` muestra la cola. `POST encounters/{id}/triage/` guarda los signos vitales.                                                                                                                                                                                             |
| Consulta          | `GET patients/?q=` busca la historia. `GET encounters/?patient_id=` lista sus atenciones. `GET diagnosis-codes/?q=` busca CIE-10. `PUT encounters/{id}/draft/` guarda o actualiza el borrador.                                                                                                         |
| Exámenes          | `POST encounters/{id}/orders/` crea la orden. `GET orders/?status=requested` muestra las pendientes por área. `POST orders/{id}/results/` recibe un formulario multipart con `files`, `interpretation` y `confirm_signature=true`. Cada archivo se envía como un campo `files`.                        |
| Firma             | `POST encounters/{id}/notes/` firma el borrador del usuario con `{"confirm_signature": true}` cuando las órdenes tienen resultado. Cualquier médico autorizado puede retomar un borrador, guardarlo a su nombre y firmarlo.                                                                            |
| Farmacia          | `GET prescriptions/` muestra las recetas firmadas. `POST prescriptions/{id}/deliveries/` recibe `confirm_signature` e `items` con `prescription_item_id` y `quantity`.                                                                                                                                 |
| PDFs              | `GET notes/{id}/documents/care/`, `GET notes/{id}/documents/leave/` y `GET deliveries/{id}/document/` descargan la ficha, el descanso y el comprobante.                                                                                                                                                |
| Interoperabilidad | `GET encounters/{id}/fhir/` devuelve un `Bundle` FHIR R4.                                                                                                                                                                                                                                              |
| Reportes          | `GET reports/encounters/?start=AAAA-MM-DD&end=AAAA-MM-DD` devuelve totales y conteos por CIE-10. El rango incluye ambas fechas en hora de Lima.                                                                                                                                                        |

Una corrección de la consulta crea una nueva versión. Si la receta ya tiene entregas, las cantidades
e indicaciones de la receta original se conservan junto con su historial de dispensación.
Los adjuntos se guardan en PostgreSQL, en una tabla privada separada de sus metadatos. La descarga
requiere autorización y el respaldo de PostgreSQL incluye los archivos.

## Alcance de interoperabilidad

Cada atención se exporta como un `Bundle` de tipo `collection` con referencias internas, recursos
asistenciales y enlaces autenticados a adjuntos. Los recursos se verifican en la API con los
modelos R4 `4.0.1`. Se aplican los perfiles `PacientePe` y `ConditionPe` donde hay DNI o CE.
Las altas provisionales usan identificador local y recursos R4 base. El perfil peruano de profesional
exige un documento de identidad adicional al CMP. Por eso, el personal se representa como
`Practitioner` R4 base. La exportación cubre la demo local y la firma es una simulación sin validez
legal. [Perfiles publicados por MINSA](https://dyaku.minsa.gob.pe/guides/artifacts.html)

## Pruebas y evidencias

Ejecuta las pruebas en una base PostgreSQL local dedicada. Django crea una base de prueba separada y
el rol necesita permiso para crearla.

```bash
mkdir -p .qa/evidence
export QA_EVIDENCE_DIR=".qa/evidence"
./.venv/Scripts/python.exe manage.py test --noinput --verbosity 2
./.venv/Scripts/python.exe manage.py spectacular --file .qa/openapi.yaml --validate --fail-on-warn
./.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
```

o

```powershell
New-Item -ItemType Directory -Force .qa/evidence | Out-Null
$env:QA_EVIDENCE_DIR = ".qa/evidence"
.\.venv\Scripts\python.exe manage.py test --noinput --verbosity 2
.\.venv\Scripts\python.exe manage.py spectacular --file .qa/openapi.yaml --validate --fail-on-warn
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

El [informe de QA](docs/QA.md) recoge el alcance, los resultados, los defectos y la reproducción
de la validación FHIR, la carga y la recuperación de datos.
