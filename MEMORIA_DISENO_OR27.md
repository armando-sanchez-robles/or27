# Memoria Viva de OR27 · Índice

**Última actualización:** 2026-12-28
**Estado operativo:** **`OR27 v7.1.0` (`ADR-048`)** · base vigente en Cloud SQL (`ADR-049`) · auditoría sellada con ancla en GCS (`ADR-050`) · 57 suites offline · Iteración 16 en ejecución ([PLAN_ITERACION_16.md](PLAN_ITERACION_16.md)).
**Estado de sesión y comandos de operación:** [RECORDATORIO_SESION.md](RECORDATORIO_SESION.md)

> Este archivo es solo el mapa. El contenido vive en `docs/memoria/`, un tema por archivo. **Lee este índice y después únicamente los archivos que tu tarea necesite.**

## Qué leer según la tarea

| Si vas a… | Lee |
|---|---|
| Entender qué es OR27 y sus dos metas | [vision_y_metas.md](docs/memoria/vision_y_metas.md) |
| Tocar arquitectura, GCP o el flujo general | [arquitectura/plano_general_gcp.md](docs/memoria/arquitectura/plano_general_gcp.md) |
| Trabajar con un proveedor o CLI concreto | [arquitectura/suscripciones/](docs/memoria/arquitectura/suscripciones/) (un archivo por suscripción) |
| Cambiar o consultar una decisión | [adr/README.md](docs/memoria/adr/README.md) → el `ADR-0NN` concreto |
| Saber qué tareas admite y el alcance del sandbox | [capacidades_y_sandbox.md](docs/memoria/capacidades_y_sandbox.md) |
| Continuar el trabajo en curso | Última entrada de la [bitácora reciente](docs/memoria/bitacora/2026-12-26_a_31_revisiones_profundas_e_iteraciones_14_a_16.md) y [PLAN_ITERACION_16.md](PLAN_ITERACION_16.md) |
| Corregir hallazgos de las revisiones | [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](MEJORAS_REVISION_PROFUNDA_2026-12-28.md) (vigente) · [27-dic](MEJORAS_REVISION_PROFUNDA_2026-12-27.md) · [26-dic](MEJORAS_REVISION_PROFUNDA_2026-12-26.md) |
| Proponer o retomar una idea | [backlog/README.md](docs/memoria/backlog/README.md) → archivo del tema |
| Preparar una demostración | [guia_demo_entrevistas.md](docs/memoria/guia_demo_entrevistas.md) |
| Investigar cómo se llegó a algo | [sesiones/](docs/memoria/sesiones/) (historial por tema) y bitácoras anteriores |

## Mapa de archivos

| Área | Archivos |
|---|---|
| Visión | [vision_y_metas.md](docs/memoria/vision_y_metas.md) |
| Arquitectura | [plano_general_gcp.md](docs/memoria/arquitectura/plano_general_gcp.md) · [estado_operativo_detallado.md](docs/memoria/estado_operativo_detallado.md) |
| Suscripciones | [claude_max](docs/memoria/arquitectura/suscripciones/claude_max.md) · [chatgpt_pro_codex](docs/memoria/arquitectura/suscripciones/chatgpt_pro_codex.md) · [kimi_allegro](docs/memoria/arquitectura/suscripciones/kimi_allegro.md) · [qwencloud](docs/memoria/arquitectura/suscripciones/qwencloud.md) · [zai_glm](docs/memoria/arquitectura/suscripciones/zai_glm.md) · [minimax](docs/memoria/arquitectura/suscripciones/minimax.md) · [xai_grok](docs/memoria/arquitectura/suscripciones/xai_grok.md) · [mistral_vibe](docs/memoria/arquitectura/suscripciones/mistral_vibe.md) |
| Decisiones | [adr/](docs/memoria/adr/README.md): `ADR-001` a `ADR-051`, un archivo cada uno |
| Capacidades | [capacidades_y_sandbox.md](docs/memoria/capacidades_y_sandbox.md) |
| Bitácora | [13–21 dic · base y migración GCP](docs/memoria/bitacora/2026-12-13_a_21_base_determinista_y_migracion_gcp.md) · [22–25 dic · federación, proveedores y #empresas](docs/memoria/bitacora/2026-12-22_a_25_federacion_proveedores_y_empresas.md) · [26–31 dic · revisiones e Iteraciones 14–16](docs/memoria/bitacora/2026-12-26_a_31_revisiones_profundas_e_iteraciones_14_a_16.md) |
| Backlog | [núcleo y remediaciones](docs/memoria/backlog/nucleo_calidad_y_remediaciones.md) · [proveedores](docs/memoria/backlog/proveedores_y_suscripciones.md) · [#empresas](docs/memoria/backlog/empresas_gemelos_organizacionales.md) · [integraciones](docs/memoria/backlog/integraciones_y_capacidades.md) · [seguridad y alineación](docs/memoria/backlog/seguridad_y_alineacion.md) |
| Historial de sesiones | [núcleo e iteraciones](docs/memoria/sesiones/nucleo_e_iteraciones.md) · [evaluación y baterías](docs/memoria/sesiones/evaluacion_y_baterias.md) · [proveedores e integraciones](docs/memoria/sesiones/proveedores_e_integraciones.md) · [#empresas](docs/memoria/sesiones/empresas.md) · [revisiones](docs/memoria/sesiones/revisiones_y_diagnosticos.md) · [piloto Azure](docs/memoria/sesiones/azure_piloto.md) |
| Planes | [PLAN_ITERACION_16.md](PLAN_ITERACION_16.md) · [PLAN_ITERACION_15.md](PLAN_ITERACION_15.md) · [PLAN_MAESTRO_OR27.md](PLAN_MAESTRO_OR27.md) · [históricos](docs/planes_historicos/) |

## Dónde escribir

| Qué ocurrió | Dónde va |
|---|---|
| Decisión técnica o arquitectónica nueva o cambiada | Archivo nuevo `docs/memoria/adr/ADR-0NN_<tema>.md` y una fila en [adr/README.md](docs/memoria/adr/README.md). Siguiente libre: **`ADR-052`**. |
| Cierre de un bloque de trabajo o conversación relevante | Entrada fechada al final del archivo de bitácora del periodo vigente. Al cambiar de periodo o de tema dominante, archivo nuevo `AAAA-MM-DD_a_DD_<tema>.md` y una fila en este índice. |
| Idea o mejora que no se implementa ahora | Ítem numerado en el archivo de backlog de su tema y una fila en [backlog/README.md](docs/memoria/backlog/README.md). Siguiente libre: **40**. |
| Cambia el estado general (versión, compuertas, siguiente paso) | [RECORDATORIO_SESION.md](RECORDATORIO_SESION.md) y las tres primeras líneas de este índice. |
| Cambia un proveedor, cuota o CLI | Su archivo en `arquitectura/suscripciones/`. |

Reglas de mantenimiento:

- Este índice no acumula contenido: solo estado en tres líneas, mapas y reglas.
- Un archivo temático que supere unos 30 KB se parte por subtema y se actualiza el mapa.
- Nunca secretos ni datos personales en ningún archivo de la memoria.
