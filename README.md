# E Se Fosse? — Estúdio (versão unificada)

Painel local para produzir o canal de desenho animado de humor: roteiro, vozes,
desenhos, montagem e publicação.

Esta pasta junta as duas versões anteriores (os originais ficam intactos como backup):

- `D:\e-se-fosse` (v1): ComfyUI local (SDXL, Flux 2, Qwen-Image-Edit) com
  reserva no Gemini, contador de gasto de imagens, campo `arte` no roteiro
  (transformações do personagem: "três braços"), porte (altura) de cada
  personagem, scripts `baixar_flux.py`, `testar_qwen.py`, `testar_todos.py`.
- `D:\e-se-fosse-2` (v2): tudo da tabela abaixo (30 fps, diretor de cena,
  tela Direção, publicação no YouTube…).

Na junção, o desenho de cada fala usa os dois: o `arte` da cena diz **como** o
personagem está, e o `acao_visual` da fala diz **o que** ele faz. O banco e o
config da v1 ficaram em `dados/estudio-v1.db` e `dados/config-v1.json`.

## Como rodar neste PC (Docker Desktop) — modo atual

Painel e ComfyUI em containers no próprio Windows (RTX 5070), código do GitHub, dados em `dados/`:

```powershell
git pull
docker compose --profile gpu up -d --build     # painel em http://127.0.0.1:8810 + ComfyUI
```

Instalação, arquitetura, atualização e problemas comuns em
[docs/DOCKER-WINDOWS.md](docs/DOCKER-WINDOWS.md). Sem Docker, `.\rodar-local.ps1` ainda funciona
(nunca os dois ao mesmo tempo: mesma porta).

## Como rodar (Docker no notebook Linux)

Tudo roda em containers no notebook da rede; o Windows não instala nada
(`tar`, `scp` e `ssh` já vêm no Windows 11).

**No notebook, uma vez:** Docker Engine com o plugin compose, `git`, acesso por
ssh. Para o desenho grátis: driver NVIDIA + `nvidia-container-toolkit`.

**No Windows:**

```powershell
.\implantar.ps1             # 1ª vez cria implantar.config: preencha usuario@ip
.\implantar.ps1 -ComDados   # 1ª vez: envia código + dados/ e sobe os containers
.\implantar.ps1 -Mensagem "o que mudou"   # depois: envia só o código
.\implantar.ps1 -Logs       # registro dos containers
.\iniciar.ps1               # só abre o painel: http://<ip-do-notebook>:8810
```

Cada envio vira uma versão no Git do notebook (`git log` lá).

**Desenho:** ComfyUI (grátis, FLUX.2 klein 4B) é o **prioritário**; Gemini (pago) só de
reserva e com limite diário (Ajustes → Produção). Neste PC ele roda no Docker Desktop:
`.\comfyui.ps1 ligar` · `.\comfyui.ps1 modelo` (1ª vez) · `.\comfyui.ps1 desligar`.
No notebook, `"gpu": true` em `implantar.config` sobe o container `comfyui`.
Tudo em [docs/COMFYUI.md](docs/COMFYUI.md).

**Ritmo e análises:** a montagem troca de imagem a cada ~1 s, fecha no rosto de quem fala
e termina num painel de comentário em loop; toda produção grava uma conferência automática
(ritmo, close, tela parada, buraco de som, volume). O menu **Análises** mostra o normal do
canal, outliers, prisão de views, o diagnóstico de 48 h e o segundo em que a curva cai.
Tudo em [docs/ANALISES.md](docs/ANALISES.md).

**Chaves:** Ajustes → Chaves grava em `segredos/chaves.json` no notebook (fora do Git).

**YouTube (1ª vez):** `ssh -L 8812:localhost:8812 usuario@notebook`, clique em
Enviar no painel e abra o link que aparece no Monitor.

## O portal

| Tela | Para quê |
|---|---|
| **Visão geral** | Fila agendada, produção ao vivo, próximas publicações, gasto com imagens, saúde dos provedores |
| **Ideias** | Escrever tema, sugestões da IA, radar de virais (ranking, canais vigiados, temas do radar) e roteiros prontos de `roteiros/` |
| **Episódios** | Lista com filtro e busca; cada episódio abre um painel com Resumo, Roteiro, Direção, Áudio, Produção e Publicar |
| **Agenda** | Calendário de 14 dias com vagas livres, agendar episódios prontos |
| **Galeria** | Vídeos, capas e quadro 0 por pasta; arquivar, restaurar, apagar |
| **Elenco** | Personagens (editar perfil, voz, desenhos) e cenários (desenhar novos) |
| **Som** | Biblioteca, licenças proibidas e o que falta baixar |
| **Monitor** | Produção ao vivo, histórico, tarefas em segundo plano, disco e o **registro ao vivo** de tudo que o estúdio escreve no terminal |
| **Ajustes** | Provedores testados na hora, canal e horários, chaves no cofre, opções de produção, diagnóstico |

O registro ao vivo fica em `app/servicos/registro.py` (só em memória) e as rotas
novas do portal em `app/painel_api.py`. A publicação no YouTube pelo painel usa o
mesmo `publicar.py`.

## O que a v2 trouxe

| Antes (v1) | Agora (v2) |
|---|---|
| 15 fps | **30 fps** — animação sem engasgo |
| 16:9 era o mesmo Short recortado | Roteiro curto gera **só Short**; o longo precisa de 10+ cenas e tem conteúdo próprio |
| Voz sempre do Edge TTS | Usa o **provedor de Ajustes** (VoiceStudio/ElevenLabs); Edge só como reserva |
| Áudio no pico | **loudnorm −14 LUFS**, o padrão do YouTube |
| Cartela de abertura de 1,8 s | **gancho de até 1 s**, a primeira fala entra logo |
| Só `titulo` "E se...?" | **`titulo_feed`** = a situação, para o feed; marca fica na capa |
| Sem metadados de publicação | `saida/publicacao.json` com título, descrição e hashtags |
| Upload manual | **`publicar.py`** sobe para o YouTube (privado por padrão) |
| `requirements.txt` incompleto | `numpy`, `imageio-ffmpeg`, `google-genai`, `yt-dlp` e YouTube API inclusos |
| Radar falhava em silêncio sem yt-dlp | Avisa no terminal e segue com os canais vigiados |
| Personagem parado enquanto fala | **Diretor de cena**: cada fala tem ação e objeto (comer a banana) e o corpo se mexe no ritmo |
| Direção invisível e não editável | Tela **Direção** no painel: vê a ação de cada fala, troca, edita o prompt ou desliga aquela imagem |
| Movimento só de sobe-e-desce | **Squash & stretch**, inclinação, pulo e reação de quem assiste |
| Palavra-chave em cima da legenda, onomatopeia no rosto | Os dois textos entram na **área livre**: medem a caixa real, desviam de rosto, HUD, título e legenda, e diminuem (ou a onomatopeia não sai) quando não há lugar |

## O diretor de cena

`app/servicos/diretor.py` lê cada fala e decide o que se **vê**:

- **ação**: comer, beber, correr, pular, cair, tremer, rir, chorar, dormir,
  apontar, pegar, escrever, jogar, empurrar, abraçar, dançar, gritar;
- **objeto**: banana, lanche, bola, celular, prova, caneta, mochila…;
- **movimento do corpo**: mastigar, cambalear, tremer, inclinar, pular;
- **reação**: quem só assiste dá um pulinho nas cenas fortes.

**A ação de cada fala é dado do roteiro**, não um palpite do render: a IA escreve
`acao_visual` em toda fala e o normalizador do roteirista agora **guarda** esse
campo (antes ele era descartado e o diretor tinha de reinventar a ação em cada
vídeo). A ordem de decisão é: correção do painel > `acao_visual` do roteiro >
verbo no **texto da fala** (palavra inteira: “jogador” não vira “jogando bola”,
“a prova cai na sexta” não vira tombo) > descrição da cena (só se citar quem
fala — “Mel sai correndo pela sala” não faz a professora correr ao dizer
“Melissa, senta”) > pose de fala. Os roteiros antigos, sem `acao_visual`, seguem
pelos dois últimos degraus; e o diretor não grava mais o prompt deduzido no
roteiro, para o palpite não congelar.

**Regra 18: uma imagem por personagem por cena.** Na etapa "Desenhos de cada
cena" o **Desenhista** (`app/servicos/desenhista.py`) desenha no ComfyUI o fundo
de cada cena e um desenho por personagem por cena
(`dados/episodios/<ep>/desenhos/cena-XX-<personagem>.png`), confere e redesenha.
A montagem usa esse MESMO desenho na cena inteira, mesmo que o personagem fale 3
vezes; o movimento vem da animação e da câmera. A boca entra depois como camada
por cima (`imagem.camada_boca`, para o Rhubarb), sem trocar o desenho.

O jeito antigo da v2 (um desenho novo por fala, `momento-e<ep>-<cena>-f<fala>.png`)
só volta com `"voltar_desenho_por_fala": true` em Ajustes › imagem. A chave antiga
`dirigir_por_fala` é ignorada de propósito.

### Revisar a direção antes de produzir (painel)

Em **Episódios → Direção** o painel mostra, fala por fala: quem fala, o texto,
a **ação que o diretor escolheu**, o prompt que vai para a imagem e a miniatura
quando aquele desenho já existe no disco.

Fluxo: **Criar episódio → Direção → Escrever roteiro → revisar → Salvar e produzir**.

- o seletor troca a ação (18 opções + "Só falando (automático)");
- o campo de texto corrige o prompt à mão;
- desmarcar **Nova imagem** faz aquela fala usar a pose do personagem: nenhum
  crédito de imagem é gasto e o traço continua o mesmo;
- as correções ficam em `direcao_fala` e o roteiro revisado em `episodio_roteiro`,
  então a produção usa exatamente o que você aprovou (e escreve outro roteiro na
  próxima vez).

Endpoints: `GET/PUT /api/episodios/{id}/direcao` e `POST /api/episodios/{id}/roteiro`.

## Produzir

```powershell
# um Short a partir de um roteiro pronto
python produzir.py ep05 --rascunho

# do zero: abre uma novelinha de 5 episódios e produz o primeiro
python piloto.py

# novelinha mais curta (2 a 5 episódios)
python piloto.py --episodios 3

# vídeo longo de verdade (14 cenas, 5–6 min)
python piloto.py --longo

# novelinha aberta: produz o episódio que falta (o mesmo caminho do painel)
python piloto.py --quantos 3

# mesmo com novelinha aberta, faz sketch
python piloto.py --sketch
```

Cada episódio sai em `dados/episodios/<id>/saida/`:

```
short.mp4          9:16, 30 fps
longo.mp4          16:9 (só quando o roteiro tem 10+ cenas)
completo.mp4       9:16, a novelinha inteira (só na pasta do último episódio)
completo.json      série, episódios e duração do completo
publicacao-completo.json  texto do YouTube do completo (só na pasta do último)
capa_a/b/c.png      três miniaturas para teste A/B
quadro0.png         primeiro frame, que é a capa no feed
publicacao.json     título, descrição e hashtags prontos
```

## Publicar

```powershell
python publicar.py dados/episodios/ep002-... --formato short
python publicar.py dados/episodios/ep003-... --formato completo   # pasta do último da série
```

Sobe como **privado**; você confere no Studio e publica. Para ir direto ao ar,
`--publico`. A configuração OAuth (uma vez) está no topo de `publicar.py`.

O completo entra no mesmo fluxo do painel (pedido → aprovação do Julio → envio
ou agendamento), com título e descrição próprios, gerados junto com o vídeo.

Uma série com buraco (um episódio produzido fora de ordem) **para** a produção
com `409 SERIE_COM_BURACO`: o gancho de um episódio é a abertura do seguinte, e
produzir o que falta prometeria algo que já foi ao ar. Acerte os números da
série no painel antes de continuar.

## Regras editoriais que continuam valendo

O roteirista segue as regras do canal: 60% das falas de personagem, fala curta
(legenda na tela), mascote em cena, piada no fim, pergunta ao público, gancho
do próximo e nenhuma marca registrada.

## Pastas

```
dados/
  estudio.db        banco SQLite
  config.json       ajustes (sem segredos)
  personagens/      folhas e kits de arte
  vozes/            arquivo de voz de cada personagem
  cenarios/         fundos reutilizáveis
  trilhas/          efeitos, ambientes, músicas + catalogo.json
  episodios/<id>/   roteiro, áudios, cenas e render
  radar/            coletas e ranking de virais
```

Chaves de API ficam no cofre do Windows (serviço `e-se-fosse`), nunca em arquivo.

## Grok Bot (integração em andamento, branch `grokbot`)

Plano em `IMPLEMENTACOES-GROKBOT.md`; mitigações explicadas em `docs/MITIGACOES.md`.
Testes: `python -m pip install -r requirements-dev.txt` e `python -m pytest -q testes`.

- **PR 0 — mitigações:** Edge TTS como voz padrão e reserva; ComfyUI primeiro e
  Gemini só de reserva, com teto em US$ (`imagem.teto_usd_dia`) **e** limite de
  imagens por dia (o que bater primeiro), num contador único (`dados/gastos.jsonl`;
  o antigo `gasto_imagens.json` migra sozinho); trava de licença do FLUX (9B e
  [dev] fora do render final) nos dois fluxos (`imagem.fluxo_klein`: `v3` testado
  ou `oficial`); Desenhista com 1 imagem por personagem por cena, juntando o `arte`
  do roteiro com a ação mais forte; lista única de marcas; trava entre processos;
  painel só em 127.0.0.1; `config.migrar()` aplica as decisões ao `config.json`
  gravado, com backup.
- **PR 1 — rede e segurança:** no notebook o painel escuta só no 127.0.0.1 e o
  `iniciar.ps1` abre o túnel ssh sozinho (`-Fechar` fecha). Tokens por variável:
  `ESTUDIO_TOKEN` (agente e painel, `X-Estudio-Token`) e `ESTUDIO_TOKEN_HUMANO`
  (só o Julio, `X-Estudio-Aprovacao`); o agente nunca apaga, nunca grava chave e
  nunca muda Ajustes pela rota do painel. `ESTUDIO_LAN=1` só sobe com token.
  `/api/arquivo` entrega só mídia (e `.json` de episódios, personagens e radar):
  token do YouTube, banco, backups de Ajustes e chaves nunca saem.
- **PR 2 — base da API do agente:** `app/agente_api.py` em `/api/agente`, com
  envelope único de erro (`codigo`, `mensagem`, `como_resolver`); `GET versao`;
  `GET eventos?desde=&tipos=` sobre a tabela `evento` (persistente, 30 dias),
  alimentada pela fila, pelas tarefas, pela criação de episódio e pelo ligar do
  servidor; idempotência por `Idempotency-Key` (24 h); banco no esquema 4.
- **PR 3 — fila persistente e resumo:** cada trabalho fica na tabela `trabalho`
  com os parâmetros; ao ligar, o que estava rodando vira `interrompido` (com
  evento) e `POST /api/agente/trabalhos/{id}/repetir` refaz igual. Trava de
  outro processo responde 423. `GET /api/agente/resumo` responde "como está o
  estúdio?" numa chamada (saúde, fila, 7 dias, pipeline, gasto, alertas), sem
  esperar o diagnóstico, que fica em cache de 60 s (`?fresco=true` testa agora).
- **PR 4 — conformidade e roteiro:** `servicos/conformidade.py` dá um parecer
  regra por regra (ok, aviso, erro, manual, não se aplica; só erro reprova), sem
  mexer no roteiro. API: criar episódio (marca vira clichê, dinheiro = 422 regra 3,
  elenco e pilar conferidos, `Idempotency-Key`), escrever roteiro como tarefa
  (evento `episodio.roteiro_escrito`), enviar roteiro pronto (reprovado não grava;
  salvar reabre o checkpoint) e conferir um roteiro sem gravar.
- **PR 5 — checkpoints, Desenhista, pacote e laudo:** etapas roteiro, arte, prévia
  e publicação, com quem aprova em `aprovacoes` (padrão: roteiro e arte = Julio
  ou Grok Bot; prévia e publicação = só o Julio). Roteiro só aprova sem erro de
  conformidade; arte, com laudo sem reprovação. Render final recusa com 409 sem
  roteiro e arte aprovados, e com 422 se voz ou modelo de imagem forem não
  comerciais. Desenhista pela API (todas as cenas ou só algumas), laudo único
  (`…/laudo`), conformidade do pacote (regras 1–3, 10, 13–19 e duração) e
  galeria com sha256. Na tela: cartão "Aprovações" no Resumo do episódio.
- **PR 6 — agenda e publicação:** `servicos/agenda.py` é a lógica única de
  horários (painel, produção, `piloto.py` e API). Publicação em três passos:
  pedido (o agente pode; confere o pacote e as travas sem abrir o OAuth),
  aprovação (só o Julio, presa ao sha256 do vídeo; outro render invalida) e envio
  (só pedido aprovado). `publicar_em` sobe privado com `publishAt` (agendamento do
  próprio YouTube); sem auditoria do Google, público/agendado = 422.
  `selfDeclaredMadeForKids` sempre `false`. Tela: "Aprovar publicação" na aba
  Publicar. Também: acentos do `piloto.py` corrigidos.
- **PR 7 — gastos, ajustes, radar e métricas:** `GET /api/agente/gastos`
  (por dia, teto em US$, limite de imagens, bloqueado hoje); `PATCH
  /api/agente/ajustes` só com a lista branca (o resto é do Julio); radar pela API
  (coletar como tarefa, temas já filtrados por marca e compra); métricas do
  YouTube por entrada manual, com agregados por episódio e pilar.
- **PR 8 — CLI e documentação:** `.\estudio.ps1 <comando>` (PowerShell puro, modo
  local ou notebook com túnel, `-Json` para o Grok Bot); `docs/GROKBOT.md` diz o que
  o Grok Bot pode e não pode; `docs/openapi-agente.json` é o contrato
  (`python exportar_openapi.py` regenera); checklist em `docs/ACEITACAO-GROKBOT.md`.

## Desenho vetorial (branch `vetor`)

Cada personagem é **imagem** (IA, como antes) ou **vetor** (esqueleto comum animado
por código: aponta, cai, come, pula; pisca e mexe a boca; custo zero). Troque em
Elenco › personagem › "Como é desenhado". A tela **Banco de imagens** mostra tudo o
que já foi desenhado, com o tipo, a origem e a licença, e anima os vetores no
navegador com os mesmos quadros-chave do vídeo. Próxima etapa: personagem novo pelo
Gemini, vetorizado sobre o mesmo esqueleto.