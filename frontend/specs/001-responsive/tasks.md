# Tareas 001 — Plataforma adaptable

Las estimaciones son por tarea. Completa primero sus dependencias y marca la casilla al verificar «Hecho cuando».

## 1. Selección de disposición y navegación

- [x] **T01 · Definir la regla de disposición y los recursos visibles** — 25 min · RF-1, RF-2, RF-3 · Sin dependencias.
  - **Hecho cuando:** la lógica pura devuelve menú plegable a 1023 px, permite barra fija a 1024 px si cabe, acepta un ajuste de altura exacto y retira logo, calendario, enlaces y hora en el orden acordado. También devuelve menú plegable cuando las opciones del rol superan la altura disponible.
- [x] **T02 · Definir las transiciones del panel y el destino del foco** — 25 min · RF-3, RF-4, RF-5, RF-8, RF-9 · Depende de T01.
  - **Hecho cuando:** la lógica pura distingue cerrado, listado y recurso abierto, y devuelve el estado y foco esperados para abrir, volver, cerrar, navegar, cambiar de disposición y perder la sesión.
- [x] **T03 · Probar las reglas puras con Vitest** — 25 min · RF-1, RF-2, RF-3, RF-4, RF-5, RF-8, RF-9 · Depende de T01 y T02.
  - **Hecho cuando:** pasan los casos del umbral, altura exacta, retirada y recuperación de los cuatro recursos, plegado por altura, destinos de foco y prioridad del vencimiento.
- [x] **T04 · Reutilizar el contenido de la navegación existente** — 25 min · RF-2, RF-3, RF-4, RF-9 · Depende de T02.
  - **Hecho cuando:** la barra y el panel usan la misma lista autorizada del rol, el mismo calendario, la hora de Lima y los enlaces institucionales actuales.
- [x] **T05 · Medir el área visible y la barra de referencia** — 30 min · RF-1, RF-2, RF-3, RF-8 · Depende de T03 y T04.
  - **Hecho cuando:** la disposición se vuelve a calcular al cambiar el tamaño del área visible o del contenido de referencia. Las mediciones incluyen los recursos ocultos y el contenido de referencia queda fuera de la navegación por teclado.
- [x] **T06 · Fijar la barra amplia y aplicar la prioridad de recursos** — 25 min · RF-1, RF-2 · Depende de T05.
  - **Hecho cuando:** al desplazar una vista larga la barra conserva su posición y carece de desplazamiento propio. Al reducir y recuperar altura, se ocultan y restauran solo los recursos que corresponden.
- [x] **T07 · Incorporar el menú plegable en el encabezado** — 25 min · RF-3, RF-5, RF-9 · Depende de T04 y T05.
  - **Hecho cuando:** el botón de tres líneas se anuncia como «Abrir menú» y abre el listado en texto, con opciones del rol, los tres recursos y «Cerrar sesión». A poca altura se alcanza la última opción sin mover el fondo.
- [x] **T08 · Abrir recursos y devolver el foco al listado** — 20 min · RF-4, RF-5 · Depende de T07.
  - **Hecho cuando:** calendario, hora y enlaces reemplazan individualmente el listado, «Volver al menú» recibe el foco y volver lo devuelve a la opción de origen.
- [x] **T09 · Aplicar cierre, foco y continuidad al navegar o redimensionar** — 30 min · RF-5, RF-8 · Depende de T06 y T08.
  - **Hecho cuando:** Escape y «Cerrar menú» devuelven el foco al botón, elegir una vista enfoca su encabezado y cambiar de disposición aplica el destino previsto sin reiniciar la vista ni sus campos.

## 2. Tablas, formularios y diálogos

- [x] **T10 · Hacer accesible el desplazamiento horizontal de las tablas** — 25 min · RF-6 · Depende de T09.
  - **Hecho cuando:** las tablas compartidas y la de Jefatura conservan todas las columnas y permiten llegar a la última por tacto y teclado sin ensanchar la página.
- [x] **T11 · Verificar acciones de tabla cerca de los bordes** — 20 min · RF-6 · Depende de T10.
  - **Hecho cuando:** una prueba de navegador muestra que un cuadro de opciones abierto desde un control cercano al borde puede usarse sin quedar recortado por la región de desplazamiento.
- [x] **T12 · Adaptar el acceso, el cambio de contraseña y los formularios internos** — 25 min · RF-7, RF-8 · Depende de T09.
  - **Hecho cuando:** campos, textos y botones no se superponen a 320 px de ancho y los valores y los errores se conservan al redimensionar con sesión vigente.
- [x] **T13 · Ajustar diálogos a la altura visible y al teclado virtual** — 30 min · RF-7, RF-8 · Depende de T12.
  - **Hecho cuando:** con el teclado abierto o la altura reducida, se puede desplazar el diálogo hasta el campo enfocado, su error y la acción final.
- [x] **T14 · Integrar la prioridad de los diálogos y el aviso de sesión** — 25 min · RF-5, RF-8, RF-9 · Depende de T09 y T13.
  - **Hecho cuando:** con el menú abierto, el diálogo superior recibe el foco y bloquea el fondo. Al continuar la sesión, el foco vuelve al control, menú o encabezado que corresponda. Al vencer, se desmonta la vista protegida con sus valores.
- [x] **T15 · Probar navegación y diálogos con React Testing Library** — 25 min · RF-3, RF-4, RF-5, RF-7, RF-8, RF-9 · Depende de T14.
  - **Hecho cuando:** pasan las pruebas de opciones por rol, nombres accesibles, apertura y retorno desde cada recurso, cierre, destino del foco y asociación de errores a los campos.

## 3. Verificación en navegador y cierre

- [x] **T16 · Automatizar tamaños y desplazamiento de la barra** — 25 min · RF-1, RF-2, RF-3 · Depende de T09.
  - **Hecho cuando:** Playwright cubre 320 × 568, 568 × 320, 768 × 1024, 1024 × 768 y 1280 × 720, distingue 1023 de 1024 con altura suficiente y comprueba ambas respuestas a la falta de altura en ventanas amplias.
- [x] **T17 · Automatizar las transiciones de menú, formularios y sesión** — 30 min · RF-3, RF-4, RF-5, RF-7, RF-8, RF-9 · Depende de T14 y T15.
  - **Hecho cuando:** Playwright comprueba el foco y los valores o errores durante cambios de disposición, la prioridad del aviso de inactividad, la continuación y el vencimiento simultáneo al redimensionamiento. Usa un solo reloj simulado por contexto.
- [x] **T18 · Comprobar los nueve roles en ambas disposiciones** — 25 min · RF-1, RF-3, RF-5, RF-9 · Depende de T16 y T17.
  - **Hecho cuando:** Playwright verifica las opciones autorizadas para cada uno de los nueve perfiles en barra fija y menú plegable, y comprueba que un destino ajeno al rol sigue restringido.
- [x] **T19 · Ejecutar el recorrido Admisión → Triaje → Consulta en ancho estrecho** — 25 min · RF-3, RF-5, RF-6, RF-7, RF-8, RF-9 · Depende de T11, T17 y T18.
  - **Hecho cuando:** el recorrido de Playwright completa una atención ficticia con la API y base de pruebas y permite operar los controles de las tablas, formularios y diálogos del flujo.
- [x] **T20 · Revisar acceso y vistas de Administración, Admisión y Triaje** — 25 min · RF-1, RF-2, RF-3, RF-5, RF-6, RF-7 · Depende de T19.
  - **Hecho cuando:** el acceso, el cambio de contraseña, sus diálogos y las vistas de esos tres roles se revisan con teclado y a zoom real del 200 %. No se recortan textos ni se desplaza horizontalmente la página fuera de las tablas.
- [x] **T21 · Revisar las otras seis vistas internas** — 30 min · RF-1, RF-2, RF-3, RF-5, RF-6, RF-7, RF-9 · Depende de T19.
  - **Hecho cuando:** se revisan Medicina, Laboratorio, Radiología, Ecografía, Farmacia y Jefatura con teclado y a zoom real del 200 %. Las opciones del rol, las tablas y sus acciones se mantienen alcanzables.
- [x] **T22 · Revisar en un celular con teclado virtual y rotación** — 20 min · RF-3, RF-4, RF-5, RF-6, RF-7, RF-8, RF-9 · Depende de T20 y T21.
  - **Hecho cuando:** con tacto se abre y cierra el menú, se consulta un recurso, se alcanza la última columna y se llega al campo, error y acción final con el teclado virtual abierto. Al rotar, los valores se conservan mientras siga vigente la sesión.
  - Verificado en Chrome sobre un Samsung físico con datos ficticios. El menú y la última columna respondieron al tacto. El campo, el error y la acción final quedaron al alcance con el teclado nativo abierto. Tras girar el celular a horizontal se conservaron la vista, el valor escrito y el error.
- [x] **T23 · Ejecutar la verificación final y revisar las evidencias** — 20 min · RF-1, RF-2, RF-3, RF-4, RF-5, RF-6, RF-7, RF-8, RF-9 · Depende de T22.
  - **Hecho cuando:** pasan `npm.cmd run build`, `npm.cmd test` y `npm.cmd run test:e2e`. Se confirma que el contrato OpenAPI se conserva y que las evidencias compartidas están libres de credenciales, tokens y datos clínicos.
  - Verificación final del 26 de noviembre de 2026. Pasaron la compilación, las 29 pruebas de Vitest y las 7 de Playwright. Las 38 operaciones de OpenAPI se validaron sin advertencias y el esquema servido por Vite coincidió con el generado por Django. Se revisaron las capturas locales con datos ficticios y el resumen de resultados excluye credenciales, tokens y datos clínicos.
