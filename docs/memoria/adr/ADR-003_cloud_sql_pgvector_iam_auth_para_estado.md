### `ADR-003` · Cloud SQL (`pgvector` + IAM Auth) para estado caliente vs. Google Drive 30 TB para archivo frío
- **Contexto:** Se evaluó dónde ubicar la base de datos y los artefactos aprovechando los 30 TB de Google One.
- **Decisión:** Nunca usar Google Drive ni OneDrive como motor transaccional en caliente (por latencia y límites de *rate-limit* documental). Operar el estado caliente en **Cloud SQL PostgreSQL 16 + `pgvector` (768d)** autenticado por IAM + **GCS** para `/input ↔ /output`, reservando **Google Drive 30 TB** para exportación y bóveda histórica a 1 clic.
