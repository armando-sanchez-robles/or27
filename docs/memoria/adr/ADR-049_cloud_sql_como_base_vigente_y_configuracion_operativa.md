# `ADR-049` · Cloud SQL como única base vigente y configuración operativa local

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada · **Decisión del usuario:** "ni A ni B: súbela a GCP".

## Contexto

Había dos copias SQLite de la base (`<repo>/datos`, dentro de OneDrive, y `%LOCALAPPDATA%\OR27\datos`) y además Cloud SQL (`or27-pg-central`, PostgreSQL 16), que ya contenía 124 de las 134 tareas locales y 7 propias. Cada punto de entrada elegía base por su cuenta: el script de arranque usaba PostgreSQL y el servidor MCP por stdio caía a SQLite.

## Decisión

1. **Cloud SQL es la única base vigente** de la instalación del usuario. Las dos copias SQLite quedan archivadas como `*.migrada-2026-12-28` (con su WAL) y ningún proceso las abre.
2. **Fusión, no sobrescritura** (`python -m app.migrar_db_gcp --fusionar [--aplicar]`): claves naturales con `ON CONFLICT DO NOTHING`; tablas con identificador serial solo para tareas sin filas en destino y con identificador asignado por PostgreSQL; `event_log` copiado tal cual, sin re-firmar; `jobs` no se copia. Ensayo transaccional por defecto.
3. **Configuración operativa local** (`app/config_operativa.py`, archivo `%LOCALAPPDATA%\OR27\config\operacion.json`, fuera del repositorio): la aplican solo los puntos de entrada (`iniciar_or27_cloud.ps1`, `app/mcp_servidor.py`). La biblioteca y las pruebas no la leen: sin variable de entorno siguen en SQLite, así que una prueba no puede escribir en la base vigente. Un archivo inválido detiene el arranque en vez de caer a SQLite.
4. **Sin secretos en la configuración:** solo admite `db_backend` y `motor_pruebas`; la conexión sigue por IAM.

## Resultado verificado

- Respaldo de la instancia antes de fusionar (`pre-fusion-sqlite-2026-12-28`).
- Insertado: 10 tareas con sus 10 turnos, 10 mensajes, 15 eventos, 6 instantáneas, 8 revisiones, 54 asientos de costo y 69 eventos de auditoría; 18 682 fragmentos de memoria (texto).
- Destino tras la fusión: 141 tareas, 3 570 eventos, 240 eventos de auditoría, 71 asientos de costo, 18 732 fragmentos. Segunda pasada: 0 inserciones.
- `schema_migrations` creado en Cloud SQL.

## Consecuencias y pendientes

- OR27 necesita Cloud SQL encendido. `detener_or27_cloud.ps1` lo apaga; con la instancia apagada, el servidor MCP falla con error de conexión (no cae a SQLite).
- **Vectores de memoria pendientes:** los locales eran de 384 dimensiones y el destino usa 768. La búsqueda por texto funciona; regenerar los vectores de los ~11 600 fragmentos vigentes con Vertex requiere confirmación del usuario (costo estimado menor a 1 USD).
- No se copiaron 7 eventos de auditoría de una pseudo-tarea de prueba sin tarea asociada (`e2e-live-preview-fullstack`); siguen en los archivos archivados.
- Los 69 eventos de auditoría copiados son cadenas heredadas sin sello vigente: se sellarán como legado en `I16-1.4`, ahora sobre Cloud SQL.
- `app/almacen/sqlite_gcs_sync.py` deja de ser la vía de respaldo principal; los respaldos son los de Cloud SQL. `I16-5.1` e `I16-5.2` se reducen a impedir el uso accidental de SQLite en operación.
