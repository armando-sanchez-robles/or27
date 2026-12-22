---
name: or27-contracts
description: Contratos obligatorios de ejecución aislada de OR27 para aplicaciones Web/API en Cloud Run, entregables verificados G0-G1-G2 y salidas UTF-8 sin placeholders.
---

# Contratos Deterministas OR27 (`G0 → G1 → G2`)

1. **Contrato Web / API en Google Cloud Run (`HOST`, `PORT`, `DB_PATH`):**
   - Leer `HOST = os.getenv("HOST", "0.0.0.0")`, `PORT = int(os.getenv("PORT", "8080"))` y `DB_PATH = os.getenv("DB_PATH", "datos.sqlite3")`.
   - Crear carpetas padre de `DB_PATH` antes de conectar (`Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)`).
   - Exponer al menos una ruta HTTP `200 OK` en `/` o `/health`.
2. **Integridad de Entregables (`G2`):**
   - Entregar archivos completos en UTF-8 válido, jamás truncados ni con marcadores `TODO`, `FIXME`, `...` o placeholders.
   - Cero secretos, cero llaves API y cero PII real en código, semillas SQL o pruebas.
