# OR27 v3 · Integración de clientes adicionales

Equipo Windows, pruebas locales del 13 de diciembre de 2026. El [catálogo operativo](perfiles_adicionales.json) complementa las [fichas anteriores](adicionales.md). Las pruebas solicitaron el nombre de un archivo y la palabra «Diseño» en un objeto JSON. Los procesos se lanzaron en carpetas temporales, sin invocar la consola a través de archivos por lotes. Los adaptadores se encuentran en [cli_adicionales.py](../app/cli_adicionales.py).

## OpenCode 1.19.3

El catálogo devuelto por `opencode models zai-coding-plan --pure` incluye `glm-5.3-flash`, `glm-5.3` y `glm-5.4`. Las selecciones de la configuración anterior, `glm-5.2` y `glm-4.7`, fallaron al ejecutarlas y no están en ese catálogo.

La prueba con `zai-coding-plan/glm-5.3-flash` devolvió el JSON exacto en 34 segundos. Se verificó con `debug config` que el cliente aplica el ajuste temporal `OPENCODE_CONFIG_CONTENT={"permission":{"*":"deny"}}`. Se usó `run --pure --format json -m zai-coding-plan/glm-5.3-flash` con entrada estándar. OR27 comprueba el estado de los eventos, descarta intentos de herramientas, exige que el cierre indique `stop` y valida el objeto completo recibido en los eventos de texto. Si se informa `part.cost`, se conserva como estimación del proveedor.

Una segunda llamada real desde el adaptador de OR27 superó la validación del contrato de entrega de archivos. El contenido devuelto para `prueba.txt` coincidió exactamente con «Diseño». El proveedor informó costo cero en esa prueba, sin confirmar el consumo de la suscripción.

La configuración de permisos depende de la versión instalada. Antes de cambiarla se debe comprobar el resultado del perfil efectivo. Consultar [configuración de OpenCode](https://opencode.ai/docs/config/) y [permisos](https://opencode.ai/docs/permissions/).

## CodeBuddy 2.133.1

La selección `default-model` logró devolver los datos exactos en 125 segundos. Se deja en reserva para solicitudes explícitas porque el alias no identifica una familia estable. Se usa la entrada Node del paquete para conservar el argumento vacío de `--tools`. También se emplean `--strict-mcp-config`, `--permission-mode dontAsk`, `--no-session-persistence`, `--setting-sources project`, `--output-format json` y `--max-turns 3`. El directorio de proyecto se crea vacío y es temporal.

En este perfil, `--json-schema` provocó una respuesta explicando que el asistente no tenía la herramienta de salida estructurada. Por eso OR27 incorpora el esquema a la petición y comprueba localmente el contenido del último objeto de tipo `result` del arreglo. Se rechazan intentos de herramienta y resultados sin contenido aunque el proceso devuelva código cero. `gemini-2.5-flash` no produjo contenido y `gemini-3.5-flash` fue rechazado por el proveedor para este plan.

## Adaptadores pendientes de acceso

- **GitHub Copilot CLI 1.0.5**. Se probó el ejecutable nativo con las herramientas filtradas y los servidores MCP integrados desactivados. Tanto `gpt-5-mini` como `gpt-4.1` finalizaron sin datos. El registro de la segunda prueba indicó que no había un modelo compatible disponible. El lector JSONL queda sin habilitar en la selección. El cliente recibe el texto por argumento y tiene un límite práctico de longitud en Windows.
- **Muse Code 0.1.0, compilación R708.1**. Se confirmó en Ubuntu bajo WSL. `exec --json` permite un archivo temporal como entrada, restringir escritura, shell y herramientas web, limitar pasos y omitir el registro de sesión. El proveedor local de eco confirmó la forma del evento `run.terminal.completed`. El proveedor real predeterminado, Meta, no produjo una respuesta terminal válida en las pruebas con 90 y 120 segundos. El eco se excluye como prueba de calidad o disponibilidad. La ficha usa `meta` como referencia al proveedor, sin atribuir un modelo concreto.
- **Z.ai de Guizmo 0.3.5**. El código instalado en `dist/index.js` transforma el límite cero de rondas en 400 mediante `parseInt(options.maxToolRounds) || 400`. Se excluye del trabajo sin herramientas. El perfil de OpenCode con GLM constituye otra vía comprobada a esta familia.
- **OpenClaw 2026.1.30**. No se encontró una configuración local de agente y modelo para este equipo. La pasarela requiere configurar un agente y confirmar permisos antes de evaluar su respuesta. No se iniciaron sesiones ni se enviaron mensajes a canales externos.

Los límites de espera de OR27 son 180 segundos para OpenCode y CodeBuddy, 150 para Copilot y 140 para Muse, con un límite adicional de 120 dentro de WSL. Los perfiles no verificados se registran para diagnóstico y quedan fuera de selección. Los proveedores pueden cambiar sus catálogos, cuotas y condiciones de acceso.
