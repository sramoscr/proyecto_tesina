# Frontend del Centro de Salud Villa del Norte

Tener las carpetas hermanas frontend y backend.

Interfaz de demostración para los nueve roles del backend Django. Usa únicamente datos ficticios.

## Arranque con PowerShell

Requiere Node.js 24, npm y el backend de la carpeta hermana `backend` configurado según su guía.
Con Django escuchando en `http://127.0.0.1:8000`, ejecuta desde `frontend`:

```bash
npm ci
npm run dev
```

o

```powershell
npm.cmd ci
npm.cmd run dev
```

Abre [la aplicación local](http://localhost:5173/).

Si Django usa otro puerto, configura antes de iniciar Vite:

```powershell
$env:DJANGO_URL = "http://127.0.0.1:8001"
```

o

```bash
export DJANGO_URL="http://127.0.0.1:8001"
```

Las solicitudes a `/api` se envían mediante el proxy de
Vite. Para servir la compilación fuera de Vite, configura la entrega de `dist`, el retorno de
`index.html` para las rutas de React y el proxy de `/api` al mismo origen HTTPS.

## Sesión

La recarga conserva la sesión mientras siga vigente. Después de 20 minutos sin actividad aparece
el aviso. A los 22 minutos se cierra si el usuario no confirma. Las pestañas del mismo origen
comparten la actividad y el cierre. Usa Chrome en localhost o bajo HTTPS para disponer de Web Locks.

El acceso JWT permanece en memoria. La demo guarda la renovación en el almacenamiento del
navegador para poder restaurar la sesión con la API actual. JavaScript del mismo origen puede
leerla. El frontend conserva los datos clínicos y las contraseñas fuera de ese almacenamiento.

## Comprobaciones con PowerShell

```bash
npm run build
npm test
npm run test:e2e
```

o

```powershell
npm.cmd run build
npm.cmd test
npm.cmd run test:e2e
```

Las pruebas de navegador usan Chrome instalado y el Python del entorno virtual del backend. El rol
de PostgreSQL configurado para Django necesita capacidad para crear bases. El ejecutor crea una
base temporal con cuentas ficticias y un código CIE-10 de prueba, ejecuta Playwright y elimina la base temporal al finalizar. Si tu entorno virtual está en otra ruta, establece:

```powershell
 $env:DJANGO_PYTHON="ruta"
```

o

```bash
 export DJANGO_PYTHON="ruta"
```
