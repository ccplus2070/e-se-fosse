"""Insertos: quadros desenhados de uma situação que cortam a cena (fila em curvas, relógio girando)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from app.servicos import desenhista, montagem, produtor, roteirista


def _cena():
    return {"id": 1, "cenario": "recreio", "falas": [{"personagem": "Léo", "texto": "a"}, {"personagem": "Mel", "texto": "b"}],
            "insertos": [{"depois_da_fala": 0, "desenho": "a huge snaking queue seen from above", "duracao": 9,
                          "movimento": "voar", "legenda": "3 dias depois"},
                         {"depois_da_fala": -1, "desenho": "a wall clock spinning"},
                         {"depois_da_fala": 1, "desenho": "x"}, {"desenho": ""}]}


def test_conferencia_limpa_os_insertos():
    lim = roteirista.limpar_insertos(_cena())
    assert len(lim) == 2
    assert lim[0]["duracao"] == 2.5 and lim[0]["movimento"] == "zoom" and lim[0]["legenda"] == "3 DIAS DEPOIS"


def test_linha_abre_espaco_para_o_inserto():
    cena = _cena()
    cena["insertos"] = roteirista.limpar_insertos(cena)
    falas = [{"cena": 1, "personagem": "Léo", "texto": "a", "duracao": 1.0},
             {"cena": 1, "personagem": "Mel", "texto": "b", "duracao": 1.0}]
    linha = produtor.montar_linha({"cenas": [cena], "quadro0": {}}, falas)
    bloco = next(b for b in linha if b["tipo"] == "cena")
    antes, depois = sorted(bloco["insertos"], key=lambda x: x["inicio"])
    assert antes["fim"] <= bloco["falas"][0]["inicio"] + 1e-6          # -1: antes da primeira fala
    assert bloco["falas"][0]["fim"] <= depois["inicio"] <= bloco["falas"][1]["inicio"]
    assert abs((depois["fim"] - depois["inicio"]) - 2.5) < 1e-6


def test_desenhista_pede_um_desenho_por_inserto(tmp_path: Path):
    cena = _cena()
    cena["insertos"] = roteirista.limpar_insertos(cena)
    pedidos = desenhista.planejar_episodio({"cenas": [cena]}, {}, tmp_path)
    ins = [p for p in pedidos if p.tipo == "inserto"]
    assert len(ins) == 2 and ins[0].proporcao == "9:16"
    assert ins[0].destino == desenhista.inserto_arquivo(tmp_path / "desenhos", 1, 0)


def test_montagem_mostra_o_inserto(tmp_path: Path):
    cena = _cena()
    cena["insertos"] = roteirista.limpar_insertos(cena)[:1]
    falas = [{"cena": 1, "personagem": "Léo", "texto": "a", "duracao": 0.5},
             {"cena": 1, "personagem": "Mel", "texto": "b", "duracao": 0.5}]
    linha = [b for b in produtor.montar_linha({"cenas": [cena], "quadro0": {}}, falas) if b["tipo"] != "quadro0"]
    arq = desenhista.inserto_arquivo(tmp_path / "desenhos", 1, 0)
    arq.parent.mkdir(parents=True)
    Image.new("RGB", (768, 1344), (200, 30, 30)).save(arq)
    bloco = next(b for b in linha if b["tipo"] == "cena")
    alvo = (bloco["insertos"][0]["inicio"] + bloco["insertos"][0]["fim"]) / 2
    f = montagem.RASCUNHO_SHORT
    quadros = produtor.render_formato({"cenas": [cena], "quadro0": {}, "titulo": "t"}, linha, {}, f, fps=4, pasta=tmp_path)
    visto = False
    for q, img in enumerate(quadros):
        if q / 4 >= alvo:
            r, g, b = img.convert("RGB").getpixel((f.largura // 2, f.altura // 3))
            assert r > 150 and g < 90
            visto = True
            break
    assert visto
