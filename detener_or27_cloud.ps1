param(
    [int]$MaxPreviewAgeSeconds = 3600,
    [switch]$SkipPreviews,
    [switch]$PushSqliteGcs
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$env:PYTHONUTF8 = "1"
$errores = @()

$sqlDetenido = $false

# La parada de Cloud SQL va en `finally`: se ejecuta aunque un paso previo falle, lance un error terminante
# ($ErrorActionPreference = "Stop") o se interrumpa con Ctrl+C. Sigue siendo el último paso porque la
# recolección de previews y el respaldo deben poder terminar antes de apagar la base.
try {
    if (-not $SkipPreviews) {
        Write-Host "Recolectando servicios Cloud Run Preview expirados + ramas Neon/claves Redis (or27-prev-* > $MaxPreviewAgeSeconds s)..." -ForegroundColor Cyan
        python -X utf8 -B -m app.gcp_provision gc-previews --max-edad-s $MaxPreviewAgeSeconds
        if ($LASTEXITCODE -ne 0) {
            $errores += "gc-previews falló con código $LASTEXITCODE"
        }
    }

    if ($PushSqliteGcs -or $env:OR27_SQLITE_GCS_SYNC -eq "1") {
        Write-Host "Respaldando instantánea consistente de SQLite hacia Google Cloud Storage (gs://.../sqlite-sync/)..." -ForegroundColor Cyan
        python -X utf8 -B -m app.almacen.sqlite_gcs_sync push
        if ($LASTEXITCODE -ne 0) {
            $errores += "sqlite_gcs_sync push falló con código $LASTEXITCODE"
        }
    }
} catch {
    $errores += "un paso previo a la parada de Cloud SQL abortó: $($_.Exception.Message)"
} finally {
    try {
        Write-Host "Apagando cómputo Cloud SQL or27-pg-central (activationPolicy=NEVER: `$0/h cómputo; SSD/backups residual ~1.70-3.00 USD/mes cubierto por créditos GCP)..." -ForegroundColor Yellow
        python -X utf8 -B -m app.gcp_provision sql-stop
        if ($LASTEXITCODE -ne 0) {
            $errores += "sql-stop falló con código $LASTEXITCODE"
        } else {
            $sqlDetenido = $true
        }
    } catch {
        $errores += "sql-stop abortó: $($_.Exception.Message)"
    }
    if (-not $sqlDetenido) {
        Write-Host "ATENCIÓN: NO se confirmó la parada de Cloud SQL or27-pg-central; puede seguir facturando cómputo. Reintenta: python -X utf8 -B -m app.gcp_provision sql-stop" -ForegroundColor Red
    }
}

if ($errores.Count -gt 0) {
    Write-Host ("ATENCIÓN: La detención Cloud finalizó con errores: " + ($errores -join "; ")) -ForegroundColor Red
    exit 1
}

Write-Host "Infraestructura Cloud de OR27 detenida y verificada limpiamente." -ForegroundColor Green
exit 0
