# MEMORY.md — Frontend - Centro de salud Villa del Norte

Memoria del proyecto entre sesiones. Máximo ~50 líneas: resume o elimina lo que ya no aporte.

## Estado actual

- v1 funcionando: aplicación web adaptable en React, Vite, TypeScript estricto y Tailwind CSS 4, conectada a la API Django del directorio hermano `backend`.
- El login y las nueve vistas por rol siguen el diseño de Penpot. Incluyen logos, calendario, hora de Lima y enlaces institucionales.
- Se verificó el recorrido de admisión, triaje, consulta con CIE-10, laboratorio, farmacia y reportes, incluidas las descargas FHIR y PDF.
- Responsive 001 implementado. Barra fija cuando cabe, menú plegable en ventanas estrechas y desplazamiento horizontal dentro de las tablas. Chrome en un Samsung físico confirmó la continuidad del formulario al girar y su uso con el teclado nativo abierto.
- Verificación del 26 de noviembre de 2026: compilación, 29 pruebas de Vitest, 10 de Playwright con PostgreSQL de prueba y 38 operaciones de OpenAPI validadas. También se revisaron las nueve vistas a zoom real del 200 %.
- RF-9 corregido y verificado. Al ampliar durante el aviso, «Continuar sesión» enfoca el encabezado si el menú se cerró. La regresión falló antes de la corrección y pasó después. Chrome DevTools confirmó el resultado con clic y Enter.
- Admisión 002 implementada. Cada ficha muestra las atenciones abiertas y su historial. Django bloquea una apertura duplicada y permite el cierre por antigüedad o la anulación con motivos fijos. Triaje vuelve a consultar la cola ante un formulario obsoleto.
- La referencia `specs/002-admision-duplicidad/openapi-baseline.yaml` conserva las 38 operaciones originales sin el ejemplo de acceso. OpenAPI valida 42 operaciones tras incorporar las cuatro nuevas.
- Verificación de 002 del 26 de noviembre de 2026. Pasaron `npm.cmd run build`, 40 pruebas de Vitest, 16 de Playwright y 26 de Django sobre PostgreSQL. Chrome DevTools comprobó el diálogo y el desplazamiento de la tabla a 320 px.

## Decisiones (y por qué)

- La constitución aprobada en `docs/constitution.md` fija seis principios verificables para mantener el frontend educativo y fácil de mantener.
- Usar la V5 académica para orientar los flujos, Penpot para el diseño y OpenAPI para los datos y permisos. Vite redirige `/api` al backend local.
- Mantener la API JWT existente. El token de acceso queda en memoria y el de renovación se guarda en el navegador para restaurar la sesión al recargar. Web Locks coordina la renovación entre pestañas.
- Avisar tras 20 minutos de inactividad y cerrar a los 22 si nadie confirma. Compartir actividad y cierre entre pestañas.
- Mantener la vista activa montada al redimensionar para conservar los formularios. El aviso de inactividad tiene prioridad sobre el menú adaptable. Al continuar, recuperar el control anterior si sigue disponible, el menú si sigue abierto o el encabezado.
- El botón **Registrarse** dirige al departamento de Sistemas mediante un diálogo. La creación de cuentas corresponde a Administración.
- Fijar historia, parámetros y referencia al confirmar una acción de Admisión. Un reintento reutiliza esa referencia. Una visita nueva exige verificar que no haya abiertas y confirmarla con otra referencia.

## Aprendizajes y errores a evitar

- En Tailwind CSS 4, el modificador `!` va al final de la utilidad, como en `border!`.
- En Playwright, las páginas de un mismo contexto comparten el reloj simulado. Probar la inactividad con un solo reloj por contexto y PostgreSQL aislado.
- Django decide permisos y transiciones. Enviar las credenciales como texto JSON y excluir contraseñas, tokens y datos clínicos de registros y evidencias compartidas.
- Si se confirma una acción y su botón desaparece durante la consulta, devolver el foco a **Actualizar atenciones**. Al cancelar, devolverlo al botón que abrió el diálogo.

## Próximos pasos

- Antes de usar 002 con la base de trabajo, aplicar la migración del backend y actualizar juntos los dos proyectos. La apertura ahora exige los tres campos adicionales del contrato acordado.
- Revisar la v1 con usuarios de los distintos roles usando datos ficticios. Registrar los ajustes de usabilidad que se acuerden.
- Ante cambios de sesión o de flujos por rol, repetir las verificaciones de `README.md` y actualizar esta memoria con los resultados.
