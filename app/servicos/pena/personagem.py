"""Personagem inteira: corpo, cabeça e objeto na mão, com os pés em (0, 0)."""
from __future__ import annotations

import math

from . import cabeca, corpo, esqueleto, objetos
from .esqueleto import Pose


def _cabeca_pos(ficha: dict, j: dict, prop: dict) -> tuple[float, float, float]:
    px, py, tr = j["pescoco"]
    ang = j["cabeca"][2]
    a = math.radians(tr)
    return px + math.sin(a) * prop["pescoco"], py - math.cos(a) * prop["pescoco"], ang


def _escala_cabeca(ficha: dict) -> float:
    return 0.92 if ficha["idade"] == 0 else 1.0


def svg(ficha: dict, pose: Pose, expressao: str, boca: str | None, piscando: bool, virado: str,
        objeto: str | None = None, lado_objeto: str = "d", olhar: tuple[float, float] = (0, 0)) -> str:
    """`ficha` já validada (cabeca.validar_ficha). virado: "dir" ou "esq" (espelha)."""
    if virado not in ("dir", "esq"):
        raise ValueError("virado é 'dir' ou 'esq'.")
    prop = corpo.proporcao(ficha)
    j = esqueleto.juntas(pose, prop)
    hx, hy, ha = _cabeca_pos(ficha, j, prop)
    esc = _escala_cabeca(ficha)
    cab = (f'<g transform="translate({hx:.1f},{hy:.1f}) rotate({ha:.1f}) scale({esc})">'
           f'{cabeca.svg(ficha, expressao, boca, piscando, olhar)}</g>')
    partes = [corpo.perna(ficha, j, prop, "e"), corpo.perna(ficha, j, prop, "d"), corpo.tronco(ficha, j, prop),
              corpo.saia(ficha, j, prop), corpo.cinto(ficha, j, prop), corpo.pescoco(ficha, j, prop), cab]
    for lado in ("e", "d"):
        partes.append(corpo.braco(ficha, j, prop, lado))
        if objeto and lado == lado_objeto:
            partes.append(objetos.na_mao(objeto, j[f"mao_{lado}"], escala=objetos.ESCALA_NA_MAO.get(objeto, 1.0)))
        partes.append(corpo.mao(ficha, j, prop, lado))
    miolo = f'<g transform="translate(0,{-corpo.altura_do_quadril(prop):.1f})">{"".join(partes)}</g>'
    if virado == "esq":
        miolo = f'<g transform="scale(-1,1)">{miolo}</g>'
    return f'<g data-personagem="{ficha["id"]}">{miolo}</g>'


def caixa_rosto(ficha: dict, pose: Pose, virado: str) -> tuple[float, float, float, float]:
    """Caixa do rosto (x, y, w, h) relativa aos pés."""
    prop = corpo.proporcao(ficha)
    j = esqueleto.juntas(pose, prop)
    hx, hy, _ = _cabeca_pos(ficha, j, prop)
    esc = _escala_cabeca(ficha)
    bx, by, bw, bh = cabeca.caixa_rosto(ficha)
    x, y = hx + bx * esc, hy + by * esc - corpo.altura_do_quadril(prop)
    w, h = bw * esc, bh * esc
    if virado == "esq":
        x = -(x + w)
    return (x, y, w, h)


def mao_absoluta(ficha: dict, pose: Pose, lado: str, virado: str) -> tuple[float, float, float]:
    prop = corpo.proporcao(ficha)
    x, y, a = esqueleto.juntas(pose, prop)[f"mao_{lado}"]
    y -= corpo.altura_do_quadril(prop)
    return (-x, y, -a) if virado == "esq" else (x, y, a)


AMOSTRA_ELENCO = [
    {**cabeca.AMOSTRA_FICHAS[0], "corpo": "medio",
     "roupa": {"cor": "#3d4a9a", "cor2": "#e0b23a", "padrao": "flores", "gola": "redonda", "comprimento": "vestido"}},
    {**cabeca.AMOSTRA_FICHAS[1], "corpo": "grande",
     "roupa": {"cor": "#f1ece0", "cor2": "#39405e", "padrao": "liso", "gola": "v", "comprimento": "curto"}},
    {**cabeca.AMOSTRA_FICHAS[2], "corpo": "baixo",
     "roupa": {"cor": "#c8553d", "cor2": "#2d6a8e", "padrao": "bolinhas", "gola": "babado", "comprimento": "vestido"}},
    {**cabeca.AMOSTRA_FICHAS[3], "corpo": "magro",
     "roupa": {"cor": "#4f7a4a", "cor2": "#2e3346", "padrao": "listras", "gola": "redonda", "comprimento": "longo"}},
]


def amostra(destino=None):
    from . import traco
    poses = [("parado", "neutro", None), ("fala", "fala", None), ("bravo", "raiva", None), ("comemora", "alegria", None),
             ("segura", "convencido", "galinha")]
    cel_w, cel_h = 300, 640
    partes = [f'<rect width="{cel_w * len(poses)}" height="{cel_h * len(AMOSTRA_ELENCO)}" fill="#f6efe0"/>']
    for i, ficha in enumerate(AMOSTRA_ELENCO):
        f = cabeca.validar_ficha(ficha)
        for k, (p, e, obj) in enumerate(poses):
            partes.append(f'<g transform="translate({k * cel_w + cel_w / 2},{(i + 1) * cel_h - 20})">'
                          f'{svg(f, esqueleto.POSES[p], e, None, False, "dir", objeto=obj)}</g>')
    destino = destino or traco.pasta_amostras() / "elenco.png"
    traco.raster(traco.svg("".join(partes), cel_w * len(poses), cel_h * len(AMOSTRA_ELENCO)), 1200).save(destino)
    return destino


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["amostra"]:
        print(amostra())
