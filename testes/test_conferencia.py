"""Kit de conferência: uma folha com as poses principais, para comparar ajustes.

Foi o que faltou nas rodadas da pupila e da sobrancelha: cada conferência era uma
montagem manual. A folha usa o mesmo `render.imagem` do vídeo, então o que aparece
nela é o quadro que vai para a produção.
"""
from __future__ import annotations

import conferir_animacao
from app.servicos.vetor import render


def test_folha_tem_um_quadro_por_amostra(monkeypatch):
    vistos = []

    def imagem(nome, movimento, t, expressao, boca, piscando, altura):
        vistos.append((movimento, expressao, boca, piscando))
        from PIL import Image
        return Image.new("RGBA", (40, 60), (0, 0, 0, 0))

    monkeypatch.setattr(render, "imagem", imagem)

    folha = conferir_animacao.folha("Léo", altura=60)

    assert len(vistos) == len(conferir_animacao.AMOSTRAS)
    assert ("parado", "neutro", None, True) in vistos          # piscar está na folha
    assert folha.height > 60 and folha.width > 40


def test_folha_de_verdade_desenha_o_personagem():
    """Sem mock: um personagem do elenco simplificado renderiza e a folha tem desenho."""
    folha = conferir_animacao.folha("Mel", altura=120,
                                    amostras=[("parado", 0.0, "neutro", None, False, "parado")])

    cores = {c for _, c in folha.convert("RGB").getcolors(maxcolors=1 << 20)}
    assert len(cores) > 3                                       # fundo + traço, não uma tela vazia
