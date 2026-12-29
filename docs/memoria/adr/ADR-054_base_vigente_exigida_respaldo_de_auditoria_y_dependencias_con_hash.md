# `ADR-054` · Base vigente exigida al arrancar, respaldo portable de la auditoría y dependencias con hash

> Parte de la memoria viva de OR27. Índice: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md) · [Índice de ADRs](README.md).

**Fecha:** 28 de diciembre de 2026 · **Estado:** aceptada y aplicada (Iteración 16, Bloque 5) · **Origen:** hallazgos `O1` a `O7` de [MEJORAS_REVISION_PROFUNDA_2026-12-28.md](../../../MEJORAS_REVISION_PROFUNDA_2026-12-28.md) y `I16-5.1` a `I16-5.4` de [PLAN_ITERACION_16.md](../../../PLAN_ITERACION_16.md).

## Contexto

Desde `ADR-049` la base vigente es Cloud SQL, elegida por la configuración operativa local. Quedaba abierto:

- La configuración solo la aplicaban el script de arranque, el MCP y la utilidad de auditoría. Arrancar el servidor de otra forma (`python -m uvicorn app.server:app`) usaba SQLite sin avisar y creaba una segunda base (`O1`).
- Sin `%LOCALAPPDATA%` utilizable, la ruta de datos caía en silencio a `<repo>\datos`, dentro de OneDrive; un fallo de migración se tragaba con `except: pass` (`O1`).
- Los errores de pull y push de SQLite hacia GCS se tragaban (`O3`).
- La llave de auditoría está en DPAPI: no sale del equipo. Si el equipo se pierde, la cadena en Cloud SQL deja de ser verificable (`O4`).
- `detener_or27_cloud.ps1` apagaba Cloud SQL al final: un fallo previo la dejaba facturando. `requirements.lock` estaba escrito a mano, sin hashes, y nadie lo instalaba. Acciones de GitHub fijadas por tag (`O5`, `O6`).

Por decisión del usuario del 28-dic (tabla de decisiones del plan, punto 4), `I16-5.1` e `I16-5.2` se reducen a **impedir SQLite accidental en operación**: la sincronización SQLite con GCS ya no es el camino de datos vigente.

## Decisión

### Una sola base

1. **El servidor comprueba al arrancar que no va a usar SQLite por descuido** (`config_operativa.exigir_base_vigente`, primera línea del `lifespan`). Si `OR27_DB_BACKEND` no está definida y la configuración operativa declara otra base, el arranque se detiene con un mensaje que dice cómo arrancar bien. Un archivo de configuración ilegible también lo detiene.
2. **Una variable de entorno explícita sigue mandando.** `OR27_DB_BACKEND=sqlite` es una elección, no un descuido: así trabajan las pruebas y quien quiera una base local aparte.
3. **El servidor comprueba, no aplica.** Aplicar la configuración dentro del `lifespan` haría que una prueba con `TestClient` sin entorno aislado escribiera en la base vigente. Aplicar sigue siendo cosa de los puntos de entrada (script de arranque, MCP, utilidades).
4. **Sin directorio de datos fuera de OneDrive hay error** (`DirectorioDatosNoDisponible`), no una base vacía en `<repo>\datos`. Un fallo al migrar se registra.
5. **`/api/salud` dice qué base usa el proceso** (`almacen`: backend, si salió del entorno o del valor por defecto, la declarada y si coinciden).
6. Los fallos de pull y push de SQLite hacia GCS se registran y se muestran en salud (`ultimo_pull`, `ultimo_push`).

### Respaldo de la auditoría

7. **`python -m app.respaldo_auditoria exportar | comprobar | importar`** lleva a otro equipo la llave HMAC, el documento de anclas, su marca y el spool pendiente, en un archivo cifrado con una contraseña del titular (scrypt para derivar la clave, cifrado autenticado Fernet). La llave nunca se imprime ni se escribe en claro.
8. **Importar no pisa nada por defecto.** Si el equipo ya tiene otra llave u otras anclas, se detiene; con `--forzar` guarda antes una copia `*.previo-<fecha>`.
9. El spool no se restaura solo: se extrae junto al respaldo para drenarlo a mano.

### Scripts y dependencias

10. `detener_or27_cloud.ps1` apaga Cloud SQL en un `finally`: se ejecuta aunque falle un paso previo, y el script sale con código distinto de 0 si no se confirmó la parada.
11. `gcp_provision.controlar_sql` relee la instancia tras el cambio e informa la política observada; si no coincide con la pedida, falla.
12. **Dos locks generados con `uv` y con hashes** (`requirements.lock` y `requirements-postgres.lock`; el comando que los regenera está en su cabecera). El CI instala desde ellos con `--require-hashes`.
13. Un solo rango para `pgvector` (`>=0.3.5,<1`); `trimesh>=4.4,<6` (lo instalado era 5.2.0, fuera del rango anterior); `cryptography` declarada como dependencia directa.
14. Acciones de GitHub fijadas por SHA de commit, con la versión en un comentario.

## Consecuencias

- En esta máquina, `python -m uvicorn app.server:app` sin más ya no arranca: hay que usar `iniciar_or27_cloud.ps1` o definir `OR27_DB_BACKEND`. Lo mismo le pasa a una prueba con `TestClient` lanzada fuera del runner y sin esa variable.
- **La contraseña del respaldo no se puede recuperar.** Perderla equivale a perder el respaldo.
- El CI instala ahora `trimesh` 5.2.0 y `pgvector` 0.5.1 (antes 4.12.2 y la que resolviera `pip`), y el job de Postgres instala más paquetes que antes.
- Dependabot no regenera los locks: tras aceptar un cambio suyo en `requirements*.txt` hay que regenerarlos con el comando de la cabecera.

## Lo que no se hizo y por qué

- **Pull y push con generación, push periódico** (`O2`, `O3` completos): la sincronización SQLite con GCS no es el camino vigente; solo se dejó de tragar sus errores. Backlog 49.
- **Cifrado de cliente de las instantáneas SQLite y versionado del bucket** (`O4`): mismo motivo. Backlog 49.
- **Quitar el límite `fastapi<0.130`:** investigado, no cambiado. La incompatibilidad estaba en dos pruebas que inspeccionan rutas (`isinstance(r, APIRoute)`), no en el servidor; una corrida de Dependabot con FastAPI 0.168 pasó en Ubuntu y Postgres. Backlog 50.
- **Rebase de los 10 PR de Dependabot** (`O7`): pendiente de que el CI de `main` esté en verde con los locks nuevos. Backlog 51.
- `pypdf>=4.0,<6` contradice lo instalado en local (6.14.2); el lock fija 5.9.0. Backlog 51.
- `python -m pip install --upgrade pip` sigue sin hash en el CI.

## Verificación

Suite #58: `UnaSolaBase` (5 pruebas, incluye el `lifespan` real que se niega a arrancar y no crea base) y `RespaldoDeLaAuditoria` (3 pruebas: ida y vuelta a un equipo nuevo, contraseña equivocada y respaldo alterado, no pisar otra llave). `verificar_iteracion_8.test_01b` para la relectura de la política, que falla con el código anterior. Scripts PowerShell: sintaxis validada y seis escenarios simulados con un `python` falso; **no se ejecutaron contra GCP**. Los locks se comprobaron con `pip install --dry-run --require-hashes`; **el CI en Linux y Windows no se ha ejecutado con ellos**.
