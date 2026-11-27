# Tareas 002 — Prevención de atenciones duplicadas en Admisión

Las estimaciones son de trabajo activo. Completa las dependencias y marca cada casilla al verificar «Hecho cuando». T02 requiere aprobación del cambio de contrato antes de implementar las tareas que dependen de ella. Usa datos ficticios y bases de prueba durante toda la verificación.

## 1. Contrato y almacenamiento

- [x] **T01 · Registrar la referencia de OpenAPI y sus consumidores** — 20 min · RF-1 a RF-9 · Sin dependencias.
  - **Hecho cuando:** el esquema vigente se valida, queda una copia de referencia y están identificados el formulario y los auxiliares de pruebas que consumen el `POST` de apertura.
  - **Referencia.** [OpenAPI vigente](openapi-baseline.yaml), generado con `python manage.py spectacular --validate --fail-on-warn`. Se retiró de la copia el ejemplo de credenciales de acceso. La copia conserva las 38 operaciones de `/api/v1/`. El `POST /api/v1/encounters/` exige `patient_id` de tipo UUID, usa JWT y documenta `201` al crear.
  - **Consumidores directos.** El formulario «Abrir atención» en `src/pages/Patients.tsx` y el auxiliar `open_at` en `clinic/tests/factories.py` del backend envían el `POST`.
  - **Pruebas dependientes.** `clinic/tests/test_workflows.py` y `clinic/tests/test_concurrency.py` usan `open_at`. El recorrido de `tests/workflow.spec.ts` abre la atención desde el formulario de Admisión.
  - **Verificación.** OpenAPI pasó la validación sin advertencias y la copia se validó tras retirar el ejemplo. Pasaron las dos pruebas de T01, una para la copia y el contrato de apertura y otra para el inventario de consumidores.
- [x] **T02 · Acordar el cambio de contrato** — 20 min · RF-1 a RF-9 · Depende de T01.
  - **Hecho cuando:** consta la aprobación de las rutas y los permisos propuestos, de los nuevos campos obligatorios del `POST` y del `400` para la petición anterior que solo envía `patient_id`.
  - **Aprobación.** El usuario autorizó continuar con las tareas restantes tras identificar T02 como la aprobación del contrato descrito en el plan.
- [x] **T03 · Añadir los estados administrativos y la revisión de apertura** — 20 min · RF-1, RF-2, RF-3, RF-4 · Depende de T02.
  - **Hecho cuando:** los modelos declaran ambos estados, el campo admite los dos valores completos y cada historia nueva tiene revisión cero. `finished_at` sigue representando la finalización clínica.
- [x] **T04 · Modelar el resultado de cada solicitud** — 30 min · RF-2 a RF-6, RF-8, RF-9 · Depende de T03.
  - **Hecho cuando:** el modelo declara una referencia única, asociación a actor e historia, acción, datos autorizados y resultado. La restricción parcial impide dos cierres o anulaciones aplicados sobre la misma atención.
- [x] **T05 · Generar y comprobar la migración** — 25 min · RF-1 a RF-6, RF-8 · Depende de T04.
  - **Hecho cuando:** la migración se aplica sobre PostgreSQL de prueba con duplicados anteriores, conserva sus identificadores y estados, inicializa las revisiones en cero y pasa `makemigrations --check --dry-run`.

## 2. Reglas de dominio y operaciones

- [x] **T06 · Definir qué atención está abierta y cuándo se puede abrir otra** — 25 min · RF-1, RF-2, RF-4, RF-6, RF-8 · Depende de T03.
  - **Hecho cuando:** las pruebas de los predicados distinguen los estados abiertos de los terminales y cubren el rechazo por abierta existente o revisión desactualizada.
- [x] **T07 · Definir la elegibilidad del cierre por antigüedad** — 25 min · RF-3, RF-5, RF-7, RF-8 · Depende de T03.
  - **Hecho cuando:** las pruebas con hora de servidor inyectada rechazan 23 h 59 min 59 s y aceptan 24 h, incluso al cruzar medianoche en Lima. Un estado distinto de triaje o signos vitales registrados impiden el cierre.
- [x] **T08 · Definir la elegibilidad de una anulación** — 25 min · RF-4, RF-5, RF-7, RF-8 · Depende de T06.
  - **Hecho cuando:** las pruebas aceptan una referencia abierta o finalizada de la misma historia. Rechazan el objetivo ya evaluado, la misma atención, otra historia, una referencia cerrada o anulada y la falta de confirmación de misma visita.
- [x] **T09 · Reservar la referencia y recuperar el resultado de un reenvío** — 30 min · RF-2, RF-5, RF-6, RF-7, RF-8 · Depende de T05.
  - **Hecho cuando:** un reenvío con el mismo actor, historia y datos devuelve su resultado original. El servicio rechaza reutilizar la referencia con otros datos u otro actor.
- [x] **T10 · Serializar la apertura y actualizar la revisión** — 30 min · RF-2, RF-5, RF-6, RF-8 · Depende de T06 y T09.
  - **Hecho cuando:** el servicio comprueba revisión y abiertas bajo el bloqueo del paciente. Una apertura aplicada crea una atención para Triaje e incrementa la revisión una vez. Un rechazo de dominio queda consultable sin crear una atención.
- [x] **T11 · Aplicar el cierre y registrar su motivo** — 30 min · RF-3, RF-5, RF-6, RF-7, RF-8 · Depende de T07 y T09.
  - **Hecho cuando:** una atención elegible queda cerrada y sale de la cola. El resultado y el registro de auditoría conservan fecha, actor y motivo «Atención abierta por mucho tiempo». Un reenvío no repite la transición ni la auditoría.
- [x] **T12 · Anular el duplicado y conservar la atención válida** — 30 min · RF-4, RF-5, RF-6, RF-7, RF-8 · Depende de T08, T09 y T11.
  - **Hecho cuando:** el servicio bloquea y revalida el objetivo y la referencia. La duplicada sale de la cola con «Error - duplicidad», la válida queda intacta y el resultado y la auditoría identifican cuál se conservó.

## 3. API, integraciones y pruebas de concurrencia

- [x] **T13 · Exponer el historial administrativo por historia** — 30 min · RF-1, RF-2, RF-3, RF-4, RF-7, RF-9 · Depende de T10, T11 y T12.
  - **Hecho cuando:** una consulta autorizada devuelve todas las abiertas junto con la revisión coherente, pagina las terminales y admite el filtro de finalizadas. Las filas muestran sus datos administrativos y el inicio de elegibilidad del cierre, sin campos clínicos.
- [x] **T14 · Actualizar el contrato de apertura y los auxiliares de pruebas** — 30 min · RF-2, RF-6, RF-7, RF-8 · Depende de T02, T10 y T13.
  - **Hecho cuando:** el `POST` valida referencia, revisión y confirmación. Responde `201` al crear, `200` al reenviar una apertura aplicada y `400` a la petición antigua. Los auxiliares obtienen la revisión y usan el contrato nuevo.
- [x] **T15 · Exponer el cierre y la anulación para Admisión** — 25 min · RF-3, RF-4, RF-5, RF-6, RF-7, RF-8 · Depende de T11 y T12.
  - **Hecho cuando:** la ruta acepta ambas acciones, exige referencia y confirmación de misma visita al anular, rechaza motivos enviados por el cliente, documenta los conflictos y devuelve `403` a los roles ajenos.
- [x] **T16 · Exponer el listado y la consulta de solicitudes** — 30 min · RF-2, RF-5, RF-6, RF-7, RF-9 · Depende de T14 y T15.
  - **Hecho cuando:** Admisión puede consultar sus solicitudes por historia. La respuesta diferencia el resultado original del estado actual, y una referencia inexistente, ajena o de otra historia devuelve `404`.
- [x] **T17 · Resolver el guardado obsoleto desde Triaje** — 25 min · RF-3, RF-4, RF-7, RF-8 · Depende de T11, T12 y T15.
  - **Hecho cuando:** al intentar guardar después de un cierre o una anulación, Triaje recibe `409` con `encounter_state_changed` y el estado actual. No se guardan signos vitales y la atención deja de aparecer al consultar la cola.
- [x] **T18 · Proteger las escrituras de Consulta en los nuevos estados** — 25 min · RF-3, RF-4, RF-7, RF-8 · Depende de T14 y T15.
  - **Hecho cuando:** las pruebas rechazan guardar borradores o firmar atenciones cerradas administrativamente o anuladas. Sigue pasando el recorrido clínico autorizado.
- [x] **T19 · Verificar la compatibilidad de FHIR y reportes** — 30 min · RF-3, RF-4, RF-7, RF-8 · Depende de T15.
  - **Hecho cuando:** el validador acepta la exportación autorizada de ambos estados nuevos y una prueba confirma que los reportes siguen usando el cálculo vigente.
  - **Resultado.** Ambos paquetes ficticios pasaron el esquema JSON de FHIR R4 y el validador HL7 con CorePE. Cada uno obtuvo cero errores y tres advertencias. Pasó la regresión de reportes.
- [x] **T20 · Probar la apertura concurrente con la misma revisión** — 30 min · RF-2, RF-6, RF-8 · Depende de T13 y T14.
  - **Hecho cuando:** con conexiones independientes y una historia inicialmente sin abiertas, una solicitud crea una atención y la otra se rechaza. El rechazo por revisión desactualizada también se reproduce si esa atención ya finalizó antes de evaluar la segunda solicitud.
- [x] **T21 · Probar el reenvío concurrente de la misma referencia** — 25 min · RF-2, RF-5, RF-6, RF-8 · Depende de T14, T15 y T16.
  - **Hecho cuando:** dos envíos con la misma referencia producen una sola transición y un solo registro de éxito. El resultado consultado sigue identificando la atención original aunque haya cambiado de estado.
- [x] **T22 · Probar acciones administrativas sobre el mismo objetivo** — 30 min · RF-3, RF-4, RF-5, RF-6, RF-8 · Depende de T15 y T16.
  - **Hecho cuando:** las pruebas de dos cierres, dos anulaciones y cierre frente a anulación confirman una sola transición y una sola auditoría. El rechazo queda consultable.
- [x] **T23 · Probar anulaciones cruzadas** — 20 min · RF-4, RF-5, RF-6, RF-8 · Depende de T15 y T16.
  - **Hecho cuando:** dos solicitudes que pretenden conservar mutuamente la atención que la otra anula dejan una sola anulación aplicada. La otra se rechaza al reevaluar la referencia.
- [x] **T24 · Probar ambos órdenes de la carrera con Triaje** — 30 min · RF-3, RF-4, RF-5, RF-7, RF-8 · Depende de T17.
  - **Hecho cuando:** se fuerza cada orden con conexiones independientes. Si Triaje guarda primero, se conserva su registro. Si Admisión confirma primero, se aplica su acción y el guardado de Triaje se rechaza.

## 4. Interfaz de Admisión y Triaje

- [x] **T25 · Tipar las atenciones y solicitudes del contrato aprobado** — 25 min · RF-1 a RF-9 · Depende de T02.
  - **Hecho cuando:** TypeScript distingue los estados, la revisión, las entradas de apertura y acción y la diferencia entre estado actual y resultado. Compilan los tipos con los nombres acordados en OpenAPI.
- [x] **T26 · Implementar y probar las reglas puras de presentación** — 25 min · RF-1 a RF-7, RF-9 · Depende de T25.
  - **Hecho cuando:** Vitest verifica los bloqueos de apertura, los candidatos que presenta el selector y los mensajes que distinguen resultado aplicado, rechazado y sin confirmar del estado actual.
- [x] **T27 · Consultar el historial y descartar lecturas obsoletas** — 25 min · RF-1, RF-2, RF-4, RF-6, RF-9 · Depende de T13 y T25.
  - **Hecho cuando:** el hook consulta por historia y página, expone carga, error y recarga. Al cambiar de historia, una respuesta tardía de la anterior no aparece en la ficha nueva.
- [x] **T28 · Enviar confirmaciones con una referencia y un contexto fijos** — 30 min · RF-2 a RF-6, RF-9 · Depende de T14, T15, T25 y T27.
  - **Hecho cuando:** el hook fija historia, acción y parámetros al confirmar, genera un UUID una vez y conserva en memoria los envíos pendientes por historia. Cambiar de ficha descarta la confirmación aún sin enviar y mantiene la ya enviada asociada a su origen.
- [x] **T29 · Recuperar y reenviar solicitudes por referencia** — 30 min · RF-2, RF-5, RF-6, RF-7, RF-9 · Depende de T16 y T28.
  - **Hecho cuando:** al volver a una historia se recuperan sus solicitudes registradas. Se puede consultar una referencia conocida y, si están disponibles los datos originales, reenviar con el mismo UUID y contenido. Una respuesta desconocida permanece sin confirmar.
- [x] **T30 · Mostrar el historial en la ficha de Admisión** — 30 min · RF-1, RF-2, RF-3, RF-4, RF-6, RF-7, RF-9 · Depende de T26 y T27.
  - **Hecho cuando:** la ficha separa abiertas e historial paginado, muestra fecha y hora de Lima, identificadores, estados y motivos. Presenta carga, error con recarga y ausencia de abiertas. La ficha médica conserva sus acciones vigentes.
- [x] **T31 · Conectar la apertura y renovar el contador de Triaje** — 25 min · RF-2, RF-3, RF-4, RF-6, RF-9 · Depende de T28, T29 y T30.
  - **Hecho cuando:** se muestra qué atenciones bloquean la apertura. En una ficha verificada sin abiertas se puede confirmar otra visita de forma explícita, incluso con un resultado anterior incierto. El historial y el contador se actualizan tras una operación confirmada.
- [x] **T32 · Mostrar y confirmar el cierre por antigüedad** — 25 min · RF-3, RF-5, RF-7, RF-9 · Depende de T28 y T30.
  - **Hecho cuando:** la acción aparece únicamente en filas elegibles, el diálogo identifica la atención y muestra el motivo fijo, y descartarlo no envía la solicitud.
- [x] **T33 · Incorporar el selector de atención válida** — 25 min · RF-4, RF-7, RF-9 · Depende de T26 y T30.
  - **Hecho cuando:** se distinguen los identificadores, fechas y estados de las posibles referencias. Se recorren las páginas de finalizadas y se conserva por ID la elección al cambiar de página.
- [x] **T34 · Confirmar y enviar la anulación** — 25 min · RF-4, RF-5, RF-7, RF-9 · Depende de T28 y T33.
  - **Hecho cuando:** el diálogo muestra el duplicado, la atención válida y «Error - duplicidad». El envío se habilita al confirmar que corresponden a la misma visita.
- [x] **T35 · Mostrar las solicitudes y el resultado de cada acción** — 25 min · RF-2, RF-5, RF-6, RF-9 · Depende de T26, T29 y T31.
  - **Hecho cuando:** el panel muestra la referencia, el resultado y el estado actual por separado. Se distingue «Consultar resultado» de «Reenviar la misma solicitud» y de «Abrir otra visita».
- [x] **T36 · Adaptar el listado general y el conflicto visible en Triaje** — 25 min · RF-3, RF-4, RF-7, RF-8 · Depende de T17, T18 y T25.
  - **Hecho cuando:** las etiquetas nuevas son legibles y Consulta queda deshabilitada en esos estados. Triaje anuncia el conflicto, descarta la selección obsoleta y vuelve a consultar la cola.
- [x] **T37 · Probar historial y confirmaciones con React Testing Library** — 30 min · RF-1 a RF-7 · Depende de T31, T32, T34 y T35.
  - **Hecho cuando:** pasan los casos de carga, error, vacío, motivos fijos, selección válida y cancelación. El historial y los diálogos muestran información administrativa en español.
- [x] **T38 · Probar cambios de ficha y respuestas tardías con React Testing Library** — 25 min · RF-2, RF-5, RF-6, RF-9 · Depende de T29, T34 y T35.
  - **Hecho cuando:** las pruebas verifican que una ficha nueva no recibe la consulta ni el resultado de la anterior. La confirmación sin enviar se descarta, y la solicitud enviada se recupera con su referencia al regresar.

## 5. Navegador y verificación de entrega

- [x] **T39 · Preparar datos ficticios para Playwright** — 25 min · RF-1 a RF-4, RF-7, RF-8 · Depende de T05.
  - **Hecho cuando:** el ejecutor deja en la base temporal historias sin atenciones, con duplicados heredados, con una atención de 24 horas o más y con una ya evaluada en Triaje. Los recorridos que modifican datos usan historias independientes.
- [x] **T40 · Automatizar el bloqueo de apertura, el cierre y la nueva visita** — 30 min · RF-1, RF-2, RF-3, RF-5, RF-6, RF-7 · Depende de T31, T32 y T39.
  - **Hecho cuando:** Playwright comprueba que una abierta bloquea otra, que el cierre cambia el historial y que se registra una visita distinta solo con una nueva confirmación. El recorrido abarca una ventana amplia y una estrecha.
- [x] **T41 · Automatizar la anulación de un duplicado** — 25 min · RF-4, RF-5, RF-7, RF-8 · Depende de T34 y T39.
  - **Hecho cuando:** Playwright selecciona la atención que se conserva, verifica el motivo y confirma la anulación de la duplicada. La válida sigue intacta en el historial y la duplicada desaparece de la cola.
- [x] **T42 · Automatizar la recuperación ante una respuesta perdida** — 30 min · RF-2, RF-5, RF-6 · Depende de T31, T35 y T39.
  - **Hecho cuando:** Playwright oculta una respuesta después de que Django procesa la solicitud, observa «Resultado sin confirmar» y recupera el resultado original. El reenvío con la misma referencia no crea otra atención.
- [x] **T43 · Automatizar el cambio de historia durante una operación** — 25 min · RF-1, RF-5, RF-6, RF-9 · Depende de T34, T35 y T39.
  - **Hecho cuando:** Playwright cambia de ficha antes y después de confirmar. El primer cambio descarta el diálogo, y el segundo mantiene el resultado únicamente en la ficha original.
- [x] **T44 · Automatizar el rechazo del formulario obsoleto de Triaje** — 25 min · RF-3, RF-4, RF-7, RF-8 · Depende de T32, T36 y T39.
  - **Hecho cuando:** con Admisión y Triaje en sesiones independientes, Playwright comprueba que un formulario abierto antes de la acción administrativa muestra la alerta al guardar y que la cola se refresca sin esa atención.
- [x] **T45 · Revisar el diálogo y las tablas con teclado y tacto** — 20 min · RF-1, RF-3, RF-4, RF-5, RF-9 · Depende de T40, T41 y T43.
  - **Hecho cuando:** en anchos amplio y estrecho pueden alcanzarse los campos, las confirmaciones y la última columna. El foco vuelve al control correspondiente y el desbordamiento horizontal queda dentro de la tabla.
- [x] **T46 · Validar y comparar el contrato OpenAPI** — 20 min · RF-1 a RF-9 · Depende de T01, T02, T13, T14, T15, T16 y T17.
  - **Hecho cuando:** `python manage.py spectacular --validate --fail-on-warn` pasa y la comparación con T01 muestra los cambios acordados en operaciones, estados, permisos y respuestas.
  - **Resultado.** Validación sin advertencias. El contrato pasa de 38 a 42 operaciones, con cuatro nuevas y tres actualizadas. Se conservaron todas las rutas previas y el nombre `StatusEnum`.
- [x] **T47 · Ejecutar la regresión del backend sobre PostgreSQL** — 25 min · RF-1 a RF-9 · Depende de T18 a T24 y T46.
  - **Hecho cuando:** pasan `python manage.py makemigrations --check --dry-run` y `python manage.py test`, incluidas las pruebas de concurrencia, permisos y compatibilidad de Consulta, FHIR y reportes.
  - **Resultado.** 26 pruebas aprobadas con una base de prueba de PostgreSQL. Django indicó que no faltan migraciones y comprobó que la migración conserva los duplicados heredados.
- [x] **T48 · Ejecutar la regresión completa del frontend** — 25 min · RF-1 a RF-9 · Depende de T37, T38 y T40 a T44.
  - **Hecho cuando:** pasan `npm.cmd run build`, `npm.cmd test` y `npm.cmd run test:e2e` con Django y PostgreSQL de prueba, incluido el recorrido clínico previo.
  - **Resultado.** Compilación correcta, 40 pruebas de Vitest y 16 de Playwright aprobadas. El recorrido clínico previo y la comprobación del foco tras confirmar también pasaron.
- [x] **T49 · Revisar cobertura y cerrar la entrega** — 20 min · RF-1 a RF-9 · Depende de T45 a T48.
  - **Hecho cuando:** cada criterio de la especificación tiene una verificación satisfactoria, las evidencias compartidas excluyen datos clínicos, credenciales y tokens, y `MEMORY.md` registra los comandos, resultados y pendientes que correspondan.
  - **Cobertura.** RF-1 y RF-9 con historial, carga fallida y cambio de ficha. RF-2 y RF-6 con aperturas simultáneas, doble clic, reenvío y recuperación tras una respuesta perdida. RF-3 a RF-5 con límite de 24 horas, motivos fijos, conservación de la atención válida y auditoría única. RF-7 y RF-8 con permisos, cola de Triaje, acciones simultáneas y rechazos al reevaluar el estado.
  - **Revisión visual.** Chrome DevTools a 1366 y 320 px. Playwright comprobó teclado, tacto emulado, foco y desplazamiento interno de la tabla. Se usaron datos ficticios.
  - **Pendiente de puesta en marcha.** Aplicar la migración en la base de trabajo y actualizar juntos el frontend y el backend. La verificación usó bases temporales.
