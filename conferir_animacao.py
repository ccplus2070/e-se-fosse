"""Folha de conferência da animação: as poses principais de um personagem numa imagem.

Serve para olhar o desenho sem abrir o vídeo: cada célula é um quadro do mesmo
caminho que a produção usa (`vetor.render.imagem`), com o movimento, o momento e
o que está sendo testado embaixo. Rodando antes e depois de um ajuste, as duas
folhas mostram o que mudou — e uma folha guardada vira a referência para comparar.

Uso:
    python conferir_animacao.py                       # Léo, comparacao/conferencia-leo.png
    python conferir_animacao.py Mel --saida /tmp/mel.png --altura 240
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from app.servicos.vetor import render

# (movimento, segundo, expressão, boca, piscando, rótulo)
AMOSTRAS = [
    ("parado", 0.0, "neutro", None, False, "parado · olho aberto"),
    ("parado", 1.2, "neutro", None, True, "parado · piscando"),
    ("apontar", 0.56, "feliz", None, False, "apontar · pupila e sobrancelha"),
    ("pular", 0.20, "panico", None, False, "pular · subida (arrasto)"),
    ("pular", 0.55, "panico", None, False, "pular · topo (sombra pequena)"),
    ("cair", 0.90, "panico", None, False, "cair · queda"),
    ("fala", 0.35, "feliz", "A", False, "fala · boca aberta"),
    ("fala", 0.35, "feliz", "M", False, "fala · boca fechada"),
]
COLUNAS = 4
FUNDO = (236, 201, 160)
MARGEM = 10
LEGENDA = 26


def folha(nome: str = "Léo", altura: int = 320,
          amostras: list[tuple] | None = None) -> Image.Image:
    """Uma imagem com um quadro por amostra, lado a lado, com legenda embaixo."""
    amostras = AMOSTRAS if amostras is None else amostras
    quadros = []
    for movimento, t, expressao, boca, piscando, *resto in amostras:
        img = render.imagem(nome, movimento, t, expressao, boca, piscando, altura)
        quadros.append((img, resto[0] if resto else f"{movimento} · {t:.2f}s"))
    largura = max(q.width for q, _ in quadros)
    linhas = (len(quadros) + COLUNAS - 1) // COLUNAS
    total = (largura + MARGEM) * COLUNAS + MARGEM
    total_y = LEGENDA + (altura + LEGENDA + MARGEM) * linhas + MARGEM
    saida = Image.new("RGB", (total, total_y), FUNDO)
    desenho = ImageDraw.Draw(saida)
    # título numa faixa própria: em cima da última legenda, ele cobria o rótulo
    desenho.text((MARGEM, 6), f"{nome} · folha de conferência", fill=(26, 26, 26))
    for i, (quadro, rotulo) in enumerate(quadros):
        cx, cy = i % COLUNAS, i // COLUNAS
        x = MARGEM + cx * (largura + MARGEM) + (largura - quadro.width) // 2
        y = LEGENDA + MARGEM + cy * (altura + LEGENDA + MARGEM)
        saida.paste(quadro, (x, y), quadro)
        desenho.text((x + 4, y + altura + 6), rotulo, fill=(26, 26, 26))
    return saida


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Folha de conferência da animação vetorial.")
    p.add_argument("personagem", nargs="?", default="Léo")
    p.add_argument("--saida", default="comparacao/conferencia.png")
    p.add_argument("--altura", type=int, default=320)
    args = p.parse_args(argv)
    destino = Path(args.saida)
    try:
        imagem = folha(args.personagem, args.altura)
    except KeyError as erro:
        print(f"personagem sem versão vetorial: {erro}", file=sys.stderr)
        return 1
    destino.parent.mkdir(parents=True, exist_ok=True)
    imagem.save(destino)
    print(f"ok {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
