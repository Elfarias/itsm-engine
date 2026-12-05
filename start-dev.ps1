# ==========================================
# Inicia o ambiente local do ITSM Agent
# Uso (na pasta do projeto):  .\start-dev.ps1
# ==========================================
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "=== Iniciando o ITSM Agent ===" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Write-Host "Arquivo .env nao encontrado. Copie .env.example para .env e preencha as senhas (docs/02-instalacao.md)." -ForegroundColor Red
    exit 1
}

# Usa o Python do ambiente virtual do projeto, se existir.
$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }

Write-Host "[1/3] Subindo o PostgreSQL e aguardando ficar pronto..." -ForegroundColor Yellow
docker compose up -d --wait
if ($LASTEXITCODE -ne 0) {
    Write-Host "O PostgreSQL nao subiu. O Docker Desktop esta aberto? Veja docs/problemas-comuns.md." -ForegroundColor Red
    exit 1
}

Write-Host "[2/3] Aplicando migracoes pendentes..." -ForegroundColor Yellow
& $python -m app.migrate
if ($LASTEXITCODE -ne 0) {
    Write-Host "As migracoes falharam. Leia a mensagem acima e docs/problemas-comuns.md." -ForegroundColor Red
    exit 1
}

Write-Host "[3/3] Iniciando a API em uma nova janela..." -ForegroundColor Yellow
Start-Process powershell -WorkingDirectory $PSScriptRoot -ArgumentList "-NoExit", "-Command", "& '$python' -m app.main"

Write-Host "=== Pronto! Abra http://127.0.0.1:8000/docs no navegador. ===" -ForegroundColor Green
