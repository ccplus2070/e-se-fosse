"""Arte do canal vetorizada por partes — passo 1: a cabeça.

Usa um boneco sintético no estilo do canal (cabeça redonda com contorno preto,
pescoço, camiseta, calça) para conferir: separar a cabeça sem roupa nem pescoço,
vetorizar sem fundo, descartar desenho com mão fora do rosto, não usar/usar sem
apagar, aparecer no Banco de imagens e as rotas do painel.
"""
from __future__ import annotations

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


def test_svg_so_sai_de_vetores(personagem, cliente):
    arte.vetorizar_cabecas(personagem)
    r = cliente.get("/api/arquivo/vetores/arte/teste/cabecas/neutro-A.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]       # não roda script
    (config.PERSONAGENS / "teste" / "x.svg").write_text("<svg/>", "utf-8")
    assert cliente.get("/api/arquivo/personagens/teste/x.svg").status_code == 404
