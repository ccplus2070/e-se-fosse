# Estúdio E Se Fosse — roda no próprio Windows (fase antes do Docker).
#
#   .\rodar-local.ps1          liga o servidor numa janela própria e abre o painel
#   .\rodar-local.ps1 -Parar   desliga
#
# Usa o Python instalado para o seu usuário e o ambiente .venv desta pasta.
param([switch]$Parar)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Get-Servidor {
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -match 'uvicorn app\.main:app' }
}

if ($Parar) {
    $procs = @(Get-Servidor)
    foreach ($p in $procs) { try { Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop } catch {} }
    Write-Host ($(if ($procs.Count) { 'Estúdio desligado.' } else { 'O estúdio não estava ligado.' }))
    exit
}

if (Get-Servidor) {
    Write-Host 'O estúdio já está ligado.' -ForegroundColor Green
    Start-Process 'http://127.0.0.1:8810'
    exit
}

$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    $base = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
    if (-not (Test-Path $base)) { throw 'Python 3.12 não encontrado. Instale: winget install Python.Python.3.12 --scope user' }
    Write-Host 'Criando o ambiente .venv…' -ForegroundColor Cyan
    & $base -m venv .venv
}
Write-Host 'Conferindo dependências…' -ForegroundColor Cyan
& $py -m pip install -q --disable-pip-version-check -r requirements.txt

# janela própria e minimizada: fechar a janela desliga o estúdio
Start-Process -FilePath $py -WorkingDirectory $PSScriptRoot -WindowStyle Minimized `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8810'

foreach ($i in 1..40) {
    try { Invoke-RestMethod 'http://127.0.0.1:8810/api/estado' -TimeoutSec 2 | Out-Null; break }
    catch { Start-Sleep -Milliseconds 500 }
}
Write-Host 'Estúdio no ar em http://127.0.0.1:8810' -ForegroundColor Green
Start-Process 'http://127.0.0.1:8810'
