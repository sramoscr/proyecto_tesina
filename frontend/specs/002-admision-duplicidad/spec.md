# Especificación 002 — Prevención de atenciones duplicadas en Admisión

## Contexto y objetivo

Admisión dispone de un listado general de atenciones. Al revisar una historia clínica, la ficha del paciente no indica si ya tiene una atención abierta ni cuándo se inició. Esto dificulta reconocer una atención existente antes de enviar al paciente a Triaje.

La ficha deberá mostrar las atenciones de la historia seleccionada, impedir una nueva apertura mientras exista otra abierta y permitir resolver atenciones antiguas o duplicadas que todavía no han iniciado el triaje. Una visita legítima posterior podrá registrarse aunque ya exista una atención finalizada ese día.

## Usuarios

- **Admisión.** Consulta el historial administrativo, abre atenciones y resuelve cierres por antigüedad o anulaciones por duplicidad cuando corresponde.
- **Triaje.** Recibe las nuevas atenciones y consulta su cola sin incluir las cerradas por antigüedad ni las anuladas.

## Historias de usuario

- Como integrante de Admisión, quiero ver el estado y la fecha de las atenciones de una historia clínica para saber si ya hay una abierta antes de registrar otra visita.
- Como integrante de Admisión, quiero cerrar con un motivo una atención que lleva 24 horas o más pendiente de triaje para poder abrir una nueva si corresponde.
- Como integrante de Admisión, quiero identificar cuál atención corresponde a la visita y anular las duplicadas que aún no tienen signos vitales registrados para retirar de la cola solo los registros erróneos.
- Como integrante de Triaje, quiero recibir una sola atención por apertura y que las atenciones cerradas o anuladas dejen de aparecer en mi cola.

## Requisitos funcionales

Se considera **abierta** una atención pendiente de triaje, en consulta o pendiente de resultados. **Cerrada por antigüedad** y **Anulada por duplicidad** distinguen acciones administrativas de una atención **Finalizada** por el flujo clínico. El plazo de 24 horas se mide desde la apertura, por tiempo transcurrido. Las fechas y horas se muestran según la hora de Lima.

Una **solicitud** es una confirmación concreta de apertura, cierre o anulación. Admisión puede usar su referencia para consultar el resultado desde la historia correspondiente, aunque se pierda la respuesta o cambie el estado de la atención. Un doble clic o un reenvío de la misma confirmación se considera la misma solicitud. Una apertura iniciada y confirmada expresamente para otra visita es una solicitud nueva.

| ID | Requisito | Criterios de aceptación en notación EARS |
|---|---|---|
| RF-1 | Consulta por historia clínica | **Cuando** Admisión seleccione una historia clínica, la plataforma deberá distinguir sus atenciones abiertas del resto del historial administrativo y mostrar un identificador, la fecha y hora de apertura y el estado de cada atención. Para las cerradas por antigüedad o anuladas por duplicidad, deberá mostrar también la fecha y hora de la acción y su motivo. **Si** la consulta se completa y no hay atenciones abiertas, deberá indicarlo expresamente. |
| RF-2 | Prevención de nuevas aperturas duplicadas | **Mientras** exista al menos una atención abierta, la plataforma deberá impedir otra apertura en esa historia clínica e identificar las atenciones que la bloquean. **Cuando** la plataforma acepte una nueva solicitud de apertura, tras verificar que no hay ninguna abierta, deberá crear una sola atención pendiente de triaje. Las atenciones finalizadas, cerradas o anuladas permiten registrar una visita posterior, incluso el mismo día. **Si** dos solicitudes de apertura nuevas para la misma historia compiten antes de que se resuelva la primera, como máximo una podrá crear una atención. **Si** hay una solicitud anterior sin resultado confirmado, Admisión podrá iniciar otra solo tras comprobar que no queda ninguna abierta y confirmar expresamente que es una visita distinta. La solicitud anterior seguirá consultable con su propia referencia. |
| RF-3 | Cierre por antigüedad | **Si** una atención sigue pendiente de triaje, carece de signos vitales registrados y han transcurrido al menos 24 horas desde su apertura, Admisión deberá poder cerrarla. El motivo fijo es «Atención abierta por mucho tiempo». **Cuando** el cierre se aplique, la atención deberá quedar cerrada por antigüedad y salir de la cola de triaje. **Si** era la última abierta, Admisión podrá iniciar otra mediante una confirmación independiente. |
| RF-4 | Anulación de duplicados | **Si** Admisión identifica varias atenciones de una misma visita, deberá revisar sus fechas, horas e identificadores, seleccionar la duplicada y elegir otra atención de la misma historia que esté abierta o finalizada como la válida. Admisión deberá confirmar expresamente que ambas corresponden a la misma visita. **Cuando** se aplique la anulación, la plataforma deberá anular solo la duplicada, siempre que siga pendiente de triaje y sin signos vitales registrados, retirarla de la cola y conservar intacta la válida. El motivo fijo es «Error - duplicidad». **Si** hay más duplicadas elegibles, Admisión podrá revisarlas una por una. El plazo de 24 horas se aplica al cierre por antigüedad. |
| RF-5 | Confirmación y trazabilidad | **Cuando** Admisión vaya a confirmar un cierre o una anulación, la plataforma deberá mostrar la historia clínica, la atención elegida, la acción y su motivo fijo. En una anulación deberá identificar también la atención que se conserva. El motivo deberá aceptarse al confirmar la acción. **Si** Admisión descarta la confirmación o se intenta registrar un motivo distinto del previsto para esa acción, la atención deberá conservar su estado. **Cuando** se aplique un cierre o una anulación, deberá quedar registrado una sola vez qué ocurrió, cuándo, quién lo realizó y por qué. Se conservará la apertura original y, en una anulación, la referencia a la atención válida. |
| RF-6 | Consulta del estado y del resultado | **Si** no se puede consultar el estado de las atenciones, la plataforma deberá indicarlo y permitir una nueva consulta. La apertura solo se habilitará cuando se pueda verificar que no hay atenciones abiertas. **Cuando** Admisión consulte o reenvíe una solicitud, la plataforma deberá tratarla como la misma operación y mostrar si se aplicó o se rechazó, si ya está resuelta. Si se abrió una atención, deberá identificarla, incluso si ya cambió de estado. Deberá mostrar por separado el resultado de la solicitud y el estado actual. **Si** sigue sin poder comprobarse el resultado, deberá indicarse «Resultado sin confirmar». El estado actual por sí solo no deberá presentarse como confirmación de éxito o rechazo de esa solicitud. |
| RF-7 | Límites de Admisión | **Mientras** una atención ya tenga signos vitales registrados, haya avanzado a consulta o espera de resultados, o esté finalizada, Admisión podrá consultar su estado administrativo. Las acciones de cierre por antigüedad y anulación por duplicidad estarán disponibles exclusivamente para Admisión y solo sobre atenciones elegibles. **Si** no se identifica otra atención válida de la misma visita, la plataforma deberá impedir la anulación por duplicidad. |
| RF-8 | Acciones concurrentes | **Cuando** se vaya a aplicar un cierre o una anulación, la plataforma deberá comprobar el estado vigente de la atención objetivo y, para una anulación, de la atención elegida para conservar. **Si** el registro de Triaje y una acción de Admisión compiten, o si dos acciones de Admisión compiten por modificar la misma atención, prevalecerá la primera operación válida que se aplique. La otra se rechazará si su atención dejó de ser elegible y se informará el estado actualizado. **Si** dos anulaciones pretenden anular cada una la atención que la otra elige conservar, se aplicará como máximo una. La otra se rechazará porque su referencia ya está anulada. |
| RF-9 | Cambio de historia clínica | **Cuando** Admisión cambie de historia clínica antes de confirmar una acción, la plataforma deberá descartar esa confirmación. **Si** cambia de historia mientras una consulta o una solicitud confirmada está pendiente, cualquier resultado deberá quedar asociado únicamente a la historia original. La ficha seleccionada deberá mostrar sus propios datos y confirmaciones. Al regresar a la historia original, Admisión podrá volver a consultar el resultado de su solicitud. |

## Requisitos no funcionales

- Los estados, las instrucciones y los mensajes de resultado deberán estar en español y distinguir las acciones por su texto.
- La ficha y sus confirmaciones deberán poder usarse con teclado y tacto en las disposiciones admitidas por la plataforma.
- El historial y las confirmaciones de Admisión deberán limitarse a información administrativa. Los motivos se tomarán exclusivamente de los textos fijos de cada acción. Las verificaciones deberán usar datos ficticios y excluir datos clínicos, credenciales y tokens de las evidencias compartidas.

## Casos límite

- Una atención con 23 horas, 59 minutos y 59 segundos todavía no es elegible para el cierre por antigüedad. A las 24 horas será elegible si sigue pendiente de triaje y sin signos vitales, aunque la fecha local haya cambiado antes.
- Una atención abierta desde un día anterior sigue bloqueando nuevas aperturas. Si ya pasó a consulta o espera de resultados, Admisión puede verla y la restricción sigue vigente hasta que esa atención deje de estar abierta.
- La atención válida de la visita puede haber avanzado o haber finalizado. Una cerrada por antigüedad o anulada queda excluida como referencia. La coincidencia de fecha o paciente por sí sola es insuficiente para declarar una duplicidad.
- Si Triaje guarda primero, el cierre o la anulación se rechaza. Si se aplica primero la acción de Admisión, Triaje recibe un aviso de que cambió el estado, la atención sale de la cola y los signos vitales de ese intento no se guardan, aunque el formulario ya estuviera abierto.
- Si una apertura se creó y finalizó antes de que se consultara la respuesta perdida, el reenvío de esa misma solicitud devuelve el resultado de la apertura original. Una apertura para una visita distinta se registra únicamente con otra confirmación y previa comprobación de que no queda ninguna abierta.
- Si Admisión cierra con éxito la última atención abierta y falla la apertura posterior, el cierre permanece registrado. Cada solicitud conserva su propio resultado.

## Fuera de alcance

- Cierre automático por tiempo, selección automática de la atención válida y anulación masiva.
- Cambio de las transiciones clínicas, edición de signos vitales o notas, borrado o fusión de historiales y reapertura de atenciones cerradas o anuladas.
- Cambios en los indicadores y reportes de Jefatura.

## Criterios de finalización

- Verificar la ficha con una historia sin atenciones, otra con varias abiertas y otra con historial finalizado, cerrado y anulado. Comprobar fechas, estados y motivos sin mostrar información clínica.
- Verificar que dos aperturas simultáneas, un doble clic y el reenvío de una solicitud cuya respuesta se perdió producen como máximo una nueva atención. Comprobar el reenvío aun si la atención original ya finalizó. Verificar también que una visita distinta puede abrirse con confirmación expresa cuando no queda ninguna abierta, incluso si sigue sin confirmarse el resultado anterior.
- Verificar el cierre justo antes y justo al cumplirse 24 horas. Comprobar que ambos motivos fijos se muestran en su acción y en el historial. Descartar la confirmación o intentar modificar el motivo deberá conservar el estado de la atención.
- Verificar que la anulación conserva la atención elegida y retira solo el duplicado de la cola. Probar una referencia abierta, otra finalizada y el rechazo de una referencia cerrada o anulada. Comprobar que un reenvío de la misma acción no multiplica el registro del cierre o la anulación.
- Verificar dos cierres, dos anulaciones y un cierre frente a una anulación sobre la misma atención. Probar también dos anulaciones que intentan conservar mutuamente la atención que la otra anula y ambos órdenes de confirmación entre Triaje y Admisión.
- Verificar una consulta fallida, una respuesta perdida seguida de una acción de otra persona y un cambio de paciente antes y después de confirmar. Comprobar que se distinguen el resultado de la solicitud y el estado actual, y que cada respuesta se muestra en la historia correspondiente.
- Comprobar, antes de habilitar la funcionalidad, que el contrato de la plataforma refleja los estados, permisos, acciones y resultados de la especificación. Verificar que los demás roles conservan sus permisos vigentes.

## Dudas abiertas

- [NECESITA ACLARACIÓN] Cómo se contabilizarán las atenciones cerradas por antigüedad o anuladas por duplicidad en los indicadores de Jefatura. Esta decisión corresponde a una revisión de reportes fuera del alcance de esta versión.
