# Revisão do vídeo e biblioteca de melhorias — plano

> Execução inline (Claude), pedido do Julio: "pode subir".

**Goal:** o Julio escreve considerações livres ao lado do vídeo; a IA tira melhorias gerais; os agentes seguem; um botão refaz o episódio com elas; a página Melhorias mostra as instruções valendo e o histórico.

**Architecture:** um serviço novo `app/servicos/revisoes.py` (arquivos JSON em `dados/revisoes/`), um bloco de prompt por agente inserido nos prompts existentes, rotas no `painel_api`, aba e tela no `app.js`.

**Spec:** `docs/superpowers/specs/2026-12-03-revisao-do-video-design.md`

## Global Constraints

- Nada produz sozinho: refazer deixa o roteiro pendente de revisão.
- Até 12 instruções ativas por agente no prompt (mais reforçadas e recentes primeiro).
- Agentes (`para`): `ideias`, `roteirista`, `mesa`, `desenhista`. Áreas: roteiro, desenho, cenario, animacao, voz, som, outro.
- Estados: `ativa`, `desligada`, `excluida`, `programacao`, `programada`.
- Histórico nunca apaga (append em `historico.jsonl`).
- app.js é CRLF; .py LF.

## Review Focus

- IA devolve JSON torto ou vazio → considerações ficam salvas, nenhuma regra muda, erro legível.
- Transformar de novo o mesmo episódio → refaz só as dele, mantém editadas à mão e desligadas/excluídas.
- Arquivos ainda não existem (servidor novo) → listas vazias, sem erro.
- Refazer sem vídeo/roteiro → erro 400 claro.
- Regra excluída não entra em prompt nenhum.

---

### Task 1: `revisoes.py` — guardar, listar, editar, excluir, restaurar, histórico, bloco de prompt
Test: `testes/test_revisoes.py`. Funções: `ler_consideracoes(eid)`, `salvar_consideracoes(eid, texto)`, `regras()`, `valendo()`, `aplicar(eid, itens)`, `editar(id, texto)`, `mudar_estado(id, estado)`, `historico(limite)`, `bloco_prompt(para) -> str`, `ids_ativos(para)`.

### Task 2: `transformar(eid)` — IA tira as melhorias
Prompt com considerações + resumo do roteiro + regras existentes (id e texto); resposta `{"melhorias":[{area, regra, para, programacao, reforca}]}`. Usa `roteirista._pedir_autor`.

### Task 3: agentes leem o bloco
`roteirista.montar_prompt` (roteirista), `debate_roteiro.montar_prompt` (mesa), `sala_roteiristas._prompt_brainstorm`/`_prompt_juri` (ideias), prompts de cenário e inserto do `desenhista` (desenhista). `roteiro["regras_julio"]` guarda os ids.

### Task 4: refazer com as melhorias
`episodios.refazer_com_melhorias(eid)`: guarda `saida/*.mp4` em `saida/anterior/` e `desenhos/` em `desenhos-anterior/`; `roteirista.escrever(..., base=roteiro_atual)` mantém título, molde e história.

### Task 5: rotas
`GET/PUT /api/episodios/{eid}/consideracoes`, `POST .../consideracoes/transformar`, `POST .../refazer-com-melhorias`, `GET /api/melhorias`, `PATCH /api/melhorias/{id}`, `GET /api/melhorias/historico`.

### Task 6: painel
Aba "Revisão" no episódio (vídeo 2D/2,5D, campo, Transformar + Refazer, instruções agrupadas, uma embaixo da outra) e tela "Melhorias" (abas Instruções valendo / Histórico; editar, excluir, ligar/desligar, restaurar).

### Task 7: subir e semear o ep. 15
Deploy; salvar as considerações do ep. 15 e transformar.
