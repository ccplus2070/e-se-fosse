"""Cenário: o estilo não descreve personagem, e um fundo com alguém é desenhado de novo."""
from PIL import Image

from app.servicos import imagem_ia


def test_estilo_de_cenario_nao_descreve_personagem():
    for palavra in ("eyes", "arms", "legs", "head", "expression"):
        assert palavra not in imagem_ia.ESTILO_CENARIO


def test_cenario_com_gente_e_desenhado_de_novo(tmp_path, monkeypatch):
    prompts, respostas = [], iter([True, False])
    monkeypatch.setattr(imagem_ia, "_gerar", lambda partes, **k: (prompts.append(partes[0]), Image.new("RGB", (8, 8)))[1])
    monkeypatch.setattr(imagem_ia, "_tem_gente", lambda img: next(respostas))
    imagem_ia.cenario("praca", "tarde", tmp_path / "p.png")
    assert len(prompts) == 2 and (tmp_path / "p.png").exists()
    assert "no kid" not in prompts[0] and "round head" not in prompts[0]
