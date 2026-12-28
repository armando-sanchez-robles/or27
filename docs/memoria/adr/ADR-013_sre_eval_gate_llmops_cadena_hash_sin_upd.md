### `ADR-013` · SRE, Eval Gate LLMOps, Cadena Hash sin `UPDATE`, Residencia Regional y HITL Durable
- **Contexto:** Una plataforma enterprise requiere demostrar cumplimiento matemático de auditoría, control de regresiones al editar prompts, SLOs medibles y suspensión sin consumo humano-en-el-bucle.
- **Decisión (`app/observabilidad.py`, `app/prompts_registro.py`, `evaluacion/eval_gate.py`, `app/cumplimiento.py`):**
  - Exportación jerárquica a **Cloud Trace** y **Cloud Monitoring** + cálculo de **SLOs y Error Budget Burn Rate** en `/api/salud`.
  - Registro SemVer [prompts.json](../../../inventario/prompts.json) grabando `prompt_id` y `template_sha256` en `captures`, validado en cada push por `evaluacion.eval_gate`.
  - Cadena criptográfica SHA-256 (`prev_hash` + `entry_hash`) calculada *antes* del `INSERT` en `event_log` para preservar la restricción `SELECT, INSERT` (0 `UPDATE`) y verificable en `GET /api/tareas/{id}/integridad-auditoria`.
  - Política `strict_region_residency="us-central1"`, pausa durable `esperando_aprobacion` (0 consumo de worker mientras el humano aprueba/rechaza) y referencia declarativa **VPC-SC** en [vpc_sc_referencia.yaml](../../../infra/vpc_sc_referencia.yaml) (documentando honestamente que VPC-SC en vivo requiere nodo `Organization` de Google Workspace / Cloud Identity).
