# Elenco de apoio e figurantes — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Objetivo:** a história traz coadjuvantes, elenco de apoio e figurantes que se mexem (modos `grupo`, `multidao` e `criado`, escolhidos pelo roteiro), com o Léo sempre falando.

**Arquitetura:** o personagem ganha `categoria` e `lugar` (banco 11). O roteirista recebe o elenco em três blocos e um campo `figurantes` por cena; a conferência cobra as regras. No render, os figurantes entram como atores vetoriais **antes** do elenco na lista de `atores` (o `compor_quadro` desenha na ordem da lista). O grupo é gerado por código, com fichas no formato de `vetor/personagens.ELENCO`. A multidão é uma camada PNG por cenário, desenhada uma vez.

**Stack:** Python 3.12, FastAPI, SQLite, Pillow, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-elenco-de-apoio-e-figurantes-design.md`

## Restrições globais
- Português em nomes, comentários e mensagens. Erro acionável.
- Não mexer na seção 2 de `docs/PROMPT-AGENTES.md`. Não ler nem logar segredos.
- Limites: até 2 `novos_personagens` falantes e até 2 figurantes `criado` por episódio; `quantidade` do grupo entre 0 e 4; no máximo 4 falando no Short e 6 no longo (fora o Narrador).
- Na câmera `close` (`fechar_no_falante`) não há figurantes; figurantes não entram nas capas.
- Figurante: `altura_rel` ≈ 0,6 da do elenco, sem `etiqueta` e sem `contorno`, paleta menos saturada.
- Multidão: ComfyUI primeiro, `gastos.conferir_teto` antes de imagem paga; falhou → cena sem camada, com aviso.
- Render de rascunho no máximo 15% mais lento.
- `python -m pytest -q testes` verde ao fim de cada tarefa.

## Pontos de revisão
1. Roteiro sem Léo no elenco (testes e canais de outro membro): a regra "Léo fala" só vale quando existe um personagem fixo chamado Léo.
2. Figurante `criado` citado em `falas`: a fala sai, com aviso, e o roteiro não é reprovado por isso.
3. Cena com `figurantes` malformado (string, número, modo desconhecido): o item é descartado com aviso, sem exceção.
4. Personagem fixo cobrindo figurante: os figurantes ficam fora da faixa de x de cada ator do elenco (±0,12), senão são descartados.
5. Banco antigo (esquema 10) com o Seu Tião: depois da migração ele vira `coadjuvante` / `escola`; os 7 de fábrica ficam `fixo`.

---

### Tarefa 1: banco 11 (`categoria`, `lugar`)

**Arquivos:** modificar `app/banco.py` (`ESQUEMA_VERSAO`, `_COLUNAS_PERSONAGEM`, `_migrar`). Teste: `testes/test_elenco_de_apoio.py` (novo).

**Interfaces produzidas:** colunas `personagem.categoria TEXT NOT NULL DEFAULT 'fixo'` e `personagem.lugar TEXT NOT NULL DEFAULT ''`. `CATEGORIAS = ("fixo", "coadjuvante", "apoio", "figurante")` em `app/banco.py`.

- [ ] Teste `test_migracao_marca_seu_tiao_coadjuvante`: insere o Seu Tião sem as colunas novas, chama `banco._migrar`, confere `categoria == "coadjuvante"`, `lugar == "escola"`, Léo `fixo` e `banco.esquema() == 11`.
- [ ] Rodar e ver falhar.
- [ ] Implementar: colunas novas em `_COLUNAS_PERSONAGEM`, `ESQUEMA_VERSAO = 11` e, em `_migrar`, `UPDATE personagem SET categoria='coadjuvante', lugar='escola' WHERE nome='Seu Tião' AND categoria='fixo' AND lugar=''`.
- [ ] Rodar a suíte.
- [ ] Commit.

### Tarefa 2: roteiro (instrução, esquema, conferência)

**Arquivos:** modificar `app/servicos/roteirista.py`. Teste: `testes/test_elenco_de_apoio.py`.

**Interfaces:**
- Produz `bloco_elenco(personagens: list[dict]) -> str`: os três blocos (fixo, apoio já criado com o lugar, como criar), usado em `montar_prompt` e `planejar_serie` no lugar de `"ELENCO DISPONÍVEL (use só estes nomes):\n" + _ficha_elenco(...)`.
- Produz `MODOS_FIGURANTE = ("grupo", "multidao", "criado")`, `ACOES_FIGURANTE = ("parados", "fila", "passando", "plateia", "conversando")`, `MAX_FALANTES = {"short": 4, "longo": 6}`, `MAX_FIGURANTES_CRIADOS = 2`.
- `novos_personagens(roteiro, existentes)` passa a devolver também `categoria` (padrão `coadjuvante`; desconhecida → `coadjuvante`) e `lugar` (até 40 caracteres). Até 2 falantes e até 2 com `categoria == "figurante"`.
- `cena["figurantes"]` normalizado para uma lista de `{"modo", "quantidade"?, "acao", "densidade"?, "nome"?}`.

- [ ] Testes:
  - `test_prompt_nao_proibe_criar`: `"use só estes nomes"` não está em `montar_prompt(...)`; estão `"novos_personagens"`, `"figurantes"`, `"multidao"` e o nome do Léo no bloco do protagonista.
  - `test_reprova_sem_fala_do_leo`: um roteiro válido do conftest sem fala do Léo → `conferir(...)["ok"] is False` e o erro cita "Léo". O mesmo roteiro, com nomes válidos sem "Léo", não é reprovado por isso.
  - `test_reprova_mais_de_4_falando_no_short`: 5 falantes → erro; 4 → sem esse erro.
  - `test_fala_de_figurante_sai_com_aviso`: `novos_personagens` com `categoria: "figurante"` e uma fala dele → a fala sai e há aviso.
  - `test_figurantes_malformados_sao_descartados`: `"figurantes": ["x", 3, {"modo": "voar"}, {"modo": "grupo", "quantidade": 9, "acao": "fila"}]` → sobra 1 item com `quantidade == 4`.
  - `test_novos_personagens_categoria_e_lugar`: `categoria` e `lugar` preservados; terceira criação falante cortada; dois figurantes aceitos além dos 2 falantes.
- [ ] Rodar e ver falhar.
- [ ] Implementar. Regras: `"Léo fala"` só quando `"Léo"` está nos nomes válidos e não é figurante. A contagem de falantes exclui o Narrador. Longo quando `len(cenas) > 5`. No close, nada a fazer aqui (é no render).
- [ ] Rodar a suíte. Corrigir os testes antigos que dependem da frase removida ou de 5 ou mais falantes (ajustar o roteiro do teste, não a regra).
- [ ] Commit.

### Tarefa 3: produção cria por categoria

**Arquivos:** modificar `app/servicos/producao.py` (bloco "personagens novos" e "arte"). Teste: `testes/test_elenco_de_apoio.py`.

**Interfaces consumidas:** `novos_personagens[]` com `categoria` e `lugar` (Tarefa 2).

- [ ] Teste `test_figurante_criado_sem_voz` (com `voz.escalar_personagem` trocado por um espião): `categoria` e `lugar` gravados; o espião não é chamado para o figurante e é chamado para o coadjuvante.
- [ ] Rodar e ver falhar.
- [ ] Implementar: o `INSERT` grava `categoria` e `lugar`; pular `voz.escalar_personagem` quando a categoria for `figurante`. A vetorização continua para todos os novos.
- [ ] Rodar a suíte.
- [ ] Commit.

### Tarefa 4: figurantes `grupo` e `criado` no render

**Arquivos:** criar `app/servicos/vetor/figurantes.py`; modificar `app/servicos/vetor/personagens.py` (`spec`) e `app/servicos/produtor.py` (montagem dos atores da cena). Teste: `testes/test_figurantes.py` (novo).

**Interfaces produzidas:**
- `figurantes.nome(semente: int, i: int) -> str`, que devolve `"~fig:<semente>:<i>"`.
- `figurantes.ficha(nome: str) -> dict | None`: ficha humana no formato do `ELENCO`, determinística pela semente, com paletas apagadas e porte (`adulto` | `idoso` | `crianca`) em `"porte"`.
- `personagens.spec(nome)` resolve nomes `~fig:` via `figurantes.ficha`.
- `figurantes.posicoes(acao: str, quantidade: int, ocupados_x: list[float], dentro: float) -> list[dict]`: dicts `{"x_rel", "y_rel", "escala", "movimento", "segundos_extra"}`. Descarta posições a menos de 0,12 de um `ocupados_x`.
- `produtor.atores_figurantes(cena, bloco, t, dentro, f, enquadramento, ocupados_x, episodio_id) -> list[dict]`: atores vetoriais (`altura_rel = enquadramento * 0.6 * porte`, sem `etiqueta` nem `contorno`). Respiram com `parado` e fazem um gesto do catálogo (`olhar_de_lado`, `assentir`, `dar_de_ombros`, `acenar`) a cada ~4 s, com fase própria. `passando` usa `andar` com x avançando.
- Semente = `episodio_id * 100 + cena["id"]`.

- [ ] Testes:
  - `test_ficha_deterministica_e_humana`: a mesma semente dá a mesma ficha; sementes diferentes dão roupas diferentes em pelo menos 1 de 4; `esqueleto == "humano"`.
  - `test_posicoes_desviam_do_elenco`: `posicoes("fila", 4, [0.5], 0.0)` não tem `x_rel` em (0,38; 0,62).
  - `test_render_da_cena_com_grupo`: `produtor.atores_figurantes` para uma cena com `{"modo": "grupo", "quantidade": 3, "acao": "fila"}` devolve 3 atores com imagem RGBA, sem `etiqueta`, e `altura_rel` menor que o `enquadramento`.
  - `test_close_sem_figurantes`: com `fechar_no_falante` verdadeiro, o render não chama `atores_figurantes` (testado pela função de seleção `figurantes_da_cena(cena, close: bool) -> list[dict]`, que devolve `[]` no close e sem multidão).
- [ ] Rodar e ver falhar.
- [ ] Implementar e ligar no laço de `render_formato`: montar os atores do elenco primeiro (para saber `ocupados_x`) e depois **inserir os figurantes no começo** da lista. Figurante `criado` usa o próprio nome (personagem vetorizado) com o mesmo posicionamento.
- [ ] Medir: render de rascunho de um roteiro do conftest com e sem figurantes (`time.perf_counter`). Diferença ≤ 15%, senão usar o degrau de altura (`altura_px`) e o cache de `quadro_do_ator`.
- [ ] Rodar a suíte.
- [ ] Commit.

### Tarefa 5: camada de multidão

**Arquivos:** modificar `app/servicos/elenco_dinamico.py`, `app/servicos/imagem_ia.py`, `app/servicos/producao.py` (etapa "cenários") e `app/servicos/produtor.py` (camada). Teste: `testes/test_figurantes.py`.

**Interfaces produzidas:**
- `elenco_dinamico.caminho_multidao(cenario: str, hora: str, densidade: str) -> Path`, que é `config.DADOS / "cenarios" / cenario / f"multidao-{hora}-{densidade}.png"`.
- `elenco_dinamico.preparar_multidoes(roteiro, episodio_id=None, desenhar=None) -> dict` com `{"desenhados": [...], "erros": [...]}`. `desenhar(prompt, destino)` é injetável (padrão: `imagem_ia.desenhar_multidao`).
- `imagem_ia.desenhar_multidao(cenario: str, hora: str, densidade: str, destino: Path) -> Path`: desenha com o prompt "only people… plain background", remove o fundo chapado e grava um PNG RGBA. ComfyUI primeiro e `gastos.conferir_teto` antes do Gemini.
- `produtor.ator_multidao(caminho, t) -> dict | None`: ator com `pode_sair`, `altura_rel` 0,42 e `y_rel` 0,70, balançando `y_rel += 0.004 * sin(2π t / 3)`. A metade direita pode ter fase deslocada (opcional).

- [ ] Testes:
  - `test_preparar_multidoes_desenha_uma_vez`: dois roteiros com a mesma `(cenario, hora, densidade)` → `desenhar` falso chamado 1 vez.
  - `test_multidao_falha_nao_derruba`: `desenhar` levanta `imagem_ia.ErroImagem` → `erros` tem 1 item e nenhuma exceção sobe.
  - `test_ator_multidao_balanca`: `y_rel` em `t=0` difere do de `t=0.75`; arquivo inexistente → `None`.
- [ ] Rodar e ver falhar.
- [ ] Implementar e ligar: em `producao`, depois de `preparar_cenarios`, `await trava.em_thread(elenco_dinamico.preparar_multidoes, roteiro, episodio_id)`. No render, a multidão entra **antes** de tudo na lista de atores.
- [ ] Rodar a suíte.
- [ ] Commit.

### Tarefa 6: documentação e entrega

**Arquivos:** `docs/GROK-NOVIDADES.md` (novidade curta: níveis de personagem e figurantes), `docs/MITIGACOES.md` (linha "Elenco repetido").

- [ ] Escrever as duas notas, sem mexer na seção 2 de `PROMPT-AGENTES.md`.
- [ ] `python -m pytest -q testes` verde.
- [ ] Commit, push do branch e PR. Integrar a `main` junto com os PRs 1 e 2 do pedido 001 e atualizar a produção (`git pull` + `docker compose up -d --build estudio` no servidor).
