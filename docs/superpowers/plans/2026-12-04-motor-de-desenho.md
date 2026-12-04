# Motor de desenho "pena" — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um motor próprio em Python (`app/servicos/pena/`) que desenha vídeos de caricatura em traço de pena a partir de um JSON de cena, com voz, sonoplastia pela voz da personagem, legenda a ~80% e uma página Laboratório no painel.

**Architecture:** Cada quadro é um SVG montado em camadas (cenário → atores → objetos → frente), rasterizado por resvg e acabado com Pillow/numpy (desfoque, grão, vinheta, legenda). Tudo é função pura do tempo `t` e da cena resolvida (atos já convertidos de `@palavra` para segundos), o que dá determinismo e permite render em paralelo. O Laboratório põe renders na fila de trabalhos.

**Tech Stack:** Python 3.11, resvg-py, Pillow, numpy, edge-tts (marcas de palavra), ffmpeg, FastAPI, JS puro do painel.

**Spec:** `docs/superpowers/specs/2026-12-04-motor-de-desenho-design.md`

## Global Constraints

- Nada da skill "História em nanquim" entra no repositório: código, catálogos, textos e nomes de campos são nossos. Não abrir os arquivos da skill durante a implementação.
- O motor vetorial do E se fosse? (`app/servicos/vetor/`) não é alterado. Dele só se importa: `vetor.fala.visemas`, `vetor.movimentos.suavizar`.
- Tinta nunca `#000000`: tinta padrão `#1d1a17`; linha fina `#5a4636` com opacidade 0.55.
- Paleta travada por vídeo: 4 ou 5 cores hex; menos ou mais é erro de validação.
- Legenda: 1 a 3 palavras por vez, amarela `#ffd84a` com contorno da tinta, centro vertical a 80% da altura; se cruzar o rosto de um ator, sobe só o necessário; nunca abaixo de 80%.
- Sonoplastia automática: no máximo 1 a cada 4,0 s; som de voz mixado 6 dB abaixo da fala.
- Saídas: ficha PNG, folha PNG, teste 10 s 720×1280, prévia 720×1280, final 1080×1920; 30 fps; áudio normalizado a -14 LUFS (`montagem.normalizar_audio`).
- Determinismo: todo sorteio usa `random.Random(semente)` com semente derivada de `(cena.semente, nome da peça)`; nunca `random` global nem `time`.
- Render paralelo: no máximo `min(4, os.cpu_count() or 1)` processos.
- Testes: `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider testes` (suíte atual: 847 verdes; não pode cair).
- Rotas novas ⇒ rodar `.venv/Scripts/python.exe exportar_openapi.py` (snapshot do test_openapi).
- app.js e estilo.css são CRLF; .py são LF.
- **Conferência visual**: as tarefas marcadas 👁 terminam gerando uma imagem em `dados/laboratorio/_amostras/`; olhar a imagem (Read) antes do commit e mostrá-la ao Julio na mensagem seguinte.

## Review Focus

1. Fala sem marcas de palavra (provedor não-Edge ou Edge falhou) — `@palavra` deve cair num tempo estimado pelos visemas, nunca quebrar o render. (teste na Tarefa 8)
2. `@palavra` que não existe na fala, ou palavra repetida — erro de validação claro com o plano e a palavra; repetida usa `@palavra#2`. (Tarefa 8)
3. Plano mais curto que a mola da pose (fala de 0,6 s) — pose ainda chega ao alvo antes do fim, sem pular. (Tarefa 2)
4. Rosto colado na borda inferior (close) — a legenda sobe, mas nunca para fora do quadro nem acima de 55%. (Tarefa 10)
5. Duas personagens rindo ao mesmo tempo — a sonoplastia automática respeita o limite global, não por personagem. (Tarefa 9)

---

## Mapa de arquivos

Criar em `app/servicos/pena/`: `__init__.py`, `paleta.py`, `traco.py`, `esqueleto.py`, `cabeca.py`, `corpo.py`, `objetos.py`, `personagem.py`, `cenario.py`, `camera.py`, `cena.py`, `tempos.py`, `sonoplastia.py`, `legenda.py`, `quadro.py`, `conferir.py`, `render.py`, `laboratorio.py`, `exemplos/comedia_coroa.json`, `exemplos/criando_aguia.json`.
Testes: `testes/test_pena_<modulo>.py`.
Modificar: `app/main.py` (rotas do Laboratório), `app/estatico/app.js` + `estilo.css` (página), `docs/openapi-agente.json`.

Tipos compartilhados (dicts simples, sem classes):
- **Ficha** (elenco): `{"id","nome","sexo":"f|m","corpo":"grande|magro|baixo|medio","pele":hex,"cabeca":{"largura","altura","cranio","bochecha","mandibula","queixo"}, "idade":0..3, "nariz":"bola|ponta|gancho|batata", "olhos":{"tamanho","tipo":"ponto|oval|sonolento"}, "sobrancelha":{"grossura","inclinacao"}, "boca":{"largura"}, "cabelo":{"tipo":"careca|curto|coque|longo|cacheado","cor"}, "chapeu":null|"coroa"|"cartola"|"bone"|"lenco", "bigode":null|"fino"|"farto", "barba":null|"curta"|"longa", "cilios":bool, "batom":null|hex, "roupa":{"cor","padrao":"liso|listras|bolinhas|xadrez|flores","gola":"redonda|v|babado","comprimento":"curto|longo|vestido"}, "voz":{"edge","altura","velocidade"}}`. Faixas da cabeça: fatores de largura 0.4..1.3.
- **Pose**: `dict[str_osso, float_angulo_graus]` + `"quadril_y"`; ossos: `tronco, cabeca, braco_e, antebraco_e, mao_e, braco_d, antebraco_d, mao_d, perna_e, canela_e, perna_d, canela_d`.
- **Cena resolvida**: igual ao JSON, com cada `quando` já em segundos absolutos e `plano["inicio"], plano["fim"]`, `plano["palavras"]=[(t0,t1,palavra)]`.

---

### Task 1: Paleta e traço de pena 👁

**Files:**
- Create: `app/servicos/pena/__init__.py`, `app/servicos/pena/paleta.py`, `app/servicos/pena/traco.py`
- Test: `testes/test_pena_traco.py`

**Interfaces:**
- Produces:
  - `paleta.validar(cores: list[str]) -> list[str]` (ValueError fora de 4..5 ou hex inválido)
  - `paleta.tons(cor: str) -> dict[str,str]` chaves `base, sombra, luz` (sombra: mais escura e um pouco mais fria; luz: mais clara e mais quente)
  - `paleta.TINTA = "#1d1a17"`, `paleta.LINHA_FINA = "#5a4636"`
  - `traco.pena(pontos: list[tuple[float,float]], largura: float, cor: str = TINTA) -> str` — `<path>` preenchido, largura máxima no meio, ~15% nas pontas
  - `traco.forma(pontos, cor: str, contorno: float = 3.0, fechada=True, suave=True) -> str` — preenchimento chapado + contorno de pena
  - `traco.luz_diagonal(pontos, cor: str, angulo: float = 35.0) -> str` — a forma em `tons(cor)["sombra"]` com a metade iluminada em `base` recortada por uma reta no ângulo (clipPath)
  - `traco.textura(caixa: tuple[x,y,w,h], tipo: "risquinhos"|"pontos"|"fileiras", cor: str, semente: int) -> str` — marcas curtas (≤ 12 px), nunca linha mais longa que 12
  - `traco.padrao(tipo: str, cor: str, fundo: str, escala: float) -> tuple[str_id, str_defs]` — `<pattern>` para listras/bolinhas/xadrez/flores
  - `traco.svg(conteudo: str, largura: int, altura: int, viewbox=None) -> str`; `traco.raster(svg: str, largura: int) -> PIL.Image` (resvg_py.svg_to_bytes)

- [ ] **Step 1: testes que falham**

```python
def test_paleta_4_a_5():
    assert paleta.validar(["#aa3322","#ddcc88","#335577","#88aa55"])
    for ruim in (["#aa3322"]*3, ["#aa3322"]*6, ["#zz0000"]*4):
        with pytest.raises(ValueError): paleta.validar(ruim)

def test_tons_derivados():
    t = paleta.tons("#cc6644")
    assert _lum(t["sombra"]) < _lum(t["base"]) < _lum(t["luz"])

def test_pena_afina_nas_pontas():
    larg = traco._larguras(20, 10.0)            # helper interno exposto: larguras ao longo de 20 amostras
    assert larg[0] < 2.0 and larg[-1] < 2.0 and max(larg) == pytest.approx(10.0, rel=0.05)

def test_nunca_preto_puro():
    s = traco.forma([(0,0),(10,0),(10,10)], "#ffffff")
    assert "#000000" not in s.lower() and "black" not in s.lower()

def test_textura_marcas_curtas_e_deterministica():
    a = traco.textura((0,0,200,200), "risquinhos", "#333333", semente=7)
    assert a == traco.textura((0,0,200,200), "risquinhos", "#333333", semente=7)
    assert all(c <= 12.0 for c in traco._comprimentos(a))

def test_raster_tamanho():
    img = traco.raster(traco.svg(traco.forma([(0,0),(50,0),(50,50)], "#cc6644"), 100, 100), 200)
    assert img.size == (200, 200)
```

- [ ] **Step 2:** `pytest testes/test_pena_traco.py -q` → FAIL (módulo não existe)
- [ ] **Step 3:** implementar. Curvas suaves por Catmull-Rom → Bézier; a pena é o contorno de ida (normal +w/2) e volta (−w/2) com `w(s)=largura*sin(pi*s)^0.6` mínimo 15%. Linhas finas usam `LINHA_FINA` com `opacity=0.55`.
- [ ] **Step 4:** `pytest testes/test_pena_traco.py -q` → PASS
- [ ] **Step 5 👁:** script `python -m app.servicos.pena.traco amostra` grava `dados/laboratorio/_amostras/traco.png` (pena reta e curva, 3 formas com luz diagonal, 3 texturas, 4 padrões). Olhar; ajustar até a linha parecer pena e a luz ficar dura.
- [ ] **Step 6:** commit `pena: paleta e traço de pena`

### Task 2: Esqueleto, poses e mola

**Files:** Create `app/servicos/pena/esqueleto.py`; Test `testes/test_pena_esqueleto.py`

**Interfaces:**
- Consumes: `vetor.movimentos.suavizar(nome, p)`
- Produces:
  - `POSES: dict[str, Pose]` com pelo menos: `parado, fala, aponta, segura, ergue, bracos_cruzados, maos_na_cintura, bate_pe, conta_dedos, comemora, susto, encolhe, ri, bravo, anda_1, anda_2`
  - `MOLA_S = 0.28` (duração da transição)
  - `pose_no_tempo(atos: list[dict], t: float) -> Pose` — atos ordenados `{"t": seg, "pose": nome}`; transição com `suavizar("back", …)` (passa e volta); antes do 1º ato vale o 1º
  - `respirar(pose: Pose, t: float, semente: int) -> Pose` — tronco ±1,2°, quadril_y ±1,5 px, período 3,2 s com fase pela semente
  - `andar(t: float, passo_s: float = 0.5) -> Pose` (alterna anda_1/anda_2 com peso: quadril desce no contato)
  - `juntas(pose: Pose, proporcao: dict) -> dict[str, tuple[x,y,angulo]]` — posição/ângulo absoluto de cada osso (cinemática direta); `proporcao` vem de `corpo.proporcao(ficha)` (Task 4) — aqui aceitar dict com comprimentos
  - `mao(pose, proporcao, lado: "e"|"d") -> tuple[x, y, angulo]`

- [ ] **Step 1: testes**

```python
def test_mola_passa_do_alvo_e_volta():
    atos=[{"t":0,"pose":"parado"},{"t":1.0,"pose":"ergue"}]
    alvo = esqueleto.POSES["ergue"]["braco_d"]; ini = esqueleto.POSES["parado"]["braco_d"]
    meio = [esqueleto.pose_no_tempo(atos, 1.0 + k*0.01)["braco_d"] for k in range(29)]
    sinal = 1 if alvo > ini else -1
    assert max(sinal*(v-alvo) for v in meio) > 0          # passou
    assert esqueleto.pose_no_tempo(atos, 1.0+esqueleto.MOLA_S)["braco_d"] == pytest.approx(alvo)

def test_plano_curto_chega_ao_alvo():                   # Review Focus 3
    atos=[{"t":0,"pose":"parado"},{"t":0.3,"pose":"aponta"}]
    assert esqueleto.pose_no_tempo(atos, 0.6)["braco_d"] == pytest.approx(esqueleto.POSES["aponta"]["braco_d"])

def test_respira_pequeno_e_deterministico():
    p = esqueleto.POSES["parado"]
    a, b = esqueleto.respirar(p, 1.3, 5), esqueleto.respirar(p, 1.3, 5)
    assert a == b and abs(a["tronco"]-p["tronco"]) <= 1.2

def test_mao_segue_o_braco():
    prop = {"tronco":100,"braco":60,"antebraco":55,"mao":15,"perna":80,"canela":75,"ombro":30,"quadril":20}
    m1 = esqueleto.mao(esqueleto.POSES["parado"], prop, "d")
    m2 = esqueleto.mao(esqueleto.POSES["ergue"], prop, "d")
    assert m2[1] < m1[1] - 50                               # mão sobe
```

- [ ] **Step 2:** rodar → FAIL
- [ ] **Step 3:** implementar (cinemática direta 2D; y cresce para baixo; origem no quadril)
- [ ] **Step 4:** rodar → PASS
- [ ] **Step 5:** commit `pena: esqueleto, poses com mola e respiração`

### Task 3: Cabeça de caricatura, expressões e boca 👁

**Files:** Create `app/servicos/pena/cabeca.py`; Test `testes/test_pena_cabeca.py`

**Interfaces:**
- Consumes: `traco.*`, `paleta.tons`
- Produces:
  - `EXPRESSOES = ("neutro","fala","alegria","raiva","choque","tristeza","medo","convencido")`
  - `BOCAS = ("fechada","a","e","o","u","m","f","sorriso","grito","careta")` — formas de visema mapeadas de `vetor.fala` em `boca_do_visema(v: str) -> str`
  - `validar_ficha(f: dict) -> dict` — preenche padrões, ValueError com o campo inválido (faixas fora de 0.4..1.3, expressão/cabelo/nariz desconhecidos, cor não-hex)
  - `svg(ficha, expressao: str, boca: str | None, piscando: bool, olhar: tuple[float,float]=(0,0)) -> str` — grupo `<g>` centrado na base do pescoço (0,0), altura da cabeça = `ficha["cabeca"]["altura"]*120`
  - `caixa_rosto(ficha) -> tuple[x,y,w,h]` relativa ao pescoço (usada pela legenda e conferências)
- Decisões de desenho: contorno da cabeça por 4 faixas (crânio, bochecha, mandíbula, queixo) interpoladas em curva suave; rugas = nº de marcas finas por idade (0,1,3,5); `sexo:"f"` não basta — cílios só com `cilios:true` (3 traços por olho, curvos para fora); `batom` pinta o lábio superior/inferior e aumenta a boca em 10%; sobrancelha feminina padrão mais fina (grossura × 0,6) quando `sexo:"f"` e grossura não informada.

- [ ] **Step 1: testes**

```python
REI = {...ficha masculina...}; RAINHA = {...ficha com "sexo":"f","cilios":True,"batom":"#b8324a"...}

def test_ficha_invalida_diz_o_campo():
    with pytest.raises(ValueError, match="bochecha"):
        cabeca.validar_ficha({**RAINHA, "cabeca": {**RAINHA["cabeca"], "bochecha": 2.0}})

def test_todas_expressoes_rasterizam():
    f = cabeca.validar_ficha(RAINHA)
    for e in cabeca.EXPRESSOES:
        img = traco.raster(traco.svg(cabeca.svg(f, e, None, False), 300, 300, (-150,-250,300,300)), 150)
        assert img.getbbox()

def test_cilios_e_batom_aparecem():
    s = cabeca.svg(cabeca.validar_ficha(RAINHA), "neutro", None, False)
    assert 'data-parte="cilios"' in s and "#b8324a" in s
    assert 'data-parte="cilios"' not in cabeca.svg(cabeca.validar_ficha(REI), "neutro", None, False)

def test_mesma_ficha_mesmo_svg():
    f = cabeca.validar_ficha(REI)
    assert cabeca.svg(f, "raiva", "a", False) == cabeca.svg(f, "raiva", "a", False)

def test_todo_visema_tem_boca():
    for v in ("A","E","I","O","U","M","F","L","S","X","repouso"):
        assert cabeca.boca_do_visema(v) in cabeca.BOCAS
```
(Antes de escrever o último teste, ler `vetor/fala.py` para a lista real de formas de visema e usá-la.)

- [ ] **Step 2:** rodar → FAIL
- [ ] **Step 3:** implementar
- [ ] **Step 4:** rodar → PASS
- [ ] **Step 5 👁:** amostra `cabecas.png`: rei, rainha, criança, idoso × 8 expressões. Conferir: rainha parece mulher; nenhuma lembra a figura da skill; expressões legíveis a 150 px.
- [ ] **Step 6:** commit `pena: cabeça de caricatura por faixas e expressões`

### Task 4: Corpo, roupa, objetos na mão e personagem inteiro 👁

**Files:** Create `corpo.py`, `objetos.py`, `personagem.py`; Test `testes/test_pena_personagem.py`

**Interfaces:**
- Consumes: Tasks 1–3
- Produces:
  - `corpo.proporcao(ficha) -> dict` (chaves da Task 2) — grande: tronco largo; magro: membros +10%; baixo: pernas −30%; médio
  - `corpo.svg(ficha, juntas) -> str` — membros como formas de pena com luz diagonal; roupa com `traco.padrao`; vestido cobre até o joelho
  - `objetos.CATALOGO: dict[str, Callable[[str_cor], str]]` com pelo menos `galinha, ovo, coroa, saco, carta, xicara, vassoura, livro, peca_engrenagem, asa, pena, lupa`; cada objeto tem `pega: (x,y)` (ponto que vai na mão) em `objetos.PEGA[nome]`
  - `objetos.na_mao(nome, mao: tuple[x,y,ang], ajuste: tuple[dx,dy,dang]=(0,0,0)) -> str` — `<g transform>` que coloca `PEGA[nome]` exatamente na mão e gira com ela
  - `personagem.svg(ficha, pose: Pose, expressao, boca, piscando, virado: "dir"|"esq", objeto: str|None=None, lado_objeto="d") -> str` — base dos pés em (0,0); `virado="esq"` espelha tudo menos texto
  - `personagem.caixa_rosto(ficha, pose, virado) -> tuple` (absoluta em relação aos pés)

- [ ] **Step 1: testes**

```python
def test_objeto_preso_na_mao_em_toda_pose():
    f = cabeca.validar_ficha(RAINHA); prop = corpo.proporcao(f)
    for nome_pose in ("parado","segura","ergue","comemora"):
        pose = esqueleto.POSES[nome_pose]; mx, my, _ = esqueleto.mao(pose, prop, "d")
        g = objetos.na_mao("galinha", (mx, my, 0))
        px, py = objetos._ponto_de_pega_transformado(g)
        assert (px, py) == pytest.approx((mx, my), abs=0.5)

def test_vestido_cobre_ate_o_joelho():
    f = cabeca.validar_ficha({**RAINHA, "roupa": {**RAINHA["roupa"], "comprimento": "vestido"}})
    assert 'data-parte="vestido"' in personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "dir")

def test_virado_espelha():
    f = cabeca.validar_ficha(REI)
    assert "scale(-1" in personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "esq")

def test_caixa_do_rosto_acima_do_tronco():
    f = cabeca.validar_ficha(REI)
    x, y, w, h = personagem.caixa_rosto(f, esqueleto.POSES["parado"], "dir")
    assert y + h < -corpo.proporcao(f)["perna"]
```

- [ ] **Step 2:** rodar → FAIL
- [ ] **Step 3:** implementar
- [ ] **Step 4:** rodar → PASS
- [ ] **Step 5 👁:** amostra `elenco.png`: 4 corpos × 3 poses, rainha segurando a galinha em `segura` e `ergue`. Conferir: objeto colado na mão; roupa com padrão; luz do mesmo lado em todos.
- [ ] **Step 6:** commit `pena: corpo, roupa e objeto preso na mão`

### Task 5: Cenários em camadas e vida 👁

**Files:** Create `cenario.py`; Test `testes/test_pena_cenario.py`

**Interfaces:**
- Produces:
  - `CENARIOS: dict[str, dict]` — receitas de camadas, pelo menos `sala_trono, cozinha, quintal, rua_vila, campo_noite, oficina, laboratorio_branco`
  - `LUZES = ("dia","noite","interior")`
  - `camadas(nome: str, luz: str, paleta: list[str], semente: int) -> dict[str, str]` com chaves `ceu, fundo, meio, frente` (SVG de cada uma, viewBox 0 0 1080 1920; chão a y=1500)
  - `vida(nome: str, luz: str, t: float, semente: int) -> str` — elementos animados por receita: `poeira` (interior com facho), `passaros` (dia, exterior), `estrelas` (noite, piscando), `fumaca`, `folhas`, `chuva`
  - Peças (funções internas, reutilizáveis): parede, piso de tábuas, janela com facho, porta, casa, colina, árvore, cerca, sol, lua, nuvem, estrela, cofre, mesa, trono, bancada
- Luz: `noite` escurece e esfria a paleta (mistura 35% com `#22304a`); `interior` acrescenta um facho trapezoidal quente semitransparente a partir da janela.

- [ ] **Step 1: testes**

```python
def test_toda_receita_tem_4_camadas_e_rasteriza(): ...  # cada CENARIOS × cada luz: 4 chaves, raster não vazio
def test_vida_muda_com_t_e_e_deterministica():
    assert cenario.vida("campo_noite","noite",1.0,3) == cenario.vida("campo_noite","noite",1.0,3)
    assert cenario.vida("campo_noite","noite",1.0,3) != cenario.vida("campo_noite","noite",1.4,3)
def test_cenario_desconhecido_erro():
    with pytest.raises(ValueError, match="cenário"): cenario.camadas("lua_de_marte","dia",PAL,1)
def test_noite_mais_escura_que_dia(): ...  # luminância média do raster de "noite" < "dia"
```

- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5 👁:** amostra `cenarios.png` (cada cenário em dia/noite/interior quando fizer sentido). Conferir profundidade (frente/fundo) e que o fundo não compete com os atores (fundo mais claro e menos contraste).
- [ ] **Step 6:** commit `pena: cenários em camadas com vida`

### Task 6: Câmera

**Files:** Create `camera.py`; Test `testes/test_pena_camera.py`

**Interfaces:**
- Produces:
  - `ENQUADRAMENTOS = {"aberto":{"zoom":1.0,"desfoque":0}, "medio":{"zoom":1.45,"desfoque":2}, "close":{"zoom":2.3,"desfoque":5}, "reacao":{"zoom":2.0,"desfoque":4}, "objeto":{"zoom":2.6,"desfoque":6}}`
  - `EMPURRAO_POR_S = 0.012` (zoom extra por segundo; nunca parado)
  - `SOCO = {"zoom":0.12, "dur":0.22}`
  - `TRANSICAO_S = 0.18` (borrão direcional no corte)
  - `estado(plano: dict, t: float, foco: tuple[x,y]) -> dict` com `zoom, cx, cy, desfoque_fundo, borrao` — `t` absoluto; soco em `plano["camera"]["soco_t"]` (já resolvido); borrão > 0 só em `[fim-TRANSICAO_S/2, fim]` e `[inicio, inicio+TRANSICAO_S/2]`
  - `enquadrar(estado, largura, altura) -> tuple[vx, vy, vw, vh]` — viewBox para o SVG, centrado no foco e limitado à cena (sem mostrar fora do 1080×1920)

- [ ] **Step 1: testes**

```python
def test_camera_nunca_para():  z1 < z2 em t e t+0.5 dentro do plano
def test_soco_aumenta_e_volta():  zoom em soco_t+0.1 > zoom em soco_t-0.05; em soco_t+0.4 volta à curva do empurrão
def test_borrao_so_nas_bordas_do_plano(): ...
def test_viewbox_nunca_sai_da_cena():  para foco em (10, 1900) com close: vx>=0, vy>=0, vx+vw<=1080, vy+vh<=1920
```
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5:** commit `pena: câmera por plano`

### Task 7: Tempos das palavras (Edge) e voz das falas

**Files:** Create `tempos.py`; Test `testes/test_pena_tempos.py`

**Interfaces:**
- Consumes: `voz.voz_edge_do_perfil`, `voz.tom_edge_hz`, `elenco_audio.PerfilVoz`, `vetor.fala.visemas`
- Produces:
  - `async falar_com_tempos(texto: str, perfil: PerfilVoz, destino: Path) -> list[tuple[float,float,str]]` — Edge com `edge_tts.Communicate(..., boundary="WordBoundary")` quando o parâmetro existir (edge-tts ≥ 7; senão o padrão já manda WordBoundary); lê `stream()`: chunks `audio` vão para o arquivo; `WordBoundary` → `(offset/1e7, (offset+duration)/1e7, text)`; salva também `destino.with_suffix(".tempos.json")`
  - `estimar(texto: str, duracao: float) -> list[tuple[float,float,str]]` — sem marcas: distribui pela soma de visemas de cada palavra (`vetor.fala.visemas`)
  - `perfil_da_ficha(ficha) -> PerfilVoz`

- [ ] **Step 1: testes** (o Edge é trocado por um falso que devolve chunks; nada de rede)

```python
def test_marcas_viram_segundos(monkeypatch, tmp_path):
    falso = _ComunicaFalso([{"type":"audio","data":b"ID3x"},
                            {"type":"WordBoundary","offset":5_000_000,"duration":3_000_000,"text":"Majestade"}])
    monkeypatch.setattr(tempos, "_comunicar", lambda *a, **k: falso)
    marcas = asyncio.run(tempos.falar_com_tempos("Majestade", PERFIL, tmp_path/"f.mp3"))
    assert marcas == [(0.5, 0.8, "Majestade")] and (tmp_path/"f.mp3").read_bytes() == b"ID3x"

def test_estimar_cobre_a_duracao_em_ordem():
    m = tempos.estimar("a galinha botou ouro", 2.0)
    assert [p for *_, p in m] == ["a","galinha","botou","ouro"]
    assert m[0][0] == 0 and m[-1][1] == pytest.approx(2.0) and all(a[1] <= b[0] + 1e-9 for a, b in zip(m, m[1:]))
```
- [ ] **Step 2–4:** FAIL → implementar (`_comunicar` é o ponto de troca nos testes) → PASS
- [ ] **Step 5:** commit `pena: voz com tempo de cada palavra`

### Task 8: Cena — validação, `@palavra` e linha do tempo

**Files:** Create `cena.py`; Test `testes/test_pena_cena.py`

**Interfaces:**
- Consumes: `cabeca.validar_ficha`, `paleta.validar`, `cenario.CENARIOS/LUZES`, `camera.ENQUADRAMENTOS`, `esqueleto.POSES`, `cabeca.EXPRESSOES`, `objetos.CATALOGO`, `sonoplastia.SONS` (esta tarefa cria `sonoplastia.py` só com a constante `SONS` da Task 9; a Task 9 completa o módulo)
- Produces:
  - `validar(cena: dict) -> dict` — erros juntos numa `ErroCena(ValueError)` com `.erros: list[str]`, cada um com "plano N:" e o campo
  - `resolver(cena: dict, marcas_por_plano: list[list[tuple]], duracoes: list[float], folga_s: float = 0.25) -> dict` — devolve a cena resolvida (formato no Mapa); `quando` aceita fração 0..1 do plano, `"@palavra"`, `"@palavra#2"` (2ª ocorrência), `"@palavra+0.2"` (deslocamento); comparação sem acento e sem pontuação, minúscula; plano começa no fim do anterior + `folga_s`
  - `duracao_total(cena_resolvida) -> float`
- Formato do JSON de cena:
```json
{"titulo":"...", "semente":1, "paleta":["#..."], "elenco":[Ficha...],
 "planos":[{"fala":{"quem":"rainha","texto":"Que galinha é essa?"},
            "cenario":"sala_trono","luz":"interior","enquadramento":"medio","foco":"rainha",
            "atores":[{"id":"rainha","x":0.35,"escala":1.0,"virado":"dir","andar":null,
                       "atos":[{"quando":0,"pose":"maos_na_cintura","expressao":"convencido"},
                               {"quando":"@galinha","pose":"aponta","expressao":"choque","som":"hmpf"}]}],
            "objetos":[{"tipo":"galinha","na_mao":"mordomo","lado":"d","entra":0}],
            "camera":{"soco":"@galinha"}}]}
```
`quem: "narrador"` usa `cena["narrador"]` (ficha só de voz).

- [ ] **Step 1: testes**

```python
def test_palavra_resolve_para_o_inicio_dela(): ...      # "@galinha" → t0 absoluto da marca
def test_palavra_repetida_usa_ocorrencia():  "@ovo#2"
def test_deslocamento(): "@ovo+0.2"
def test_palavra_inexistente_erro_claro():               # Review Focus 2
    with pytest.raises(cena.ErroCena) as e: cena.resolver(...)
    assert "plano 1" in e.value.erros[0] and "@dragao" in e.value.erros[0]
def test_sem_marcas_usa_estimativa():                    # Review Focus 1
    r = cena.resolver(CENA, [None], [2.0]); assert r["planos"][0]["palavras"]
def test_validar_junta_todos_os_erros():  pose, expressão, cenário e cor ruins → 4 erros
def test_ator_sem_ficha_erro(): ...
def test_acento_e_pontuacao_ignorados():  "@majestade" casa com "Majestade!"
```
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5:** commit `pena: cena com validação e @palavra`

### Task 9: Sonoplastia pela voz da personagem e mixagem

**Files:** Create/extend `sonoplastia.py`; Test `testes/test_pena_sonoplastia.py`

**Interfaces:**
- Consumes: `tempos.falar_com_tempos` (para gerar a interjeição na voz da ficha), `som_sintetico` (efeitos não-voz), `montagem.normalizar_audio`, `elenco_audio.ajustar_por_emocao`
- Produces:
  - `SONS = {"risada": ("Ha ha ha ha!", "alegria"), "resmungo": ("Argh!", "raiva"), "grito": ("Aaah!", "medo"), "suspiro": ("Aaai...", "tristeza"), "hmpf": ("Hmpf!", "raiva"), "ufa": ("Ufa!", "alegria"), "ai": ("Ai!", "choque")}` (texto, emoção para entonação)
  - `EFEITOS = {"baque": som_sintetico.tombo, "chicote": ..., "plim": som_sintetico.plim, "pancada": ..., "puf": ...}`
  - `INTERVALO_AUTO_S = 4.0`; `GANHO_DB = -6.0`
  - `AUTO = {"raiva": "resmungo", "alegria": "risada"}`
  - `eventos(cena_resolvida) -> list[dict]` — `{"t","quem","som","auto":bool}`; pedidos explícitos sempre entram; automáticos só para atos com expressão em `AUTO` que não pediram som, e só se o último som (de qualquer personagem) foi há ≥ 4,0 s; nunca em cima de uma fala da mesma personagem (só entre falas ou se outra personagem fala)
  - `async gerar(eventos, elenco, pasta) -> list[dict]` (cada evento ganha `arquivo`; cache por `(voz, som)` em `pasta/sons/`)
  - `mixar(falas: list[tuple[float, Path]], sons: list[tuple[float, Path]], efeitos: list[tuple[float, str]], duracao: float, destino: Path) -> Path` — soma em numpy a 44,1 kHz, sons a −6 dB, depois `normalizar_audio(..., -14.0)`

- [ ] **Step 1: testes**

```python
def test_auto_respeita_intervalo_global():               # Review Focus 5
    ev = sonoplastia.eventos(_cena_com_atos([("rainha",1.0,"alegria"),("mordomo",2.0,"alegria"),("rainha",5.5,"raiva")]))
    assert [(e["t"], e["som"]) for e in ev if e["auto"]] == [(1.0,"risada"), (5.5,"resmungo")]

def test_pedido_explicito_sempre_entra():  dois "som" a 0,5 s de distância → os dois
def test_som_usa_a_voz_da_personagem(monkeypatch, tmp_path):
    vistas = []; monkeypatch.setattr(sonoplastia.tempos, "falar_com_tempos", _grava(vistas))
    asyncio.run(sonoplastia.gerar([{"t":1,"quem":"rainha","som":"risada","auto":False}], ELENCO, tmp_path))
    assert vistas[0].texto == "Ha ha ha ha!" and vistas[0].voz == ELENCO["rainha"]["voz"]["edge"]
def test_mix_som_abaixo_da_fala(tmp_path):  rms do trecho só-som ≈ rms do trecho só-fala − 6 dB (±1) antes da normalização (testar `_somar` interno)
```
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5:** commit `pena: sonoplastia pela voz da personagem`

### Task 10: Legenda e montagem do quadro 👁

**Files:** Create `legenda.py`, `quadro.py`; Test `testes/test_pena_quadro.py`

**Interfaces:**
- Consumes: Tasks 1–8; `montagem._fonte`, `montagem._texto_contornado`
- Produces:
  - `legenda.grupos(palavras: list[tuple], max_palavras=3, max_s=1.1) -> list[tuple[t0,t1,str]]`
  - `legenda.posicao(altura: int, caixa_texto_h: int, rostos: list[tuple[x,y,w,h]]) -> int` — devolve o y do topo do texto. Centro em `0.80*altura`; se a faixa cruza um rosto, sobe até o fundo do texto ficar acima do topo desse rosto (repetir enquanto cruzar outro); nunca com o topo acima de `0.55*altura` (se não couber, fica em 0.55); nunca desce do centro a 80%
  - `legenda.desenhar(img, texto, y)` — amarelo `#ffd84a`, contorno `TINTA` 6 px a 1080
  - `quadro.svg_do_quadro(cena_r, t) -> tuple[str_svg_fundo, str_svg_atores, str_svg_frente, dict_info]` — `info` traz `rostos` (caixas em px do quadro final), `foco`, `camera`
  - `quadro.quadro(cena_r, t, largura: int) -> PIL.Image` — raster das 3 partes, desfoque do fundo pela câmera, frente desfocada (raio 6 a 1080), borrão de transição, grão (ruído determinístico por quadro, amplitude 6/255), vinheta (escurece 18% nos cantos), legenda
  - `quadro.ator_no_tempo(cena_r, ator, t) -> dict` (pose, expressão, boca, piscando, objeto) — boca: se a fala do plano é dessa personagem, `boca_do_visema` pelos visemas alinhados às marcas; piscar a cada 2,5–4,5 s por semente, 0,12 s fechado

- [ ] **Step 1: testes**

```python
def test_legenda_a_80_sem_rosto():
    y = legenda.posicao(1920, 100, []); assert y + 50 == pytest.approx(0.80*1920, abs=2)
def test_legenda_sobe_quando_rosto_no_caminho():
    y = legenda.posicao(1920, 100, [(400,1480,300,200)]); assert y + 100 <= 1480
def test_legenda_nunca_acima_de_55():                    # Review Focus 4
    y = legenda.posicao(1920, 100, [(0,700,1080,1200)]); assert y >= 0.55*1920 - 1
def test_grupos_de_ate_3_palavras(): ...
def test_quadro_deterministico_e_tamanho():
    a = quadro.quadro(CENA_R, 1.23, 360); b = quadro.quadro(CENA_R, 1.23, 360)
    assert a.size == (360, 640) and a.tobytes() == b.tobytes()
def test_boca_mexe_so_de_quem_fala(): ...
```
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5 👁:** amostra `quadros.png`: 6 quadros da cena de comédia (aberto, médio, close, reação, objeto, transição). Conferir legenda, desfoque, grão, vinheta.
- [ ] **Step 6:** commit `pena: quadro final com legenda a 80%`

### Task 11: Conferências do motor

**Files:** Create `conferir.py`; Test `testes/test_pena_conferir.py`

**Interfaces:**
- Consumes: `quadro.svg_do_quadro` (info de rostos/objetos), cena resolvida
- Produces: `avisos(cena_r, palavras_por_s: float | None = None) -> list[dict]` com `{"codigo","plano","texto"}`; códigos:
  - `ROSTO_CORTADO` / `OBJETO_CORTADO` — caixa a menos de 2% da borda no meio do plano
  - `ENQUADRAMENTO_REPETIDO` — mesmo `enquadramento` e mesmo `foco` em planos seguidos
  - `PLANO_PARADO` — plano > 1,2 s em que nenhum ator muda de pose
  - `IMAGEM_PARADA` — intervalo > 2,5 s sem corte nem troca de pose
  - `POUCA_REACAO` — < 1/4 dos planos com um segundo personagem reagindo (ator que não fala com ato no plano)
  - `VOZ_RAPIDA` / `VOZ_LENTA` — fora de 2,4..3,6 palavras/s

- [ ] **Step 1:** um teste por código, cada um com uma cena mínima que dispara só aquele aviso, e `test_cena_exemplo_sem_avisos` (pendente até a Task 13: marcar `skip` só se o arquivo não existir)
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5:** commit `pena: conferências antes do render`

### Task 12: Render — ficha, folha, teste, prévia e final

**Files:** Create `render.py`; Test `testes/test_pena_render.py`

**Interfaces:**
- Consumes: tudo acima; `montagem.montar_video(quadros, audio, destino, fps)`
- Produces:
  - `ETAPAS = ("ficha","folha","teste","previa","final")`
  - `async preparar(cena: dict, pasta: Path) -> dict` — valida, gera voz de cada fala (`tempos.falar_com_tempos`), resolve, gera sonoplastia, mixa; grava `pasta/cena_resolvida.json`, `pasta/audio.wav`; cache: falas já geradas com o mesmo texto+voz não são refeitas; cada fala passa por `conferencia_fala.conferir(wav, texto)` quando `conferencia_fala.disponivel()`, e palavra faltando vira aviso `FALA_COMEU_PALAVRA` (plano, palavras) — teste `test_fala_que_comeu_palavra_vira_aviso` com `conferir` trocado por um falso
  - `ficha(cena_r, destino) -> Path` — elenco nas 8 expressões + cenários usados + paleta com nomes
  - `folha(cena_r, destino) -> Path` — um quadro por plano (no meio do plano), numerado, com avisos em vermelho embaixo
  - `video(cena_r, audio, destino, largura, de_s=0.0, ate_s=None, fps=30, processos=None) -> Path` — quadros em paralelo (`ProcessPoolExecutor`, `max_workers=min(4, cpu)`), em blocos de 60 para não segurar memória, na ordem
  - `async rodar(cena: dict, pasta: Path, etapa: str, progresso: Callable[[float,str],None] | None = None) -> dict` — `teste` = 10 s a 720 a partir de 0; `previa` = tudo a 720; `final` = 1080; devolve `{"arquivos": {...}, "avisos": [...]}`

- [ ] **Step 1: testes** (voz trocada por falsa que grava 1 s de silêncio e marcas estimadas)

```python
def test_mesma_cena_mesmo_video(tmp_path):  dois `rodar(..., "teste")` com 2 s de cena → sha256 dos quadros 0, 15, 30 iguais (comparar PNG dos quadros, não o mp4)
def test_teste_tem_10s_ou_a_cena(tmp_path): duração do mp4 (ffprobe via montagem.descricao_video) == min(10, total) ± 0.1
def test_ficha_e_folha_existem(tmp_path): ...
def test_final_1080x1920_30fps(tmp_path):  cena de 1 s → descricao_video: 1080x1920, 30 fps
def test_paralelo_limita_processos(monkeypatch): ProcessPoolExecutor chamado com max_workers <= 4
```
- [ ] **Step 2–4:** FAIL → implementar → PASS
- [ ] **Step 5:** commit `pena: render de ficha, folha e vídeo`

### Task 13: Cenas de exemplo e Laboratório (servidor) 👁

**Files:** Create `exemplos/comedia_coroa.json`, `exemplos/criando_aguia.json`, `laboratorio.py`; Modify `app/main.py`, `docs/openapi-agente.json`; Test `testes/test_pena_laboratorio.py`

**Interfaces:**
- Consumes: `render.rodar`, `fila.novo/enfileirar`
- Produces:
  - `laboratorio.exemplos() -> list[{"id","titulo","planos","segundos_estimados"}]`
  - `laboratorio.pedir(cena: dict | None, exemplo: str | None, etapa: str) -> Trabalho` — exatamente um de `cena`/`exemplo`; valida antes de enfileirar (400 com `ErroCena.erros`); tipo de trabalho `"laboratorio"` (entra em `fila.TIPOS_PESADOS`); pasta `config.DADOS / "laboratorio" / f"{id}"` com `id` = 12 primeiros hex do sha256 da cena; um mesmo id+etapa já na fila devolve o existente
  - `laboratorio.resultado(lid) -> {"id","arquivos":{"ficha","folha","teste",...},"avisos"}` (404 se não existe)
  - Rotas: `GET /api/laboratorio/exemplos`, `POST /api/laboratorio/render` body `{"cena"?: dict, "exemplo"?: str, "etapa": "ficha"|"folha"|"teste"|"previa"}`, `GET /api/laboratorio/{lid}`, `GET /api/laboratorio/{lid}/arquivo/{nome}` (FileResponse; nome só dos permitidos)
- Cenas (nossas, escritas do zero):
  - `comedia_coroa`: ~25 s, 3 personagens (uma rainha baixinha e vaidosa com cílios e batom; um cozinheiro grande e atrapalhado; uma menina esperta), cenários `cozinha` → `sala_trono`; a coroa cai na sopa; pelo menos 1 `risada` e 1 `resmungo`; objeto na mão (concha, coroa).
  - `criando_aguia`: ~20 s, narrador + uma cientista em `laboratorio_branco`; peças entram uma a uma (`pena`, `asa`, `lupa` para "enxergar longe"…) até "Incrível… criamos uma ÁGUIA!" (desenho da águia como objeto `aguia` — acrescentar ao catálogo).

- [ ] **Step 1: testes**

```python
def test_exemplos_validos():  cena.validar em cada exemplo sem erro
def test_exemplos_sem_avisos(monkeypatch): conferir.avisos(resolvida com marcas estimadas) == []
def test_comedia_tem_risada_e_resmungo(): sons pedidos/automáticos incluem os dois
def test_pedir_valida_antes_da_fila(): cena ruim → ErroEstudio 400 com a lista de erros; fila intacta
def test_mesmo_pedido_nao_duplica(): ...
def test_rotas(): exemplos 200; render 200 com id; arquivo fora da lista 404; etapa "final" 400 (Laboratório não faz final)
def test_cena_e_exemplo_juntos_400(): ...
```
- [ ] **Step 2–4:** FAIL → implementar → PASS; `exportar_openapi.py`
- [ ] **Step 5 👁:** rodar local `render.rodar(exemplo, …, "teste")` das duas cenas (voz Edge real), olhar ficha, folha e 3 quadros do teste; corrigir o que estiver feio antes do commit
- [ ] **Step 6:** suíte inteira verde; commit `pena: laboratório no servidor com 2 cenas de exemplo`

### Task 14: Página Laboratório no painel

**Files:** Modify `app/estatico/app.js`, `app/estatico/estilo.css`; Test `testes/test_painel_v2.py`

**Interfaces:**
- Consumes: rotas da Task 13
- Produces: rota `laboratorio` no grupo Sistema de `MENU_V2` (`['laboratorio', 'Laboratório', 'varinha']`), em todos os modelos; tela `telaLaboratorio()`: lista de exemplos (cartões), caixa "colar JSON de cena", botões Ficha / Folha / Teste 10 s / Prévia; enquanto roda, mostra o progresso pelo `/api/trabalhos/{id}`; ao terminar mostra a ficha e a folha como imagens e o teste num `<video controls>`; avisos e erros de validação em lista. ACOES: `lab-render`, `lab-colar`. Não entra em `telaEmConstrucao`.

- [ ] **Step 1:** teste em `test_painel_v2.py`: o app.js contém `'laboratorio'` no grupo Sistema e `telaLaboratorio`; `GET /` serve o app (padrão dos testes existentes)
- [ ] **Step 2–4:** FAIL → implementar → PASS; checagem `node --check` (docker) do app.js
- [ ] **Step 5:** commit `painel: página Laboratório`

### Task 15: Verificação no servidor

- [ ] **Step 1:** revisão final do branch (executing-plans), correções com teste
- [ ] **Step 2:** PR; **pedir ao Julio para fazer o merge** (merge = deploy; conferir `/api/trabalhos` ativos = 0 antes)
- [ ] **Step 3:** depois do deploy, pelo Laboratório no servidor: as 2 cenas geram ficha, folha e teste de 10 s sem avisos; baixar a folha e um quadro do teste, olhar e mostrar ao Julio junto do link do vídeo de teste
- [ ] **Step 4:** conferir que o E se fosse? segue produzindo (Monitor sem erro; suíte verde no container)
