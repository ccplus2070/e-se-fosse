# Modelos de vídeo (parte 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O painel passa a ter modelos de vídeo (E se fosse?, nanquim, criando) com seletor na barra lateral, melhorias e agenda cientes do modelo, e o cartão "Antes de publicar" que trava a aprovação.

**Architecture:** Registro em código (`app/servicos/modelos.py`) + coluna `episodio.modelo`. Serviços existentes recebem `modelo` com padrão `e-se-fosse`, então nada atual quebra. Conferência anti-desmonetização em `app/servicos/antes_de_publicar.py`, chamada pela rota e por `publicacao.aprovar`.

**Tech Stack:** FastAPI, SQLite, JS puro (app.js), pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-modelos-de-video-design.md`

## Global Constraints

- Modelo padrão `e-se-fosse`; ids `e-se-fosse`, `nanquim`, `criando`; estados `pronto` / `em construção`.
- Rotas atuais funcionam sem parâmetro de modelo (= `e-se-fosse`).
- Gancho de modelo em construção → `ErroEstudio(409, "MODELO_EM_CONSTRUCAO", …)`.
- Limite do canal: 1 Short por dia + longos nos dias de longo, somando todos os modelos.
- app.js/estilo.css CRLF; .py LF. Testes: `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider testes`.

## Review Focus

- Episódio antigo (sem coluna antes da migração) lê como `e-se-fosse` — teste na Task 1.
- `?modelo=` desconhecido → 400, não lista vazia silenciosa — teste na Task 1.
- Regra de melhoria antiga sem campo `modelo` vale para `e-se-fosse` e não para `nanquim` — teste na Task 2.
- Só um modelo com vídeo pronto: a agenda não abre buraco — teste na Task 3.
- Vídeo refeito (sha novo) apaga as marcas à mão do "Antes de publicar" — teste na Task 4.

---

### Task 1: Registro de modelos e episódio com modelo

**Files:**
- Create: `app/servicos/modelos.py`
- Modify: `app/banco.py` (`_COLUNAS_EPISODIO`), `app/servicos/episodios.py` (`criar`), `app/main.py` (`listar_episodios`, `POST /api/episodios`, nova `GET /api/modelos`)
- Test: `testes/test_modelos.py`

**Interfaces:**
- Produces: `modelos.MODELOS: dict[str, dict]` (campos: `id, nome, icone, estilo, estado, nome_videos, menu_estudio: list[[rota, rotulo, icone]], acervo: list[[rota, rotulo, icone]], chega_na_parte: int|None`); `modelos.ler(mid: str) -> dict` (ValueError se não existe); `modelos.validar(mid: str|None) -> str` (None/"" → `e-se-fosse`); `modelos.gancho(mid: str, nome: str) -> Callable` (`nome` em `ideias|escrever_roteiro|produzir`); `modelos.lista_publica() -> list[dict]` (inclui `na_fila`: episódios do modelo com `publicar_em` futuro).
- `episodios.criar(..., modelo: str = "e-se-fosse")`.

- [ ] **Step 1: Testes** — `test_episodio_antigo_e_do_e_se_fosse` (cria banco, insere episódio sem informar modelo → `ep["modelo"] == "e-se-fosse"`); `test_criar_com_modelo` (`criar("x", modelo="nanquim")` grava `nanquim`); `test_lista_filtra_por_modelo` (GET `/api/episodios?modelo=nanquim` só traz os nanquim; sem parâmetro traz todos); `test_modelo_desconhecido_400`; `test_api_modelos` (3 modelos, `e-se-fosse` pronto, outros `em construção`, `chega_na_parte` 3 e 4); `test_gancho_em_construcao_409` (`modelos.gancho("nanquim","produzir")()` levanta ErroEstudio 409 `MODELO_EM_CONSTRUCAO`).
- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.** Coluna `"modelo": "TEXT NOT NULL DEFAULT 'e-se-fosse'"`. Ganchos do `e-se-fosse` apontam para `sala_roteiristas` (ideias), `episodios.escrever_roteiro`, `producao.produzir_episodio` (import tardio). Menus conforme a tabela da spec.
- [ ] **Step 4: Rodar a suíte inteira.** Expected: tudo verde.
- [ ] **Step 5: Commit** `Modelos de vídeo: registro e episódio com modelo`.

### Task 2: Melhorias por modelo

**Files:** Modify `app/servicos/revisoes.py`, `app/main.py` (`GET /api/melhorias?modelo=`); Test `testes/test_revisoes.py`

**Interfaces:**
- Consumes: `modelos.validar`.
- Produces: `revisoes.ids_ativos(para: str, modelo: str = "e-se-fosse")`, `revisoes.bloco_prompt(para: str, modelo: str = "e-se-fosse")`, `revisoes.valendo(modelo: str | None = None)`; regra gravada por `aplicar` ganha `modelo` = modelo do episódio. Regra sem `modelo` = `e-se-fosse`.

- [ ] **Step 1: Testes** — `test_regra_antiga_vale_para_e_se_fosse` (regra sem campo → aparece em `bloco_prompt("roteirista")`, não em `bloco_prompt("roteirista","nanquim")`); `test_aplicar_grava_modelo_do_episodio` (episódio nanquim → regra `modelo == "nanquim"`); `test_melhorias_rota_filtra`.
- [ ] **Step 2: Ver falhar. Step 3: Implementar** (chamadores atuais continuam sem passar modelo). **Step 4: Suíte verde. Step 5: Commit** `Melhorias por modelo`.

### Task 3: Agenda alternando modelos

**Files:** Modify `app/servicos/agenda.py`, `app/servicos/producao.py` (`_proximo_horario`); Test `testes/test_agenda_modelos.py`

**Interfaces:**
- Produces: `agenda.proximo_horario(longo=False, depois_de=None, modelo: str | None = None) -> datetime`; `fila_7_dias()` traz `modelo` em cada `short`/`longo`/`proximos`.
- Regra: ao testar uma vaga do dia D para um vídeo do modelo M, pular se os dois dias com Short anteriores a D (D-1 e D-2) são ambos M **e** existe episódio de outro modelo com status pronto para agendar (`status` em `("pronto","aguardando_publicacao")` e `publicar_em IS NULL`). Sem `modelo`, comportamento atual.

- [ ] **Step 1: Testes** — `test_pula_terceiro_dia_seguido_com_outro_pronto` (D+1 e D+2 com Short de M, outro modelo pronto → devolve D+4, pulando D+3); `test_nao_pula_sem_outro_pronto` (mesmo cenário sem outro pronto → D+3); `test_sem_modelo_igual_a_hoje`; `test_fila_7_dias_traz_modelo`.
- [ ] **Step 2: Ver falhar.** Confirmar no código o nome real do status de "pronto sem agenda" antes de fixar a tupla; registrar ruling se diferente.
- [ ] **Step 3: Implementar**; `producao._proximo_horario` passa o modelo do episódio. **Step 4: Suíte verde. Step 5: Commit** `Agenda alterna os modelos`.

### Task 4: Antes de publicar

**Files:** Create `app/servicos/antes_de_publicar.py`; Modify `app/banco.py` (tabela `checagem_publicar`), `app/servicos/publicacao.py` (`aprovar`), `app/main.py` (2 rotas); Test `testes/test_antes_de_publicar.py`

**Interfaces:**
- Produces: `antes_de_publicar.ITENS: list[dict]` (`id, grupo, texto, modo: "auto"|"mao"`); ids: `revisado, nao_repetido, cenas_mudam, tres_videos, som_licenca, sem_trecho_alheio, sem_marca, feito_criancas, sintetico, titulo_capa, ritmo`; `conferir(eid: int) -> {"itens": [{id, grupo, texto, estado: "ok"|"mao"|"problema", marcado: bool, motivo: str}], "pode_aprovar": bool}`; `marcar(eid: int, item: str, marcado: bool, sha: str) -> dict` (só itens `mao`; ValueError senão); marcas guardam o `video_sha256` do momento e deixam de valer se o sha atual for outro.
- Rotas: `GET /api/episodios/{eid}/antes-de-publicar`, `PUT /api/episodios/{eid}/antes-de-publicar/{item}` `{marcado}`.
- `publicacao.aprovar` levanta `ErroEstudio(409, "ANTES_DE_PUBLICAR", …)` se `pode_aprovar` é falso.

Conferências automáticas (spec, tabela): `revisado` = checkpoint `roteiro` aprovado; `nao_repetido` = `roteiro["molde"]` (estrutura+abertura+final) diferente dos 3 últimos episódios do mesmo modelo **e** título sem as mesmas 3 primeiras palavras de nenhum deles; `cenas_mudam` = conjunto de cenários ou de elenco diferente do episódio anterior do mesmo modelo; `som_licenca` = regra 19 de `conformidade.conferir_pacote` sem erro + trilhas com licença na biblioteca; `sem_trecho_alheio` = sempre ok ("tudo é gerado pelo estúdio"); `sem_marca` = regra 2 sem erro; `feito_criancas` = `config.canal.feito_para_criancas` falso com público "10-16" (problema se marcado como sim); `sintetico` = ok com motivo "animação claramente desenhada"; `ritmo` = no dia de `publicar_em`, Shorts agendados no canal ≤ 1 (longos à parte).

- [ ] **Step 1: Testes** — um teste por item automático (caso ok e caso problema onde existir); `test_itens_a_mao_seguram_aprovacao`; `test_marca_apagada_quando_video_muda`; `test_marcar_item_auto_400`; `test_aprovar_publicacao_travado_409`.
- [ ] **Step 2: Ver falhar. Step 3: Implementar.** Ajustar fixtures dos testes de publicação existentes que aprovam (marcar os 2 itens à mão / cenário ok) sem afrouxar a trava. **Step 4: Suíte verde. Step 5: Commit** `Antes de publicar: lista anti-desmonetização trava a aprovação`.

### Task 5: Painel

**Files:** Modify `app/estatico/app.js`, `app/estatico/estilo.css`; Test: `node --check` + `testes/test_painel_v2.py` (marcadores no HTML/JS, como os testes atuais fazem)

**Interfaces:** Consumes `GET /api/modelos`, `?modelo=` nas listas, rotas da Task 4, `GET /api/melhorias?modelo=`.

- [ ] **Step 1: Teste** em `test_painel_v2.py`: app.js contém `seletor-modelo`, `antes-de-publicar`, e o menu vem de `/modelos`.
- [ ] **Step 2: Implementar:** `GLOBAL.modelo` (localStorage com try/catch + `?modelo=` no hash vence); seletor no topo da barra lateral (mock `mock_canais.html`, "modelo" no lugar de "canal"); `MENU_V2` montado do registro (Estúdio/Acervo do modelo + Canal + Sistema fixos); Episódios/Hoje/Ideias/Melhorias passam `?modelo=`; criar episódio envia `modelo`; tela "em construção" para rotas de modelo `em construção` (texto: "Este modelo chega na parte N" + `estilo`); Agenda com etiqueta do modelo; Análises com filtro de modelo na lista de vídeos; cartão "Antes de publicar" na aba Publicar acima de "Aprovar publicação" (grupos, ✓/☐/✗ com motivo, caixinhas fazem PUT, botão de aprovar `disabled` sem `pode_aprovar`).
- [ ] **Step 3:** `node --check` ok; suíte verde. **Step 4: Commit** `Painel: seletor de modelo e cartão Antes de publicar`.

### Task 6: Entrega

- [ ] Suíte inteira verde; PR para `main`; merge e deploy **só se nenhuma produção estiver rodando** no servidor; conferir `GET /api/modelos` e um episódio antigo no servidor.
