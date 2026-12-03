# Zerar e refazer roteiros — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Zerar os roteiros dos episódios não publicados e reescrevê-los com o roteirista atual, sem perder nada (backup), com a mesa de pelo menos 3 IAs.

**Architecture:** Um serviço novo `app/servicos/zerar_roteiros.py` (backup + limpeza + lote sequencial que reusa `tarefas.rodar(f"roteiro-{eid}")`), rotas no `painel_api.py`, ajustes pontuais no roteirista (reescrita corrige erro), na mesa (Grok, substituição), em `roteiros/` (antigos) e no painel (`app.js`).

**Tech Stack:** Python 3.12, FastAPI, SQLite, JS sem framework.

**Spec:** `docs/superpowers/specs/2026-12-03-zerar-e-refazer-roteiros-design.md`

## Global Constraints
- Só episódios não publicados: `youtube_id` vazio e nenhum `saida/publicado-*.json` na pasta do episódio.
- Backup em `config.DADOS / f".lixeira-zerar-{AAAAMMDD-HHMMSS}"` antes de apagar qualquer coisa.
- Passo inicial = 2, status = "rascunho" (o que `episodios.criar` grava).
- Lote sem produção automática.
- Mesa: até 3 revisores, ordem `["grok", "deepseek", "gemini", "api"]`, sem quem escreveu.

## Review Focus
- Rodar "zerar" duas vezes seguidas, ou com o lote já rodando: a segunda não começa outro lote (devolve o estado atual).
- Episódio publicado no meio da lista: fica intacto (nem backup-move, nem limpeza).
- Episódio que falha no lote (IA sem crédito, ideia descartada): o lote segue para o próximo e conta a falha.
- Temas repetidos com acento/caixa diferentes ("Fila" x "fila"): viram um só.
- Episódio sem pasta e sem roteiro (ex.: 10, 13): entra no lote normalmente.

---

### Task 1: Mesa com o Grok e substituição de quem cai

**Files:** Modify `app/servicos/debate_roteiro.py:42-87`, `app/servicos/roteirista.py` (`_rodada`); Test `testes/test_revisor_deepseek.py`, `testes/test_roteiro_grok.py`

**Interfaces:** Produces `debate_roteiro.revisores_para(provedor) -> list[str]` = todos com chave, sem o autor, na ordem nova (sem corte); `MAX_REVISORES = 3`; `_rodada` para ao juntar `MAX_REVISORES` pareceres, pulando quem falha.

- [ ] Atualizar asserts: `revisores_para("api") == ["grok","deepseek","gemini"]` com as 4 chaves; teste novo `test_rodada_substitui_quem_cai`: 4 revisores, o 1º levanta erro → `presentes == [2º,3º,4º]`.
- [ ] Rodar e ver falhar; implementar; rodar e passar; commit.

### Task 2: Reescrita corrige o erro de regra uma vez

**Files:** Modify `app/servicos/roteirista.py` (laço de reescrita em `_debater`); Test `testes/test_nota_minima_8.py`

- [ ] Teste `test_reescrita_com_erro_de_regra_corrige`: `_pedir` devolve 1º uma reescrita que `conferir` reprova (`{"ok": False, "erros": ["6 personagens falando"]}`), depois uma que passa; revisão 6 → 8; esperado: roteiro final é a correção, `pedidos` tem 2 reescritas e o 2º prompt contém "6 personagens falando".
- [ ] Implementar: se `rel` não ok, pedir de novo ao mesmo autor com `"\n\nSua reescrita foi recusada por: {erros}. Corrija só isso e reenvie o JSON inteiro."`, conferir de novo; só então desistir. Rodar, passar, commit.

### Task 3: Serviço de zerar e refazer

**Files:** Create `app/servicos/zerar_roteiros.py`; Modify `app/servicos/episodios.py` (`escrever_roteiro(eid, pedido="", produzir_sozinho=True)`); Test `testes/test_zerar_roteiros.py`

**Interfaces:**
- `candidatos() -> list[dict]` — episódios não publicados.
- `zerar(agora: datetime | None = None) -> dict` — backup + limpeza + junta repetidos; devolve `{"backup": str, "episodios": [ids], "removidos": [ids]}`.
- `async refazer(ids: list[int]) -> dict` — um por vez via `tarefas.rodar(f"roteiro-{eid}", ..., lambda: episodios.escrever_roteiro(eid, produzir_sozinho=False))` e espera a task; atualiza `ESTADO = {"total", "feitos", "falhas": [{"id","erro"}], "atual"}`.
- `começar() -> dict` (rota usa): se `tarefas.estado("zerar-roteiros")["estado"] == "rodando"` devolve o estado; senão `zerar()` e `tarefas.rodar("zerar-roteiros", ..., lambda: refazer(ids))`.

- [ ] Testes: `test_publicado_fica_intacto`, `test_backup_e_limpeza` (linhas de `episodio_roteiro`, `direcao_fala`, `checkpoint` somem; JSON no backup; pasta `ep015-*` e `15/` movidas; `episodio.roteiro == ""`, `passo == 2`), `test_repetidos_viram_um` ("E se a Fila…" e "e se a fila…" → fica o menor id), `test_lote_segue_depois_de_falha` (escrever_roteiro falso: o 1º levanta, o 2º ok → `feitos == 2`, 1 falha, sem produzir).
- [ ] Implementar; rodar; commit.

### Task 4: Rotas, painel, roteiros antigos e aviso

**Files:** Modify `app/painel_api.py` (rotas + `detalhe_episodio`), `app/estatico/app.js`, `produzir.py`; `git mv roteiros/*.json roteiros/antigos/`; testes que leem `roteiros/*.json` passam a ler `roteiros/antigos/*.json`; Test `testes/test_zerar_roteiros.py`

- [ ] Rotas: `POST /api/episodios/zerar-roteiros?confirmar=sim` (400 sem confirmar) → `zerar_roteiros.comecar()`; `GET /api/episodios/zerar-roteiros` → estado + `ESTADO`; `POST .../parar` → `tarefas.cancelar`.
- [ ] `detalhe_episodio` ganha `roteiro_modelo_antigo: bool` (origem começa com `roteiro:` e roteiro sem `_autor`).
- [ ] Painel: botão "Zerar e refazer roteiros" na lista de Episódios com confirmação e barra de andamento; na gaveta, alerta se `roteiro_tarefa.estado == "falhou"` ("A última tentativa não foi salva: … Este ainda é o roteiro anterior.") e tag "modelo antigo"; aba Roteiros prontos explica a aposentadoria.
- [ ] Teste de rota (400 sem confirmar; GET devolve estado). Suíte inteira; commit; PR; merge (o cron do .24 sobe).
- [ ] No .24: rodar o zerar pela rota depois que a versão nova estiver no ar.
