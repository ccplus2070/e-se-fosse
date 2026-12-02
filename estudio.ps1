<#
  estudio.ps1 — o Grok Bot (ou você) fala com o Estúdio E Se Fosse por aqui.
  PowerShell puro: funciona sem Python no Windows (modo notebook).

    .\estudio.ps1 <comando> [argumentos] [-Json] [-Modo auto|local|notebook]

  Primeiro comando sempre:  .\estudio.ps1 versao -Json ; .\estudio.ps1 resumo -Json
  Ajuda:                    .\estudio.ps1 ajuda

  Saída: texto curto em português; -Json devolve o JSON cru da API.
  Código de saída: 0 ok · 1 erro da API · 2 estúdio fora do ar · 3 sem acesso
  (ssh, token) · 4 uso errado.

  Token: $env:ESTUDIO_TOKEN ou %LOCALAPPDATA%\e-se-fosse\token-agente.txt.
  Nunca é impresso. Este script NUNCA lê ESTUDIO_TOKEN_HUMANO.
#>
param(
    [Parameter(Position = 0)][string]$Comando = 'ajuda',
    [Parameter(Position = 1)][string]$A1 = '',
    [Parameter(Position = 2)][string]$A2 = '',
    [switch]$Json,
    [ValidateSet('auto', 'local', 'notebook')][string]$Modo = 'auto',
    [int]$Desde = -1, [string]$Tipos = '', [string]$Estado = '', [int]$Linhas = 50,
    [string]$Status = '', [string]$Pilar = 'Escola', [string]$Elenco = '',
    [switch]$EscreverRoteiro, [switch]$Escrever, [string]$Arquivo = '', [switch]$SoConferir,
    [string]$Fase = 'roteiro', [string]$Nota = '', [switch]$Final, [switch]$Refazer,
    [string]$Cenas = '', [switch]$Longo, [string]$Para = '.', [int]$Dias = 7,
    [string]$Formato = 'short', [string]$Privacidade = 'private', [string]$Quando = '',
    [int]$Episodio = 0, [switch]$Fresco, [switch]$Coletar, [int]$Temas = 0, [string]$Chave = '',
    [string]$Tipo = '', [string]$Personagem = '', [string]$Busca = '',
    [ValidateSet('recentes', 'antigos', 'titulo', 'duracao')][string]$Ordem = 'recentes',
    [switch]$Vetorizar, [string]$Pecas = '', [switch]$Rodar, [switch]$Quebrar,
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Resto = @()
)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
Add-Type -AssemblyName System.Net.Http

$RAIZ = $PSScriptRoot
$PASTA_LOCAL = Join-Path $env:LOCALAPPDATA 'e-se-fosse'
New-Item -ItemType Directory -Force $PASTA_LOCAL | Out-Null
$ARQ_CURSOR = Join-Path $PASTA_LOCAL 'grokbot-cursor.json'
$ARQ_TUNEL = Join-Path $PASTA_LOCAL 'tunel.pid'

function Sair([int]$codigo, [string]$texto) {
    if ($texto) { if ($codigo -eq 0) { Write-Output $texto } else { [Console]::Error.WriteLine($texto) } }
    exit $codigo
}

# ------------------------------------------------------------------ modo e endereço
$config = $null
$arqConfig = Join-Path $RAIZ 'implantar.config'
if ($Modo -eq 'auto') { $Modo = if (Test-Path $arqConfig) { 'notebook' } else { 'local' } }
if ($Modo -eq 'notebook') {
    if (-not (Test-Path $arqConfig)) { Sair 4 'Modo notebook sem implantar.config. Rode .\implantar.ps1 primeiro.' }
    $config = Get-Content $arqConfig -Raw | ConvertFrom-Json
}
$BASE = if ($env:ESTUDIO_URL) { $env:ESTUDIO_URL.TrimEnd('/') }
        elseif ($Modo -eq 'notebook') { 'http://127.0.0.1:18810' } else { 'http://127.0.0.1:8810' }

function Get-Token {
    if ($env:ESTUDIO_TOKEN) { return $env:ESTUDIO_TOKEN.Trim() }
    $arq = Join-Path $PASTA_LOCAL 'token-agente.txt'
    if (Test-Path $arq) { return (Get-Content $arq -Raw).Trim() }
    return ''
}

function Test-Estudio {
    $c = New-Object System.Net.Http.HttpClient
    $c.Timeout = [TimeSpan]::FromSeconds(3)
    # /saude não tem dado nenhum e não pede token; servidor antigo sem /saude: 401/403 também é "no ar"
    try {
        $r = $null
        try { $r = $c.GetAsync("$BASE/saude").Result } catch { $r = $null }
        if ($null -eq $r) { return $false }
        $s = [int]$r.StatusCode
        if ($s -eq 404) {
            try { $r = $c.GetAsync("$BASE/api/estado").Result } catch { $r = $null }
            if ($null -eq $r) { return $false }
            $s = [int]$r.StatusCode
        }
        return ($s -lt 400 -or $s -eq 401 -or $s -eq 403)
    } finally { $c.Dispose() }
}

function Open-Tunel {
    if ($Modo -ne 'notebook' -or $env:ESTUDIO_URL) { return }
    if (Test-Estudio) { return }
    $srv = $config.servidor
    & ssh -o BatchMode=yes -o ConnectTimeout=8 $srv true 2>$null
    if ($LASTEXITCODE -ne 0) {
        Sair 3 ("Sem acesso ssh por chave a $srv. Crie a chave uma vez: ssh-keygen -t ed25519 ; " +
            "type `$env:USERPROFILE\.ssh\id_ed25519.pub | ssh $srv `"cat >> ~/.ssh/authorized_keys`"")
    }
    $p = Start-Process ssh -PassThru -WindowStyle Hidden -ArgumentList @(
        '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes', '-o', 'ServerAliveInterval=30',
        '-N', '-L', '18810:127.0.0.1:8810', $srv)
    Set-Content $ARQ_TUNEL $p.Id
    foreach ($i in 1..15) { if (Test-Estudio) { return }; Start-Sleep -Milliseconds 500 }
}

# ------------------------------------------------------------------ HTTP
function Invoke-Estudio([string]$metodo, [string]$caminho, $corpo = $null, [string]$chaveIdem = '', [int]$prazo = 30) {
    $c = New-Object System.Net.Http.HttpClient
    $c.Timeout = [TimeSpan]::FromSeconds($prazo)
    $msg = New-Object System.Net.Http.HttpRequestMessage ([System.Net.Http.HttpMethod]::new($metodo)), "$BASE$caminho"
    $tok = Get-Token
    if ($tok) { [void]$msg.Headers.TryAddWithoutValidation('X-Estudio-Token', $tok) }
    if ($chaveIdem) { [void]$msg.Headers.TryAddWithoutValidation('Idempotency-Key', $chaveIdem) }
    # quem chama e o que está fazendo: aparece em Integração › Atividade do Grok
    [void]$msg.Headers.TryAddWithoutValidation('User-Agent', 'estudio.ps1')
    if ($env:ESTUDIO_AGENTE) { [void]$msg.Headers.TryAddWithoutValidation('X-Estudio-Agente', [uri]::EscapeDataString($env:ESTUDIO_AGENTE)) }
    if ($env:ESTUDIO_TAREFA) { [void]$msg.Headers.TryAddWithoutValidation('X-Estudio-Tarefa', [uri]::EscapeDataString($env:ESTUDIO_TAREFA)) }
    if ($null -ne $corpo) {
        $texto = $corpo | ConvertTo-Json -Depth 30 -Compress
        $msg.Content = New-Object System.Net.Http.ByteArrayContent (, [Text.Encoding]::UTF8.GetBytes($texto))
        $msg.Content.Headers.ContentType = [System.Net.Http.Headers.MediaTypeHeaderValue]::Parse('application/json; charset=utf-8')
    }
    try { $r = $c.SendAsync($msg).Result }
    catch { Sair 2 "O estúdio não respondeu em $BASE. Ligue com: .\estudio.ps1 ligar (ou o PC/notebook está desligado)." }
    finally { }
    $bytes = $r.Content.ReadAsByteArrayAsync().Result
    $c.Dispose()
    $bruto = [Text.Encoding]::UTF8.GetString($bytes)
    $dados = $null
    try { $dados = $bruto | ConvertFrom-Json } catch { $dados = $null }
    $status = [int]$r.StatusCode
    if ($status -ge 400) {
        if ($Json) { Write-Output $bruto }
        $e = if ($dados -and $dados.erro) { $dados.erro } else { $null }
        $texto = if ($e) { "Erro $status $($e.codigo): $($e.mensagem)" + $(if ($e.como_resolver) { "`nComo resolver: $($e.como_resolver)" } else { '' }) }
                 else { "Erro $status em $metodo ${caminho}: $bruto" }
        Sair $(if ($status -eq 401) { 3 } else { 1 }) $texto
    }
    return @{ dados = $dados; bruto = $bruto; status = $status }
}

function Saida($r, [scriptblock]$texto) {
    if ($Json) { Write-Output $r.bruto; exit 0 }
    & $texto $r.dados
    exit 0
}

function Chave-Idem([string]$nome) { if ($Chave) { $Chave } else { "$nome-$(Get-Date -Format yyyyMMddHH)" } }
function Exigir([string]$valor, [string]$uso) { if (-not $valor) { Sair 4 "Uso: .\estudio.ps1 $uso" } }
function Lista-Int([string]$t) { if (-not $t) { return @() }; return @($t -split ',' | Where-Object { $_ } | ForEach-Object { [int]$_ }) }
function Ler-Json([string]$arq) {
    if (-not (Test-Path $arq)) { Sair 4 "Arquivo não encontrado: $arq" }
    return ([IO.File]::ReadAllText((Resolve-Path $arq), [Text.Encoding]::UTF8) | ConvertFrom-Json)
}

# ------------------------------------------------------------------ comandos sem servidor
switch ($Comando) {
    'ajuda' {
        Get-Content $PSCommandPath -TotalCount 17 | Select-Object -Skip 1 | ForEach-Object { $_ }
        Write-Output 'Comandos: resumo, diagnostico, eventos, trabalhos, trabalho, cancelar, repetir, episodios,'
        Write-Output '  episodio, criar, roteiro, conferir, checkpoints, aprovar, reprovar, desenhar, desenhos, produzir,'
        Write-Output '  laudo, galeria, baixar, arquivar, restaurar, agenda, agendar, pedir-publicacao, publicacao,'
        Write-Output '  enviar, cancelar-pedido, gastos, metricas, registrar-metricas, ajustes, ajustar, radar,'
        Write-Output '  banco, vetor, arte, biblioteca, versao, ligar, desligar.'
        Write-Output 'Análises e gerentes: manual, analises, conferencia, gerentes [-Rodar], papeis, contexto,'
        Write-Output '  relatorio <papel> -Arquivo r.json, propor <papel> -Arquivo p.json, validar <id>,'
        Write-Output '  moldes [-Quebrar], pedidos [-Coletar], tiktok, pilares. Detalhes: docs/GROKBOT.md'
        exit 0
    }
    'ligar' {
        if ($Modo -eq 'local') { & (Join-Path $RAIZ 'rodar-local.ps1'); exit $LASTEXITCODE }
        & ssh -o BatchMode=yes $config.servidor "cd $($config.pasta) && docker compose up -d"
        if ($LASTEXITCODE -ne 0) { Sair 3 'Não consegui ligar no notebook (ssh/docker).' }
        Open-Tunel; Sair 0 'Estúdio ligado no notebook.'
    }
    'desligar' {
        if ($Modo -eq 'local') { & (Join-Path $RAIZ 'rodar-local.ps1') -Parar; exit 0 }
        & ssh -o BatchMode=yes $config.servidor "cd $($config.pasta) && docker compose stop"
        if (Test-Path $ARQ_TUNEL) { Stop-Process -Id ([int](Get-Content $ARQ_TUNEL)) -ErrorAction SilentlyContinue; Remove-Item $ARQ_TUNEL }
        Sair 0 'Estúdio desligado no notebook.'
    }
}

Open-Tunel
if (-not (Test-Estudio)) { Sair 2 "O estúdio está fora do ar ($BASE). Use: .\estudio.ps1 ligar" }

# ------------------------------------------------------------------ comandos
switch ($Comando) {
    'versao' { Saida (Invoke-Estudio GET '/api/agente/versao') { param($d) "Estúdio $($d.app) ($($d.git)) · API do agente $($d.api_agente) · banco $($d.esquema_banco)" } }
    'resumo' {
        Saida (Invoke-Estudio GET "/api/agente/resumo$(if ($Fresco) { '?fresco=true' })") {
            param($d)
            "Saúde: $($d.saude.geral) · modo $($d.servidor.modo) · $($d.servidor.versao)"
            if ($d.fila.rodando) { "Produzindo: $($d.fila.rodando.titulo) — $($d.fila.rodando.etapa_atual) ($([math]::Round($d.fila.rodando.progresso * 100))%)" } else { 'Nada produzindo agora.' }
            "Fila de 7 dias: $($d.agenda_7_dias.dias_cobertos)/7 (regra 10 $($d.agenda_7_dias.regra10)) · esperando na fila: $($d.fila.esperando)"
            "Gasto hoje: US$ $($d.gasto_hoje.usd) de $($d.gasto_hoje.teto_usd) · imagens pagas $($d.gasto_hoje.imagens_pagas)/$($d.gasto_hoje.limite_imagens)"
            foreach ($a in $d.alertas) { "! $($a.codigo): $($a.texto)" }
        }
    }
    'diagnostico' { Saida (Invoke-Estudio GET "/api/agente/diagnostico$(if ($Fresco) { '?fresco=true' })") { param($d) "Saúde: $($d.geral)"; foreach ($g in $d.grupos.PSObject.Properties) { foreach ($i in $g.Value.itens) { "  [$($i.estado)] $($g.Value.titulo): $($i.nome) — $($i.detalhe)" } } } }
    'eventos' {
        $desde = $Desde
        if ($desde -lt 0) { $desde = if (Test-Path $ARQ_CURSOR) { [int]((Get-Content $ARQ_CURSOR -Raw | ConvertFrom-Json).ultimo) } else { 0 } }
        $r = Invoke-Estudio GET "/api/agente/eventos?desde=$desde$(if ($Tipos) { "&tipos=$([uri]::EscapeDataString($Tipos))" })"
        @{ ultimo = $r.dados.ultimo; boot_id = $r.dados.boot_id } | ConvertTo-Json | Set-Content $ARQ_CURSOR -Encoding UTF8
        Saida $r { param($d) if (-not $d.eventos) { 'Nada novo.' }; foreach ($e in $d.eventos) { "#$($e.id) $($e.em) [$($e.tipo)] $($e.texto)" } }
    }
    'trabalhos' { Saida (Invoke-Estudio GET "/api/agente/trabalhos$(if ($Estado) { "?estado=$Estado" })") { param($d) foreach ($t in $d.trabalhos) { "#$($t.id) [$($t.estado)] $($t.titulo)$(if ($t.etapa_atual) { " — $($t.etapa_atual)" })" } } }
    'trabalho' { Exigir $A1 'trabalho <id> [-Linhas 80]'; Saida (Invoke-Estudio GET "/api/agente/trabalhos/${A1}?linhas=$Linhas") { param($d) "#$($d.trabalho.id) [$($d.trabalho.estado)] $($d.trabalho.titulo) — $($d.trabalho.etapa_atual)"; foreach ($l in $d.registro) { "  $($l.hora) $($l.texto)" } } }
    'cancelar' { Exigir $A1 'cancelar <id>'; Saida (Invoke-Estudio POST "/api/agente/trabalhos/$A1/cancelar" @{}) { param($d) "Cancelado: $($d.cancelado)" } }
    'repetir' { Exigir $A1 'repetir <id>'; Saida (Invoke-Estudio POST "/api/agente/trabalhos/$A1/repetir" @{} (Chave-Idem "repetir-$A1")) { param($d) "Novo trabalho #$($d.trabalho.id) (repete #$($d.repete))" } }
    'episodios' { Saida (Invoke-Estudio GET "/api/agente/episodios$(if ($Status) { "?status=$Status" })") { param($d) foreach ($e in $d.episodios) { "#$($e.id) [$($e.status)] $($e.titulo)$(if ($e.publicar_em) { " · $($e.publicar_em)" })" } } }
    'episodio' { Exigir $A1 'episodio <id>'; Saida (Invoke-Estudio GET "/api/agente/episodios/$A1") { param($d) $e = $d.episodio; "#$($e.id) [$($e.status)] $($e.titulo) · pilar $($e.pilar) · roteiro: $(if ($e.roteiro) { $e.roteiro_origem } else { 'não' }) · arquivos: $($e.arquivos.Count)" } }
    'criar' {
        Exigir $A1 'criar "<tema>" [-Pilar Escola] [-Elenco Léo,Mel] [-EscreverRoteiro]'
        $corpo = @{ tema = $A1; pilar = $Pilar; elenco = @($Elenco -split ',' | Where-Object { $_ }); escrever_roteiro = [bool]$EscreverRoteiro }
        Saida (Invoke-Estudio POST '/api/agente/episodios' $corpo (Chave-Idem "criar-$($A1.GetHashCode())")) { param($d) "Episódio #$($d.episodio.id) criado: $($d.episodio.tema)"; foreach ($a in $d.avisos) { "! $a" }; if ($d.tarefa_roteiro) { 'A IA está escrevendo o roteiro (evento episodio.roteiro_escrito).' } }
    }
    'roteiro' {
        Exigir $A1 'roteiro <id> -Escrever | roteiro <id> -Arquivo r.json [-SoConferir]'
        if ($Escrever) { Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/roteiro/escrever" @{} (Chave-Idem "roteiro-$A1")) { param($d) "Roteiro em produção (tarefa $($d.tarefa.chave))." } }
        Exigir $Arquivo 'roteiro <id> -Arquivo r.json [-SoConferir]'
        $corpo = @{ roteiro = (Ler-Json $Arquivo); modo = $(if ($SoConferir) { 'so_conferir' } else { 'conferir_e_salvar' }) }
        Saida (Invoke-Estudio PUT "/api/agente/episodios/$A1/roteiro" $corpo) { param($d) "Conforme. Salvo: $($d.salvo)"; foreach ($r in $d.conformidade.regras) { if ($r.status -in 'aviso', 'manual') { "  [$($r.status)] regra $($r.regra) $($r.nome) $($r.trecho)" } } }
    }
    'conferir' {
        if ($Arquivo) { $r = Invoke-Estudio POST '/api/agente/conformidade' @{ roteiro = (Ler-Json $Arquivo) } }
        else { Exigir $A1 'conferir -Arquivo r.json | conferir <id> [-Fase pacote]'; $r = Invoke-Estudio GET "/api/agente/episodios/$A1/conformidade?fase=$Fase" }
        Saida $r { param($d) "Fase $($d.fase): $(if ($d.ok) { 'APROVADO' } else { 'REPROVADO' })"; foreach ($x in $d.regras) { if ($x.status -ne 'ok' -and $x.status -ne 'nao_se_aplica') { "  [$($x.status)] regra $($x.regra) $($x.nome)$(if ($x.trecho) { ': ' + $x.trecho })$(if ($x.correcao) { ' → ' + $x.correcao })" } } }
    }
    'checkpoints' { Exigir $A1 'checkpoints <id>'; Saida (Invoke-Estudio GET "/api/agente/episodios/$A1/checkpoints") { param($d) foreach ($c in $d.checkpoints) { "$($c.etapa): $($c.estado) (quem pode: $($c.quem_pode))$(if ($c.motivo) { ' — ' + $c.motivo })" } } }
    'aprovar' { Exigir $A2 'aprovar <id> <etapa> [-Nota "..."]'; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/checkpoints/$A2/aprovar" @{ nota = $Nota }) { param($d) "$($d.etapa): $($d.estado) por $($d.por)" } }
    'reprovar' { Exigir $A2 'reprovar <id> <etapa> -Nota "o que refazer"'; Exigir $Nota 'reprovar <id> <etapa> -Nota "o que refazer"'; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/checkpoints/$A2/reprovar" @{ nota = $Nota }) { param($d) "$($d.etapa): $($d.estado)" } }
    'desenhar' { Exigir $A1 'desenhar <id> [-Final] [-Refazer] [-Cenas 2,3]'; $corpo = @{ rascunho = -not $Final; refazer = [bool]$Refazer; cenas = @(Lista-Int $Cenas) }; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/desenhar" $corpo (Chave-Idem "desenhar-$A1")) { param($d) "Desenhista na fila: trabalho #$($d.trabalho.id)" } }
    'desenhos' { Exigir $A1 'desenhos <id>'; Saida (Invoke-Estudio GET "/api/agente/episodios/$A1/desenhos") { param($d) "$($d.aprovadas)/$($d.total) aprovadas · $($d.reprovadas) reprovadas · Gemini US$ $($d.gasto_gemini_usd)"; foreach ($p in $d.pendencias_manuais) { "  pendente: $p" } } }
    'produzir' { Exigir $A1 'produzir <id> [-Final] [-Longo]'; $corpo = @{ rascunho = -not $Final; longo = [bool]$Longo }; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/produzir" $corpo (Chave-Idem "produzir-$A1-$([bool]$Final)")) { param($d) "$(if ($d.ja_na_fila) { 'Já estava na fila' } else { 'Na fila' }): trabalho #$($d.trabalho.id)" } }
    'laudo' { Exigir $A1 'laudo <id>'; Saida (Invoke-Estudio GET "/api/agente/episodios/$A1/laudo") { param($d) "Pronto para pedir publicação: $($d.pronto_para_pedir_publicacao)"; foreach ($m in $d.motivos) { "  - $m" }; if ($d.videos.short) { "Short: $($d.videos.short.duracao_s) s · sha256 $($d.videos.short.sha256)" } } }
    'galeria' { Saida (Invoke-Estudio GET "/api/agente/galeria?ordem=$Ordem") { param($d) foreach ($e in $d.episodios) { "$($e.pasta): $($e.titulo) ($(@($e.arquivos).Count) arquivos)$(if ($e.produzido_em) { ' · ' + $e.produzido_em.Substring(0, 16).Replace('T', ' ') })" } } }
    'baixar' {
        Exigir $A1 'baixar <url> [-Para pasta]'
        $c = New-Object System.Net.Http.HttpClient; $tok = Get-Token
        if ($tok) { [void]$c.DefaultRequestHeaders.TryAddWithoutValidation('X-Estudio-Token', $tok) }
        $url = if ($A1 -like 'http*') { $A1 } else { "$BASE$A1" }
        $r = $c.GetAsync($url).Result
        if (-not $r.IsSuccessStatusCode) { Sair 1 "Erro $([int]$r.StatusCode) ao baixar $A1" }
        New-Item -ItemType Directory -Force $Para | Out-Null
        $destino = Join-Path (Resolve-Path $Para) ([uri]$url).Segments[-1]
        [IO.File]::WriteAllBytes($destino, $r.Content.ReadAsByteArrayAsync().Result)
        Sair 0 "Baixado: $destino"
    }
    'arquivar' { Exigir $A1 'arquivar <pasta>'; Saida (Invoke-Estudio POST "/api/agente/galeria/$A1/arquivar" @{}) { param($d) "Arquivado: $A1" } }
    'restaurar' { Exigir $A1 'restaurar <pasta>'; Saida (Invoke-Estudio POST "/api/agente/galeria/$A1/restaurar" @{}) { param($d) "Restaurado: $A1" } }
    'agenda' { Saida (Invoke-Estudio GET "/api/agente/agenda?dias=$Dias") { param($d) "Regra 10: $($d.regra10.cobertos)/$($d.regra10.minimo_dias) ($($d.regra10.status))"; foreach ($b in $d.buracos) { "  vaga: $b" }; foreach ($s in $d.sugestao) { "  sugestão: episódio $($s.episodio_id) em $($s.publicar_em)" } } }
    'agendar' { Exigir $A2 'agendar <id> "2026-12-02 08:00"'; $quando = ($A2 -replace ' ', 'T'); Saida (Invoke-Estudio PUT "/api/agente/episodios/$A1/agenda" @{ publicar_em = $quando }) { param($d) "Agendado: $($d.publicar_em)" } }
    'pedir-publicacao' { Exigir $A1 'pedir-publicacao <id> [-Formato short] [-Privacidade public] [-Quando "..."]'; $corpo = @{ formato = $Formato; privacidade = $Privacidade; publicar_em = $(if ($Quando) { $Quando -replace ' ', 'T' } else { $null }) }; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/publicacao/pedidos" $corpo) { param($d) "Pedido #$($d.pedido.id) esperando o Julio aprovar no painel. Prévia: $($d.pedido.link_previa)" } }
    'publicacao' { Exigir $A1 'publicacao <id>'; Saida (Invoke-Estudio GET "/api/agente/episodios/$A1/publicacao") { param($d) foreach ($p in $d.pedidos) { "#$($p.id) [$($p.estado)] $($p.formato) $($p.privacidade)$(if ($p.video_id) { ' → ' + $p.video_id })" } } }
    'enviar' { Exigir $A2 'enviar <id> <pedido>'; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/publicacao/pedidos/$A2/enviar" @{} (Chave-Idem "enviar-$A1-$A2")) { param($d) "Envio começou (tarefa $($d.tarefa.chave))." } }
    'cancelar-pedido' { Exigir $A2 'cancelar-pedido <id> <pedido>'; Saida (Invoke-Estudio POST "/api/agente/episodios/$A1/publicacao/pedidos/$A2/cancelar" @{}) { param($d) "Pedido #$($d.pedido.id) cancelado." } }
    'gastos' { Saida (Invoke-Estudio GET "/api/agente/gastos?dias=$Dias") { param($d) "Hoje: US$ $($d.hoje_usd) de $($d.teto_dia_usd) · imagens $($d.imagens_hoje)/$($d.limite_imagens) · bloqueado: $($d.bloqueado_hoje)" } }
    'metricas' { Saida (Invoke-Estudio GET "/api/agente/metricas$(if ($Episodio) { "?episodio_id=$Episodio" })") { param($d) foreach ($p in $d.por_pilar) { "$($p.pilar): $($p.views) views · retenção $($p.retencao_media) · CTR $($p.ctr)" } } }
    'registrar-metricas' { Exigir $Arquivo 'registrar-metricas -Arquivo m.json'; Saida (Invoke-Estudio POST '/api/agente/metricas' (Ler-Json $Arquivo)) { param($d) "Gravados: $($d.gravados)" } }
    'ajustes' { Saida (Invoke-Estudio GET '/api/agente/ajustes') { param($d) "O agente pode mudar: $($d.agente_pode_mudar -join ', ')" } }
    'ajustar' {
        $pares = @($A1, $A2) + $Resto | Where-Object { $_ -and $_ -like '*=*' }
        if (-not $pares) { Sair 4 'Uso: .\estudio.ps1 ajustar chave=valor [chave=valor…]' }
        $corpo = @{}
        foreach ($p in $pares) {
            $k, $v = $p -split '=', 2
            try { $corpo[$k] = $v | ConvertFrom-Json } catch { $corpo[$k] = $v }
        }
        Saida (Invoke-Estudio PATCH '/api/agente/ajustes' $corpo) { param($d) "Alterado: $(($d.alterado.PSObject.Properties.Name) -join ', ')" }
    }
    'radar' {
        if ($Coletar) { Saida (Invoke-Estudio POST '/api/agente/radar/coletar' @{} (Chave-Idem 'radar')) { param($d) 'Radar coletando (evento radar.coletado ao terminar).' } }
        if ($Temas -gt 0) { Saida (Invoke-Estudio POST '/api/agente/radar/temas' @{ quantos = $Temas }) { param($d) foreach ($t in $d.temas) { "$($t.tema) [$($t.pilar)] · formato: $($t.formato)" } } }
        Saida (Invoke-Estudio GET '/api/agente/radar') { param($d) "Ranking de $($d.data) ($($d.idade_dias) dia(s)): $(@($d.ranking).Count) vídeos" }
    }
    'banco' {
        $q = @()
        if ($Tipo) { $q += "tipo=$Tipo" }
        if ($Personagem) { $q += "personagem=$([uri]::EscapeDataString($Personagem))" }
        if ($Busca) { $q += "busca=$([uri]::EscapeDataString($Busca))" }
        Saida (Invoke-Estudio GET "/api/agente/banco-imagens$(if ($q) { '?' + ($q -join '&') })") {
            param($d) "Banco: $($d.resumo.total) itens · vetor $($d.resumo.vetor) · imagem $($d.resumo.imagem)"
            foreach ($i in @($d.itens) | Select-Object -First 40) { "  [$($i.tipo)] $($i.categoria): $($i.nome)$(if ($i.personagem) { ' · ' + $i.personagem })$(if ($i.episodio) { ' · ' + $i.episodio }) ($($i.origem))" }
        }
    }
    'vetor' {
        Saida (Invoke-Estudio GET '/api/agente/vetor') {
            param($d) foreach ($p in $d.personagens) { "$($p.nome): $(if ($p.em_uso) { 'EM USO (vetor)' } else { 'disponível, hoje como imagem' }) · desenho $($p.desenho)" }
            "Movimentos: $($d.movimentos -join ', ')"
        }
    }
    'biblioteca' {
        Saida (Invoke-Estudio GET '/api/agente/biblioteca') {
            param($d)
            "Cenários: $((@($d.cenarios.PSObject.Properties) | ForEach-Object { "$($_.Name)$(if ($_.Value.origem -eq 'historia') { '*' })" }) -join ', ')  (* = criado por uma história)"
            "Objetos: $((@($d.objetos.PSObject.Properties) | ForEach-Object { "$($_.Name)$(if (-not $_.Value.pronto) { ' (sem desenho)' })" }) -join ', ')"
            "Efeitos: $((@($d.efeitos.PSObject.Properties.Name)) -join ', ')"
            foreach ($p in @($d.expressoes.PSObject.Properties)) { "Expressões de $($p.Name): $($p.Value -join ', ')" }
        }
    }
    'arte' {
        if ($Vetorizar) {
            Exigir $A1 'arte <slug> -Vetorizar [-Pecas cabecas,bracos,roupa]'
            $corpo = @{}; if ($Pecas) { $corpo.pecas = @($Pecas -split ',' | Where-Object { $_ }) }
            Saida (Invoke-Estudio POST "/api/agente/vetor/arte/$A1/vetorizar" $corpo (Chave-Idem "arte-$A1")) { param($d) "Vetorizando $A1 ($($d.pecas -join ', ')): tarefa $($d.tarefa.chave) (evento arte.vetorizada ao terminar)." }
        }
        Saida (Invoke-Estudio GET '/api/agente/vetor/arte') {
            param($d) foreach ($p in $d.personagens) { "$($p.slug): $($p.cabecas) cabeças · braços $($p.bracos)/2 · roupa $(if ($p.roupa) { 'sim' } else { 'não' }) · pernas $(if ($p.pernas) { 'sim' } else { 'não' })$(if ($p.boneco_completo) { ' · BONECO PRONTO' })$(if (@($p.falta).Count) { ' · falta: ' + ($p.falta -join ', ') })" }
        }
    }
    # -------------------------------------------------------------- análises e gerentes
    'manual' {
        if ($Json) { Write-Output (@{ manual = "$BASE/grok"; openapi = "$BASE/api/agente/openapi.json" } | ConvertTo-Json -Compress); exit 0 }
        Sair 0 "Manual do Grok (instruções + biblioteca da API): $BASE/grok`nOpenAPI do agente: $BASE/api/agente/openapi.json"
    }
    'analises' {
        Saida (Invoke-Estudio GET '/api/agente/analises') {
            param($d) $c = $d.canal
            # a API manda fração (0.8) ou porcentagem (80): mostra sempre em %
            function Pct($x) { if ($null -eq $x) { '—' } elseif ([double]$x -le 1.5) { "$([math]::Round([double]$x * 100))%" } else { "$([math]::Round([double]$x))%" } }
            "Canal: $($c.videos) vídeo(s) · normal $(if ($null -ne $c.normal_views) { "$($c.normal_views) views" } else { 'ainda sem dados' }) · continuaram $(Pct $c.mediana_continuaram) (meta $(Pct $c.meta_continuaram))"
            foreach ($a in @($d.alertas)) { "  [$($a.nivel)] $($a.titulo): $($a.texto)" }
            foreach ($v in @($d.videos) | Select-Object -First 15) { "  #$($v.episodio_id) $($v.titulo) · $($v.views) views · continuaram $(Pct $v.continuaram_pct)$(if ($v.multiplicador) { " · $($v.multiplicador)x o normal" })" }
        }
    }
    'conferencia' {
        Exigir $A1 'conferencia <id do episódio>'
        Saida (Invoke-Estudio GET "/api/agente/episodios/$A1/conferencia") {
            param($d) $l = $d.conferencia
            if (-not $l) { "Episódio $A1 ainda não tem conferência (renderize primeiro)."; return }
            "Conferência do episódio ${A1}: $(if ($l.aprovado) { 'aprovado' } else { "$($l.avisos) aviso(s)" })"
            foreach ($i in @($l.itens)) { "  [$($i.status)] $($i.nome)$(if ($null -ne $i.valor) { ': ' + $i.valor })" }
        }
    }
    'gerentes' {
        if ($Rodar) {
            Saida (Invoke-Estudio POST '/api/agente/consultoria/rodar' @{} '' 300) {
                param($d) foreach ($p in @('qualidade', 'estudio')) { if ($d.$p) { "${p}: relatório $($d.$p.relatorio_id) · $(@($d.$p.propostas).Count) proposta(s)" } }
            }
        }
        Saida (Invoke-Estudio GET '/api/agente/consultoria') {
            param($d)
            "Gerentes: última rodada $(if ($d.ultima_rodada) { $d.ultima_rodada } else { 'nunca' }) · próxima $($d.proxima_rodada)"
            foreach ($r in @($d.relatorios) | Select-Object -First 2) { "  [$($r.papel) · $($r.autor)] $($r.resumo)" }
            "Pendentes (o Julio decide no painel): $(@($d.pendentes).Count)"
            foreach ($p in @($d.pendentes)) { "  #$($p.id) [$($p.papel)] [$($p.tipo)] [$($p.prioridade)] $($p.titulo)$(if ($p.dados.validacao) { " · nota $($p.dados.validacao.nota) ($($p.dados.validacao.veredito))" })" }
            "A fazer: $(@($d.a_fazer).Count)"
            foreach ($p in @($d.a_fazer)) { "  #$($p.id) [$($p.tipo)] $($p.titulo)" }
        }
    }
    'papeis' {
        Saida (Invoke-Estudio GET '/api/agente/consultoria/papeis') {
            param($d) foreach ($p in $d.papeis.PSObject.Properties) { "$($p.Name): $($p.Value.nome) — $($p.Value.foco)" }
            "Tipos: $($d.tipos -join ', ') · prioridades: $($d.prioridades -join ', ')"
            $d.como_usar
        }
    }
    'contexto' {
        Saida (Invoke-Estudio GET '/api/agente/consultoria/contexto' $null '' 60) {
            param($d) $c = $d.contexto
            "Retrato de $($c.gerado_em) (use -Json para ler tudo):"
            "  episódios recentes: $(@($c.episodios_recentes).Count) · conferências: $(@($c.conferencias).Count) · falhas em 3 dias: $(@($c.falhas_3_dias).Count)"
            "  pilares: $($c.pilares -join ', ')"
            "  moldes dos virais: $(@($c.moldes_dos_virais).Count) · propostas recentes: $(@($c.propostas_recentes).Count)"
        }
    }
    'relatorio' {
        Exigir $A1 'relatorio <qualidade|estudio> -Arquivo relatorio.json   ({resumo, propostas[], fontes[]})'
        Exigir $Arquivo 'relatorio <qualidade|estudio> -Arquivo relatorio.json'
        $corpo = Ler-Json $Arquivo
        $corpo | Add-Member -Force -NotePropertyName papel -NotePropertyValue $A1
        Saida (Invoke-Estudio POST '/api/agente/consultoria/relatorios' $corpo) { param($d) "Relatório $($d.relatorio_id) entregue · propostas pendentes: $(@($d.propostas) -join ', ') (o Julio decide no painel)" }
    }
    'propor' {
        Exigir $A1 'propor <qualidade|estudio> -Arquivo proposta.json   ({tipo, titulo, detalhe, motivo, prioridade, tema|pilar})'
        Exigir $Arquivo 'propor <qualidade|estudio> -Arquivo proposta.json'
        $corpo = Ler-Json $Arquivo
        $corpo | Add-Member -Force -NotePropertyName papel -NotePropertyValue $A1
        Saida (Invoke-Estudio POST '/api/agente/consultoria/propostas' $corpo) { param($d) "Proposta #$($d.proposta.id) ($($d.proposta.tipo)) criada, pendente: $($d.proposta.titulo)" }
    }
    'validar' {
        Exigir $A1 'validar <id da proposta de pilar novo>'
        Saida (Invoke-Estudio POST "/api/agente/consultoria/validar/$A1" @{} '' 180) {
            param($d) $v = $d.validacao; $n = $v.numeros
            "Pilar $($v.pilar): nota $($v.nota) — $($v.veredito)"
            "  demanda $($v.demanda) · abertura $($v.abertura) · curto $($v.curto)"
            "  $($n.videos) vídeos · mediana $($n.mediana_views) views · $($n.canais) canais · 3 maiores com $($n.tres_maiores_pct)% · buscas: $($v.termos -join ' | ')"
        }
    }
    'moldes' {
        if ($Quebrar) { Saida (Invoke-Estudio POST '/api/agente/radar/moldes' @{}) { param($d) "Quebrando até 3 virais (tarefa $($d.tarefa.chave)). Veja depois: .\estudio.ps1 moldes" } }
        Saida (Invoke-Estudio GET '/api/agente/radar/moldes') {
            param($d) "Moldes: $(@($d.moldes).Count) · outliers ainda por quebrar: $($d.faltam_quebrar)"
            foreach ($m in @($d.moldes)) { "  $($m.titulo) ($($m.outlier)x) — molde: $($m.molde)$(if ($m.exemplo_tema) { ' · ex.: ' + $m.exemplo_tema })" }
        }
    }
    'pedidos' {
        if ($Coletar) { Saida (Invoke-Estudio POST '/api/agente/publico/coletar' @{} '' 120) { param($d) "Comentários lidos. Veja: .\estudio.ps1 pedidos" } }
        Saida (Invoke-Estudio GET '/api/agente/publico/pedidos') {
            param($d) "Ideias do público: $(@($d.ideias).Count) · votos: $(@($d.votos).Count) · bloqueados: $($d.bloqueados)"
            foreach ($i in @($d.ideias) | Select-Object -First 15) { "  $($i.ideia) · $($i.pedidos) pedido(s) · $($i.curtidas) curtida(s)" }
        }
    }
    'tiktok' {
        Saida (Invoke-Estudio GET '/api/agente/tiktok/estatisticas' $null '' 60) {
            param($d) $p = $d.perfil
            "TikTok $(if ($d.estado.conectado) { 'conectado' } else { 'DESCONECTADO' }): $($p.display_name) · $($p.follower_count) seguidores · $($p.video_count) vídeos · $($p.likes_count) curtidas · normal $($d.normal_views) views"
            foreach ($v in @($d.videos) | Select-Object -First 10) { "  $($v.title) · $($v.view_count) views$(if ($v.multiplicador) { " · $($v.multiplicador)x" })" }
        }
    }
    'pilares' {
        Saida (Invoke-Estudio GET '/api/agente/pilares') { param($d) "Pilares: $($d.todos -join ', ')"; foreach ($e in @($d.extras)) { "  novo: $($e.nome) — $($e.descricao)" } }
    }
    default { Sair 4 "Comando desconhecido: $Comando. Veja: .\estudio.ps1 ajuda" }
}
