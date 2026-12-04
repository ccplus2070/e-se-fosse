"""Cabeça de caricatura retrô por parâmetros: rosto de frente, pálpebra pesada, rugas, dentes tortos.

Cada personagem tem a cabeça um pouco torta do seu jeito (irregularidade fixa pelo id). Origem (0, 0) = onde a cabeça senta no pescoço; a cabeça sobe até y = -H.
Faixas do contorno (fatores de largura): crânio (topo), bochecha, mandíbula, queixo.
"""
from __future__ import annotations

import copy
import math
import random
import sys
from pathlib import Path
from typing import Any

from . import traco
from .paleta import LINHA_FINA, TINTA, hex_valido, misturar, tons

EXPRESSOES = ("neutro", "fala", "alegria", "raiva", "choque", "tristeza", "medo", "convencido")
BOCAS = ("fechada", "a", "e", "o", "u", "m", "f", "sorriso", "grito", "careta")
NARIZES = ("bola", "ponta", "gancho", "batata")
TIPOS_OLHO = ("ponto", "oval", "sonolento")
CABELOS = ("careca", "curto", "coque", "longo", "cacheado")
CHAPEUS = (None, "coroa", "cartola", "bone", "lenco", "touca_chef")
BIGODES = (None, "fino", "farto")
BARBAS = (None, "curta", "longa")
CORPOS = ("grande", "magro", "baixo", "medio")
PADROES_ROUPA = ("liso", "listras", "bolinhas", "xadrez", "flores")
GOLAS = ("redonda", "v", "babado")
COMPRIMENTOS = ("curto", "longo", "vestido")
FAIXAS = ("cranio", "bochecha", "mandibula", "queixo")

BRANCO_OLHO = "#fbf6ec"
BOCA_DENTRO = "#5b1f22"
LINGUA = "#c85a5a"
DENTE = "#f6eedb"
GENGIVA = "#c7706a"
OURO = "#e0b23a"

PADRAO: dict[str, Any] = {
    "sexo": "m", "corpo": "medio", "pele": "#e8b48a",
    "cabeca": {"largura": 1.0, "altura": 1.0, "cranio": 1.0, "bochecha": 1.0, "mandibula": 0.9, "queixo": 0.6},
    "idade": 1, "nariz": "bola", "olhos": {"tamanho": 1.0, "tipo": "oval"},
    "sobrancelha": {"grossura": None, "inclinacao": 0.0}, "boca": {"largura": 1.0},
    "cabelo": {"tipo": "curto", "cor": "#4a3020"}, "chapeu": None, "bigode": None, "barba": None,
    "cilios": False, "batom": None,
    "roupa": {"cor": "#2d6a8e", "cor2": None, "padrao": "liso", "gola": "redonda", "comprimento": "longo"},
    "voz": {"edge": "", "altura": 0.0, "velocidade": 1.0},
}


def _erro(campo: str, msg: str) -> ValueError:
    return ValueError(f"Ficha: campo '{campo}' {msg}")


def _escolha(f: dict, campo: str, valor: Any, opcoes: tuple) -> None:
    if valor not in opcoes:
        raise _erro(campo, f"não aceita {valor!r}. Use: {', '.join(str(o) for o in opcoes)}.")


def _cor(campo: str, valor: Any, pode_vazio: bool = False) -> None:
    if valor is None and pode_vazio:
        return
    if not hex_valido(valor):
        raise _erro(campo, f"precisa ser uma cor #rrggbb (veio {valor!r}).")


def validar_ficha(ficha: dict) -> dict:
    """Ficha completa (padrões preenchidos) ou ValueError dizendo o campo."""
    if not isinstance(ficha, dict) or not str(ficha.get("id") or "").strip():
        raise _erro("id", "é obrigatório.")
    f = copy.deepcopy(PADRAO)
    for k, v in ficha.items():
        if isinstance(v, dict) and isinstance(f.get(k), dict):
            f[k] = {**f[k], **v}
        else:
            f[k] = copy.deepcopy(v)
    f["id"] = str(f["id"]).strip()
    f.setdefault("nome", f["id"])
    _escolha(f, "sexo", f["sexo"], ("m", "f"))
    _escolha(f, "corpo", f["corpo"], CORPOS)
    _cor("pele", f["pele"])
    for k in ("largura", "altura"):
        v = f["cabeca"].get(k)
        if not isinstance(v, (int, float)) or not 0.6 <= v <= 1.6:
            raise _erro(f"cabeca.{k}", "precisa estar entre 0.6 e 1.6.")
    for k in FAIXAS:
        v = f["cabeca"].get(k)
        if not isinstance(v, (int, float)) or not 0.4 <= v <= 1.3:
            raise _erro(f"cabeca.{k}", "precisa estar entre 0.4 e 1.3.")
    if f["idade"] not in (0, 1, 2, 3):
        raise _erro("idade", "vai de 0 (criança) a 3 (idoso).")
    _escolha(f, "nariz", f["nariz"], NARIZES)
    _escolha(f, "olhos.tipo", f["olhos"].get("tipo"), TIPOS_OLHO)
    if not 0.6 <= float(f["olhos"].get("tamanho", 1)) <= 1.8:
        raise _erro("olhos.tamanho", "precisa estar entre 0.6 e 1.8.")
    if f["sobrancelha"].get("grossura") is None:
        f["sobrancelha"]["grossura"] = 0.6 if f["sexo"] == "f" else 1.0
    _escolha(f, "cabelo.tipo", f["cabelo"].get("tipo"), CABELOS)
    _cor("cabelo.cor", f["cabelo"].get("cor"))
    _escolha(f, "chapeu", f["chapeu"], CHAPEUS)
    _escolha(f, "bigode", f["bigode"], BIGODES)
    _escolha(f, "barba", f["barba"], BARBAS)
    if not isinstance(f["cilios"], bool):
        raise _erro("cilios", "é verdadeiro ou falso.")
    _cor("batom", f["batom"], pode_vazio=True)
    r = f["roupa"]
    _cor("roupa.cor", r.get("cor"))
    _cor("roupa.cor2", r.get("cor2"), pode_vazio=True)
    _escolha(f, "roupa.padrao", r.get("padrao"), PADROES_ROUPA)
    _escolha(f, "roupa.gola", r.get("gola"), GOLAS)
    _escolha(f, "roupa.comprimento", r.get("comprimento"), COMPRIMENTOS)
    return f


# --------------------------------------------------------------------------- medidas

def _medidas(f: dict) -> dict[str, float]:
    c = f["cabeca"]
    H = c["altura"] * 130
    W = c["largura"] * 100
    return {"H": H, "W": W, "cr": W / 2 * c["cranio"], "bo": W / 2 * c["bochecha"],
            "ma": W / 2 * c["mandibula"] * 1.05, "qu": W / 2 * c["queixo"] * 0.75}


def _calombos(f: dict, n: int) -> list[float]:
    """Pequenas irregularidades do contorno, fixas por personagem (cada um tem a sua cabeça torta)."""
    rng = random.Random("cabeca:" + f["id"])
    return [1 + rng.uniform(-0.035, 0.035) for _ in range(n)]


def _contorno(f: dict, m: dict) -> list[tuple[float, float]]:
    H, cr, bo, ma, qu = m["H"], m["cr"], m["bo"], m["ma"], m["qu"]
    lado = [(cr * 0.55, -0.99 * H), (cr, -0.84 * H), ((cr + bo) / 2, -0.64 * H), (bo, -0.42 * H),
            (ma, -0.17 * H), (qu, -0.02 * H)]
    k = _calombos(f, 2 * len(lado))
    dir_ = [(x * k[i], y) for i, (x, y) in enumerate(lado)]
    esq = [(-x * k[len(lado) + i], y) for i, (x, y) in enumerate(lado)]
    return [(0.0, -H)] + dir_ + [(0.0, 0.035 * H)] + esq[::-1]


def caixa_rosto(f: dict) -> tuple[float, float, float, float]:
    m = _medidas(f)
    larg = max(m["cr"], m["bo"], m["ma"]) * 1.1 + 0.08 * m["W"]
    if f["cabelo"]["tipo"] in ("longo", "cacheado"):
        larg *= 1.15
    topo = -m["H"] * (1.2 if f.get("chapeu") else 1.05)
    return (-larg, topo, 2 * larg, -topo + 0.05 * m["H"])


# --------------------------------------------------------------------------- olhos e sobrancelhas

def _elipse(cx: float, cy: float, rx: float, ry: float, n: int = 14) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _olho(f: dict, m: dict, cx: float, cy: float, lado: int, expressao: str, piscando: bool,
          olhar: tuple[float, float]) -> str:
    """lado: +1 olho da direita da tela, -1 da esquerda (o 'de fora' é para o lado)."""
    W = m["W"]
    t = f["olhos"]["tamanho"]
    rx, ry = 0.085 * W * t, 0.068 * W * t
    tipo = f["olhos"]["tipo"]
    s: list[str] = []
    topo = cy - ry
    if piscando or expressao == "alegria":
        curva = -1 if expressao == "alegria" else 1
        s.append(traco.pena([(cx - rx, cy), (cx, cy + curva * ry * 0.7), (cx + rx, cy)], 4.6))
        if expressao == "alegria":       # pés de galinha de quem ri com o rosto todo
            for k in (-1, 0, 1):
                x0 = cx + lado * rx * 1.05
                s.append(traco.linha_fina([(x0, cy + k * ry * 0.5), (x0 + lado * rx * 0.45, cy + k * ry * 0.75)], 2.4))
    else:
        arregalado = expressao in ("choque", "medo")
        if arregalado:
            rx, ry = rx * 1.3, rx * 1.3
            topo = cy - ry
        rp = 0.022 * W * (0.8 if arregalado else 1.0) * (1.6 if tipo == "ponto" else 1.0)
        px = cx + olhar[0] * rx * 0.4
        py = cy + olhar[1] * ry * 0.4 + (0 if arregalado else ry * 0.12)
        s.append(traco.forma(_elipse(cx, cy, rx, ry), BRANCO_OLHO, contorno=2.4))
        s.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{rp:.1f}" fill="{TINTA}"/>')
        # pálpebra: o que dá o olhar pesado. Fração do olho coberta de cima para baixo.
        cobre = {"neutro": 0.32, "fala": 0.30, "raiva": 0.45, "tristeza": 0.45, "convencido": 0.55,
                 "choque": 0.0, "medo": 0.0}.get(expressao, 0.3)
        if tipo == "sonolento":
            cobre = max(cobre, 0.55)
        if tipo == "ponto":
            cobre *= 0.6
        if cobre > 0:
            dentro_baixo = {"raiva": 0.35, "tristeza": -0.35}.get(expressao, 0.0)   # inclinação da pálpebra
            y_fora = cy - ry + 2 * ry * cobre * (1 - dentro_baixo)
            y_dentro = cy - ry + 2 * ry * cobre * (1 + dentro_baixo)
            x_dentro, x_fora = cx - lado * rx * 1.12, cx + lado * rx * 1.12
            pal = [(x_dentro, cy - ry * 1.3), (x_fora, cy - ry * 1.3), (x_fora, y_fora), (x_dentro, y_dentro)]
            s.append(traco.forma(pal, f["pele"], contorno=0, suave=False))
            s.append(traco.pena([(x_dentro, y_dentro), ((x_dentro + x_fora) / 2, (y_dentro + y_fora) / 2 - ry * 0.12),
                                 (x_fora, y_fora)], 5.2))
            topo = min(y_dentro, y_fora)
        else:
            s.append(traco.pena([(cx - rx, cy - ry * 0.2), (cx, cy - ry * 1.05), (cx + rx, cy - ry * 0.2)], 4.2))
        if f["idade"] >= 1:              # bolsa embaixo do olho
            s.append(traco.linha_fina([(cx - rx * 0.8, cy + ry * 1.2), (cx, cy + ry * 1.55), (cx + rx * 0.8, cy + ry * 1.2)],
                                      2.2 + 0.4 * f["idade"]))
    if f["cilios"]:
        cil = []
        for k in range(3):
            x0 = cx + lado * rx * (0.95 - k * 0.32)
            y0 = topo + (k * 0.8)
            ang = math.radians(-90 + lado * (55 - k * 20))
            cil.append(traco.pena([(x0, y0), (x0 + math.cos(ang) * rx * 0.55, y0 + math.sin(ang) * rx * 0.55)], 3.0))
        s.append(f'<g data-parte="cilios">{"".join(cil)}</g>')
    return "".join(s)


def _sobrancelha(f: dict, m: dict, cx: float, cy: float, lado: int, expressao: str) -> str:
    W = m["W"]
    t = f["olhos"]["tamanho"]
    ry = 0.068 * W * t
    y = cy - ry * 2.1
    incl = float(f["sobrancelha"].get("inclinacao", 0)) + {"raiva": 11, "tristeza": -9, "medo": -9}.get(expressao, 0)
    sobe = {"choque": 12, "medo": 6, "alegria": 4}.get(expressao, 0)
    if expressao == "convencido" and lado < 0:
        sobe += 9
    meia = 0.11 * W * t
    dentro_x, fora_x = cx - lado * meia * 0.9, cx + lado * meia * 1.1
    pts = [(dentro_x, y - sobe + incl * 0.7), (cx, y - sobe - 4 - (4 if expressao == "choque" else 0)),
           (fora_x, y - sobe - incl * 0.2 + 2)]
    return traco.pena(pts, 9.0 * f["sobrancelha"]["grossura"])


# --------------------------------------------------------------------------- nariz, orelhas, rugas

def _nariz(f: dict, m: dict) -> str:
    W, H = m["W"], m["H"]
    x, y = 0.01 * W, -0.36 * H
    pele = misturar(f["pele"], "#c0604a", 0.14)
    tipo = f["nariz"]
    if tipo == "bola":
        pts = [(x - 0.04 * W, y - 0.17 * H), (x + 0.04 * W, y - 0.17 * H), (x + 0.10 * W, y - 0.02 * H),
               (x + 0.09 * W, y + 0.05 * H), (x, y + 0.07 * H), (x - 0.09 * W, y + 0.05 * H), (x - 0.10 * W, y - 0.02 * H)]
    elif tipo == "ponta":
        pts = [(x - 0.03 * W, y - 0.17 * H), (x + 0.03 * W, y - 0.17 * H), (x + 0.07 * W, y + 0.02 * H),
               (x + 0.01 * W, y + 0.08 * H), (x - 0.07 * W, y + 0.03 * H)]
    elif tipo == "gancho":
        pts = [(x - 0.03 * W, y - 0.18 * H), (x + 0.05 * W, y - 0.15 * H), (x + 0.08 * W, y + 0.02 * H),
               (x + 0.02 * W, y + 0.10 * H), (x - 0.04 * W, y + 0.06 * H), (x - 0.06 * W, y + 0.01 * H)]
    else:
        pts = [(x - 0.05 * W, y - 0.16 * H), (x + 0.05 * W, y - 0.16 * H), (x + 0.15 * W, y + 0.0 * H),
               (x + 0.13 * W, y + 0.08 * H), (x, y + 0.10 * H), (x - 0.13 * W, y + 0.08 * H), (x - 0.15 * W, y)]
    narinas = "".join(f'<ellipse cx="{x + k * 0.035 * W:.1f}" cy="{y + 0.045 * H:.1f}" rx="{0.014 * W:.1f}" '
                      f'ry="{0.008 * H:.1f}" fill="{TINTA}" opacity="0.8"/>' for k in (-1, 1))
    return f'<g data-parte="nariz">{traco.luz_diagonal(pts, pele, contorno=3.4)}{narinas}</g>'


def _orelhas(f: dict, m: dict) -> str:
    W, H = m["W"], m["H"]
    s = ""
    for lado in (-1, 1):
        x, y = lado * (m["bo"] * 1.0), -0.45 * H
        s += traco.luz_diagonal(_elipse(x, y, 0.075 * W, 0.11 * H, 10), f["pele"], contorno=3.0)
        s += traco.linha_fina([(x - lado * 0.01 * W, y - 0.06 * H), (x + lado * 0.03 * W, y), (x, y + 0.05 * H)], 2.4)
    return s


def _rugas(f: dict, m: dict, expressao: str) -> str:
    W, H = m["W"], m["H"]
    s = ""
    forte = expressao in ("alegria", "raiva") or f["idade"] >= 2
    if f["idade"] >= 1 or forte:     # sulcos do nariz até o canto da boca
        for lado in (-1, 1):
            s += traco.linha_fina([(lado * 0.11 * W, -0.31 * H), (lado * 0.20 * W, -0.22 * H), (lado * 0.23 * W, -0.13 * H)],
                                  2.6 + (1.2 if forte else 0))
    if f["idade"] >= 2:              # testa e queixo
        for k in range(f["idade"] - 1):
            yy = -0.80 * H + k * 0.06 * H
            s += traco.linha_fina([(-0.18 * W, yy), (0, yy - 0.015 * H), (0.18 * W, yy)], 2.6)
        s += traco.linha_fina([(-0.07 * W, -0.04 * H), (0, -0.025 * H), (0.07 * W, -0.04 * H)], 2.4)
    if expressao == "raiva":         # ruga entre as sobrancelhas
        s += traco.linha_fina([(-0.015 * W, -0.70 * H), (-0.02 * W, -0.62 * H)], 2.6)
        s += traco.linha_fina([(0.015 * W, -0.70 * H), (0.02 * W, -0.62 * H)], 2.6)
    return s


def _bochechas(f: dict, m: dict, expressao: str) -> str:
    if not (f["sexo"] == "f" or f["idade"] == 0 or expressao in ("alegria", "raiva")):
        return ""
    W, H = m["W"], m["H"]
    cor = misturar(f["pele"], "#d8485e", 0.5 if expressao == "raiva" else 0.4)
    return "".join(f'<ellipse cx="{lado * 0.26 * W:.1f}" cy="{-0.30 * H:.1f}" rx="{0.075 * W:.1f}" ry="{0.045 * W:.1f}" '
                   f'fill="{cor}" opacity="0.6"/>' for lado in (-1, 1))


# --------------------------------------------------------------------------- boca

def boca_do_visema(v: str) -> str:
    return {"A": "a", "E": "e", "O": "o", "M": "m", "X": "fechada"}.get(v, "fechada")


_BOCA_DA_EXPRESSAO = {"neutro": "fechada", "fala": "e", "alegria": "sorriso", "raiva": "careta",
                      "choque": "grito", "tristeza": "fechada", "medo": "o", "convencido": "fechada"}


def _dentes(x0: float, x1: float, y: float, altura: float, n: int, semente: str, de_cima: bool = True) -> str:
    """Fileira de dentes tortos: larguras e alturas desiguais, às vezes um buraco."""
    rng = random.Random(semente)
    pesos = [rng.uniform(0.75, 1.3) for _ in range(n)]
    total = sum(pesos)
    falta = rng.randrange(n) if n >= 4 and rng.random() < 0.35 else -1
    s, x = "", x0
    for i, p in enumerate(pesos):
        w = (x1 - x0) * p / total
        if i != falta:
            h = altura * rng.uniform(0.8, 1.1)
            yy = y if de_cima else y - h
            s += (f'<rect x="{x + 0.4:.1f}" y="{yy:.1f}" width="{max(0.5, w - 0.8):.1f}" height="{h:.1f}" rx="1.2" '
                  f'fill="{DENTE}" stroke="{TINTA}" stroke-width="1.3"/>')
        x += w
    return s


def _abertura(f: dict, pts: list[tuple[float, float]], cima: tuple | None = None, baixo: tuple | None = None,
              lingua: tuple | None = None, gengiva: bool = False) -> str:
    """Boca aberta: forma escura, dentes de cima/baixo (x0, x1, y, altura, n) e língua (cx, cy, rx, ry)."""
    s = ""
    if f["batom"]:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        s += traco.forma([(mx + (x - mx) * 1.2, my + (y - my) * 1.3) for x, y in pts], f["batom"], contorno=2.4)
    s += traco.forma(pts, BOCA_DENTRO, contorno=0 if f["batom"] else 3.4)
    cid = "b" + traco._id(tuple(pts), f["id"])
    miolo = ""
    if lingua:
        miolo += f'<ellipse cx="{lingua[0]:.1f}" cy="{lingua[1]:.1f}" rx="{lingua[2]:.1f}" ry="{lingua[3]:.1f}" fill="{LINGUA}"/>'
    if gengiva and cima:
        miolo += f'<rect x="{cima[0]:.1f}" y="{cima[2] - 30:.1f}" width="{cima[1] - cima[0]:.1f}" height="30" fill="{GENGIVA}"/>'
    if cima:
        miolo += _dentes(*cima, semente=f"{f['id']}:cima")
    if baixo:
        miolo += _dentes(*baixo, semente=f"{f['id']}:baixo", de_cima=False)
    if miolo:
        s += (f'<defs><clipPath id="{cid}"><path d="{traco.caminho(pts)}"/></clipPath></defs>'
              f'<g clip-path="url(#{cid})">{miolo}</g>')
    return s


def _boca(f: dict, m: dict, forma: str, expressao: str) -> str:
    W, H = m["W"], m["H"]
    cx, cy = 0.01 * W, -0.165 * H
    bw = 0.24 * W * f["boca"]["largura"]
    batom = f["batom"]
    if forma in ("fechada", "m"):
        curva = {"neutro": 0.05, "tristeza": -0.35, "alegria": 0.3, "raiva": -0.2, "medo": -0.2}.get(expressao, 0.0)
        if expressao == "convencido":
            pts = [(cx - bw, cy + 2), (cx, cy + bw * 0.04), (cx + bw, cy - bw * 0.28)]
        else:
            pts = [(cx - bw, cy - curva * bw * 0.4), (cx, cy + curva * bw * 0.35), (cx + bw, cy - curva * bw * 0.4)]
        s = ""
        if batom:
            g = bw * (0.3 if forma == "m" else 0.24)
            labio = [pts[0], (cx - bw * 0.35, pts[1][1] - g), (cx, pts[1][1] - g * 0.6), (cx + bw * 0.35, pts[1][1] - g),
                     pts[2], (cx + bw * 0.35, pts[1][1] + g * 1.25), (cx - bw * 0.35, pts[1][1] + g * 1.25)]
            s += traco.forma(labio, batom, contorno=2.2)
        s += traco.pena(pts, 5.0 if forma == "m" else 4.2)
        for lado in (-1, 1):            # vinco no canto da boca
            x0, y0 = pts[0 if lado < 0 else 2]
            s += traco.linha_fina([(x0 + lado * 2, y0 - 5), (x0 + lado * 6, y0 + 4)], 2.2)
        return s
    if forma == "f":
        s = _boca(f, m, "fechada", expressao)
        return s + _dentes(cx - bw * 0.45, cx + bw * 0.45, cy - 1, bw * 0.22, 4, f"{f['id']}:f")
    if forma == "a":
        pts = _elipse(cx, cy + bw * 0.25, bw * 0.72, bw * 0.62, 12)
        return _abertura(f, pts, cima=(cx - bw * 0.7, cx + bw * 0.7, cy + bw * 0.25 - bw * 0.62, bw * 0.24, 6),
                         lingua=(cx, cy + bw * 0.7, bw * 0.45, bw * 0.3))
    if forma == "e":
        pts = _elipse(cx, cy + bw * 0.08, bw * 0.85, bw * 0.32, 12)
        return _abertura(f, pts, cima=(cx - bw * 0.85, cx + bw * 0.85, cy + bw * 0.08 - bw * 0.32, bw * 0.22, 7))
    if forma == "o":
        return _abertura(f, _elipse(cx, cy + bw * 0.2, bw * 0.4, bw * 0.48, 12),
                         cima=(cx - bw * 0.4, cx + bw * 0.4, cy + bw * 0.2 - bw * 0.48, bw * 0.14, 4))
    if forma == "u":
        return _abertura(f, _elipse(cx, cy + bw * 0.1, bw * 0.25, bw * 0.3, 10))
    if forma == "sorriso":            # sorriso enorme com as duas fileiras de dentes
        pts = [(cx - bw * 1.1, cy - bw * 0.25), (cx - bw * 0.5, cy - bw * 0.12), (cx, cy - bw * 0.1),
               (cx + bw * 0.5, cy - bw * 0.12), (cx + bw * 1.1, cy - bw * 0.25), (cx + bw * 0.7, cy + bw * 0.4),
               (cx, cy + bw * 0.58), (cx - bw * 0.7, cy + bw * 0.4)]
        return _abertura(f, pts, cima=(cx - bw * 1.0, cx + bw * 1.0, cy - bw * 0.2, bw * 0.3, 8),
                         baixo=(cx - bw * 0.8, cx + bw * 0.8, cy + bw * 0.55, bw * 0.22, 7), gengiva=True)
    if forma == "grito":
        pts = _elipse(cx, cy + bw * 0.5, bw * 0.7, bw * 1.0, 14)
        return _abertura(f, pts, cima=(cx - bw * 0.6, cx + bw * 0.6, cy + bw * 0.5 - bw * 1.0, bw * 0.22, 5),
                         lingua=(cx, cy + bw * 1.15, bw * 0.45, bw * 0.32))
    # careta: dentes cerrados de ponta a ponta, cantos para baixo
    pts = [(cx - bw * 1.05, cy + bw * 0.25), (cx - bw * 0.6, cy - bw * 0.2), (cx, cy - bw * 0.25),
           (cx + bw * 0.6, cy - bw * 0.2), (cx + bw * 1.05, cy + bw * 0.25), (cx + bw * 0.6, cy + bw * 0.35),
           (cx, cy + bw * 0.38), (cx - bw * 0.6, cy + bw * 0.35)]
    return _abertura(f, pts, cima=(cx - bw * 1.05, cx + bw * 1.05, cy - bw * 0.3, bw * 0.38, 8),
                     baixo=(cx - bw * 1.0, cx + bw * 1.0, cy + bw * 0.42, bw * 0.34, 8), gengiva=True)


# --------------------------------------------------------------------------- cabelo, chapéu, pelos

def _calota(m: dict, f: dict) -> list[tuple[float, float]]:
    H, cr, bo = m["H"], m["cr"], m["bo"]
    return [(-max(cr, bo) * 1.06, -0.48 * H), (-cr * 1.12, -0.80 * H), (-cr * 0.6, -1.07 * H), (0, -1.1 * H),
            (cr * 0.6, -1.07 * H), (cr * 1.12, -0.80 * H), (max(cr, bo) * 1.06, -0.48 * H), (cr * 0.82, -0.62 * H),
            (cr * 0.55, -0.80 * H), (0.04 * m["W"], -0.86 * H), (-cr * 0.5, -0.80 * H), (-cr * 0.82, -0.62 * H)]


def _cabelo_tras(f: dict, m: dict) -> str:
    tipo, cor = f["cabelo"]["tipo"], f["cabelo"]["cor"]
    H, bo, cr = m["H"], m["bo"], m["cr"]
    larg = max(bo, cr, m["ma"])
    if tipo == "longo":
        pts = [(0, -1.1 * H), (-larg * 1.25, -0.85 * H), (-larg * 1.38, -0.2 * H), (-larg * 1.3, 0.28 * H),
               (-larg * 0.6, 0.22 * H), (0, 0.15 * H), (larg * 0.6, 0.22 * H), (larg * 1.3, 0.28 * H),
               (larg * 1.38, -0.2 * H), (larg * 1.25, -0.85 * H)]
        return traco.luz_diagonal(pts, cor)
    if tipo == "coque":
        return traco.luz_diagonal(_elipse(0, -1.12 * H, cr * 0.55, cr * 0.42, 12), cor)
    if tipo == "cacheado":
        s = ""
        for k in range(11):
            a = math.pi * (0.9 + k * 0.12)
            s += traco.luz_diagonal(_elipse(math.cos(a) * larg * 1.25, -0.5 * H + math.sin(a) * H * 0.62,
                                            0.15 * m["W"], 0.15 * m["W"], 9), cor, contorno=2.6)
        return s
    return ""


def _cabelo_frente(f: dict, m: dict) -> str:
    tipo, cor = f["cabelo"]["tipo"], f["cabelo"]["cor"]
    H, cr = m["H"], m["cr"]
    if tipo == "careca":
        if f["idade"] < 2:
            return ""
        s = ""
        for lado in (-1, 1):
            for k in range(3):
                y0 = -0.64 * H + k * 0.07 * H
                x0 = lado * m["bo"] * 0.98
                s += traco.pena([(x0, y0), (x0 + lado * 0.1 * m["W"], y0 + 0.03 * H), (x0 + lado * 0.02 * m["W"], y0 + 0.08 * H)],
                                4.5, cor)
        return s
    return traco.luz_diagonal(_calota(m, f), cor)


def _chapeu(f: dict, m: dict) -> str:
    tipo = f["chapeu"]
    if not tipo:
        return ""
    W, H, cr = m["W"], m["H"], m["cr"]
    topo = -1.04 * H
    if tipo == "coroa":
        larg = cr * 0.9
        pts = [(-larg, topo + 0.07 * H)]
        for k in range(5):                         # 5 pontas, a do meio mais alta
            xk = -larg + (k + 0.5) * 2 * larg / 5
            pts += [(xk, topo - (0.3 if k == 2 else 0.22) * H), (-larg + (k + 1) * 2 * larg / 5, topo - 0.06 * H)]
        pts[-1] = (larg, topo + 0.07 * H)
        s = traco.luz_diagonal(pts, OURO, suave=False)
        for k, cor in ((-0.55, "#3a7a4a"), (0.0, "#b8324a"), (0.55, "#3a7a4a")):
            s += traco.forma(_elipse(k * larg, topo + 0.0 * H, 0.04 * W, 0.04 * W, 8), cor, contorno=1.8)
        return s
    if tipo == "cartola":
        return (traco.luz_diagonal([(-cr * 0.72, topo + 0.04 * H), (-cr * 0.66, topo - 0.6 * H),
                                    (cr * 0.66, topo - 0.6 * H), (cr * 0.72, topo + 0.04 * H)], "#2a2622", suave=False)
                + traco.forma([(-cr * 1.25, topo + 0.02 * H), (cr * 1.25, topo + 0.02 * H), (cr * 1.25, topo + 0.09 * H),
                               (-cr * 1.25, topo + 0.09 * H)], "#2a2622", suave=False))
    if tipo == "bone":
        return (traco.luz_diagonal([(-cr * 1.08, -0.74 * H), (-cr * 0.6, -1.12 * H), (cr * 0.6, -1.12 * H),
                                    (cr * 1.08, -0.74 * H)], "#c8553d")
                + traco.forma([(-cr * 1.0, -0.76 * H), (cr * 1.0, -0.76 * H), (cr * 0.9, -0.66 * H), (-cr * 0.9, -0.66 * H)],
                              "#c8553d"))
    if tipo == "lenco":
        return traco.luz_diagonal([(-cr * 1.15, -0.55 * H), (-cr * 0.75, -1.1 * H), (cr * 0.75, -1.1 * H),
                                   (cr * 1.15, -0.55 * H), (cr * 0.7, -0.74 * H), (-cr * 0.7, -0.74 * H)], "#c8553d")
    s = ""                                         # touca de cozinheiro
    for k, (dx, r) in enumerate(((-0.55, 0.3), (0.0, 0.38), (0.55, 0.3))):
        s += traco.luz_diagonal(_elipse(dx * cr * 1.3, topo - 0.34 * H - (0.06 * H if k == 1 else 0), r * W, r * W * 0.85, 12),
                                "#f4efe3")
    s += traco.luz_diagonal([(-cr * 1.0, topo + 0.1 * H), (-cr * 0.95, topo - 0.2 * H), (cr * 0.95, topo - 0.2 * H),
                             (cr * 1.0, topo + 0.1 * H)], "#f4efe3", suave=False)
    return s


def _barba(f: dict, m: dict) -> str:
    if not f["barba"]:
        return ""
    W, H, ma, qu = m["W"], m["H"], m["ma"], m["qu"]
    fundo = 0.42 * H if f["barba"] == "longa" else 0.08 * H
    pts = [(-ma * 0.95, -0.36 * H), (-ma * 1.02, -0.15 * H), (-qu * 1.1, fundo * 0.55), (0, fundo), (qu * 1.1, fundo * 0.55),
           (ma * 1.02, -0.15 * H), (ma * 0.95, -0.36 * H), (0.2 * W, -0.26 * H), (0.12 * W, -0.06 * H),
           (-0.12 * W, -0.06 * H), (-0.2 * W, -0.26 * H)]
    return traco.luz_diagonal(pts, f["cabelo"]["cor"])


def _bigode(f: dict, m: dict) -> str:
    if not f["bigode"]:
        return ""
    W, H = m["W"], m["H"]
    cx, cy = 0.01 * W, -0.255 * H
    cor = f["cabelo"]["cor"]
    if f["bigode"] == "fino":
        return (traco.pena([(cx - 0.02 * W, cy), (cx - 0.12 * W, cy + 0.01 * H), (cx - 0.2 * W, cy + 0.04 * H)], 5, cor)
                + traco.pena([(cx + 0.02 * W, cy), (cx + 0.12 * W, cy + 0.01 * H), (cx + 0.2 * W, cy + 0.04 * H)], 5, cor))
    pts = [(cx, cy - 0.03 * H), (cx + 0.14 * W, cy - 0.035 * H), (cx + 0.27 * W, cy + 0.0 * H), (cx + 0.33 * W, cy - 0.06 * H),
           (cx + 0.31 * W, cy + 0.04 * H), (cx + 0.15 * W, cy + 0.045 * H), (cx, cy + 0.02 * H),
           (cx - 0.15 * W, cy + 0.045 * H), (cx - 0.31 * W, cy + 0.04 * H), (cx - 0.33 * W, cy - 0.06 * H),
           (cx - 0.27 * W, cy + 0.0 * H), (cx - 0.14 * W, cy - 0.035 * H)]
    return traco.luz_diagonal(pts, cor, contorno=3.2)


# --------------------------------------------------------------------------- montagem

def svg(f: dict, expressao: str, boca: str | None, piscando: bool, olhar: tuple[float, float] = (0, 0)) -> str:
    """Cabeça inteira (de frente) como <g>. `f` já validada; `boca` = forma de BOCAS (fala) ou None (a da expressão)."""
    if expressao not in EXPRESSOES:
        raise ValueError(f"A expressão '{expressao}' não existe. Use: {', '.join(EXPRESSOES)}.")
    if boca is not None and boca not in BOCAS:
        raise ValueError(f"A boca '{boca}' não existe. Use: {', '.join(BOCAS)}.")
    m = _medidas(f)
    W, H = m["W"], m["H"]
    ey = -0.56 * H
    partes = [
        f'<g data-parte="cabelo_tras">{_cabelo_tras(f, m)}</g>',
        f'<g data-parte="orelha">{_orelhas(f, m)}</g>',
        f'<g data-parte="rosto">{traco.luz_diagonal(_contorno(f, m), f["pele"], contorno=4.6)}</g>',
        _bochechas(f, m, expressao), _rugas(f, m, expressao),
        f'<g data-parte="barba">{_barba(f, m)}</g>',
    ]
    for lado in (-1, 1):
        cx = lado * 0.19 * W
        partes.append(_olho(f, m, cx, ey, lado, expressao, piscando, olhar))
        partes.append(_sobrancelha(f, m, cx, ey, lado, expressao))
    forma_boca = boca or _BOCA_DA_EXPRESSAO[expressao]
    partes.append(f'<g data-parte="boca">{_boca(f, m, forma_boca, expressao)}</g>')
    partes.append(_nariz(f, m))
    partes.append(_bigode(f, m))
    partes.append(f'<g data-parte="cabelo">{_cabelo_frente(f, m)}</g>')
    partes.append(f'<g data-parte="chapeu">{_chapeu(f, m)}</g>')
    return f'<g data-parte="cabeca">{"".join(partes)}</g>'


AMOSTRA_FICHAS = [
    {"id": "rainha", "sexo": "f", "pele": "#f0c7a0", "nariz": "ponta", "chapeu": "coroa", "cilios": True,
     "batom": "#b8324a", "cabelo": {"tipo": "longo", "cor": "#2e2420"},
     "cabeca": {"largura": 0.95, "altura": 1.05, "cranio": 1.0, "bochecha": 0.9, "mandibula": 0.75, "queixo": 0.5}},
    {"id": "cozinheiro", "pele": "#d9a074", "nariz": "batata", "bigode": "farto", "chapeu": "touca_chef", "idade": 2,
     "cabelo": {"tipo": "careca", "cor": "#3b2a1e"},
     "cabeca": {"largura": 1.2, "altura": 1.0, "cranio": 0.8, "bochecha": 1.2, "mandibula": 1.1, "queixo": 0.7}},
    {"id": "menina", "sexo": "f", "idade": 0, "pele": "#a8714f", "nariz": "bola", "olhos": {"tamanho": 1.3, "tipo": "oval"},
     "cabelo": {"tipo": "cacheado", "cor": "#2b1d14"}, "cilios": True,
     "cabeca": {"largura": 1.05, "altura": 0.95, "cranio": 1.1, "bochecha": 1.0, "mandibula": 0.8, "queixo": 0.55}},
    {"id": "vovo", "idade": 3, "pele": "#e9c3a0", "nariz": "gancho", "barba": "longa", "olhos": {"tamanho": 0.9, "tipo": "sonolento"},
     "cabelo": {"tipo": "careca", "cor": "#dcd6cc"},
     "cabeca": {"largura": 0.9, "altura": 1.15, "cranio": 1.05, "bochecha": 0.8, "mandibula": 0.7, "queixo": 0.5}},
]


def amostra(destino: Path | None = None) -> Path:
    larg_cel, alt_cel = 230, 260
    partes = [f'<rect width="{larg_cel * 8}" height="{alt_cel * 4}" fill="#f6efe0"/>']
    for i, ficha in enumerate(AMOSTRA_FICHAS):
        f = validar_ficha(ficha)
        for j, e in enumerate(EXPRESSOES):
            partes.append(f'<g transform="translate({j * larg_cel + 105},{i * alt_cel + 220})">{svg(f, e, None, False)}</g>')
    destino = destino or traco.pasta_amostras() / "cabecas.png"
    traco.raster(traco.svg("".join(partes), larg_cel * 8, alt_cel * 4), larg_cel * 8).save(destino)
    return destino


if __name__ == "__main__" and sys.argv[1:] == ["amostra"]:
    print(amostra())
