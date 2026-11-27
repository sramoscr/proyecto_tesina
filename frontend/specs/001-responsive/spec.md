# Especificación 001 — Plataforma adaptable a distintos tamaños de pantalla

## Contexto y objetivo

La plataforma se diseñó inicialmente para escritorio. En una laptop, el desplazamiento de la vista puede arrastrar la navegación lateral. En una pantalla estrecha, el menú puede ocupar espacio que el personal necesita para completar sus tareas. Esta mejora adapta todas las pantallas existentes y mantiene accesibles las acciones de cada rol.

## Usuarios

- Personal de Administración, Admisión, Triaje, Medicina, Laboratorio, Radiología, Ecografía, Farmacia y Jefatura.
- Cualquier persona que use el acceso, el cambio de contraseña o los diálogos de sesión en la demo.

## Historias de usuario

- Como integrante del personal que usa una laptop, quiero que mis opciones estén siempre a la vista mientras recorro una tabla o un formulario largo.
- Como integrante del personal que usa un celular o una ventana estrecha, quiero abrir la navegación cuando la necesite y elegir por separado qué recurso consultar.
- Como usuario que revisa una tabla en una pantalla estrecha, quiero alcanzar todas sus columnas y acciones sin desplazar el resto de la pantalla horizontalmente.
- Como usuario que está completando un formulario o atendiendo un diálogo, quiero poder hacerlo en cualquier tamaño y conservar mi trabajo si cambia el espacio disponible.

## Requisitos funcionales

El ancho se mide en el área visible de la página, en píxeles con el zoom aplicado. El umbral de 1024 px separa ambas disposiciones cuando la altura permite mostrar la navegación fija.

| ID | Requisito | Criterios de aceptación en notación EARS |
|---|---|---|
| RF-1 | Navegación fija en vistas amplias | **Mientras** el área visible mida al menos 1024 px de ancho y quepan todas las opciones del rol según RF-2, la plataforma deberá mostrar una barra lateral izquierda fija, sin desplazamiento propio. **Cuando** se desplace el contenido principal en esta disposición, la barra deberá permanecer en el mismo lugar. |
| RF-2 | Prioridad del menú cuando falta altura | **Si** la barra fija completa supera la altura disponible, la plataforma deberá ocultar únicamente los elementos necesarios, en este orden: logo secundario, calendario, enlaces institucionales y hora. **Cuando** vuelva a haber espacio, deberá recuperar los elementos en orden inverso. **Mientras** un recurso esté oculto en la barra fija, no habrá un acceso alternativo en esa disposición. **Si** aun sin los elementos auxiliares no caben todas las opciones del rol, deberá activarse el menú plegable de RF-3. |
| RF-3 | Menú plegable | **Mientras** el ancho sea inferior a 1024 px o no quepan las opciones del rol según RF-2, la plataforma deberá ofrecer un botón de tres líneas con el nombre accesible «Abrir menú». **Cuando** se entre en esta disposición, el menú deberá empezar cerrado. **Cuando** se abra, deberá mostrar en texto las opciones autorizadas del rol, «Calendario», «Hora de Lima», «Enlaces institucionales» y «Cerrar sesión». **Si** el contenido abierto supera la altura disponible, deberá poder recorrerse verticalmente sin mover el contenido principal. |
| RF-4 | Consulta de recursos auxiliares | **Cuando** se elija un recurso auxiliar, el menú deberá mostrar únicamente el recurso seleccionado en lugar del listado y llevar el foco a su control «Volver al menú». **Cuando** el usuario vuelva al listado, el foco deberá regresar a la opción que abrió el recurso. |
| RF-5 | Apertura, cierre y foco del menú | **Cuando** se abra el menú, deberá mostrarse el listado, el foco deberá entrar en él y el contenido de fondo deberá quedar sin interacción. **Cuando** el usuario use el control de cierre o presione Escape con el menú o un recurso abierto, la plataforma deberá cerrar el menú completo y devolver el foco al botón de apertura. **Cuando** se elija una vista del rol, deberá cerrarse el menú y llevar el foco al encabezado de la vista seleccionada. |
| RF-6 | Tablas con desplazamiento localizado | **Si** una tabla no cabe en el ancho visible, la plataforma deberá conservar todas sus columnas y acciones y permitir alcanzar la última columna y sus controles mediante tacto y teclado. El desplazamiento horizontal deberá ocurrir dentro de la tabla. **Cuando** una acción de la tabla abra un cuadro de opciones junto a un borde, sus opciones deberán quedar visibles y utilizables sin recorte. |
| RF-7 | Formularios, acceso y diálogos adaptables | **Mientras** se muestre cualquier pantalla existente, los textos deberán poder leerse sin superponerse ni recortarse y los campos, mensajes y acciones deberán poder alcanzarse mediante tacto y teclado. **Si** el teclado virtual o la altura disponible ocultan parte de un formulario o diálogo, la plataforma deberá permitir desplazar su contenido hasta el campo enfocado, el mensaje asociado y la acción de continuar o cerrar. |
| RF-8 | Continuidad al cambiar el tamaño | **Cuando** cambie la orientación, el tamaño de la ventana o el zoom y la sesión siga vigente, la plataforma deberá conservar la vista activa, los valores escritos y los mensajes de error que aún correspondan. **Cuando** se pase a la barra fija con el menú o un recurso abierto, deberá cerrarse ese panel y el foco deberá pasar a la opción activa de la barra o, si no existe, al encabezado principal. **Cuando** se pase al menú plegable y el foco estuviera en la barra, deberá pasar al botón de apertura. |
| RF-9 | Permisos y prioridad de los diálogos | **Mientras** la sesión esté vigente, la plataforma deberá mostrar solo las acciones autorizadas del rol. **Cuando** aparezca un diálogo con el menú abierto, el diálogo deberá recibir el foco y tener prioridad sobre el menú y el contenido de fondo. **Mientras** esté abierto el aviso de inactividad, el foco deberá permanecer en el aviso aunque cambie la disposición. **Cuando** se cierre un diálogo y la sesión siga vigente, el foco deberá volver al control que lo abrió o, para el aviso automático, al último control enfocado, siempre que siga visible y habilitado. Si ese control ya no está disponible, el foco deberá volver al menú si sigue abierto o al encabezado de la vista. **Si** el cambio a barra fija cerró el menú durante el aviso, al continuar la sesión el encabezado tendrá prioridad sobre la opción activa de la barra. **Si** la sesión termina durante un cambio de tamaño o con cualquier panel abierto, el cierre de sesión deberá prevalecer y la pantalla de acceso deberá reemplazar la vista protegida y sus valores escritos. |

## Requisitos no funcionales

- La interfaz deberá mantener el idioma español y la identidad visual del Centro de Salud Villa del Norte.
- La navegación y las acciones deberán poder usarse con tacto y teclado, con foco visible y controles reconocibles sin depender solo del color.
- Las vistas deberán seguir siendo utilizables al aumentar el zoom al 200 %. El desplazamiento horizontal se limita a las tablas que lo necesiten.
- La revisión y las evidencias deberán usar datos ficticios y excluir credenciales, tokens y datos clínicos de capturas y registros compartidos.

## Casos límite

- Una laptop de poca altura prioriza todas las opciones del rol. Si dejan de caber incluso sin recursos auxiliares, el menú plegable sigue accesible.
- Al rotar una tablet con un recurso auxiliar abierto o un formulario en curso, se aplican las reglas de foco de RF-8 y se conservan los datos mientras la sesión siga vigente.
- Una tabla con nombres o identificadores largos mantiene accesibles su última columna y sus acciones por tacto y teclado. Una tabla vacía conserva su mensaje.
- Si falla una solicitud y el teclado virtual está abierto, los valores se conservan mientras la sesión sea válida. El usuario puede llegar al error y a las acciones de recuperación que contemple el flujo.
- Con el menú o un recurso abierto, el aviso de inactividad captura el foco y permite continuar o cerrar la sesión. Si esta vence al rotar o redimensionar, se aplica el cierre de RF-9.

## Fuera de alcance

- Crear una aplicación móvil nativa o añadir nuevas funciones clínicas o administrativas.
- Cambiar los permisos, las reglas de sesión, los datos de las tablas o el significado de los reportes.

## Criterios de finalización

- Revisar el acceso, el cambio de contraseña, los diálogos y las nueve vistas internas. Incluir 320 × 568 y 568 × 320, 768 × 1024 y 1024 × 768, y 1280 × 720. Comprobar el cambio entre 1023 y 1024 px con altura suficiente y reducir progresivamente la altura en una ventana amplia hasta comprobar los dos comportamientos de RF-2.
- Verificar con tacto, teclado y zoom al 200 % la última columna de una tabla ancha, sus acciones junto a los bordes, un formulario con error y teclado virtual, el foco al entrar y salir del menú, y el aviso de inactividad.
- La compilación y la suite de Vitest deberán pasar. Se añadirán o actualizarán pruebas para los cambios de comportamiento. Playwright deberá verificar la navegación autorizada de los nueve roles, un recorrido de Admisión a Consulta, y el cambio de disposición con menú, formularios y sesión en curso.
- Comprobar que se conserva el contrato OpenAPI y que las revisiones y evidencias usan datos ficticios y carecen de datos clínicos, credenciales y tokens.

## Dudas abiertas

Ninguna tras la revisión de QA.
