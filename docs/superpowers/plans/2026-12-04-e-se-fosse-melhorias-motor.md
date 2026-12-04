# E se fosse? — melhorias com o motor (parte 2b) — plano

> Execução inline (executing-plans), TDD por tarefa. Spec: `docs/superpowers/specs/2026-12-04-e-se-fosse-melhorias-motor-design.md`.

**Goal:** vida no fundo, céu passando o tempo, objeto em ação e sons pela voz no E se fosse? (2D e 2,5D), atrás de uma chave, com um trabalho "comparar" para o Julio ver o lado a lado.

## Global Constraints
- Chave `config["video"]["melhorias_motor"]` (padrão `False`); `roteiro["melhorias_motor"]` (bool) vale por cima. Desligada = quadro 2D idêntico ao de hoje.
- Tudo determinístico (sem `random` sem semente).
- Tom do céu: força máxima 0,18; noite sem tom.
- Sons pela voz: ≥ 4 s entre dois; nunca em cima da fala da própria personagem; ganho −6 dB relativo à fala; falha de voz pula o som.
- Python com LF. Testes: `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider testes/`.

## Review Focus
1. Chave desligada mudando o vídeo de hoje (pixel diferente ou pacote 2,5D com campos novos).
2. Objeto que termina fora de `x_final/y_final` ou com escala ≠ 1 depois do fim da ação.
3. Som de reação cortando a fala seguinte da mesma personagem (a batida de reação tem só 0,6 s).
4. Cena sem `cenario`/`hora` (valores ausentes) quebrando céu ou vida.
5. `motor.js` com pacote antigo (sem `ceu`, `objetos`, `vida`) — tem que renderizar como hoje.

## Tarefas
1. **Chave + objeto em ação (2D)** — `app/servicos/melhorias.py` (`ligadas(roteiro) -> bool`), `app/servicos/mola.py` (`ACOES`, `normalizar(acao)`, `objeto(acao, p) -> {"p", "escala_x", "escala_y", "giro", "dy"}`), `encenacao.preparar` ganha `acao`, produtor usa `mola.objeto` quando ligada. Testes: `testes/test_mola.py`.
2. **Céu e vida (2D)** — `app/servicos/ceu.py` (`tom(minutos, hora) -> (r,g,b,forca)`, `aplicar(img, tom)`), `app/servicos/vida.py` (`externo(cena)`, `desenhar(img, cena, t, minutos) -> img`), produtor aplica no fundo da cena quando ligada. Testes: `testes/test_ceu_vida.py` (inclui quadro idêntico com a chave desligada).
3. **Sons pela voz** — `app/servicos/sons_voz.py` (`eventos(linha) -> [{t, fim, personagem, tipo, texto}]`, `async preparar(roteiro, linha, personagens, pasta) -> [(t, fim, wav)]`), `render_audio(..., sons_voz=None)`, `_produzir` chama quando ligada. Testes: `testes/test_sons_voz.py`.
4. **2,5D** — `diretor25d.montar_pacote` põe `vida`, `ceu`, `objetos` (+ PNG dos objetos nos arquivos) quando ligada; `motor.js` lê os três (ausentes = como hoje), estrelas à noite, fumaça na cozinha. Testes: `testes/test_diretor25d_melhorias.py` + `node --check`.
5. **Comparar** — `app/servicos/comparar.py` (`pedir(episodio_id, cena_id, estilos)`), rota `POST /api/comparar` (async), arquivos `GET /api/comparar/{cid}/arquivo/{nome}`, botão no painel do episódio. Saída `lado-a-lado-2d.mp4` (e `-25d` se o PC estiver ligado). Testes: `testes/test_comparar.py`.
6. **Roteirista** — o prompt aprende `acao` dos objetos (uma linha + exemplo).
