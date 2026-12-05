# ==========================================
# Para o ambiente local do ITSM Agent
# Uso (na pasta do projeto):  .\stop-dev.ps1
# Os dados do banco sao mantidos. Para apagar tudo: docker compose down -v
# ==========================================
Set-Location $PSScriptRoot

Write-Host "=== Parando o ITSM Agent ===" -ForegroundColor Cyan

Write-Host "[1/2] Encerrando a API (porta 8000)..." -ForegroundColor Yellow
$connections = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($conn in $connections) {
    Write-Host "Encerrando processo PID $($conn.OwningProcess)..." -ForegroundColor Yellow
    Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
}

Write-Host "[2/2] Parando o PostgreSQL..." -ForegroundColor Yellow
docker compose stop

Write-Host "=== Ambiente parado. ===" -ForegroundColor Green
