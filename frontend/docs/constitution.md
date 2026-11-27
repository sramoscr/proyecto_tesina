# Constitución del frontend — Centro de Salud Villa del Norte

1. **Stack simple.** Usa React, Vite, TypeScript y Tailwind. Reutiliza lo existente y justifica cualquier dependencia nueva antes de incorporarla.
2. **Spec y código alineados.** Antes de cambiar el comportamiento, acuerda el cambio en la spec y comprueba que respete el contrato OpenAPI.
3. **Lógica separada de la interfaz.** Los componentes presentan datos y capturan acciones. Las reglas reutilizables se prueban fuera de la interfaz. Django decide permisos y transiciones clínicas.
4. **Pruebas según el impacto.** Todo cambio de código debe compilar y pasar Vitest. Si cambia el comportamiento, añade o actualiza una prueba. Si afecta sesión o flujos por rol, ejecuta Playwright.
5. **Datos protegidos.** Usa datos ficticios en demos y pruebas. Mantén el token de acceso en memoria. Guarda en el navegador solo la renovación y los metadatos de sesión. Excluye datos clínicos y credenciales de registros y evidencias.
6. **Idioma coherente.** Escribe identificadores en inglés y textos de interfaz, comentarios y documentación en español. Conserva los nombres de campos de la API.
