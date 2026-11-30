"""Arte do canal vetorizada por partes — passo 1: a cabeça.

Usa um boneco sintético no estilo do canal (cabeça redonda com contorno preto,
pescoço, camiseta, calça) para conferir: separar a cabeça sem roupa nem pescoço,
vetorizar sem fundo, descartar desenho com mão fora do rosto, não usar/usar sem
apagar, aparecer no Banco de imagens e as rotas do painel.
"""
from __future__ import annotations

import json
import re

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app import config
from app.servicos import banco_imagens
from app.servicos.vetor import arte

PELE, CAMISA, CALCA, PRETO = (236, 184, 127), (250, 208, 60), (60, 110, 180), (0, 0, 0)


def boneco(mao_fora: bool = False, boca: str = "fechada") -> Image.Image:
    im = Image.new("RGBA", (1024, 1024), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((430, 760, 600, 980), fill=CALCA, outline=PRETO, width=9)          # calça
    d.rounded_rectangle((380, 470, 650, 770), 30, fill=CAMISA, outline=PRETO, width=9)   # camiseta
    d.ellipse((470, 440, 560, 520), fill=PELE, outline=PRETO, width=9)             # pescoço (dentro da gola)
    d.ellipse((365, 150, 665, 470), fill=PELE, outline=PRETO, width=9)             # cabeça
    for x in (450, 550):
        d.ellipse((x - 35, 250, x + 35, 320), fill=(255, 255, 255), outline=PRETO, width=8)
        d.ellipse((x - 10, 275, x + 10, 295), fill=PRETO)
    if boca == "aberta":
        d.ellipse((480, 370, 545, 420), fill=(90, 20, 20), outline=PRETO, width=8)
    else:
        d.arc((470, 360, 555, 410), 20, 160, fill=PRETO, width=8)
    if mao_fora:                                                                    # mão saindo da cara
        d.ellipse((600, 320, 760, 460), fill=PELE, outline=PRETO, width=9)
    return im


@pytest.fixture
def personagem():
    pasta = config.PERSONAGENS / "teste"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco().save(pasta / "neutro-A.png")
    boneco(boca="aberta").save(pasta / "falando-A.png")
    boneco(mao_fora=True).save(pasta / "panico-A.png")
    boneco().save(pasta / "referencia.png")
    return "teste"


def test_analisar_acha_roupa_gola_e_pele():
    info = arte.analisar(np.array(boneco()))
    assert info is not None
    assert sum(abs(a - b) for a, b in zip(info["roupa"], CAMISA)) < 40
    assert sum(abs(a - b) for a, b in zip(info["pele"], PELE)) < 40
    assert 462 <= info["gola"] <= 485


def test_mascara_e_so_a_cabeca():
    im = np.array(boneco())
    m = arte.mascara_cabeca(im, arte.analisar(im))
    assert m[300, 512] and m[200, 512]               # rosto
    assert m[468, 512] or m[466, 512]                # contorno do queixo fica com a cabeça
    assert not m[600, 512]                           # camiseta
    assert not m[500, 515]                           # pescoço (pele dentro da gola)
    assert not m[900, 500]                           # calça


def test_vetorizar_cabecas(personagem):
    man = arte.vetorizar_cabecas(personagem)
    assert set(man["itens"]) == {"neutro-A", "falando-A"}
    assert "panico-A" in man["descartados"]          # mão fora do rosto
    assert man["expressoes"] == {"neutro": "neutro-A", "falando": "falando-A"}
    assert "referencia" not in man["itens"] and "referencia" not in man["descartados"]
    svg = (arte.pasta_arte(personagem) / "cabecas" / "neutro-A.svg").read_text("utf-8")
    cores = {c.lower() for c in re.findall(r'fill="#([0-9A-Fa-f]{6})"', svg)}
    assert cores and not any(c.startswith("ff00ff") for c in cores)    # sem fundo magenta
    # a peça encaixa na arte: caixa em volta da cabeça
    it = man["itens"]["neutro-A"]
    assert 340 <= it["x"] <= 370 and 125 <= it["y"] <= 155 and it["y"] + it["h"] < 500


def test_nao_usar_e_usar_sem_apagar(personagem):
    arte.vetorizar_cabecas(personagem)
    pasta = arte.pasta_arte(personagem) / "cabecas"
    man = arte.nao_usar(personagem, "falando-A")
    assert "falando-A" not in man["itens"] and "falando" not in man["expressoes"]
    assert (pasta / "nao-usadas" / "falando-A.svg").exists() and not (pasta / "falando-A.svg").exists()
    # uma nova rodada respeita a escolha do Julio
    man = arte.vetorizar_cabecas(personagem)
    assert "falando-A" not in man["itens"] and "falando-A" in man["nao_usadas"]
    man = arte.usar(personagem, "falando-A")
    assert man["expressoes"]["falando"] == "falando-A" and (pasta / "falando-A.svg").exists()


def test_nomes_invalidos():
    with pytest.raises(ValueError):
        arte.nao_usar("../segredos", "x")
    with pytest.raises(ValueError):
        arte.nao_usar("teste", "../../x")


def test_aparece_no_banco_de_imagens(personagem):
    arte.vetorizar_cabecas(personagem)
    r = banco_imagens.consultar(tipo="vetor", categoria="cabeça vetorial")
    nomes = {i["nome"] for i in r["itens"]}
    assert nomes == {"neutro-A", "falando-A"}
    i = next(i for i in r["itens"] if i["nome"] == "neutro-A")
    assert i["origem"] == "vetorizado" and i["peca"] == "cabeca" and i["expressao"] == "neutro"
    assert i["url"].endswith("/vetores/arte/teste/cabecas/neutro-A.svg")


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def test_rotas_do_painel(personagem, cliente):
    lista = cliente.get("/api/vetor/arte").json()["personagens"]
    assert any(p["slug"] == "teste" and p["cabecas"] == 0 for p in lista)
    r = cliente.post("/api/vetor/arte/teste/cabecas")
    assert r.status_code == 200 and r.json()["cabecas"] == 2
    assert cliente.get("/api/vetor/arte/teste/cabecas").json()["expressoes"]["neutro"] == "neutro-A"
    assert cliente.post("/api/vetor/arte/teste/cabecas/falando-A/nao-usar").status_code == 200
    assert cliente.post("/api/vetor/arte/teste/cabecas/falando-A/usar").status_code == 200
    assert cliente.post("/api/vetor/arte/teste/cabecas/falando-A/apagar").status_code == 404
    assert cliente.post("/api/vetor/arte/nao-existe/cabecas").status_code == 404
    assert cliente.get("/api/vetor/arte/NAO_VALE/cabecas").status_code == 404


def boneco_com_bracos() -> Image.Image:
    """Camiseta com manga curta e braço de pele dos dois lados, com vão entre braço e corpo."""
    im = boneco()
    d = ImageDraw.Draw(im)
    for x0, x1 in ((300, 352), (678, 730)):                              # braço (pele), com vão até o corpo
        d.rounded_rectangle((x0, 530, x1, 770), 25, fill=PELE, outline=PRETO, width=9)
    d.polygon([(400, 474), (292, 528), (326, 580), (398, 548)], fill=CAMISA, outline=PRETO, width=9)  # mangas
    d.polygon([(630, 474), (738, 528), (704, 580), (632, 548)], fill=CAMISA, outline=PRETO, width=9)
    return im


def test_bracos_com_manga(cliente):
    pasta = config.PERSONAGENS / "bracos"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_com_bracos().save(pasta / "neutro-A.png")
    man = arte.vetorizar_bracos("bracos")
    assert set(man["lados"]) == {"e", "d"}
    e, d = man["lados"]["e"], man["lados"]["d"]
    assert e["junta"][0] < 512 < d["junta"][0]                             # cada ombro do seu lado
    assert not e["sem_manga"] and e["cava"]                                # manga curta: tem cava
    svg = (arte.pasta_arte("bracos") / "bracos" / "braco_e.svg").read_text("utf-8")
    assert "<polyline" in svg                                              # contorno da manga
    assert e["y"] + e["h"] > 700                                           # a peça desce até a mão
    itens = banco_imagens.consultar(categoria="braço + manga")["itens"]
    assert {i["nome"] for i in itens} == {"braco_e", "braco_d"}
    assert cliente.post("/api/vetor/arte/bracos/bracos").status_code == 200


def test_roupa_sem_mangas(cliente):
    pasta = config.PERSONAGENS / "roupa"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_com_bracos().save(pasta / "neutro-A.png")
    man = arte.vetorizar_roupa("roupa")
    assert set(man["linhas_manga"]) == {"e", "d"}                          # fechada dos dois lados
    (ax, ay), (tx, ty) = man["linhas_manga"]["e"]
    assert ty < ay and abs(tx - ax) < 10                                   # reta, quase vertical
    svg = (arte.pasta_arte("roupa") / "roupa.svg").read_text("utf-8")
    assert svg.count("<polyline") == 2
    assert man["y"] > 400                                                  # sem a cabeça
    assert man["x"] > 355 and man["x"] + man["w"] < 680                    # sem os braços
    itens = banco_imagens.consultar(categoria="roupa (corpo)")["itens"]
    assert [i["nome"] for i in itens] == ["roupa"]
    assert cliente.post("/api/vetor/arte/roupa/roupa").status_code == 200


def test_pernas_soltas_atras_da_roupa(cliente):
    pasta = config.PERSONAGENS / "pernas"
    pasta.mkdir(parents=True, exist_ok=True)
    im = boneco_com_bracos()
    d = ImageDraw.Draw(im)
    d.rectangle((503, 850, 527, 990), fill=PRETO)                         # vão entre as pernas (gancho)
    d.rectangle((510, 858, 520, 990), fill=(255, 255, 255, 0))
    im.save(pasta / "neutro-A.png")
    man = arte.vetorizar_roupa("pernas")
    assert man["pernas"] is True
    p = arte.carregar_pernas("pernas")
    e, d_ = p["lados"]["e"], p["lados"]["d"]
    assert e["junta"][0] < 512 < d_["junta"][0]                           # cada quadril do seu lado
    assert 765 <= p["barra"] <= 790 and 850 <= p["gancho"] <= 870
    assert p["quadril"] and p["quadril"]["contorno"] == arte.ESPESSURA      # enchimento atrás (calça)
    assert e["y"] < p["barra"] - 20                                         # aba escondida embaixo da roupa
    assert man["y"] + man["h"] < 800                                       # a roupa não leva as pernas
    svg = (arte.pasta_arte("pernas") / "pernas" / "perna_e.svg").read_text("utf-8")
    assert "<rect" in svg and "ff00ff" not in svg.lower()
    itens = banco_imagens.consultar(categoria="perna")["itens"]
    assert {i["nome"] for i in itens} == {"perna_e", "perna_d"}
    assert any(x["slug"] == "pernas" and x["pernas"] for x in cliente.get("/api/vetor/arte").json()["personagens"])
    assert cliente.post("/api/vetor/arte/pernas/roupa").json()["pernas"] is True


def test_roupa_sem_vao_nas_pernas_fica_inteira():
    pasta = config.PERSONAGENS / "saia"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_com_bracos().save(pasta / "neutro-A.png")                      # calça sem vão: pernas juntas
    arte.vetorizar_roupa("saia")
    assert arte.carregar_pernas("saia") is None


def boneco_moletom() -> Image.Image:
    """Manga colada no corpo (sem vão): só a linha preta separa a manga da roupa, como o Tucano."""
    im = boneco()
    d = ImageDraw.Draw(im)
    for x0, x1, mx0, mx1 in ((300, 388, 305, 372), (642, 730, 658, 725)):
        d.rounded_rectangle((x0, 490, x1, 760), 30, fill=CAMISA, outline=PRETO, width=9)
        d.ellipse((mx0, 755, mx1, 815), fill=PELE, outline=PRETO, width=9)        # mão, longe da calça
    return im


def test_axilas_marcadas_a_mao(cliente):
    pasta = config.PERSONAGENS / "moletom"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_moletom().save(pasta / "neutro-A.png")
    with pytest.raises(ValueError, match="axila"):
        arte.vetorizar_bracos("moletom")                                   # sozinho não acha
    trilha = arte.seguir_traco(np.array(Image.open(pasta / "neutro-A.png").convert("RGBA")), (386, 500))
    assert trilha[-1][1] > 740 and all(378 <= x <= 392 for x, _ in trilha)  # desce pela linha preta
    r = arte.marcar_axilas("moletom", {"e": [384, 500], "d": [646, 500]})
    assert all(l["marcada"] and not l["sem_manga"] for l in r["bracos"]["lados"].values())
    assert set(r["roupa"]["trilhas_manga"]) == {"e", "d"}                  # o lado da roupa ganha o traço
    assert arte.carregar_axilas("moletom") == {"e": [384, 500], "d": [646, 500]}
    assert r["roupa"]["x"] > 360 and r["roupa"]["x"] + r["roupa"]["w"] < 670   # braços fora da roupa
    # painel
    lista = cliente.get("/api/vetor/arte").json()["personagens"]
    assert any(p["slug"] == "moletom" and p["axilas_marcadas"] and p["neutro"] == "neutro-A.png" for p in lista)
    assert cliente.post("/api/vetor/arte/moletom/axilas", json={"e": [384, 500], "d": [646, 500]}).status_code == 200
    assert cliente.post("/api/vetor/arte/moletom/axilas", json={"e": [646, 500], "d": [384, 500]}).status_code == 422
    assert cliente.post("/api/vetor/arte/moletom/axilas", json={"e": [384, 5000], "d": [646, 500]}).status_code == 422
    assert cliente.post("/api/vetor/arte/nao-existe/axilas", json={"e": [1, 1], "d": [2, 2]}).status_code == 404


def test_boneco_da_arte_no_render():
    """Com todas as peças, o render vetorial (o que a montagem chama) usa a arte original."""
    from app.servicos.vetor import boneco_arte, render
    pasta = config.PERSONAGENS / "pecas"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_moletom().save(pasta / "neutro-A.png")
    boneco_moletom().save(pasta / "falando-A.png")
    assert render.boneco_da_arte("Peças") is None                         # falta peça: não usa
    arte.vetorizar_cabecas("pecas")
    arte.marcar_axilas("pecas", {"e": [384, 500], "d": [646, 500]})
    b = render.boneco_da_arte("Peças")
    assert b is not None and set(b["bracos"]) == {"e", "d"}
    assert boneco_arte.cabeca_para(b, "neutro", "A") == "neutro-A"
    assert boneco_arte.cabeca_para(b, "panico", "A") == "neutro-A"
    aberto = render.svg("Peças", expressao="panico", boca="A")
    fechado = render.svg("Peças", expressao="panico", boca="M")
    assert "data-boca-falada" in aberto and "data-boca-falada" in fechado
    assert aberto != fechado
    assert boneco_arte.cabeca_para(b, "panico", None) == "neutro-A"          # não tem: a mais parecida/neutro
    assert boneco_arte.angulo_braco("e", 150) < 125 and boneco_arte.angulo_braco("e", -90) == -25
    parado = render.imagem("Peças", "parado", 0.0, altura=300)
    acena = render.imagem("Peças", "acenar", 0.2, altura=300)
    assert parado.size == (300, 300) and parado.getbbox()
    caixa = parado.getbbox()
    assert caixa[3] > 0.95 * 300 and caixa[3] - caixa[1] > 0.6 * 300        # pés embaixo, ~70% da altura
    assert acena.getbbox()[1] < caixa[1] + 5                                 # braço levantado
    texto = render.svg("Peças", "acenar", 0.2)
    assert "#ff00ff" not in texto.lower() and texto.count("rotate(") >= 5
    # a prévia do painel (Ver animação) recebe o mesmo boneco, montado uma vez
    i = render.info("Peças")
    assert i["origem"] == "arte"
    a = i["arte"]
    for osso in ("raiz", "tronco", "cabeca", "braco_e_sup", "braco_d_sup"):     # calça sem vão: pernas na roupa
        assert f'data-osso="{osso}"' in a["corpo"] and osso in a["pivos"]
    assert a["cabeca_por"]["neutro|A"] == "neutro-A" and a["cabeca_por"]["triste|X"] == "neutro-A"
    assert a["bocas"]["panico|A"] and a["bocas"]["panico|A"] != a["bocas"]["panico|M"]
    assert set(a["cabecas"]) == {"neutro-A", "falando-A"}


def test_sequencia_de_braco_gerada_pelo_roteiro_e_reusada(monkeypatch):
    from app import banco
    from app.servicos import imagem_ia
    from app.servicos.vetor import movimento_arte, movimentos, render

    banco.iniciar()
    pasta = config.PERSONAGENS / "pecas"
    pasta.mkdir(parents=True)
    boneco_moletom().save(pasta / "neutro-A.png")
    arte.vetorizar_cabecas("pecas")
    arte.marcar_axilas("pecas", {"e": [384, 500], "d": [646, 500]})
    roteiro = {"cenas": [{"personagens": [{"nome": "Peças"}],
                         "acoes": [{"personagem": "Peças", "movimento": "apontar"}]}]}
    chamadas = []

    def gerar(partes, **kwargs):
        chamadas.append(partes[1])
        img = Image.new("RGB", (140, 180), "white")
        d = ImageDraw.Draw(img)
        d.rectangle((50, 20, 83, 64), fill="#3456ab", outline="black", width=3)
        d.rectangle((55, 64, 78, 135 + 7 * len(chamadas)), fill="#e7ae71", outline="black", width=3)
        return img

    monkeypatch.setattr(imagem_ia, "_gerar", gerar)
    segundos = 0.5 * movimentos.MOVIMENTOS["apontar"]["duracao"]
    antes = render.imagem("Peças", "apontar", segundos, altura=300)
    assert movimento_arte.preparar(roteiro, {"Peças"}, 1) == {"novos": ["pecas: apontar"], "erros": []}
    assert movimento_arte.preparar(roteiro, {"Peças"}, 2) == {"novos": [], "erros": []}
    assert len(chamadas) == 2
    assert movimento_arte.listar() == [{"personagem": "pecas", "movimento": "apontar"}]
    variante = movimento_arte.carregar("pecas", "apontar")
    assert variante["quadros"][1]["peca"]["svg"] not in render.svg("Peças", "apontar", segundos)
    assert antes.tobytes() == render.imagem("Peças", "apontar", segundos, altura=300).tobytes()
    variante["aprovada"] = True
    assert variante["quadros"][1]["peca"]["svg"] in render.svg("Peças", "apontar", segundos)
    assert variante["quadros"][1]["peca"]["svg"] not in render.svg("Peças", "apontar", 0)
    previa = render.info("Peças")["arte"]["bracos_por_movimento"]["apontar"]
    assert variante["quadros"][1]["peca"]["svg"] in previa["quadros"][1]["svg"]
    depois = render.imagem("Peças", "apontar", segundos, altura=300)
    assert antes.tobytes() != depois.tobytes()


def test_api_do_agente_ve_e_vetoriza_so_o_que_falta(cliente):
    import time
    pasta = config.PERSONAGENS / "novo"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco_com_bracos().save(pasta / "neutro-A.png")
    lista = cliente.get("/api/agente/vetor/arte").json()
    p = next(x for x in lista["personagens"] if x["slug"] == "novo")
    assert p["falta"] == ["cabecas", "bracos", "roupa"] and p["boneco_completo"] is False
    assert cliente.post("/api/agente/vetor/arte/novo/vetorizar", json={"pecas": ["pernas"]}).status_code == 422
    assert cliente.post("/api/agente/vetor/arte/nao-tem/vetorizar").status_code == 404
    r = cliente.post("/api/agente/vetor/arte/novo/vetorizar")                # sem corpo: tudo o que falta
    assert r.status_code == 202 and r.json()["pecas"] == ["cabecas", "bracos", "roupa"]
    for _ in range(300):                                                    # tarefa leve, no loop do app
        p = next(x for x in cliente.get("/api/agente/vetor/arte").json()["personagens"] if x["slug"] == "novo")
        if not p["falta"]:
            break
        time.sleep(0.2)
    assert p["falta"] == [] and p["boneco_completo"] is True
    tarefa = next(t for t in cliente.get("/api/agente/trabalhos?tipo=tarefa").json()["trabalhos"]
                  if "novo" in json.dumps(t, ensure_ascii=False))
    assert tarefa
    tipos = [e["tipo"] for e in cliente.get("/api/agente/eventos?desde=0").json()["eventos"]]
    assert "arte.vetorizada" in tipos
    r = cliente.post("/api/agente/vetor/arte/novo/vetorizar", json={"pecas": ["roupa"]})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "PECA_JA_EXISTE"   # refazer é do Julio


def test_bracos_sem_vao_pede_marcar():
    pasta = config.PERSONAGENS / "colado"
    pasta.mkdir(parents=True, exist_ok=True)
    boneco().save(pasta / "neutro-A.png")                                 # sem braço nenhum
    with pytest.raises(ValueError, match="axila"):
        arte.vetorizar_bracos("colado")


def test_svg_so_sai_de_vetores(personagem, cliente):
    arte.vetorizar_cabecas(personagem)
    r = cliente.get("/api/arquivo/vetores/arte/teste/cabecas/neutro-A.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]       # não roda script
    (config.PERSONAGENS / "teste" / "x.svg").write_text("<svg/>", "utf-8")
    assert cliente.get("/api/arquivo/personagens/teste/x.svg").status_code == 404
