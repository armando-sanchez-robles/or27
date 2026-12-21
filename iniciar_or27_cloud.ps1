$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

$env:PYTHONUTF8 = "1"
$env:OR27_DB_BACKEND = "postgres"
$env:OR27_MOTOR_PRUEBAS = "gcp"

Write-Host "Verificando estado de Cloud SQL y plano de control GCP (or27-lab-2026)..." -ForegroundColor Cyan
python -X utf8 -B -m app.gcp_provision sql-start | Out-Host

Write-Host "Iniciando OR27 Cloud Autonomous Platform en http://127.0.0.1:8765 ..." -ForegroundColor Green
python -X utf8 -B -m uvicorn app.server:app --host 127.0.0.1 --port 8765 --reload --reload-dir app --reload-dir inventario
