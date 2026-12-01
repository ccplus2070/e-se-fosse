# Ritmo, conferência automática e portal de análises

O que o estúdio faz para um Short segurar quem chega pelo feed, e como medir
depois de postar. As metas vêm das boas práticas de Shorts que estudamos
(30/11/2026) e ficam em constantes no código, fáceis de ajustar.

## 1. Montagem no ritmo dos virais

| O quê | Meta | Onde |
|---|---|---|
| Troca de imagem (corte, zoom de impacto, flash, efeito) | ~13 a cada 10 s, nunca mais de 2 s parado | `camera.tomadas_da_cena` (`TROCA_ALVO=0.95 s`) |
| Rosto em close | 30% a 60% do tempo | tomada `fala`: close em quem fala, sozinho |
| 1º quadro | rosto grande reagindo + título | `produtor.render_formato` (`quadro_abertura`) |
| Palavra forte / onomatopeia | zoom de impacto + flash branco | `camera.pulso`, `produtor._clarao` |
| Troca de cena | "whip" de câmera | `produtor.WHIP` |
| Som entre falas | nunca cai 10 dB (música/ambiente se sobrepõem 0,15 s) | `produtor.EMENDA_SOM`, `Mixer.em_loop(rampa_s=…)` |
| Final | painel de comentário digitando UMA palavra; últimos 0,35 s emendam no 1º quadro (loop) | `montagem.painel_comentario`, `produtor.LOOP` |
| Volume | -14 LUFS | `montagem.normalizar_audio` |

Cena encenada (andar, objeto cruzando) não fecha no rosto: alterna médio e
aberto. A palavra do comentário sai de `roteiro.comentario` ("Comenta PASTEL").

## 2. Conferência automática (antes da prévia)

`servicos/conferencia_video.py` roda no fim de toda produção e grava
`saida/conferencia.json`. Também está em `GET /api/episodios/{id}/conferencia`
(painel) e `GET /api/agente/episodios/{id}/conferencia` (agente).

- **Linha do tempo:** trocas por 10 s, maior trecho sem troca, % de close, duração.
- **Vídeo pronto (ffmpeg):** cortes reais (`scene`) e tela parada (`freezedetect`).
- **Mix:** buracos de som entre falas e LUFS.
- **Falas:** o `faster-whisper` (já nas `requirements.txt`) ouve o áudio e aponta
  fala trocada, coberta ou com o fim comido. O modelo baixa no primeiro uso;
  `ESTUDIO_WHISPER` escolhe o tamanho (`tiny` em máquina fraca, `small` é o
  padrão). Sem o pacote o item fica "manual" e só a duração confere.

Nada reprova sozinho: cada item volta `ok`, `aviso` ou `manual` com a dica. No
ep 7 antigo a conferência achou 23 cortes em 47 s e 5 buracos de som; com a
montagem nova, 11,9 trocas/10 s, 51% de close e nenhum buraco.

A produção também grava `saida/linha.json` (cena, falas e tempos): é o que
liga o "degrau" da curva de retenção à fala que estava na tela.

## 3. Roteiro

`roteirista.REGRAS` e `conferir_boas_praticas` (conserta o que dá, avisa o resto):

- a 1ª fala lê a pergunta do título;
- pergunta → 3 a 5 degraus de escalada → virada → segunda virada;
- tema com porta de entrada: pessoa que todo mundo conhece + verbo simples;
- comentário de UMA palavra em MAIÚSCULA; nada de "inscreva-se" no meio nem
  "obrigado por assistir";
- `titulo_feed` até 50 caracteres e sem `#`; `titulos_teste` (3 títulos para
  o teste A/B) e `comentario_fixado`.

As regras do canal (docs/PROMPT-AGENTES.md, seção 2) continuam iguais.

## 4. Publicação

`publicacao.json` traz `titulos_teste`, `comentario_fixado`, descrição curta
sem hashtag (as hashtags vão só nas tags) e um checklist. O upload manda
`selfDeclaredMadeForKids=false` e `containsSyntheticMedia=false` (desenho 2D
não parece real). Agendar sempre; nunca apagar e repostar.

**Resolução mínima: 1080p.** O final sai em 1080x1920 (Short) ou 1920x1080 (longo). O
rascunho é 720x1280 e é gravado no mesmo `short.mp4`. Por isso, pedir publicação, enviar ao
YouTube (pelo painel, pela API ou pelo `publicar.py`) e mandar ao TikTok são recusados com
`VIDEO_ABAIXO_1080P` quando o vídeo tem menos de 1080 no lado menor. A conferência
automática mostra o item "Resolução para publicar", e o laudo do agente explica o motivo.

## 5. Portal de análises (menu Estúdio › Análises)

`servicos/analises.py`. Tabelas próprias, criadas na primeira chamada:
`metrica_extra`, `curva_retencao`, `experimento`.

| Indicador | Regra |
|---|---|
| Continuaram assistindo | meta 80%; abaixo de 70% o feed para de mostrar |
| Duração média % | média ÷ duração (com loop passa de 90%) |
| Normal do canal | mediana das views dos Shorts com 48 h+ |
| × normal | views ÷ normal; 3x+ é outlier ("faça 5 variações") |
| Prisão | 3 últimos na mesma faixa (1 mil / 10 mil / 30 mil): mude o vídeo, não a quantidade |
| Diagnóstico de 48 h | aguardar · começo fraco · queda no meio (com o degrau) · sem ação · quase · bom |
| Degrau | maior queda da curva em ~2 s, com a fala daquele segundo |
| Ficha do experimento | UMA variável, hipótese antes de postar, resultado D+2 e D+7, próximo teste |
| Cadência | Shorts em 30 dias; aviso quando há mais de 1 por dia |
| Bônus de Shorts | Shorts públicos no mês; lembrete de aceitar até o dia 15 |

### Rotas

Painel: `GET /api/analises`, `POST /api/analises/metricas` (um vídeo, aceita
82 ou 0.82), `POST /api/analises/curva`, `GET|POST /api/analises/experimento/{id}`,
`GET /api/analises/vizinhos?a=&b=`, `POST /api/analises/sincronizar`.

Agente: `GET /api/agente/analises`, `POST /api/agente/analises/extra`,
`POST /api/agente/analises/curva`, `GET|POST /api/agente/analises/experimento/{id}`.

### Coleta automática (YouTube Analytics)

`servicos/metricas_youtube.py`, com token próprio só de leitura
(`dados/youtube-analytics-token.json`), separado do token de upload:

```powershell
.\.venv\Scripts\python.exe -m app.servicos.metricas_youtube autorizar   # uma vez
.\.venv\Scripts\python.exe -m app.servicos.metricas_youtube             # coleta 28 dias
```

Traz, por vídeo: views, minutos, duração média, % assistida, likes,
comentários, compartilhamentos, inscritos, views engajadas (se o canal tiver),
a curva de retenção e a % do feed de Shorts e da busca. **Não vêm pela API:**
o "continuaram assistindo" e o CTR dos Shorts. Esses se digitam no portal
(botão "Números").

## 6. Pedidos do público (os comentários sugerem, o Julio decide)

`servicos/pedidos_publico.py`, tabela `pedido_publico`. Em **Análises › Pedidos do público**:

- **Ler comentários** lê os comentários dos vídeos publicados (YouTube Data API, só leitura)
  e, de quebra, liga sozinho ao episódio certo os vídeos subidos pelo Studio (pelo título:
  `titulo_feed`, `titulos_teste` ou título do episódio).
- Comentário com "e se…" vira **ideia**; ideias parecidas se juntam num grupo, com peso =
  curtidas + 3 × pedidos. Resposta curta com a palavra pedida no fim do episódio
  ("Comenta MÃE ou PAI") vira **voto**, e o portal mostra a palavra vencedora.
- **Bloqueio automático** (regras do canal): marca registrada, pedido de dinheiro ou compra,
  link e palavrão.
- **Nada vira vídeo sozinho.** O Julio ajusta o tema, escolhe o pilar e clica em "Criar
  episódio com este tema"; o episódio nasce com `origem = publico:<autor>` e o portal sugere
  o comentário fixado de agradecimento ("Esse episódio foi ideia de @fulano!").
- O agente (GrokBot) só lê (`GET /api/agente/publico/pedidos`) e pode disparar a coleta
  (`POST /api/agente/publico/coletar`); aprovar é só no painel.

Permissão: o login do Analytics passou a pedir também `youtube.readonly`. Tokens antigos
continuam valendo para o Analytics; para os comentários, rode uma vez
`.\.venv\Scripts\python.exe -m app.servicos.metricas_youtube autorizar` (agora ele mostra
o nome do canal conectado).

## 7. TikTok (rascunho) e o submenu de Análises

Análises tem duas abas: **YouTube** (tudo acima) e **TikTok**.

`servicos/tiktok.py` usa o caminho oficial (Content Posting API, escopo `video.upload`): o
Short vai para a **caixa de entrada do TikTok como rascunho**; o Julio abre o app, cola a
legenda que o estúdio sugere e publica. Publicar direto só depois da auditoria do app no TikTok.

- Chaves `tiktok_client_key` e `tiktok_client_secret` (Sandbox) coladas na aba TikTok; vão
  para a pasta de chaves fora do projeto.
- Login OAuth v2: o TikTok volta para o site público
  (`https://ccplus2070.github.io/taesefosse-site/retorno.html`, repositório `taesefosse-site`),
  que repassa o código para `GET /api/tiktok/retorno` no PC (com checagem de `state`). O token
  fica com as outras chaves e se renova sozinho.
- Rotas: `GET /api/tiktok/estado`, `GET /api/tiktok/conectar`, `GET /api/tiktok/retorno`,
  `POST /api/tiktok/enviar/{id}`, `GET /api/tiktok/legenda/{id}`. O agente não envia ao TikTok.

### Números do TikTok

A aba TikTok mostra seguidores, curtidas e vídeos do perfil e, por vídeo público: views,
× normal do perfil (mediana), curtidas, comentários, compartilhamentos e engajamento
(`GET /api/tiktok/estatisticas`, escopos `user.info.stats` e `video.list`). A API do TikTok
entrega só a **contagem** de comentários, não o texto: os pedidos do público continuam vindo
do YouTube. Depois de adicionar escopos no app, é preciso **Conectar TikTok de novo**.

## 8. Gerentes do estúdio (Análises › Gerentes)

`servicos/consultoria.py`. A cada 48 h (ajustável de 12 a 168 h), o Gemini lê o retrato do
painel junto com este documento e a seção 2 do PROMPT-AGENTES.md e, se ligado, pesquisa na
internet (busca do Google, com as fontes guardadas). Dois papéis:

- **Gerente de Qualidade:** conferência, retenção, degrau, falhas e regras.
- **Gerente de Estúdio:** cadência, pilares e temas, outliers, pedidos do público, custo,
  redes e **pilares novos**.

Cada um entrega um resumo e até 5 propostas (`acao`, `ajuste`, `tema`, `novo_pilar`), todas
pendentes. Ao aprovar:

- **Pilar novo:** entra em `pilar_extra`. Aparece em "Criar episódio" e o roteirista recebe a
  orientação do pilar.
- **Tema:** vira episódio.
- **Ação ou ajuste:** vai para "a fazer" até ser marcado como feito.

O Grok pode assumir os papéis pela API (ver docs/GROKBOT.md), mas não aprova. A rodada
automática começa 10 min depois de o painel ligar e confere a cada hora.

## 9. Moldes dos virais e validação de pilar

Ideias adaptadas do repositório TubeLabHQ/youtube-research-skills (licença MIT: `script-breakdown`
e `niche-validator`). Usamos só os nossos dados, sem o serviço pago da TubeLab.

**Moldes dos virais** (`servicos/moldes.py`, Ideias › Radar de virais):

- Entram os outliers do radar que são **curtos** (até 180 s) e têm **3x ou mais** o normal do
  próprio canal.
- Para cada um, o `yt-dlp` traz só a legenda (o vídeo não é baixado). O Gemini quebra o roteiro
  em gancho, premissa, degraus (com o segundo), virada e final.
- Ele também devolve o **molde** (o formato sem o conteúdo), como usar no nosso canal, um tema
  "E se…?" de exemplo e o que **não** copiar.
- A transcrição não é guardada: fica só o molde, em `dados/radar/moldes/<id>.json`.
- Vídeo sem legenda é marcado e não é tentado de novo.
- Os moldes alimentam o "Virar temas nossos" do radar e o contexto dos gerentes. A cada rodada,
  o Gerente de Estúdio quebra até 2 virais novos (centavos de Gemini).

**Validação de pilar novo** (`servicos/nicho.py`):

- Toda proposta "Pilar novo" é buscada no YouTube com 2 ou 3 termos: os que o gerente mandou ou
  os montados a partir do nome. Recebe três notas de 0 a 10:
  - **demanda:** mediana de views; 1 mil = 0 e 1 milhão = 10.
  - **abertura:** quantos canais diferentes aparecem e quanto os 3 maiores concentram das views.
  - **curto:** a parte dos resultados com até 70 s.
- Nota geral = 45% demanda + 35% abertura + 20% curto. Com 6,5 ou mais, "vale testar"; de 4,5 a
  6,5, "testar com 1 episódio"; abaixo de 4,5, "fraco: rever o recorte".
- É grátis e não aprova nada: a nota aparece na proposta, e o Julio decide.
