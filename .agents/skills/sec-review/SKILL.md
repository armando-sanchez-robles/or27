---
name: sec-review
description: Lista de verificación SAST y seguridad de aplicaciones/APIs (OWASP Top 10, OWASP LLM Top 10 y contratos OpenAPI) para compuertas G2-Sec y G2+ de OR27.
---

# Auditoría de Seguridad Determinista (`G2-Sec` y `G2+`)

1. **Inyección y Deserialización:** prohibido `eval`, `exec`, `pickle.loads`, `yaml.load` sin `SafeLoader`, `subprocess(..., shell=True)` con entrada externa y SQL concatenado sin parámetros (`?` o `%s`).
2. **Autenticación, Criptografía y Secretos:** prohibido hardcodear llaves (`sk-*`, `AIza*`, JWT secrets fijos en producción), algoritmos débiles (`MD5`/`SHA1` para contraseñas, `alg: "none"` en JWT) o CORS `*` con credenciales.
3. **SSRF, XSS y Path Traversal:** validar esquemas HTTPS/listas blancas antes de `urllib`/`httpx`, escapar salidas HTML (`textContent` / plantillas auto-escapadas) y confinar rutas con `Path.resolve()`.
4. **Contratos OpenAPI REST:** toda ruta mutadora declara esquema tipado, límites de longitud/paginación y códigos `400/401/403/422`.
5. **Higiene SCA de Dependencias (`Google OSV.dev` en `G2-Sec`):** fija versiones sin CVEs críticos/altos en `requirements.txt`, `pyproject.toml`, `package.json`, `go.mod` y `Cargo.toml`; evita pines obsoletos vulnerables.
