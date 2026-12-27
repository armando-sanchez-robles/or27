param(
    [int]$MaxPreviewAgeSeconds = 3600,
    [switch]$SkipPreviews
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$env:PYTHONUTF8 = "1"

if (-not $SkipPreviews) {
    Write-Host "Recolectando servicios Cloud Run Preview expirados (or27-prev-* > $MaxPreviewAgeSeconds s)..." -ForegroundColor Cyan
    python -X utf8 -B -m app.gcp_provision gc-previews --max-edad-s $MaxPreviewAgeSeconds | Out-Host
}

Write-Host "Apagando instancia Cloud SQL or27-pg-central (activationPolicy=NEVER · $0 costo en reposo)..." -ForegroundColor Yellow
python -X utf8 -B -m app.gcp_provision sql-stop | Out-Host

Write-Host "Infraestructura Cloud de OR27 detenida limpiamente." -ForegroundColor Green
