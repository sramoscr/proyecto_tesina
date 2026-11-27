# AGENTS.md — Frontend del Centro de Salud Villa del Norte

Aplicación web de demostración para el personal asistencial y administrativo. Su objetivo es recorrer el flujo de atención y consultar información según los permisos de cada rol.

## Stack y estructura

- Node.js 24, React 19, Vite 8, TypeScript 7 estricto y Tailwind CSS 4.
- `src/pages/` reúne las pantallas por rol. `src/auth/` maneja el acceso y la sesión entre pestañas. `src/api.ts` centraliza HTTP y `src/contracts.ts` tipa la API.
- `src/Shell.tsx` define la navegación compartida, `src/ui.tsx` los controles reutilizables y `src/style.css` los estilos comunes. `src/assets/` contiene los logos aprobados y `tests/` las pruebas.

## Comandos

Ejecuta desde `frontend` en PowerShell.

- `npm.cmd ci` instala las dependencias fijadas.
- `npm.cmd run dev` inicia Vite y dirige `/api` a Django en `http://127.0.0.1:8000`. Usa `$env:DJANGO_URL` para cambiar el destino.
- `npm.cmd test` ejecuta Vitest y React Testing Library.
- `npm.cmd run test:e2e` ejecuta Playwright con Chrome y Django. Consulta `README.md` para preparar PostgreSQL.
- `npm.cmd run build` comprueba tipos y genera `dist/`. El proyecto carece de un comando de lint.

## Convenciones

- Usa dos espacios, PascalCase para componentes y camelCase para hooks y funciones. Escribe los textos de interfaz y los comentarios explicativos en español.
- Reutiliza `src/ui.tsx` para formularios, tablas y mensajes. Usa HTML semántico y Tailwind. Toma Penpot como referencia visual y OpenAPI como contrato.
- Nombra las pruebas unitarias o de componentes `*.test.ts` o `*.test.tsx`, y las de navegador `*.spec.ts`.

## Reglas de dominio / trampas conocidas

- Django decide los permisos y las transiciones clínicas. **Registrarse** remite a Sistemas. Administración crea las cuentas.
- La sesión sobrevive a las recargas. El acceso JWT queda en memoria. Persiste únicamente la renovación y los metadatos de sesión. Coordina la rotación entre pestañas. Avisa a los 20 minutos de inactividad y cierra a los 22 sin confirmación.
- Envía las credenciales como texto JSON y renderiza las entradas como texto. En Tailwind CSS 4, escribe `border!` para aplicar el modificador importante.
- Lee `docs/constitution.md` y la spec activa (`specs/NNN-*/`) antes de tocar código.

## Forma de trabajar

- Planifica antes de tocar autenticación, permisos o flujos que involucren varios roles. Haz cambios pequeños y centrados en la solicitud.
- Al terminar, explica el cambio, las comprobaciones y cualquier pendiente. Actualiza `MEMORY.md` si cambia el estado del proyecto o una decisión.
- Usa asuntos de commit breves en imperativo. En una solicitud de cambios, enlaza la incidencia y adjunta capturas si cambió la interfaz.

## Memoria

- Al empezar, lee `MEMORY.md` para conocer el estado del proyecto y las decisiones tomadas.
- Al terminar una tarea, actualízalo: estado actual, decisiones importantes (con su porqué) y errores a evitar.
- Mantenlo breve (máximo ~50 líneas): resume o elimina lo que ya no aporte.
- Si algo se convierte en una regla permanente, propón moverlo a `AGENTS.md` en lugar de dejarlo en la memoria.
- No guardes nunca datos sensibles (claves, tokens, datos personales).

## Límites

- ✅ **Siempre:** lee `MEMORY.md`, aprovecha los componentes existentes y verifica los cambios.
- ⚠️ **Pregunta antes:** añade dependencias o archivos que la tarea aún no autorice. Consulta también antes de cambiar formatos de datos, contratos de API o archivos de `backend/`.
- 🚫 **Nunca:** uses datos clínicos reales en la demo ni incluyas credenciales, tokens o datos clínicos en registros, commits o evidencias compartidas. Evita editar `dist/` y `node_modules/` a mano.
  ✅ Siempre: actualizar `MEMORY.md` al terminar cada tarea.

## Verificación

- Revisa el diff. Para cambios de código, ejecuta `npm.cmd run build` y `npm.cmd test`. Cubre los errores y permisos afectados.
- Para cambios de sesión o flujos por rol, ejecuta `npm.cmd run test:e2e` con una base de prueba. Usa un solo reloj simulado por contexto de Playwright. Para cambios visuales, revisa la vista en el navegador.
