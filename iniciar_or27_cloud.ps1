param(
    [switch]$Reload,
    [ValidateSet("", "postgres", "sqlite")]
    [string]$Backend = "",
    [switch]$SqliteGcsSync
)

$ErrorActionPreference = "Stop"
# Con "Stop", Write-Error es terminante: aborta el script (código de salida 1) y nada posterior se ejecuta.
Set-Location -LiteralPath $PSScriptRoot

$env:PYTHONUTF8 = "1"
if (-not $Backend) {
    # Sin -Backend explícito manda la configuración operativa local (base vigente); si no existe, Cloud SQL.
    $Backend = (python -X utf8 -B -m app.config_operativa valor --clave db_backend)
    if ($LASTEXITCODE -ne 0) {
        Write-Error "No se pudo leer la configuración operativa de OR27 (código $LASTEXITCODE)."
    }
    if (-not $Backend) { $Backend = "postgres" }
}
$env:OR27_DB_BACKEND = $Backend
$env:OR27_MOTOR_PRUEBAS = "gcp"

if ($Backend -eq "postgres") {
    Write-Host "Verificando estado rápido de Cloud SQL y esquema PostgreSQL (or27-lab-2026)..." -ForegroundColor Cyan
    python -X utf8 -B -m app.gcp_provision sql-ready
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Fallo al verificar o preparar Cloud SQL (código $LASTEXITCODE). Se aborta el arranque de Uvicorn."
    }
} else {
    if ($SqliteGcsSync -or $env:OR27_SQLITE_GCS_SYNC -eq "1") {
        $env:OR27_SQLITE_GCS_SYNC = "1"
        Write-Host "Sincronizando estado inicial SQLite desde Google Cloud Storage (gs://.../sqlite-sync/)..." -ForegroundColor Cyan
        python -X utf8 -B -m app.almacen.sqlite_gcs_sync pull
        if ($LASTEXITCODE -ne 0) {
            Write-Error "Fallo al sincronizar SQLite desde Google Cloud Storage (código $LASTEXITCODE). Se aborta el arranque."
        }
    }
    python -X utf8 -B -m app.almacen.sqlite_gcs_sync status
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Fallo verificando estado de almacenamiento SQLite local (código $LASTEXITCODE)."
    }
}

Write-Host "Iniciando OR27 Cloud Autonomous Platform en http://127.0.0.1:8765 (backend=$Backend) ..." -ForegroundColor Green
if ($Reload) {
    python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765 --reload --reload-dir app --reload-dir inventario --reload-exclude "tareas/*" --reload-exclude "datos/*" --reload-exclude "resultados/*"
} else {
    python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765
}
exit $LASTEXITCODE
