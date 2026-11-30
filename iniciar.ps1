# Estúdio E Se Fosse — abre o painel que roda no notebook, por túnel ssh.
#
#   .\iniciar.ps1           abre (ou reaproveita) o túnel e o painel
#   .\iniciar.ps1 -Fechar   fecha o túnel
#
# O painel do notebook escuta só no 127.0.0.1 dele: nada fica aberto na rede.
# O túnel leva o 127.0.0.1:8810 do Windows até lá. Precisa de ssh por chave
# (sem senha): veja docs/GROKBOT.md, seção "ssh por chave".
# Para mandar mudanças e (re)subir os containers, use .\implantar.ps1
param([switch]$Fechar)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$arqConfig = Join-Path $PSScriptRoot 'implantar.config'
if (-not (Test-Path $arqConfig)) {
    Write-Host 'Sem implantar.config: este PC roda o estúdio local. Use .\rodar-local.ps1' -ForegroundColor Yellow
    exit 1
}
$srv = (Get-Content $arqConfig -Raw | ConvertFrom-Json).servidor
$pastaLocal = Join-Path $env:LOCALAPPDATA 'e-se-fosse'
New-Item -ItemType Directory -Force $pastaLocal | Out-Null
$arqPid = Join-Path $pastaLocal 'tunel-painel.pid'

function Get-Tunel {
    if (-not (Test-Path $arqPid)) { return $null }
    $id = [int](Get-Content $arqPid -Raw)
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -eq 'ssh') { return $p }
    return $null
}

if ($Fechar) {
    $t = Get-Tunel
    if ($t) { Stop-Process -Id $t.Id -Force; Remove-Item $arqPid -Force; Write-Host 'Túnel fechado.' }
    else { Write-Host 'Não havia túnel aberto.' }
    exit
}

if (-not (Get-Tunel)) {
    $ocupada = Get-NetTCPConnection -LocalPort 8810 -State Listen -ErrorAction SilentlyContinue
    if ($ocupada) {
        Write-Host 'A porta 8810 deste PC já está em uso (o estúdio local está ligado?).' -ForegroundColor Yellow
        Write-Host 'Desligue com .\rodar-local.ps1 -Parar e rode de novo.' -ForegroundColor Yellow
        exit 1
    }
    & ssh -o BatchMode=yes -o ConnectTimeout=8 $srv true 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Não consegui entrar em $srv sem senha." -ForegroundColor Red
        Write-Host 'Crie a chave uma vez (no PowerShell):' -ForegroundColor Yellow
        Write-Host '  ssh-keygen -t ed25519'
        Write-Host "  type `$env:USERPROFILE\.ssh\id_ed25519.pub | ssh $srv `"mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys`""
        exit 3
    }
    $p = Start-Process ssh -PassThru -WindowStyle Hidden -ArgumentList @(
        '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=30',
        '-N', '-L', '8810:127.0.0.1:8810', $srv)
    Set-Content $arqPid $p.Id
    Start-Sleep -Seconds 2
}

foreach ($i in 1..20) {
    try { Invoke-RestMethod 'http://127.0.0.1:8810/api/estado' -TimeoutSec 3 | Out-Null; break }
    catch { Start-Sleep -Milliseconds 700 }
}
Write-Host 'Painel em http://127.0.0.1:8810 (pelo túnel)' -ForegroundColor Green
Start-Process 'http://127.0.0.1:8810'
