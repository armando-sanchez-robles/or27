---
name: or27-episodic-memory
description: Contratos Zero-Trust de OR27 para memoria episódica append-only estilo Funes entre sesiones y agentes, consulta Pulled en 2 pasos (recall --oneline -> get), cuotas por tipo de bloque y exportación ATIF-v1.7.
---

# `or27-episodic-memory` · Memoria Episódica Soberana Estilo Funes & Trayectorias `ATIF-v1.7`

## Cuándo activar este contrato
- Consultas sobre decisiones tomadas en sesiones anteriores, por qué se descartó un enfoque técnico (*dead ends* / vetos `G2` / `Turnover` / `Kill-Gate`), continuidad entre distintos CLIs (`Claude`, `Codex`, `Kimi`, `Qwen`, `OpenCode`, `Grok`, `Mistral`, `Antigravity`) o exportación de trayectorias para auditoría y evaluación.

## Reglas obligatorias de Memoria Episódica en OR27 (`ADR-046`)
1. **Consulta *Pulled* en 2 Pasos para Ahorro de Ventana:**
   - Invoca primero `episodic_recall` con `oneline: true` (`~150` tokens por 8 impactos) para inspeccionar candidatos y usa `solo_dead_ends: true` cuando busques errores o caminos ya descartados.
   - Una vez identificado el impacto relevante, abre únicamente el rango necesario mediante `episodic_get(session_id, seq_from, seq_to)` siguiendo el puntero `-> get`.
2. **Higiene Pre-Chunking *Fail-Closed* y Cero Subida Externa:**
   - Toda ingesta es determinista (0 LLM en ingesta), *append-only* y pasa obligatoriamente por elisión `data:base64` (`[elided]`), redacción DLP L1 sobre el bloque reconstruido completo, cortafuegos anti-memético `ADR-041` y *Double-Scan Hold-Back* antes de trocear o embeddear.
   - Jamás publiques memorias fuera del perímetro soberano de OR27 (`SQLite` local / `Cloud SQL pgvector`); usa `ATIF-v1.7` o `.funes.jsonl` redactado para intercambio local.
