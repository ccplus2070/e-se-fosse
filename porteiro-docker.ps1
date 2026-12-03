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
    # Ao entrar no Windows E a cada 5 min: se o porteiro cair (03/12/2026 ele parou e a produção
    # ficou na fila sem ninguém saber), a próxima volta o liga de novo. IgnoreNew + a trava (Mutex)
    # abaixo garantem um porteiro só.
    $gatilho = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $gatilho.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date) `
        -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
    $config = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
        -MultipleInstances IgnoreNew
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

# serviço do estúdio -> container no PC
$Mapa = @{ 'comfyui' = 'e-se-fosse-comfyui'; 'ouvido' = 'e-se-fosse-ouvido'; 'voz' = 'e-se-fosse-voz'; 'motor25d' = 'e-se-fosse-motor25d' }
$script:UltimaDemanda = @{}
foreach ($c in $Containers) { $script:UltimaDemanda[$c] = Get-Date }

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
    $ocioso = if ($d.ocioso_min) { [double]$d.ocioso_min } else { $OciosoMin }
    # quais containers este pedido precisa (estúdio antigo, sem "servicos": todos)
    $precisa = @()
    if ($d.precisa) {
        if ($d.servicos) { $precisa = @($d.servicos | ForEach-Object { $Mapa[$_] } | Where-Object { $_ }) }
        else { $precisa = $Containers }
    }
    foreach ($c in $precisa) { $script:UltimaDemanda[$c] = Get-Date }

    # liga só o que falta
    $faltam = @($precisa | Where-Object { -not (Docker-NoAr) -or -not (Rodando $_) })
    if ($faltam.Count -gt 0) {
        if (-not (Abrir-Docker)) { return }
        foreach ($c in $faltam) {
            docker start $c 2>$null | Out-Null
            Escrever-Log ("Liguei {0} ({1})." -f $c, (@($d.motivos) -join '; '))
        }
    }
    if (-not (Docker-NoAr)) { return }

    # desliga o que ninguém pediu há $ocioso minutos (ou já, se Ajustes mandou desligar)
    $ocupado = ComfyOcupado
    foreach ($c in @($Containers | Where-Object { Rodando $_ })) {
        if ($precisa -contains $c) { continue }
        $parado = ((Get-Date) - $script:UltimaDemanda[$c]).TotalMinutes
        if (-not $d.desligar_agora -and $parado -lt $ocioso) { continue }
        if ($ocupado -and ($c -eq 'e-se-fosse-comfyui' -or $c -eq 'e-se-fosse-motor25d')) { continue }
        docker stop $c 2>$null | Out-Null
        if ($d.desligar_agora) { Escrever-Log ("Desliguei {0}: Docker do PC desligado em Ajustes." -f $c) }
        else { Escrever-Log ("Desliguei {0}: {1:N0} min sem trabalho." -f $c, $parado) }
    }
}

if ($UmaVez) { Rodada; Write-Output "Rodada feita. Log: $Log"; return }

# um porteiro só: se já há outro rodando, este sai calado
$trava = New-Object System.Threading.Mutex($false, 'Global\EseFossePorteiroDocker')
if (-not $trava.WaitOne(0)) { return }

Escrever-Log "Porteiro começou (estúdio $Estudio, desliga após $OciosoMin min sem trabalho)."
while ($true) {
    try { Rodada } catch { Escrever-Log "Erro: $($_.Exception.Message)" }
    Start-Sleep -Seconds $IntervaloS
}
