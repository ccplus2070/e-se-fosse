<#
  comfyui.ps1 — liga e desliga o ComfyUI (desenho grátis na placa de vídeo) neste PC.

    .\comfyui.ps1 situacao     está no ar? qual modelo? (padrão)
    .\comfyui.ps1 ligar        sobe o container (1ª vez: constrói a imagem, ~10 min)
    .\comfyui.ps1 modelo       baixa o FLUX.2 klein 4B (Apache 2.0, ~12 GB) uma vez
    .\comfyui.ps1 desligar     para o container (libera a placa de vídeo)
    .\comfyui.ps1 registro     últimas linhas do ComfyUI

  Precisa do Docker Desktop aberto (com WSL2). Detalhes: docs/COMFYUI.md
#>
param([Parameter(Position = 0)][ValidateSet('situacao', 'ligar', 'modelo', 'desligar', 'registro')][string]$Comando = 'situacao')
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
Set-Location $PSScriptRoot
$URL = 'http://127.0.0.1:8188'

function No-Ar { try { Invoke-RestMethod "$URL/system_stats" -TimeoutSec 3 | Out-Null; $true } catch { $false } }
function Docker-Pronto {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        $dd = 'C:\Program Files\Docker\Docker\resources\bin'
        if (Test-Path "$dd\docker.exe") { $env:Path = "$dd;$env:Path" } else { throw 'Docker não encontrado. Instale o Docker Desktop (docs/COMFYUI.md).' }
    }
    docker info *> $null
    if ($LASTEXITCODE -ne 0) { throw 'O Docker Desktop não está aberto. Abra o Docker Desktop, espere "Engine running" e tente de novo.' }
}

switch ($Comando) {
    'situacao' {
        if (No-Ar) {
            $s = Invoke-RestMethod "$URL/system_stats" -TimeoutSec 5
            $placa = ($s.devices | Select-Object -First 1)
            "ComfyUI no ar em $URL · $($placa.name) · VRAM livre $([math]::Round($placa.vram_free/1GB,1)) GB"
            $m = Get-ChildItem comfyui\models\diffusion_models -Filter '*klein*' -ErrorAction SilentlyContinue
            if ($m) { "Modelo: $($m.Name -join ', ')" } else { 'Sem o modelo FLUX.2 klein: rode .\comfyui.ps1 modelo' }
        } else { "ComfyUI fora do ar ($URL). Ligue com: .\comfyui.ps1 ligar (o estúdio usa o Gemini pago enquanto isso)." }
    }
    'ligar' {
        Docker-Pronto
        docker compose --profile gpu up -d --build comfyui
        Write-Output 'Esperando o ComfyUI responder…'
        for ($i = 0; $i -lt 90; $i++) { if (No-Ar) { break }; Start-Sleep 2 }
        if (No-Ar) { "ComfyUI no ar em $URL." } else { 'Ainda não respondeu: veja .\comfyui.ps1 registro' }
    }
    'modelo' {
        $env:COMFYUI_DIR = Join-Path $PSScriptRoot 'comfyui'
        & (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') baixar_flux.py
    }
    'desligar' { Docker-Pronto; docker compose --profile gpu stop comfyui; 'ComfyUI desligado.' }
    'registro' { Docker-Pronto; docker logs --tail 60 e-se-fosse-comfyui }
}
