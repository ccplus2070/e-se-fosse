<#
Porteiro do Docker do PC: liga o ComfyUI, o ouvido e o motor 2,5D só quando o estúdio (.24) precisa,
e desliga depois de um tempo sem trabalho. Assim a placa de vídeo e ~12 GB de RAM ficam
livres quando nada está sendo produzido.

A cada minuto pergunta ao estúdio GET /api/agente/pc/demanda (token do agente, o mesmo do
estudio.ps1). Se precisa: abre o Docker Desktop (se fechado) e liga os containers.
Se não precisa há $OciosoMin minutos e o ComfyUI não tem nada na fila dele: para os containers.

Não apaga nada. Não fecha o Docker Desktop (ele entra em economia sozinho sem containers).
Log: %LOCALAPPDATA%\e-se-fosse\porteiro.log (só o último ~1 MB).

Instalar como tarefa do Windows (roda ao entrar no Windows, escondido):
    .\porteiro-docker.ps1 -Instalar
Remover:
    .\porteiro-docker.ps1 -Remover
Rodar uma vez para testar (não fica em laço):
    .\porteiro-docker.ps1 -UmaVez
#>
param(
    [switch]$Instalar,
    [switch]$Remover,
    [switch]$UmaVez,
    [string]$Estudio = $(if ($env:ESTUDIO_URL) { $env:ESTUDIO_URL } else { 'http://100.80.78.66:8810' }),
    [int]$OciosoMin = 10,
    [int]$IntervaloS = 60
)

$ErrorActionPreference = 'Continue'
$NomeTarefa = 'E Se Fosse - Porteiro Docker'
$Containers = @('e-se-fosse-comfyui', 'e-se-fosse-ouvido', 'e-se-fosse-motor25d', 'e-se-fosse-voz')
$Pasta = Join-Path $env:LOCALAPPDATA 'e-se-fosse'
$Log = Join-Path $Pasta 'porteiro.log'
$ArqToken = Join-Path $Pasta 'token-agente.txt'

if ($Remover) {
    Unregister-ScheduledTask -TaskName $NomeTarefa -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "Tarefa '$NomeTarefa' removida. Os containers voltam a ligar só se você mandar."
    return
}
if ($Instalar) {
    $acao = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`""
    $gatilho = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $NomeTarefa -Action $acao -Trigger $gatilho -Settings $config `
        -Description 'Liga o Docker do estúdio só quando há trabalho pesado (E Se Fosse).' -Force | Out-Null
    # quem liga agora é o porteiro: os containers não sobem sozinhos com o Docker
    foreach ($c in $Containers) { docker update --restart=no $c | Out-Null }
    Start-ScheduledTask -TaskName $NomeTarefa
    Write-Output "Tarefa '$NomeTarefa' instalada e rodando. Log: $Log"
    return
}

New-Item -ItemType Directory -Force $Pasta | Out-Null

function Escrever-Log([string]$texto) {
    $linha = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $texto
    if ((Test-Path $Log) -and (Get-Item $Log).Length -gt 1MB) { Move-Item $Log "$Log.1" -Force }
    Add-Content -Path $Log -Value $linha -Encoding utf8
}

function Ler-Token {
    if ($env:ESTUDIO_TOKEN) { return $env:ESTUDIO_TOKEN.Trim() }
    if (Test-Path $ArqToken) { return (Get-Content $ArqToken -Raw).Trim() }
    return ''
}

function Docker-NoAr {
    docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Abrir-Docker {
    if (Docker-NoAr) { return $true }
    $exe = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
    if (-not (Test-Path $exe)) { Escrever-Log 'Docker Desktop não encontrado.'; return $false }
    Escrever-Log 'Abrindo o Docker Desktop.'
    Start-Process $exe
    for ($i = 0; $i -lt 36; $i++) { Start-Sleep 5; if (Docker-NoAr) { return $true } }
    Escrever-Log 'O Docker Desktop não respondeu em 3 min.'
    return $false
}

function Rodando([string]$nome) {
    $s = docker inspect -f '{{.State.Running}}' $nome 2>$null
    return ($s -eq 'true')
}

function ComfyOcupado {
    # ComfyUI desenhando ou motor 2,5D renderizando: não desliga no meio
    try {
        $q = Invoke-RestMethod -Uri 'http://127.0.0.1:8188/queue' -TimeoutSec 5
        if ((@($q.queue_running).Count + @($q.queue_pending).Count) -gt 0) { return $true }
    } catch { }
    try {
        $m = Invoke-RestMethod -Uri 'http://127.0.0.1:8191/saude' -TimeoutSec 5
        if ($m.rodando -or $m.fila -gt 0) { return $true }
    } catch { }
    return $false
}

$script:UltimaDemanda = Get-Date

function Rodada {
    $token = Ler-Token
    if (-not $token) { Escrever-Log "Sem token em $ArqToken; nada a fazer."; return }
    try {
        $d = Invoke-RestMethod -Uri "$Estudio/api/agente/pc/demanda" -TimeoutSec 15 `
            -Headers @{ 'X-Estudio-Token' = $token }
    } catch {
        # estúdio fora do ar: não liga nem desliga nada
        return
    }
    if ($d.precisa) {
        $script:UltimaDemanda = Get-Date
        $faltam = @($Containers | Where-Object { -not (Docker-NoAr) -or -not (Rodando $_) })
        if ($faltam.Count -gt 0) {
            if (-not (Abrir-Docker)) { return }
            foreach ($c in $Containers) {
                if (-not (Rodando $c)) {
                    docker start $c 2>$null | Out-Null
                    Escrever-Log ("Liguei {0} ({1})." -f $c, (@($d.motivos) -join '; '))
                }
            }
        }
        return
    }
    if (-not (Docker-NoAr)) { return }
    $ligados = @($Containers | Where-Object { Rodando $_ })
    if ($ligados.Count -eq 0) { return }
    $ocioso = ((Get-Date) - $script:UltimaDemanda).TotalMinutes
    if ($ocioso -lt $OciosoMin -or (ComfyOcupado)) { return }
    foreach ($c in $ligados) {
        docker stop $c 2>$null | Out-Null
        Escrever-Log ("Desliguei {0}: {1:N0} min sem trabalho." -f $c, $ocioso)
    }
}

if ($UmaVez) { Rodada; Write-Output "Rodada feita. Log: $Log"; return }

Escrever-Log "Porteiro começou (estúdio $Estudio, desliga após $OciosoMin min sem trabalho)."
while ($true) {
    try { Rodada } catch { Escrever-Log "Erro: $($_.Exception.Message)" }
    Start-Sleep -Seconds $IntervaloS
}
