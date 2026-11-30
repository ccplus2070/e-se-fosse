# Estúdio E Se Fosse — abre o painel que roda no notebook.
# Para enviar mudanças e (re)subir os containers, use .\implantar.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$arqConfig = Join-Path $PSScriptRoot 'implantar.config'
if (-not (Test-Path $arqConfig)) {
    Write-Host 'Ainda não configurado. Rode .\implantar.ps1 primeiro.' -ForegroundColor Yellow
    exit 1
}
$ip = ((Get-Content $arqConfig -Raw | ConvertFrom-Json).servidor -split '@')[-1]
Write-Host "Painel em http://${ip}:8810" -ForegroundColor Green
Start-Process "http://${ip}:8810"
