### `ADR-010` · Service Accounts segregadas por componente e Impersonation Efímera
- **Contexto:** Usar una sola Service Account amplia o múltiples archivos JSON estáticos incrementa el radio de impacto ante credenciales comprometidas.
- **Decisión (`app/seguridad_gcp.py`):** Segregar `or27-sa-orchestrator`, `or27-sa-ai-caller`, `or27-sa-sandbox-admin` y `or27-runner-exec` (0 IAM), acuñando tokens OAuth2 efímeros ($\text{TTL} \le 3600\text{ s}$) vía `iamcredentials.googleapis.com` y correlacionando cada evento en `credential_audit_log` con **Google Cloud Audit Logs**.
