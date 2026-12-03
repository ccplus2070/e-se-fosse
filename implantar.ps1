<#
  Leva o estúdio para o notebook Linux e sobe os containers.
  Usa só o que já vem no Windows 11: tar, scp e ssh. Nada é instalado aqui.

    .\implantar.ps1               envia o código e reconstrói (dados ficam no notebook)
    .\implantar.ps1 -ComDados     primeira vez: envia também a pasta dados/ (~700 MB)
    .\implantar.ps1 -Logs         mostra o registro dos containers ao vivo
    .\implantar.ps1 -Parar        desliga os containers
    .\implantar.ps1 -Mensagem "portal novo"   descreve a versão no Git
    .\implantar.ps1 -GitHub       servidor com clone do GitHub (o .24): ele puxa o main e
                                 reconstrói agora, sem esperar o cron de 5 min

  Cada envio vira uma versão no repositório Git do notebook (o Windows não
  precisa de Git). Se o repositório tiver um remoto (GitHub), ele é atualizado.

  Configuração em implantar.config (criado na primeira execução).
#>
param([switch]$ComDados, [switch]$Logs, [switch]$Parar, [switch]$GitHub, [string]$Mensagem = '')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

$arqConfig = Join-Path $PSScriptRoot 'implantar.config'
if (-not (Test-Path $arqConfig)) {
    @'
{
  "servidor": "usuario@192.168.0.50",
  "pasta": "~/e-se-fosse",
  "gpu": false
}
'@ | Out-File $arqConfig -Encoding utf8
    Write-Host "Criei implantar.config. Preencha o usuario@ip do notebook e rode de novo." -ForegroundColor Yellow
    Write-Host "gpu = true só se o notebook tiver placa NVIDIA com nvidia-container-toolkit." -ForegroundColor DarkGray
    exit 1
}
$cfg = Get-Content $arqConfig -Raw | ConvertFrom-Json
$srv = $cfg.servidor
$pasta = $cfg.pasta
$perfil = ''
if ($cfg.gpu) { $perfil = '--profile gpu' }
$ip = ($srv -split '@')[-1]

function Invoke-Remoto([string]$comando) {
    & ssh $srv $comando
    if ($LASTEXITCODE -ne 0) { throw "Falhou no notebook: $comando" }
}

if ($Logs) { & ssh -t $srv "cd $pasta && docker compose $perfil logs -f --tail 100"; exit }
if ($Parar) { Invoke-Remoto "cd $pasta && docker compose $perfil down"; Write-Host 'Desligado.'; exit }
if ($GitHub) {
    # o código vem do GitHub (deploy/atualizar-servidor.sh); nada sai deste PC
    Invoke-Remoto "cd $pasta && bash deploy/atualizar-servidor.sh --agora"
    Write-Host "Pronto. O servidor está no main do GitHub." -ForegroundColor Green
    exit
}

$tmp = Join-Path $env:TEMP "e-se-fosse-$(Get-Date -Format yyyyMMddHHmmss)"
New-Item -ItemType Directory -Force $tmp | Out-Null
try {
    # ---------------------------------------------------------------- código
    Write-Host 'Empacotando o código…' -ForegroundColor Cyan
    $pacote = Join-Path $tmp 'codigo.tgz'
    & tar -czf $pacote `
        --exclude=./dados --exclude=./segredos --exclude=./.git --exclude=./.venv `
        --exclude=./comfyui/models --exclude=./comfyui/output --exclude=./comparacao `
        --exclude=__pycache__ --exclude=*.log --exclude=./implantar.config --exclude=./.env `
        --exclude='./.env.*' --exclude=./docker-compose.override.yml `
        -C $PSScriptRoot .
    if ($LASTEXITCODE -ne 0) { throw 'tar falhou ao empacotar o código.' }

    Write-Host "Enviando para $srv…" -ForegroundColor Cyan
    & scp -q $pacote "${srv}:/tmp/e-se-fosse-codigo.tgz"
    if ($LASTEXITCODE -ne 0) { throw 'scp falhou. O ssh para o notebook está funcionando?' }
    Invoke-Remoto "mkdir -p $pasta/dados $pasta/segredos $pasta/comfyui/models $pasta/comfyui/output && chmod 700 $pasta/segredos && tar -xzf /tmp/e-se-fosse-codigo.tgz -C $pasta && rm /tmp/e-se-fosse-codigo.tgz"

    # ---------------------------------------------------------------- versão no Git
    $quando = Get-Date -Format 'yyyy-MM-dd HH:mm'
    $msg = if ($Mensagem) { "$Mensagem ($quando)" } else { "implantação $quando" }
    $msg = $msg.Replace("'", '')
    Write-Host 'Gravando a versão no Git do notebook…' -ForegroundColor Cyan
    & ssh $srv "cd $pasta && command -v git >/dev/null || { echo 'git não instalado no notebook: versão não gravada'; exit 0; }; [ -d .git ] || { git init -q -b main && git config user.name 'Estúdio E Se Fosse' && git config user.email 'estudio@localhost'; }; git add -A && (git diff --cached --quiet && echo 'nada mudou no código' || git commit -q -m '$msg' && echo 'versão gravada: $msg'); git remote | grep -q . && git push -q 2>/dev/null && echo 'enviado ao remoto' || true"

    # ---------------------------------------------------------------- dados
    if ($ComDados) {
        Write-Host 'Empacotando dados/ (pode levar alguns minutos)…' -ForegroundColor Cyan
        $pacDados = Join-Path $tmp 'dados.tgz'
        & tar -czf $pacDados -C $PSScriptRoot dados
        if ($LASTEXITCODE -ne 0) { throw 'tar falhou ao empacotar dados/.' }
        Write-Host 'Enviando dados/…' -ForegroundColor Cyan
        & scp $pacDados "${srv}:/tmp/e-se-fosse-dados.tgz"
        if ($LASTEXITCODE -ne 0) { throw 'scp falhou ao enviar dados/.' }
        Invoke-Remoto "tar -xzf /tmp/e-se-fosse-dados.tgz -C $pasta && rm /tmp/e-se-fosse-dados.tgz"
    }

    # ---------------------------------------------------------------- subir
    Write-Host 'Construindo e subindo os containers…' -ForegroundColor Cyan
    Invoke-Remoto "cd $pasta && docker compose $perfil up -d --build"
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

Write-Host ''
Write-Host "Pronto. Painel em http://${ip}:8810" -ForegroundColor Green
Start-Process "http://${ip}:8810"
