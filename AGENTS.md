---
description: Regla permanente de OR27 para mantener MEMORIA_DISENO_OR27.md como bitácora viva de decisiones, arquitectura, incidentes e ideas de todas las sesiones de chat.
---

# Reglas del Espacio de Trabajo · OR27

## 1. Memoria Viva Obligatoria (`MEMORIA_DISENO_OR27.md`)

- **Lectura de contexto:** Al iniciar cualquier revisión arquitectónica, diseño, diagnóstico o evolución de OR27, consulta primero `MEMORIA_DISENO_OR27.md`.
- **Persistencia continua de lo conversado en el chat:** Todo acuerdo, decisión de diseño, *trade-off*, cambio de alcance, incidente resuelto o idea nueva que se revise con el usuario durante la conversación **debe quedar registrado en `MEMORIA_DISENO_OR27.md`**:
  - Si define o cambia una decisión técnica/arquitectónica: añade o actualiza un `ADR-0XX` en la **Sección 3**.
  - Al cerrar cada bloque de trabajo o conversación relevante: añade una entrada fechada en la **Sección 5 (Bitácora Cronológica)** y actualiza `RECORDATORIO_SESION.md` cuando cambie el estado general del sistema.
  - Si surgen ideas o mejoras futuras que no se implementan en el momento: regístralas en la **Sección 6 (Ideas y Evoluciones Futuras)** para que nunca se pierdan entre sesiones.

## 2. Invariantes Intocables de OR27

- **Cero secretos y cero PII:** Nunca escribas llaves, tokens, contraseñas ni datos personales en el repositorio, en los tests ni en los logs.
- **No limitar Google AI Ultra 20x en operación diaria:** El modo FinOps predeterminado debe permanecer siempre en `simulacion_paralela` (calculando `api_equivalente_usd` y ahorro Ultra sin frenar ni degradar modelos); `aplicacion_activa` es exclusivamente *opt-in* para pruebas conceptuales y demos de entrevista.
- **Cero precios fijos en código:** Todas las tarifas y umbrales FinOps viven únicamente en `inventario/precios_modelos.json` con fecha y fuente oficial.
- **Calidad y CI en verde:** No elimines ni reescribas funcionalidad existente sin autorización explícita del usuario, y mantén en verde `node --check app/ui.js`, `python -X utf8 -B -m evaluacion.eval_gate` y `python -X utf8 -B -m app.ejecutar_pruebas` (así como el workflow de GitHub Actions CI al hacer push).
