# IMPLEMENTACOES-GROKBOT.md — deixar o Grok Bot administrar o estúdio

> Especificação para o **Claude Code** implementar em `D:\Youtube\e-se-fosse` (versão unificada).
> Autor: Grok Bot, a partir da cópia do código de 30/11/2026 ~00:58 (BRT) e do patch de mitigação feito sobre a v2 das 22:00 (BRT).
> **O código pode ter mudado depois dessa cópia.** Antes de cada passo, leia o código atual e reaproveite o que já existir.

---

## Prompt pronto para colar no Claude Code

```text
Leia IMPLEMENTACOES-GROKBOT.md na raiz do projeto e implemente na ordem do "Plano em PRs".
Regras:
1. Antes de cada PR, inspecione o código ATUAL (app/main.py, app/painel_api.py, app/servicos/*,
   publicar.py, docker-compose.yml, *.ps1). O documento foi escrito sobre uma cópia que pode estar
   velha: se algo já existe, reaproveite e adapte; não duplique rotas nem serviços.
2. Passo 0 primeiro: crie a branch grokbot, traga as mitigações com
   `git cherry-pick` a partir de mitigacoes.bundle (instruções no doc), resolva os 9 conflitos
   seguindo a tabela "Como resolver cada conflito" e deixe os 67 testes de testes/ passando
   (troque a porta 8811 por 8810 nos testes e mensagens).
3. Um PR (commit) por item do plano, com testes. `python -m pytest -q testes` verde ao fim de cada um.
4. Não mude as regras do canal (docs/PROMPT-AGENTES.md, seção 2). Publicar continua exigindo
   aprovação humana. Nada de apagar sem confirmar. Nunca escreva chaves em arquivo versionado
   nem em log.
5. Onde o doc marcar "DECISÃO DO JULIO", implemente o padrão indicado e deixe configurável.
6. No fim, gere docs/openapi-agente.json, docs/GROKBOT.md e rode o checklist de aceitação,
   marcando o que passou e o que ficou de fora (com o motivo).
```

---

## Índice
- [Como o Grok Bot chega ao estúdio](#como-o-grok-bot-chega-ao-estúdio)
- [Passo 0 — trazer as mitigações (patch)](#passo-0--trazer-as-mitigações)
- [1. Princípios](#1-princípios)
- [2. API do agente `/api/agente/...`](#2-api-do-agente)
- [3. CLI `estudio.ps1`](#3-cli-estudiops1)
- [4. OpenAPI](#4-openapi)
- [5. `docs/GROKBOT.md`](#5-docsgrokbotmd)
- [6. Testes, aceitação e plano em PRs](#6-testes)

Legenda de status: **[existe]** já está na v3 · **[patch]** vem do patch de mitigação · **[novo]** implementar · **[ajustar]** existe, mas precisa mudar.

---

## Como o Grok Bot chega ao estúdio

O Grok Bot é um assistente remoto. Ele **não** tem rede própria até o estúdio. O que ele tem:

- **Execução local no Windows do Julio** (DESKTOP-R3EAT8S), pelo app do Grok Bot, com aprovação do Julio: roda comandos PowerShell e copia arquivos **só quando o PC está ligado e o app aberto**.
- **Rotinas agendadas**: ele pode rodar as mesmas checagens em horários fixos (ex.: resumo às 8h, eventos a cada hora), também pelo PowerShell do Windows.

A v3 roda de dois jeitos. O Grok Bot precisa funcionar nos dois:

| Modo | Onde roda | Como o Windows alcança | Como o Grok Bot chama |
|---|---|---|---|
| **Local** (`rodar-local.ps1`) | Windows, `uvicorn` em `127.0.0.1:8810` | direto | `estudio.ps1 …` → `http://127.0.0.1:8810` |
| **Notebook** (`implantar.ps1`, Docker) | Notebook Linux da rede, container `e-se-fosse` | hoje: `http://<ip>:8810` aberto na rede | `estudio.ps1 …` abre **túnel ssh** e chama `http://127.0.0.1:18810` |

**Sem túnel público, sem ngrok, sem expor o painel.** O painel não tem senha, e hoje (v3) no modo Notebook ele fica aberto para a rede inteira **e** `/api/arquivo` entrega qualquer arquivo de `dados/`, inclusive `dados/youtube-token.json`, `dados/youtube-client.json` e o banco. Isso é corrigido no PR 1.

**DECISÃO DO JULIO (padrão proposto):** no notebook o painel passa a escutar só no loopback dele (`127.0.0.1:8810:8810` no compose) e o Windows chega por túnel ssh (`ssh -N -L 8810:127.0.0.1:8810 usuario@notebook`), que o `iniciar.ps1` abre sozinho. Mantém a decisão anterior do Julio ("painel só em 127.0.0.1"). Alternativa, se ele quiser abrir o painel de outro aparelho da rede: `ESTUDIO_LAN=1` deixa a porta na rede, **e aí o token fica obrigatório em todas as rotas `/api`** (ver Princípios).

Pré-requisito do modo Notebook para o Grok Bot: ssh **por chave**, sem senha (`ssh -o BatchMode=yes usuario@ip true` precisa funcionar no Windows). Se não funcionar, `estudio.ps1` devolve erro dizendo como criar a chave (`ssh-keygen` + `ssh-copy-id` ou `type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh usuario@ip "cat >> ~/.ssh/authorized_keys"`).

---

## Passo 0 — trazer as mitigações

O patch foi feito contra a v2 das 22:00 (BRT), não contra esta versão. **`git apply mitigacoes.patch` não funciona aqui** (falha em 12 arquivos) e o `--3way` também não, porque o diff não tem os hashes da base. Por isso vai junto um **`mitigacoes.bundle`**: um repositório git com dois commits (`base` = v2 das 22:00 e `mitigado` = v2 + patch). Com ele, o `cherry-pick` faz um merge de 3 vias de verdade.

Arquivos que o Grok Bot coloca na raiz do projeto: `mitigacoes.bundle`, `mitigacoes.patch` (referência legível), `MITIGACOES.md` (o que cada mudança faz).

```powershell
cd D:\Youtube\e-se-fosse
git status                       # se não for repositório: git init -b main
git add -A; git commit -m "v3 antes do Grok Bot"   # ponto de volta
git checkout -b grokbot
git fetch .\mitigacoes.bundle "refs/heads/*:refs/remotes/grokbot/*"
git cherry-pick grokbot/mitigado  # vai parar em 9 conflitos (testado numa cópia)
# resolva com a tabela abaixo, depois:
git add -A; git cherry-pick --continue
python -m pip install pytest; python -m pytest -q testes
```

> `.gitignore` da v3 já tira `dados/`, `segredos/`, `.env`, `implantar.config` e os arquivos do YouTube do git. Confirme com `git status` que nada disso entrou no commit.

### O que entra limpo (sem conflito)
`app/main.py`, `app/servicos/produtor.py`, `app/servicos/roteirista.py`, `app/servicos/producao.py`, `app/servicos/voz.py`, `publicar.py`, `produzir.py`, `baixar_qwen.py`, `testar_fila.py`, `README.md` e os arquivos novos: `gastos.py`, `trava.py`, `marcas.py`, `desenhista.py`, `desenhar.py`, `agentes/desenhista/DESENHISTA.md`, `testes/` (6 arquivos, 67 testes).
Mesmo assim, **revise o merge automático** de `produtor.py` e `roteirista.py`: os dois lados mexeram na lógica de desenho por cena e na limpeza de nomes.

### Como resolver cada conflito

| Arquivo | Conflito | Como resolver |
|---|---|---|
| `.gitignore` | os dois criaram | Junte as duas listas (v3 + `youtube-*.json`, `dados/gastos*.json`, `dados/.trabalho-pesado.lock`, banco). |
| `Dockerfile` | healthcheck e porta | Fique com a v3 (porta **8810**, `--host 0.0.0.0` dentro do container) + healthcheck folgado do patch (timeout 30 s, 10 tentativas). |
| `docker-compose.yml` | portas | v3 + `"127.0.0.1:8810:8810"` (decisão acima). Com `ESTUDIO_LAN=1`, volta `"8810:8810"`. Mantenha `127.0.0.1:8812` e `127.0.0.1:8188`. |
| `app/config.py` | padrões | Base da v3 (`_do_ambiente`, `segredos/chaves.json`) + chaves do patch: `voz.provedor="edge"`, `voz.cair_para_edge=true`, `imagem.teto_usd_dia=10`, `imagem.custo_usd`, `imagem.modelos_bloqueados=["q3_k_m"]`, `imagem.permitir_sdxl_img2img=false`, `imagem.voltar_desenho_por_fala=false`, `desenhista.*`, `youtube.auditoria_aprovada=false`. **Mantenha** `imagem.limite_diario_gemini` da v3 (vale o que bater primeiro). `dirigir_por_fala` passa a ser ignorada. |
| `config.json` (raiz) | v3 apagou, patch mexeu | Deixe apagado. Os valores vão para `config.PADRAO`. |
| `app/servicos/comfyui.py` | 2 blocos | Fique com o fluxo **FLUX.2 klein da v3** (`_fluxo_flux2` com `ReferenceLatent`, já testado pelo Julio, "11x mais rápido") e o `_fluxo_qwen_edit`. Por cima, aplique do patch: `LICENCAS_COMERCIAIS`, `licenca_do_modelo`, `conferir_licenca(modelo, final)`, `_bloqueado` (Q3_K_M) e SDXL img2img fora da produção. Hoje a v3 aceita qualquer arquivo com `flux-2-klein` no nome, **inclusive o 9B não comercial** (regra 19). |
| `app/servicos/imagem_ia.py` | 5 blocos | Um contador só. A v3 tem `registrar_gasto(modelo, quantas)` + `gasto_total()` em `dados/gasto_imagens.json` (por quantidade). O patch tem `gastos.registrar_gasto(servico, modelo, custo_usd)` (em US$, com teto). Fique com o **`gastos.py` do patch** como fonte única e faça `imagem_ia.gasto_total()` ler dele (mesmo formato que `painel_api._gasto()` espera: `imagens`, `hoje`, `usd`, `detalhe`). Migre o `gasto_imagens.json` antigo uma vez. Mantenha `limpar_prompt_arte` do patch **e** o `_sem_nomes` da v3 (regra 12). |
| `app/servicos/diagnostico.py` | 1 bloco | v3 (`caminho_disponivel()`, gasto no item Gemini) + do patch: item "Custos", `asyncio.to_thread` nas partes que travam e alerta de licença. |
| `app/estatico/app.js` | 1 linha | Fique com a v3. Na tela de Ajustes, troque o interruptor "Um desenho por fala" por `voltar_desenho_por_fala` (desligado). |

### Ajustes obrigatórios depois do cherry-pick
1. **Porta:** o patch usava **8811** (v2). Na v3 é **8810**: `testar_fila.py`, mensagem do middleware em `main.py`, `testes/test_publicar_e_painel.py` (`base_url`), `README`.
2. **Middleware de Host** (`_so_local` do patch): mantenha. Ele aceita `127.0.0.1`, `localhost` e `[::1]`, o que funciona no modo Local e pelo túnel. Com `ESTUDIO_LAN=1`, aceita também os hosts de `ESTUDIO_HOSTS`, **só se `ESTUDIO_TOKEN` estiver definido** (sem token, o servidor recusa subir e explica por quê).
3. **`/api/arquivo`:** a v3 ainda usa `startswith` e serve tudo de `dados/`. Aplique a lista de bloqueio do patch e acrescente `youtube-client.json`, `estudio-v1.db`, `config-v1.json`, `gasto_imagens.json`, `*.db`, `*.lock`, `*.json` fora de `episodios/`, `personagens/` e `radar/`.
4. **Publicação pelo painel:** `POST /api/episodios/{id}/publicar` (v3) chama `publicar.publicar()`, que com o patch passa a chamar `conferir_antes_de_subir()` → privado continua livre; público/não listado exige auditoria + aprovação com hash. Confira que o `SystemExit` vira erro legível na tarefa (a v3 já captura `SystemExit` em `tarefas.py`).
5. **Regra 18 × campo `arte`:** a v3 criou `cena.arte[]` (como o personagem está na cena) e ainda desenha 1 imagem por fala (`dirigir_por_fala=true`). Com o patch, o **Desenhista** faz 1 desenho por personagem por cena. Ligue os dois: o prompt do Desenhista para (cena, personagem) = `arte.desenho` da cena + a `acao_visual` mais forte daquele personagem na cena. As outras ações viram movimento (diretor de cena + câmera), sem trocar a imagem. Mantenha o `PORTE` da v3.
6. **Migração do `dados/config.json` existente** (ele vale por cima dos padrões): crie `config.migrar()` com `config_versao`. Na versão 3, ele guarda um backup `config.json.bak-<data>`, aplica as decisões do Julio (`voz.provedor=edge`, `cair_para_edge=true`, `imagem.provedor=comfyui`, `teto_usd_dia=10` se faltar), remove `dirigir_por_fala` e anota um evento `ajustes.migrados`.
7. `requirements-dev.txt` com `pytest` e `httpx`. A v3 não tinha `testes/`.

### O que a v3 já resolve × o que ainda falta do patch

| Mitigação | v3 (sem patch) | Depois do Passo 0 |
|---|---|---|
| Desenho grátis primeiro (ComfyUI/FLUX.2 klein) | **sim** (fluxo próprio + `baixar_flux.py` baixa o 4B Apache 2.0) | sim |
| Trava de licença do FLUX (9B/[dev] fora do render final) | **não**: aceita qualquer `flux-2-klein` | sim |
| Contador/teto de gasto do Gemini | **parcial**: limite de 40 imagens/dia, sem US$ | US$ 10/dia + limite de imagens |
| Nomes do elenco fora do prompt de arte (regra 12) | **parcial** (`_sem_nomes` em `acao_visual` e `arte`) | + `limpar_prompt_arte` em todo prompt e marcas |
| Lista única de marcas (regra 2) | **não** (lista em `producao.py`, outra no roteiro) | `marcas.py` |
| 60% de falas de personagem (regra 4) | **só aviso** | erro (IA reescreve) |
| Fala até 14 palavras | **corta em 16** | 14 |
| Roteiro à mão conferido em `produzir.py` | **não** | sim (`--sem-conferir` pula) |
| Regra 18 (1 imagem por personagem por cena) | **não**: `dirigir_por_fala=true` | Desenhista + montagem |
| Voz padrão Edge + reserva no final (decisão do Julio) | **não**: padrão `voicestudio`, Edge "só rascunho" | sim |
| Regra 19 na voz (motor não comercial barrado antes de gastar) | **parcial** (`bloquear_nao_comercial`) | sim + `.origem.json` por áudio |
| Duas produções ao mesmo tempo (painel + terminal) | **não** | `trava.py` |
| Upload público sem aprovação / sem auditoria | **não**: painel e `publicar.py --publico` sobem direto | aprovação com hash + auditoria |
| `selfDeclaredMadeForKids=false` (regra 1) | **sim** | + recusa se Ajustes disser o contrário |
| Painel aberto na rede sem senha | **piorou**: `8810` para a LAN no compose | loopback + túnel (PR 1) |
| `/api/arquivo` entrega token do YouTube | **sim, vulnerável** | bloqueado |
| Segredos fora do git | **sim** (`.gitignore`, `segredos/chaves.json` com 0600) | sim |
| Registro ao vivo, monitor, tarefas leves, agenda, radar no painel | **sim (novo na v3)** | reaproveitado pela API do agente |

---

## 1. Princípios

1. **Só local.** O servidor escuta em loopback. O Grok Bot chega pelo PowerShell do Windows (direto ou túnel ssh). Nunca abrir porta para a internet.
2. **Tokens** (variáveis de ambiente; no Docker, via `.env` do notebook, nunca no git):
   - `ESTUDIO_TOKEN` (agente) → header `X-Estudio-Token`. Se definido: obrigatório em **todas** as rotas `/api/agente/*` e em todo `POST/PUT/PATCH/DELETE` de `/api`. No modo `ESTUDIO_LAN=1`: obrigatório em **todo** `/api` (inclusive GET). A tela do painel pede o token uma vez e guarda no `localStorage`.
   - `ESTUDIO_TOKEN_HUMANO` (só o Julio) → header `X-Estudio-Aprovacao`. Exigido para **aprovar publicação** e para os checkpoints marcados como "só Julio". O painel pede na hora de clicar em Aprovar e não guarda.
   - Comparação com `hmac.compare_digest`. Token nunca aparece em log, erro, evento nem resposta.
   - Limite honesto: como o Grok Bot roda comandos no PC do Julio, a separação dos tokens é uma **regra de conduta + trilha de auditoria**, não uma barreira absoluta. O `docs/GROKBOT.md` proíbe o Grok Bot de ler `ESTUDIO_TOKEN_HUMANO`, e toda aprovação registra quem aprovou.
3. **JSON sempre, erro acionável em português.** Envelope único nas rotas `/api/agente/*`:
   ```json
   {"ok": false,
    "erro": {"codigo": "TETO_GASTO_ATINGIDO",
             "mensagem": "Teto de gasto do dia atingido: US$ 9,87 de US$ 10,00.",
             "como_resolver": "Ligue o ComfyUI (grátis) ou aumente imagem.teto_usd_dia em Ajustes (só o Julio).",
             "regra": 19,
             "detalhes": {}}}
   ```
   Sucesso: `{"ok": true, ...campos}`. Códigos HTTP: 400 entrada inválida, 401 sem token, 403 proibido ao agente, 404, 409 conflito/ocupado, 422 regra do canal violada, 423 trava de trabalho pesado, 429 teto, 503 provedor fora. Um `exception_handler` converte `HTTPException`, `ErroImagem`, `ErroVoz`, `TetoDeGastoAtingido`, `OcupadoErro` e `SystemExit` (do `publicar.py`) para esse formato.
4. **Idempotência.** Todo `POST` que começa trabalho aceita `Idempotency-Key` (texto até 80). A mesma chave + mesma rota em 24 h devolve a mesma resposta, sem criar outro trabalho (tabela `idempotencia`). Chave igual com corpo diferente → 409 `IDEMPOTENCIA_CONFLITO`.
5. **Um trabalho pesado por vez.** Produção, Desenhista, arte de personagem e cenário passam pela `fila` (um por vez, no processo) **e** pela `trava.trabalho_pesado` (entre processos: painel × `produzir.py` × `piloto.py`). Pedido com outro em andamento → entra na fila (`202`, `posicao`). Se a trava estiver com outro processo → `423 OCUPADO`, dizendo quem está usando.
6. **Nunca apagar sem confirmar.** O agente **não apaga nada**: qualquer `DELETE` com o token do agente → `403 APAGAR_SO_JULIO`, menos cancelar trabalho. Arquivar e restaurar (reversíveis) são permitidos.
7. **Publicar exige aprovação humana**, presa ao `sha256` do vídeo. Outro render invalida a aprovação.
8. **Segredos:** o agente nunca lê nem grava chaves (`PUT /api/ajustes/segredo` → 403 com o token do agente). `GET` só devolve se a chave existe (`true/false`).
9. **Tudo vira evento** (ver `/api/agente/eventos`), para o Grok Bot acompanhar só pelo que mudou.
10. **Horários:** o servidor grava ISO 8601 **com fuso** (`2026-11-30T08:00:00-03:00`). Hoje `fila.agora()` usa UTC e o banco usa a hora local sem fuso: padronize nas respostas do agente.

---

## 2. API do agente

Prefixo `/api/agente`, num arquivo novo `app/agente_api.py` (`APIRouter(tags=["agente"])`), que **reaproveita os serviços** (`fila`, `tarefas`, `registro`, `galeria`, `radar`, `direcao`, `desenhista`, `gastos`, `publicar`) e as funções de `painel_api.py`/`main.py`, sem copiar código. As rotas antigas continuam para a tela.

### Tabela geral

| # | Método e caminho | Para quê | Status | Regras |
|---|---|---|---|---|
| 1 | `GET /api/agente/resumo` | saúde + fila + próximos 7 dias + gasto + alertas | **[novo]** (junta `/api/painel` [existe] e `/api/monitor` [existe]) | 10, 19 |
| 2 | `GET /api/agente/diagnostico` | provedores testados agora | **[ajustar]** envolve `/api/diagnostico` [existe/patch] | 19 |
| 3 | `GET /api/agente/trabalhos` · `GET …/trabalhos/{id}` | lista e estado, com fim do registro | **[ajustar]** sobre `/api/trabalhos` [existe] + `/api/registro` [existe] | — |
| 4 | `POST …/trabalhos/{id}/cancelar` · `POST …/trabalhos/{id}/repetir` | cancelar / tentar de novo | cancelar **[existe]** (`DELETE /api/trabalhos/{id}`); repetir **[novo]** | 1 pesado por vez |
| 5 | `POST /api/agente/episodios` | criar episódio a partir de um tema | **[ajustar]** sobre `POST /api/episodios` [existe] | 2, 3 |
| 6 | `GET /api/agente/episodios[?status=]` · `GET …/episodios/{id}` | lista e detalhe | **[existe]** `/api/episodios`, `/api/episodios/{id}` | — |
| 7 | `POST …/episodios/{id}/roteiro/escrever` | IA escreve o roteiro | **[existe]** `POST /api/episodios/{id}/roteiro` (vira tarefa leve) | 2–9, 11, 12 |
| 8 | `PUT …/episodios/{id}/roteiro` | enviar roteiro JSON pronto | **[novo]** | 2–9, 11, 12 |
| 9 | `POST /api/agente/conformidade` · `GET …/episodios/{id}/conformidade` | conferir regra por regra | **[novo]** (sobre `roteirista.conferir` [existe/patch]) | 1–19 |
| 10 | `GET …/episodios/{id}/checkpoints` · `POST …/checkpoints/{etapa}/aprovar` · `…/reprovar` | pontos de aprovação humana | **[novo]** | — |
| 11 | `POST …/episodios/{id}/desenhar` · `GET …/episodios/{id}/desenhos` | Desenhista e laudo | **[patch]** `POST/GET /api/episodios/{id}/desenhar|desenhos` | 11–16, 18, 19 |
| 12 | `POST …/episodios/{id}/produzir` | rascunho ou final | **[existe]** `POST /api/episodios/{id}/produzir` | 18, 19 |
| 13 | `GET …/episodios/{id}/laudo` | laudo único: conformidade + desenhos + vídeo | **[novo]** | 1–19 |
| 14 | `GET /api/agente/galeria` | vídeos e capas com links de download | **[ajustar]** `/api/galeria` [existe] | — |
| 15 | `POST /api/agente/galeria/{pasta}/arquivar` · `…/restaurar` | arquivar (reversível) | **[existe]** | — |
| 16 | `GET /api/agente/agenda?dias=7` · `PUT …/episodios/{id}/agenda` | fila de 7 dias e agendar | **[ajustar]** `/api/agenda` [existe], `PATCH /api/episodios/{id}` [existe] | 10 |
| 17 | `POST …/episodios/{id}/publicacao/pedidos` · `GET …/publicacao` · `POST …/publicacao/pedidos/{pid}/aprovar` · `…/enviar` · `…/cancelar` | pedido → aprovação → envio | **[novo]** (sobre `publicar.py` [patch] e `POST /api/episodios/{id}/publicar` [existe]) | 1, 2, 10, 19 |
| 18 | `POST /api/agente/metricas` · `GET /api/agente/metricas` | métricas do YouTube | **[novo]** | 7, 9 (insumo) |
| 19 | `GET /api/agente/gastos` | gasto do dia, teto e por episódio | **[patch]** `/api/gastos` | 19 |
| 20 | `GET /api/agente/ajustes` · `PATCH /api/agente/ajustes` | ler tudo, gravar só a lista branca | **[ajustar]** `/api/ajustes` [existe] | 1, 2, 19 |
| 21 | `POST /api/agente/radar/coletar` · `GET /api/agente/radar` · `POST /api/agente/radar/temas` | radar de virais | **[existe]** `/api/radar*` (embrulhar) | 2, 3 |
| 22 | `GET /api/agente/eventos?desde=` | o que mudou desde o último evento | **[novo]** (sobre `registro.py` [existe], mas persistente) | — |
| 23 | `GET /api/agente/versao` | versão do código, do esquema e da API | **[novo]** | — |

### Detalhe por rota

#### 1. `GET /api/agente/resumo` [novo]
Uma chamada que responde "como está o estúdio?".
```json
{"ok": true,
 "agora": "2026-11-30T08:00:12-03:00",
 "servidor": {"modo": "notebook", "versao": "3.1.0+abc1234", "no_ar_desde": "2026-11-29T21:10:00-03:00", "boot_id": "b7f2"},
 "saude": {"geral": "atencao",
           "itens": [{"id": "comfyui", "estado": "ok", "detalhe": "FLUX.2 klein 4B (Apache 2.0)"},
                     {"id": "voz", "estado": "ok", "detalhe": "Edge TTS"},
                     {"id": "gemini", "estado": "ok", "detalhe": "reserva"},
                     {"id": "youtube", "estado": "falta", "detalhe": "auditoria da API pendente"}]},
 "fila": {"rodando": {"id": 12, "titulo": "E se o recreio…", "etapa_atual": "Vozes", "progresso": 0.46},
          "esperando": 1, "trava": null},
 "agenda_7_dias": {"minimo_dias": 7, "dias_cobertos": 4, "buracos": ["2026-12-04", "2026-12-05", "2026-12-06"],
                   "regra10": "violada", "proximos": [{"episodio_id": 9, "publicar_em": "2026-12-01T08:00-03:00", "formato": "short"}]},
 "pipeline": {"rascunho": 3, "roteiro_ok": 2, "pronto": 4, "aguardando_aprovacao": 1, "publicado": 6},
 "gasto_hoje": {"usd": 0.27, "teto_usd": 10.0, "imagens_pagas": 2, "limite_imagens": 40},
 "disco": {"livre_gb": 81.2},
 "alertas": [{"codigo": "FILA_CURTA", "nivel": "aviso", "texto": "Só 4 de 7 dias agendados (regra 10).", "acao": "produzir 3 Shorts"},
             {"codigo": "APROVACAO_PENDENTE", "nivel": "info", "texto": "Episódio 9 espera sua aprovação para ir ao ar."}],
 "ultimo_evento": 1832}
```
Alertas mínimos: `FILA_CURTA` (regra 10), `TETO_80` / `TETO_ATINGIDO`, `PROVEDOR_FORA`, `LICENCA_BLOQUEADA` (regra 19), `TRABALHO_FALHOU` (últimas 24 h), `APROVACAO_PENDENTE`, `DISCO_POUCO` (< 15 GB), `CONFIG_DIVERGENTE` (ex.: `voz.provedor` diferente da decisão do Julio). O diagnóstico usado aqui fica em cache por 60 s (`?fresco=1` força).

#### 2. `GET /api/agente/diagnostico` [ajustar]
Envelopa `diagnostico.tudo()` com `ok` e `geral` (`ok|atencao|falha`). Cada item com `id`, `estado` (`ok|aviso|falta|bloqueado`), `detalhe`, `como_resolver`. Nunca devolve chaves, só se existem.

#### 3. Trabalhos [ajustar]
`GET /api/agente/trabalhos?estado=rodando|na_fila|falhou&limite=20`
`GET /api/agente/trabalhos/{id}?linhas=50` → `como_dict()` da fila + `registro` (últimas N linhas do `registro.py` com `origem == "#<id>"`) + `parametros` (o pedido original, para repetir).
- **Persistência [novo]:** a fila é só em memória, e a tabela `trabalho` do banco existe mas não é usada. Grave cada trabalho nela (estado, etapas em JSON, parâmetros, erro). Ao ligar, o que estava `rodando`/`na_fila` vira `interrompido` (evento `trabalho.interrompido`).
- Tarefas leves (`tarefas.py`: publicar, radar, cenário) aparecem em `GET /api/agente/trabalhos?tipo=tarefa`, com a mesma forma.

`POST /api/agente/trabalhos/{id}/cancelar` → `{"ok": true, "cancelado": true}`; 404 se não existe; 409 `JA_TERMINOU`.
`POST /api/agente/trabalhos/{id}/repetir` (aceita `Idempotency-Key`) → enfileira de novo com os mesmos `parametros`; só para `falhou|cancelado|interrompido`. Resposta 202 com o trabalho novo.

#### 5. `POST /api/agente/episodios` [ajustar]
```json
// pedido
{"tema": "E se o recreio durasse para sempre?", "pilar": "Escola", "elenco": ["Léo", "Mel", "Bolinha"],
 "origem": "radar:2026-11-30", "escrever_roteiro": true}
// resposta 201
{"ok": true, "episodio": {"id": 14, "tema": "E se o recreio durasse para sempre?", "status": "rascunho"},
 "avisos": [], "tarefa_roteiro": {"chave": "roteiro-14", "estado": "rodando"}}
```
- Passa o tema por `producao.limpar_tema` + `marcas.achar` (regra 2). Com marca e `permitir_marcas=false`: troca pelo clichê e avisa (`avisos`); não recusa.
- Recusa 422 `REGRA_3` se o tema pede compra ou dinheiro.
- `elenco` desconhecido → 400 com a lista válida. Pilar fora de `Escola|Família|Jogo|Brasil|Sátira` → 400.
- `Idempotency-Key` aceito (evita episódio duplicado quando a rotina repete).

#### 7. `POST /api/agente/episodios/{id}/roteiro/escrever` [ajustar]
Hoje `POST /api/episodios/{id}/roteiro` segura a requisição enquanto a IA escreve. Para o agente: vira **tarefa leve** (`tarefas.rodar("roteiro-<id>", …)`), devolve 202 e a chave. Ao terminar, roda a conformidade e gera o evento `episodio.roteiro_escrito` com o resumo (`ok`, `erros`, `avisos`).

#### 8. `PUT /api/agente/episodios/{id}/roteiro` [novo]
Envia um roteiro pronto (formato da seção 5 do `docs/PROMPT-AGENTES.md`, com `arte` e `acao_visual`).
```json
// pedido
{"roteiro": {"titulo": "...", "cenas": [...], "mascote": "Bolinha", "pergunta": "...", "gancho": "..."},
 "modo": "conferir_e_salvar"}      // ou "so_conferir"
// resposta 200
{"ok": true, "salvo": true, "conformidade": { ...ver rota 9... }, "roteiro_normalizado": {...}}
// resposta 422 (não salva)
{"ok": false, "erro": {"codigo": "CONFORMIDADE_REPROVADA", "mensagem": "2 regras reprovadas: 4 e 12.",
  "como_resolver": "Veja conformidade.regras[*].correcao.", "detalhes": {"conformidade": {...}}}}
```
- Usa `roteirista.conferir()` **sem reescrever pela IA** (o agente corrige e reenvia).
- Salva com `direcao.gravar_roteiro` e zera as correções (`direcao.gravar_ajustes(eid, [])`), como a rota atual faz.
- Salvar o roteiro reabre o checkpoint `roteiro` (fica `pendente`).

#### 9. Conformidade regra por regra [novo]
Novo `app/servicos/conformidade.py` com `conferir_roteiro(roteiro)` e `conferir_pacote(eid, formato)`, as duas devolvendo:
```json
{"ok": false, "fase": "roteiro", "reprovadas": [4], "manuais": [11, 15],
 "regras": [
   {"regra": 1, "nome": "Nunca 'feito para crianças'", "status": "nao_se_aplica", "fase": "pacote"},
   {"regra": 2, "nome": "Sem marca registrada", "status": "ok"},
   {"regra": 3, "nome": "Nunca incentivar compra", "status": "ok"},
   {"regra": 4, "nome": "60% de falas de personagem", "status": "erro",
    "trecho": "narrador fala 5 de 9", "correcao": "Troque 2 falas do Narrador por falas de personagem."},
   {"regra": 5, "nome": "Sem vinheta", "status": "ok"},
   {"regra": 6, "nome": "Sem 'inscreva-se' no meio", "status": "ok"},
   {"regra": 7, "nome": "Pergunta de uma palavra + gancho", "status": "aviso", "trecho": "sem gancho"},
   {"regra": 8, "nome": "Bolinha aparece", "status": "ok"},
   {"regra": 9, "nome": "Callback de episódio anterior", "status": "manual"},
   {"regra": 11, "nome": "Desenho obedece o enredo (campo arte)", "status": "manual",
    "trecho": "cena 3 fala em 'três braços' e não tem arte", "correcao": "Inclua arte com 'with three arms'."},
   {"regra": 12, "nome": "Sem nome do elenco no prompt", "status": "ok"},
   {"regra": 15, "nome": "Letreiro em português", "status": "manual"}
 ]}
```
- `status`: `ok | aviso | erro | manual | nao_se_aplica`. Só `erro` reprova. `manual` = precisa de olho humano ou do Diretor de arte.
- **Roteiro** confere 2–9, 11 (heurística: palavras de transformação sem `arte`), 12 e o limite de 14 palavras.
- **Pacote** (`conferir_pacote`) confere 1 (`feito_para_criancas`), 2 e 3 no `publicacao.json`, 10 (agenda), 13–16 (laudo do Desenhista), 17 (posição da legenda, se a montagem expuser as caixas), 18 (manifesto da montagem: 1 imagem por personagem por cena), 19 (`.origem.json` dos áudios + licença do modelo de imagem) e duração (Short entre 35 e 60 s, com `ffprobe`).
- `POST /api/agente/conformidade` com `{"roteiro": {...}}` só confere (nada é gravado).
- `GET /api/agente/episodios/{id}/conformidade?fase=roteiro|pacote` confere o que está salvo e grava `parecer-conformidade.json` na pasta do episódio.

#### 10. Checkpoints humanos [novo]
Etapas: `roteiro`, `arte`, `previa` (rascunho assistido), `publicacao`. Tabela `checkpoint (episodio_id, etapa, estado, por, nota, video_sha256, em)`.
```json
// GET /api/agente/episodios/14/checkpoints
{"ok": true, "checkpoints": [
  {"etapa": "roteiro", "estado": "aprovado", "por": "grokbot", "em": "..."},
  {"etapa": "arte", "estado": "pendente", "quem_pode": "julio_ou_agente"},
  {"etapa": "previa", "estado": "pendente", "quem_pode": "julio"},
  {"etapa": "publicacao", "estado": "bloqueado", "quem_pode": "julio", "motivo": "falta o render final"}]}
// POST /api/agente/episodios/14/checkpoints/arte/aprovar   {"nota": "laudo ok, 0 pendências"}
// POST /api/agente/episodios/14/checkpoints/previa/reprovar {"nota": "boca dessincronizada na cena 2"}
```
- **DECISÃO DO JULIO** — `ajustes.aprovacoes` (padrão): `roteiro: "julio_ou_agente"`, `arte: "julio_ou_agente"`, `previa: "julio"`, `publicacao: "julio"`. Etapa `"julio"` exige o header `X-Estudio-Aprovacao`; sem ele → `403 APROVACAO_HUMANA`.
- `produzir` final (`rascunho=false`) recusa (`409 CHECKPOINT_PENDENTE`) se `roteiro` ou `arte` não estiverem aprovados. Desligável em Ajustes (`aprovacoes.exigir_antes_do_final=false`), só pelo Julio.
- Reprovar grava a nota e gera o evento `checkpoint.reprovado`. O agente usa a nota para refazer.

#### 11. Desenhista [patch]
`POST /api/agente/episodios/{id}/desenhar` `{"rascunho": true, "refazer": false, "cenas": [2, 3]}` → 202, trabalho na fila. (`cenas` é **[novo]**: redesenhar só algumas.)
`GET /api/agente/episodios/{id}/desenhos` → laudo (`laudo-desenhista.json`) + `url` de cada imagem por `/api/arquivo`:
```json
{"ok": true, "total": 12, "aprovadas": 10, "reprovadas": 1, "gasto_gemini_usd": 0.0,
 "pendencias_manuais": ["regra 11: conferir 'três braços' na cena 3", "regra 15: placa da cena 4"],
 "itens": [{"cena": 3, "personagem": "Léo", "arquivo": "desenhos/cena-03-leo.png",
            "url": "/api/arquivo/episodios/ep014-.../desenhos/cena-03-leo.png",
            "status": "aprovada", "tentativas": 2, "problemas": [], "modelo": "flux-2-klein-4b.safetensors", "licenca": "Apache 2.0"}]}
```
Regras: Gemini só se o ComfyUI falhar (com teto); erro de licença **não** cai no Gemini; usa a trava pesada.

#### 12. Produzir [existe]
`POST /api/agente/episodios/{id}/produzir` `{"rascunho": true, "longo": false}` + `Idempotency-Key`. Igual à rota atual (inclusive `ja_na_fila`). Final (`rascunho=false`): confere os checkpoints (rota 10) e a regra 19 **antes** de enfileirar (motor de voz e licença do modelo de imagem); recusa com `422 REGRA_19` e diz o que instalar.

#### 13. `GET /api/agente/episodios/{id}/laudo` [novo]
Junta tudo o que o Grok Bot precisa para recomendar a aprovação: conformidade (roteiro + pacote), resumo do laudo do Desenhista, vídeo (`duracao_s`, `resolucao`, `fps`, `lufs` se medido, `sha256`), `publicacao.json` (título ≤ 100, descrição, hashtags), capas, origem das vozes e dos desenhos (provedor + licença), gasto do episódio, checkpoints e `pronto_para_pedir_publicacao: true|false` com os motivos.

#### 14. Galeria [ajustar]
`GET /api/agente/galeria?arquivados=false` → `galeria.listar()` + para cada arquivo: `url` (`/api/arquivo/...`), `mb`, `duracao_s`, `sha256` (calculado uma vez e guardado em cache por mtime+tamanho). Download pelo PowerShell: `estudio.ps1 baixar <url> -Para <pasta>`.

#### 16. Agenda / fila de 7 dias [ajustar]
`GET /api/agente/agenda?dias=7`:
```json
{"ok": true, "regra10": {"minimo_dias": 7, "cobertos": 4, "status": "violada"},
 "dias": [{"data": "2026-12-01", "short": {"episodio_id": 9, "hora": "08:00", "estado": "aprovado"}, "longo": null},
          {"data": "2026-12-02", "short": null, "longo": null, "vaga": true}],
 "prontos_sem_data": [{"id": 11, "titulo": "..."}],
 "sugestao": [{"episodio_id": 11, "publicar_em": "2026-12-02T08:00-03:00"}]}
```
`PUT /api/agente/episodios/{id}/agenda` `{"publicar_em": "2026-12-02T08:00-03:00"}` ou `{"limpar": true}`: reaproveita `PATCH /api/episodios/{id}`. Recusa horário no passado e vaga ocupada (409). Sugestão usa a mesma lógica do `piloto.proximo_horario` (Short todo dia às `horario_short`, longo em `dias_longo` às `hora_longo`): mova essa lógica para `app/servicos/agenda.py` e use dos dois lados.

#### 17. Publicação: pedido → aprovação → envio [novo]
Tabela `pedido_publicacao (id, episodio_id, formato, privacidade, publicar_em, video_sha256, titulo, estado, criado_por, aprovado_por, aprovado_em, video_id, erro, criado_em)`. Estados: `aguardando_aprovacao → aprovado → enviando → enviado | falhou`, e `reprovado | cancelado | invalidado`.

1. **Pedido** (agente pode):
   `POST /api/agente/episodios/{id}/publicacao/pedidos` `{"formato": "short", "privacidade": "public", "publicar_em": "2026-12-02T08:00-03:00"}`
   - Roda `publicar.conferir_antes_de_subir()` em modo simulação (sem OAuth) + `conferir_pacote`. Falhou → 422 com a lista.
   - Grava `video_sha256`, título e descrição. Resposta 201 `{"pedido": {"id": 5, "estado": "aguardando_aprovacao", "video_sha256": "9f2c…", "link_previa": "/api/arquivo/…/short.mp4"}}` + evento `publicacao.pedida`.
2. **Aprovação** (só o Julio): `POST …/publicacao/pedidos/5/aprovar` com header `X-Estudio-Aprovacao` e corpo `{"video_sha256": "9f2c…"}`.
   - O hash do corpo tem que bater com o arquivo **agora**. Grava também `saida/aprovacao-<formato>.json` (mesmo formato do `publicar.aprovar`), para o `publicar.py --publico` aceitar.
   - Na tela: botão **Aprovar publicação** no episódio, que mostra o vídeo, título e descrição e pede o token humano.
3. **Envio** (agente pode, só se `aprovado`): `POST …/publicacao/pedidos/5/enviar` + `Idempotency-Key` → tarefa leve `publicar-<id>-<formato>` (a mesma da v3). Confere o hash de novo; se mudou → `invalidado`. Com `publicar_em`: sobe **privado com `status.publishAt`** (agendamento nativo do YouTube). Sem auditoria aprovada (`youtube.auditoria_aprovada=false`), público/não listado/`publishAt` → 422 explicando que o YouTube trava em privado.
4. `POST …/publicacao/pedidos/5/cancelar` (agente pode, antes de `enviando`).
5. `GET /api/agente/episodios/{id}/publicacao` → pedidos + `publicado-<formato>.json`.

Upload **privado** sem pedido: continua no `publicar.py` (o Julio, no terminal). Pela API do agente, **todo** envio passa por pedido aprovado. **DECISÃO DO JULIO:** `publicacao.agente_pode_subir_privado` (padrão `false`).
A rota antiga `POST /api/episodios/{id}/publicar` passa a exigir o mesmo pedido aprovado para `public`/`unlisted` (o `publicar.publicar()` do patch já recusa sem aprovação; mantenha os dois caminhos coerentes).
`selfDeclaredMadeForKids` sempre `false` (regra 1); teste garante.

#### 18. Métricas [novo]
Tabela `metrica (video_id, episodio_id, data, views, horas_assistidas, retencao_media, ctr, likes, comentarios, inscritos_ganhos, fonte, coletado_em)`.
- `POST /api/agente/metricas` `{"fonte": "manual|youtube_analytics", "itens": [{"video_id": "abc", "data": "2026-11-29", "views": 1200, "retencao_media": 0.71, "ctr": 0.064}]}` → upsert por `(video_id, data)`.
- `GET /api/agente/metricas?episodio_id=&desde=&ate=` → série + agregados por episódio e por pilar (média de retenção e CTR) + top 5.
- Depois (não agora): `app/servicos/metricas_youtube.py` com YouTube Analytics API (`yt-analytics.readonly`), usando o mesmo OAuth, com outro escopo. Deixe só a interface e um `TODO` documentado.

#### 19. Gastos [patch]
`GET /api/agente/gastos?dias=7` → `gastos.resumo()` + `por_dia` + `limite_imagens` (da v3) + `bloqueado_hoje: true|false`. Regra: toda imagem paga passa por `gastos.registrar_gasto` e `conferir_teto` **antes** de gastar. Eventos `gasto.teto_80` e `gasto.teto_atingido` (um por dia).

#### 20. Ajustes com lista branca [ajustar]
`GET /api/agente/ajustes` = `GET /api/ajustes` (segredos só como `true/false`).
`PATCH /api/agente/ajustes` `{"canal.horario_short": "08:00", "desenhista.tentativas": 4}` → grava só chaves da lista branca, valida tipo e faixa e devolve `{"alterado": {...}, "antes": {...}}` + evento `ajustes.alterado`.

| Agente pode mudar | Faixa | Só o Julio (403 `AJUSTE_SO_JULIO`) |
|---|---|---|
| `canal.horario_short`, `canal.hora_longo` | `HH:MM` | `canal.feito_para_criancas` (regra 1) |
| `canal.dias_longo` | dias válidos | `roteiro.permitir_marcas` (regra 2) |
| `desenhista.tentativas` | 1–6 | `youtube.*` (inclui `auditoria_aprovada`) |
| `radar.termos`, `radar.canais` | lista ≤ 50 | `voz.provedor`, `voz.bloquear_nao_comercial`, `voz.modelos_nao_comerciais`, `voz.cair_para_edge` (regra 19) |
| `roteiro.modelo` | texto | `imagem.provedor`, `imagem.teto_usd_dia`, `imagem.limite_diario_gemini`, `imagem.modelos_*`, `imagem.voltar_desenho_por_fala` |
| `imagem.estilo` | ≤ 600 caracteres | `aprovacoes.*`, `publicacao.*`, qualquer chave nova |

Chave fora das duas listas → 403 (lista branca, não lista negra).

#### 21. Radar [existe → embrulhar]
`POST /api/agente/radar/coletar` (tarefa leve, `Idempotency-Key`) → 202. `GET /api/agente/radar` → ranking + idade da última coleta. `POST /api/agente/radar/temas` `{"quantos": 5}` → temas já passados pelo filtro de marcas (regra 2) e de compra (regra 3), cada um com `fonte` (vídeo/canal) e `pontuacao`. Evento `radar.coletado`.

#### 22. Eventos [novo]
`GET /api/agente/eventos?desde=1832&limite=200&tipos=trabalho.*,publicacao.*`
```json
{"ok": true, "boot_id": "b7f2", "ultimo": 1840, "mais": false,
 "eventos": [
   {"id": 1833, "em": "2026-11-30T08:01:02-03:00", "tipo": "trabalho.etapa", "nivel": "info",
    "trabalho_id": 12, "episodio_id": 14, "texto": "Vozes: pronto em 41s", "dados": {"etapa": "vozes"}},
   {"id": 1840, "em": "...", "tipo": "trabalho.falhou", "nivel": "erro", "trabalho_id": 12,
    "texto": "Montagem falhou: ffmpeg saiu com código 1", "dados": {"como_resolver": "…"}}]}
```
- Tabela `evento` no SQLite (id crescente, guarda 30 dias). **Não** reaproveite só o `registro.py` (está em memória e zera ao reiniciar). O `registro.anotar` continua para a tela; os pontos importantes chamam também `eventos.publicar(tipo, …)`.
- Tipos: `servidor.ligou`, `trabalho.{na_fila,comecou,etapa,pronto,falhou,cancelado,interrompido}`, `tarefa.{comecou,pronto,falhou}`, `episodio.{criado,roteiro_escrito,roteiro_salvo,arquivado}`, `conformidade.reprovada`, `checkpoint.{pendente,aprovado,reprovado}`, `publicacao.{pedida,aprovada,reprovada,enviada,falhou,invalidada}`, `gasto.{teto_80,teto_atingido}`, `diagnostico.mudou`, `radar.coletado`, `ajustes.{alterado,migrados}`, `agenda.buraco`, `arte.vetorizada`, `cenario.criado`, `objeto.criado`, `expressao.criada`, `personagem.{vetorizado,precisa_axila}`.
- `desde` maior que `ultimo` (banco trocado) → devolve tudo a partir de 0 com `"reiniciado": true`.

#### 23. `GET /api/agente/versao` [novo]
`{"app": "3.1.0", "git": "abc1234", "api_agente": "1", "esquema_banco": 4, "openapi_sha256": "…"}`. O Grok Bot confere `api_agente` antes de usar.

### Tabelas novas no banco (com migração idempotente em `banco.iniciar()`)
`evento`, `idempotencia`, `checkpoint`, `pedido_publicacao`, `metrica`, mais o uso real de `trabalho` (colunas extras: `titulo`, `etapas_json`, `parametros_json`, `erro`, `tipo`). Guarde `esquema_banco` numa tabela `meta`.

---

## 3. CLI `estudio.ps1`

Um comando PowerShell responde cada pergunta. **PowerShell puro** (no modo Notebook o Windows não tem Python). Fica na raiz do projeto.

```text
.\estudio.ps1 <comando> [argumentos] [-Json] [-Modo auto|local|notebook]
```

| Comando | Chama |
|---|---|
| `resumo` | `GET /api/agente/resumo` |
| `diagnostico [-Fresco]` | `GET …/diagnostico` |
| `eventos [-Desde N] [-Tipos a,b]` | `GET …/eventos` (sem `-Desde`, usa o último visto, guardado em `%LOCALAPPDATA%\e-se-fosse\grokbot-cursor.json`) |
| `trabalhos [-Estado x]` · `trabalho <id> [-Linhas 80]` | trabalhos |
| `cancelar <id>` · `repetir <id>` | trabalhos |
| `episodios [-Status x]` · `episodio <id>` | episódios |
| `criar "<tema>" [-Pilar Escola] [-Elenco Léo,Mel] [-EscreverRoteiro]` | `POST …/episodios` |
| `roteiro <id> -Escrever` · `roteiro <id> -Arquivo r.json [-SoConferir]` | roteiro |
| `conferir -Arquivo r.json` · `conferir <id> [-Fase pacote]` | conformidade |
| `checkpoints <id>` · `aprovar <id> <etapa> [-Nota]` · `reprovar <id> <etapa> -Nota "..."` | checkpoints (as etapas "só Julio" falham com 403, de propósito) |
| `desenhar <id> [-Final] [-Refazer] [-Cenas 2,3]` · `desenhos <id>` | Desenhista |
| `produzir <id> [-Final] [-Longo]` | produzir |
| `laudo <id>` | laudo |
| `galeria` · `baixar <url> [-Para pasta]` · `arquivar <pasta>` · `restaurar <pasta>` | galeria |
| `agenda [-Dias 7]` · `agendar <id> "2026-12-02 08:00"` | agenda |
| `pedir-publicacao <id> [-Formato short] [-Privacidade public] [-Quando "..."]` · `publicacao <id>` · `enviar <id> <pedido>` · `cancelar-pedido <id> <pedido>` | publicação |
| `gastos [-Dias 7]` · `metricas [-Episodio id]` · `registrar-metricas -Arquivo m.json` | gastos e métricas |
| `ajustes` · `ajustar chave=valor [chave=valor…]` | ajustes (lista branca) |
| `radar` · `radar -Coletar` · `radar -Temas 5` | radar |
| `versao` · `ligar` · `desligar` | utilidades |

Comportamento:
- **Saída:** padrão = texto curto em português (3–10 linhas). `-Json` = JSON cru da API (`ConvertTo-Json -Depth 20`), para o Grok Bot.
- **Código de saída:** 0 ok · 1 erro da API (imprime `mensagem` + `como_resolver`) · 2 estúdio fora do ar · 3 sem acesso (ssh, token) · 4 uso errado.
- **Modo `auto`:** se `implantar.config` existe → Notebook; senão → Local.
  - Local: `http://127.0.0.1:8810`. `ligar` chama `rodar-local.ps1`.
  - Notebook: se `127.0.0.1:18810` não responde, abre o túnel em segundo plano: `Start-Process ssh -ArgumentList '-o','BatchMode=yes','-o','ExitOnForwardFailure=yes','-N','-L','18810:127.0.0.1:8810',$srv -WindowStyle Hidden` e guarda o PID em `%LOCALAPPDATA%\e-se-fosse\tunel.pid`. `ligar` = `ssh $srv "cd $pasta && docker compose up -d"`.
- **Token:** lê `$env:ESTUDIO_TOKEN` ou, se não houver, o arquivo `%LOCALAPPDATA%\e-se-fosse\token-agente.txt` (criado pelo Julio uma vez; fora do projeto). Manda em `X-Estudio-Token`. **Nunca imprime o token** e nunca lê `ESTUDIO_TOKEN_HUMANO`.
- `Idempotency-Key` automático nos comandos que começam trabalho: `"$comando-$id-$(Get-Date -Format yyyyMMddHH)"`, ou `-Chave` para escolher.
- `Invoke-RestMethod -TimeoutSec 30` (o `resumo` não pode passar de 5 s). Erros HTTP: lê o corpo JSON e mostra o envelope.
- Funciona no Windows PowerShell 5.1 **e** no PowerShell 7 (UTF-8: `[Console]::OutputEncoding = [Text.Encoding]::UTF8`; corpo com `-ContentType 'application/json; charset=utf-8'` e bytes UTF-8, para acento não virar `Ã©`, como já aconteceu no `piloto.py`).
- Opcional: `estudio_cli.py` (só stdlib) com os mesmos comandos, para rodar **dentro** do container (`ssh $srv "docker compose exec -T estudio python estudio_cli.py resumo --json"`) quando o túnel falhar.

---

## 4. OpenAPI

- O FastAPI já tem `docs_url="/api/docs"`, e `/openapi.json` sai sozinho. Para ficar **preciso**:
  - `response_model` (Pydantic) em todas as rotas `/api/agente/*`, com `examples` iguais aos deste documento;
  - `operation_id` estável (`agente_resumo`, `agente_criar_episodio`…), `tags=["agente"]`, `summary` e `description` em português, `responses={401:…,403:…,409:…,422:…,423:…,429:…}` com o modelo `Erro`;
  - declarar os headers `X-Estudio-Token`, `X-Estudio-Aprovacao` e `Idempotency-Key` (`securitySchemes` do tipo `apiKey`).
- `exportar_openapi.py` gera `docs/openapi-agente.json` (só a tag `agente` + esquemas usados), ordenado e com `indent=2`.
- Teste: o arquivo commitado é igual ao gerado (se não for, o teste diz "rode python exportar_openapi.py").
- `/openapi.json` e `/api/docs` seguem a mesma regra de rede e token do resto.

---

## 5. `docs/GROKBOT.md`

Criar este arquivo (curto, para o Grok Bot ler antes de agir). Conteúdo mínimo:

1. **Como ligar:** modo Local (`.\rodar-local.ps1`) e modo Notebook (`.\implantar.ps1`, `.\estudio.ps1 ligar`). Portas: painel **8810**; túnel do agente **18810**; login do YouTube 8812 (só túnel); ComfyUI 8188 (só no notebook).
2. **Primeiro comando sempre:** `.\estudio.ps1 versao -Json` e `.\estudio.ps1 resumo -Json`.
3. **Rotina sugerida:** `resumo` às 8h; `eventos` a cada hora; `agenda` às 18h (se a regra 10 estiver violada, propor episódios ao Julio, sem produzir sozinho, a não ser que ele tenha autorizado).
4. **Tabela de comandos** (cópia da seção 3).
5. **O Grok Bot PODE:** ler tudo (menos segredos); criar episódio; escrever, enviar e conferir roteiro; aprovar os checkpoints `roteiro` e `arte` quando `aprovacoes` permitir e a conformidade não tiver `erro`; chamar o Desenhista; produzir rascunho; produzir final com checkpoints aprovados; agendar; **pedir** publicação; enviar um pedido **já aprovado pelo Julio**; arquivar e restaurar; coletar radar; registrar métricas; mudar ajustes da lista branca; cancelar e repetir trabalhos.
6. **O Grok Bot NÃO PODE:** aprovar `previa` ou `publicacao`; ler ou usar `ESTUDIO_TOKEN_HUMANO`; apagar qualquer coisa (episódio, galeria, canal do radar); ler, gravar ou mostrar chaves (`segredos/`, cofre do Windows, `.env`, `youtube-*.json`); mudar ajustes fora da lista branca; usar `--sem-conferir`; abrir o painel para a rede ou para a internet; disparar mais de um trabalho pesado; rodar `publicar.py --publico` pelo terminal.
7. **Aprovação do Julio:** o Grok Bot manda o `laudo` resumido + o link da prévia e pede para o Julio aprovar **no painel** (botão Aprovar publicação). Sem isso, nada vai ao ar.
8. **Erros comuns e o que fazer:** `OCUPADO` (esperar o evento `trabalho.pronto`), `TETO_GASTO_ATINGIDO` (ligar o ComfyUI; não aumentar o teto), `REGRA_19` (instalar o modelo indicado; avisar o Julio), estúdio fora (código 2 → `ligar`, ou avisar que o PC ou o notebook estão desligados), ssh sem chave (código 3 → passo a passo para o Julio).
9. **As 19 regras:** link para `docs/PROMPT-AGENTES.md` §2 (fonte única).

Atualize também o `docs/PROMPT-AGENTES.md` §4: porta 8810 + "há token quando `ESTUDIO_TOKEN` está definido" (hoje diz "Não há autenticação").

---

## 6. Testes

Em `testes/` (pytest + `TestClient(app, base_url="http://127.0.0.1:8810")`, banco e `dados/` em pasta temporária, provedores falsos; **sem rede, sem GPU, sem gastar**).

| Arquivo | O que prova |
|---|---|
| `test_seguranca_rede.py` | Host estranho → 403; `ESTUDIO_LAN=1` sem token → servidor não sobe; token errado ou faltando → 401; `DELETE` com token do agente → 403; `PUT /api/ajustes/segredo` com token do agente → 403; `/api/arquivo/youtube-token.json`, `youtube-client.json`, `estudio.db`, `estudio-v1.db`, `../segredos/chaves.json`, caminho com `..` → 404; token nunca aparece em resposta, log ou evento |
| `test_agente_envelope.py` | todo erro em `/api/agente/*` tem `ok=false`, `codigo`, `mensagem`, `como_resolver`; `SystemExit` do `publicar.py` vira 422 legível |
| `test_idempotencia.py` | mesma chave → mesmo trabalho (1 só na fila); chave igual com corpo diferente → 409 |
| `test_fila_persistente.py` | trabalho gravado no banco; ao reiniciar, `rodando` → `interrompido` + evento; `repetir` usa os mesmos parâmetros; 2 pedidos pesados → 1 roda e 1 espera; trava ocupada por outro processo → 423 |
| `test_eventos.py` | ids crescentes; `desde` filtra; `tipos` filtra; `reiniciado=true` quando `desde > ultimo`; limpeza de 30 dias |
| `test_resumo.py` | campos obrigatórios; `FILA_CURTA` com < 7 dias; `TETO_80`; responde em < 1 s com diagnóstico falso lento (cache) |
| `test_conformidade.py` | um caso que reprova para cada regra checável (2, 3, 4, 6, 7, 8, 12, 14 palavras, 1 no pacote, 18 pelo manifesto, 19 pela origem do áudio e pela licença); os 6 roteiros de `roteiros/` passam; `manual` não reprova |
| `test_roteiro_put.py` | `so_conferir` não grava; reprovado não grava; aprovado grava e reabre o checkpoint |
| `test_checkpoints.py` | agente aprova `roteiro`/`arte`; agente em `previa`/`publicacao` → 403; com `X-Estudio-Aprovacao` → ok; final com checkpoint pendente → 409 |
| `test_publicacao_pedido.py` | pedido grava o hash; aprovar com hash errado → 409; vídeo re-renderizado → `invalidado`; enviar sem aprovação → 403; sem `auditoria_aprovada` e público → 422; `selfDeclaredMadeForKids` sempre `false`; o upload chamado é um falso (nada vai ao YouTube) |
| `test_ajustes_lista_branca.py` | chave permitida grava; proibida → 403; fora da faixa → 400; evento gerado |
| `test_agenda.py` | buracos de 7 dias; vaga ocupada → 409; passado → 400; mesma sugestão do `piloto.py` |
| `test_metricas.py` | upsert por `(video_id, data)`; agregados por pilar |
| `test_openapi.py` | `docs/openapi-agente.json` igual ao gerado; toda rota `/api/agente/*` tem `response_model`, `operation_id` e tag |
| `test_cli_ps1.py` (opcional, só no Windows) | `pwsh -File estudio.ps1 resumo -Json` contra um servidor de teste; códigos de saída 0/1/2 |
| testes do patch (67) | continuam passando, com a porta 8810 |

### Checklist de aceitação
- [ ] Branch `grokbot` com as mitigações trazidas pelo cherry-pick; os 9 conflitos resolvidos como na tabela; `pytest` verde (67 do patch + os novos).
- [ ] Porta 8810 em tudo; nenhuma menção a 8811.
- [ ] No notebook, `docker compose ps` mostra `127.0.0.1:8810->8810`; do Windows, `http://<ip>:8810` **não** abre e `.\iniciar.ps1` abre pelo túnel.
- [ ] `/api/arquivo` não entrega `youtube-token.json` (teste + `curl` manual).
- [ ] `.\estudio.ps1 resumo` responde em < 5 s nos dois modos; `-Json` é JSON válido.
- [ ] Do zero só pelo CLI: `criar` → `roteiro -Escrever` → `conferir` → `aprovar roteiro` → `desenhar` → `desenhos` → `aprovar arte` → `produzir` (rascunho) → `laudo`. Tudo gera eventos.
- [ ] `produzir -Final` com o modelo FLUX 9B instalado → recusa com a mensagem do que instalar (regra 19).
- [ ] `pedir-publicacao` → aparece "Aprovar publicação" no painel → aprovação com token humano → `enviar` sobe privado com `publishAt` (ou recusa explicando a auditoria).
- [ ] Agente não consegue: apagar, aprovar `publicacao`, mudar `feito_para_criancas`, `permitir_marcas` ou o teto, nem ler chaves (testado).
- [ ] Reiniciar o servidor no meio de uma produção → trabalho `interrompido` + `repetir` funciona.
- [ ] `docs/openapi-agente.json`, `docs/GROKBOT.md` e `docs/PROMPT-AGENTES.md` atualizados.
- [ ] `git status` limpo de `dados/`, `segredos/`, `.env`, `implantar.config`, tokens.

### Plano em PRs (ordem de implementação)

| PR | Entrega | Depende |
|---|---|---|
| **0** | Passo 0: baseline git, cherry-pick do bundle, conflitos, porta 8810, migração do `config.json`, `requirements-dev.txt`, 67 testes verdes | — |
| **1** | Rede e segurança: compose em loopback, `ESTUDIO_LAN`, túnel no `iniciar.ps1`, tokens (agente e humano), bloqueio do `/api/arquivo`, `DELETE`/segredo proibidos ao agente, modal de token na tela | 0 |
| **2** | Base da API do agente: `agente_api.py`, envelope de erro, `versao`, tabela `meta`, `eventos` (tabela + ganchos na fila, nas tarefas e no registro), idempotência | 1 |
| **3** | Fila persistente + `trabalhos` (logs, cancelar, repetir) + `resumo` + `diagnostico` com cache | 2 |
| **4** | `conformidade.py` (roteiro) + criar episódio + `roteiro/escrever` como tarefa + `PUT roteiro` | 2 |
| **5** | Checkpoints + Desenhista na API (`cenas`) + `conformidade` de pacote + `laudo` + galeria com `sha256` | 3, 4 |
| **6** | `agenda.py` (fila de 7 dias) + pedido/aprovação/envio de publicação + `publishAt` + botão Aprovar na tela | 5 |
| **7** | Gastos unificados na API + ajustes com lista branca + radar + métricas (ingestão manual) | 2 |
| **8** | `estudio.ps1` (+ `estudio_cli.py` opcional) + `exportar_openapi.py` + `docs/GROKBOT.md` + `PROMPT-AGENTES.md` §4 + checklist | 3–7 |

Cada PR: código + testes + um parágrafo no `README` (seção "Grok Bot"). Não junte PRs.

---

## Decisões do Julio que este documento assume (confirmar)
1. Painel do notebook só em loopback + túnel ssh (em vez de aberto na rede). Alternativa: `ESTUDIO_LAN=1` com token obrigatório.
2. Quem aprova: `roteiro` e `arte` = Julio **ou** Grok Bot; `previa` e `publicacao` = só Julio.
3. `publicacao.agente_pode_subir_privado = false`.
4. Teto: US$ 10/dia **e** 40 imagens pagas/dia (vale o que bater primeiro).
5. Já decididas antes: Edge TTS como voz padrão e reserva; ComfyUI/FLUX.2 klein 4B (Apache 2.0) como principal; Gemini só de reserva; Desenhista com 1 imagem por personagem por cena.
