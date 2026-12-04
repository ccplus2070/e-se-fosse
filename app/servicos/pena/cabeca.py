"""Cabeça de caricatura por parâmetros: contorno por faixas, rosto em 3/4, expressões e bocas de fala.

A cabeça olha para +x. Origem (0, 0) = onde a cabeça senta no pescoço; a cabeça sobe até y = -H.
Faixas do contorno (fatores de largura): crânio (topo), bochecha, mandíbula, queixo.
"""
from __future__ import annotations

import copy
import math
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
DENTE = "#fffaf0"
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
    H = c["altura"] * 120
    W = c["largura"] * 100
    return {"H": H, "W": W, "fx": 0.10 * W,
            "cr": W / 2 * c["cranio"], "bo": W / 2 * c["bochecha"], "ma": W / 2 * c["mandibula"],
            "qu": W / 2 * c["queixo"] * 0.6}


def _contorno(m: dict) -> list[tuple[float, float]]:
    H, cr, bo, ma, qu = m["H"], m["cr"], m["bo"], m["ma"], m["qu"]
    lado = [(cr * 0.62, -0.985 * H), (cr, -0.80 * H), (bo, -0.47 * H), (ma, -0.22 * H), (qu, -0.03 * H)]
    frente = [(x + m["fx"] * (1 - k / 5), y) for k, (x, y) in enumerate(lado)]     # rosto avança para +x
    tras = [(-x, y) for x, y in reversed(lado)]
    return [(m["fx"] * 0.4, -H)] + frente + [(m["fx"] * 0.2, 0.02 * H)] + tras


def caixa_rosto(f: dict) -> tuple[float, float, float, float]:
    m = _medidas(f)
    larg = max(m["cr"], m["bo"], m["ma"]) + m["fx"] + 0.15 * m["W"]
    topo = -m["H"] * (1.12 if f.get("chapeu") else 1.04)
    return (-larg, topo, 2 * larg, -topo + 0.05 * m["H"])


# --------------------------------------------------------------------------- olhos e sobrancelhas

def _elipse(cx: float, cy: float, rx: float, ry: float, n: int = 14) -> list[tuple[float, float]]:
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _olho(f: dict, m: dict, cx: float, cy: float, esc: float, expressao: str, piscando: bool,
          olhar: tuple[float, float], fora: int) -> str:
    re_ = 0.10 * m["W"] * f["olhos"]["tamanho"] * esc
    tipo = f["olhos"]["tipo"]
    partes: list[str] = []
    feliz = expressao == "alegria"
    if piscando or feliz:
        curva = -1 if feliz else 1          # alegria: ∩ ; piscando: ∪
        partes.append(traco.pena([(cx - re_, cy), (cx, cy + curva * re_ * 0.55), (cx + re_, cy)], 3.4))
        topo = cy
    else:
        arregalado = expressao in ("choque", "medo")
        rx, ry = re_ * (1.3 if arregalado else 1), re_ * 1.25 * (1.3 if arregalado else 1)
        px = cx + re_ * 0.22 + olhar[0] * re_ * 0.35
        py = cy + olhar[1] * re_ * 0.35
        rp = re_ * (0.45 if tipo == "ponto" else 0.42) * (0.7 if arregalado else 1)
        if tipo == "ponto" and not arregalado:
            partes.append(traco.forma(_elipse(px, py, rp, rp * 1.25), TINTA, contorno=0))
        else:
            partes.append(traco.forma(_elipse(cx, cy, rx, ry), BRANCO_OLHO, contorno=2.6))
            partes.append(traco.forma(_elipse(px, py, rp, rp * 1.1), TINTA, contorno=0))
            partes.append(f'<circle cx="{px - rp * 0.35:.1f}" cy="{py - rp * 0.4:.1f}" r="{rp * 0.28:.1f}" fill="{BRANCO_OLHO}"/>')
        topo = cy - ry
        palpebra = None
        if tipo == "sonolento" or expressao == "convencido":
            palpebra = [(cx - rx * 1.1, cy - ry * 1.2), (cx + rx * 1.1, cy - ry * 1.2), (cx + rx * 1.1, cy - ry * 0.05),
                        (cx - rx * 1.1, cy - ry * 0.05)]
        elif expressao == "raiva":       # pálpebra desce para o lado de dentro
            dentro = -fora
            palpebra = [(cx - rx * 1.1, cy - ry * 1.2), (cx + rx * 1.1, cy - ry * 1.2),
                        (cx + rx * 1.1, cy - ry * (0.35 if dentro > 0 else 0.95)),
                        (cx - rx * 1.1, cy - ry * (0.35 if dentro < 0 else 0.95))]
        elif expressao == "tristeza":    # pálpebra desce para o lado de fora
            palpebra = [(cx - rx * 1.1, cy - ry * 1.2), (cx + rx * 1.1, cy - ry * 1.2),
                        (cx + rx * 1.1, cy - ry * (0.45 if fora > 0 else 0.95)),
                        (cx - rx * 1.1, cy - ry * (0.45 if fora < 0 else 0.95))]
        if palpebra:
            partes.append(traco.forma(palpebra, f["pele"], contorno=0, suave=False))
            partes.append(traco.pena([palpebra[3], palpebra[2]], 3.0, suave=False))
            topo = min(palpebra[2][1], palpebra[3][1])
    if f["cilios"]:
        base_x = cx + fora * re_ * 0.75
        cil = []
        for k in range(3):
            ang = math.radians(-60 - k * 22) if fora > 0 else math.radians(-120 + k * 22)
            x0 = base_x - fora * k * re_ * 0.28
            y0 = topo + k * 1.2
            cil.append(traco.pena([(x0, y0), (x0 + math.cos(ang) * re_ * 0.65, y0 + math.sin(ang) * re_ * 0.65)], 2.6))
        partes.append(f'<g data-parte="cilios">{"".join(cil)}</g>')
    return "".join(partes)


def _sobrancelha(f: dict, m: dict, cx: float, cy: float, esc: float, expressao: str, fora: int, tras: bool) -> str:
    re_ = 0.10 * m["W"] * f["olhos"]["tamanho"] * esc
    y = cy - re_ * 1.25 - 0.06 * m["H"]
    incl = float(f["sobrancelha"].get("inclinacao", 0))
    sobe = 0.0
    incl += {"raiva": 9, "tristeza": -8, "medo": -9}.get(expressao, 0)
    sobe += {"choque": 10, "medo": 4, "alegria": 3}.get(expressao, 0)
    if expressao == "convencido" and tras:
        sobe += 7
    meia = re_ * 1.15
    dentro_x, fora_x = cx - fora * meia, cx + fora * meia
    pts = [(dentro_x, y - sobe + incl * 0.6), (cx, y - sobe - 3), (fora_x, y - sobe - incl * 0.15 + 1)]
    return traco.pena(pts, 6.5 * f["sobrancelha"]["grossura"] * esc)


# --------------------------------------------------------------------------- nariz, orelha, boca

def _nariz(f: dict, m: dict) -> str:
    W, H, fx = m["W"], m["H"], m["fx"]
    x, y = fx + 0.25 * W, -0.35 * H
    pele = misturar(f["pele"], "#c0604a", 0.12)
    tipo = f["nariz"]
    if tipo == "bola":
        pts = _elipse(x, y, 0.10 * W, 0.09 * W, 12)
    elif tipo == "ponta":
        pts = [(x - 0.06 * W, y - 0.09 * H), (x + 0.12 * W, y + 0.03 * H), (x - 0.05 * W, y + 0.05 * H)]
    elif tipo == "gancho":
        pts = [(x - 0.06 * W, y - 0.10 * H), (x + 0.10 * W, y - 0.02 * H), (x + 0.12 * W, y + 0.05 * H),
               (x + 0.02 * W, y + 0.05 * H), (x - 0.06 * W, y + 0.04 * H)]
    else:
        pts = [(x - 0.10 * W, y - 0.05 * H), (x, y - 0.11 * H), (x + 0.15 * W, y - 0.04 * H),
               (x + 0.16 * W, y + 0.06 * H), (x + 0.02 * W, y + 0.09 * H), (x - 0.11 * W, y + 0.05 * H)]
    return f'<g data-parte="nariz">{traco.luz_diagonal(pts, pele, contorno=3.2)}</g>'


def _orelha(f: dict, m: dict) -> str:
    W, H = m["W"], m["H"]
    x, y = -m["bo"] * 0.92, -0.47 * H
    pts = _elipse(x, y, 0.08 * W, 0.12 * H, 10)
    return (traco.luz_diagonal(pts, f["pele"], contorno=3.0)
            + traco.linha_fina([(x + 0.03 * W, y - 0.06 * H), (x - 0.03 * W, y), (x + 0.02 * W, y + 0.05 * H)], 2.4))


def boca_do_visema(v: str) -> str:
    return {"A": "a", "E": "e", "O": "o", "M": "m", "X": "fechada"}.get(v, "fechada")


_BOCA_DA_EXPRESSAO = {"neutro": "fechada", "fala": "e", "alegria": "sorriso", "raiva": "careta",
                      "choque": "grito", "tristeza": "fechada", "medo": "o", "convencido": "fechada"}


def _abertura(cx: float, cy: float, rx: float, ry: float, f: dict, dentes: bool = False,
              lingua: bool = False, cantos: float = 0.0) -> str:
    pts = [(cx - rx, cy + cantos), (cx - rx * 0.6, cy - ry * 0.55), (cx, cy - ry * 0.6), (cx + rx * 0.6, cy - ry * 0.55),
           (cx + rx, cy + cantos), (cx + rx * 0.55, cy + ry * 0.9), (cx, cy + ry), (cx - rx * 0.55, cy + ry * 0.9)]
    s = ""
    if f["batom"]:
        s += traco.forma([(cx + (x - cx) * 1.22, cy + (y - cy) * 1.3) for x, y in pts], f["batom"], contorno=2.2)
    cid = "b" + traco._id(tuple(pts))
    s += traco.forma(pts, BOCA_DENTRO, contorno=3.0 if not f["batom"] else 0)
    miolo = ""
    if dentes:
        miolo += f'<rect x="{cx - rx:.1f}" y="{cy - ry:.1f}" width="{2 * rx:.1f}" height="{ry * (1.0 if cantos > 0 else 0.62):.1f}" fill="{DENTE}"/>'
    if lingua:
        miolo += f'<ellipse cx="{cx + rx * 0.1:.1f}" cy="{cy + ry * 0.8:.1f}" rx="{rx * 0.55:.1f}" ry="{ry * 0.45:.1f}" fill="{LINGUA}"/>'
    if miolo:
        s += f'<defs><clipPath id="{cid}"><path d="{traco.caminho(pts)}"/></clipPath></defs><g clip-path="url(#{cid})">{miolo}</g>'
    return s


def _boca(f: dict, m: dict, forma: str, expressao: str) -> str:
    W, H, fx = m["W"], m["H"], m["fx"]
    cx, cy = fx + 0.12 * W, -0.21 * H
    bw = 0.17 * W * f["boca"]["largura"] * (1.1 if f["batom"] else 1.0)
    batom = f["batom"]
    if forma in ("fechada", "m"):
        curva = {"neutro": 0.12, "tristeza": -0.35, "alegria": 0.3, "raiva": -0.15, "medo": -0.2}.get(expressao, 0.08)
        if expressao == "convencido":
            pts = [(cx - bw, cy + 1), (cx, cy + bw * 0.08), (cx + bw, cy - bw * 0.3)]
        else:
            pts = [(cx - bw, cy - curva * bw * 0.5), (cx, cy + curva * bw * 0.5), (cx + bw, cy - curva * bw * 0.5)]
        s = ""
        if batom:
            gx = bw * (0.28 if forma == "m" else 0.22)
            labio = [(pts[0][0], pts[0][1]), (cx - bw * 0.3, pts[1][1] - gx), (cx, pts[1][1] - gx * 0.7),
                     (cx + bw * 0.3, pts[1][1] - gx), (pts[2][0], pts[2][1]), (cx + bw * 0.3, pts[1][1] + gx * 1.2),
                     (cx - bw * 0.3, pts[1][1] + gx * 1.2)]
            s += traco.forma(labio, batom, contorno=2.0)
        return s + traco.pena(pts, 4.2 if forma == "m" else 3.6)
    if forma == "f":
        s = _boca(f, m, "fechada", expressao)
        return s + f'<rect x="{cx - bw * 0.4:.1f}" y="{cy - 1:.1f}" width="{bw * 0.8:.1f}" height="{bw * 0.22:.1f}" fill="{DENTE}" stroke="{TINTA}" stroke-width="1.5"/>'
    if forma == "a":
        return _abertura(cx, cy + bw * 0.25, bw * 0.75, bw * 0.75, f, dentes=True, lingua=True)
    if forma == "e":
        return _abertura(cx, cy + bw * 0.1, bw * 0.8, bw * 0.35, f, dentes=True)
    if forma == "o":
        return _abertura(cx, cy + bw * 0.2, bw * 0.42, bw * 0.48, f)
    if forma == "u":
        return _abertura(cx, cy + bw * 0.1, bw * 0.26, bw * 0.3, f)
    if forma == "sorriso":
        return _abertura(cx, cy, bw * 1.05, bw * 0.65, f, dentes=True, lingua=True, cantos=-bw * 0.35)
    if forma == "grito":
        return _abertura(cx, cy + bw * 0.45, bw * 0.75, bw * 1.1, f, lingua=True)
    # careta: dentes cerrados, cantos para baixo
    s = _abertura(cx, cy + bw * 0.1, bw * 0.95, bw * 0.42, f, dentes=True, cantos=bw * 0.25)
    return s + traco.pena([(cx - bw * 0.8, cy + bw * 0.08), (cx + bw * 0.8, cy + bw * 0.08)], 2.0, suave=False)


# --------------------------------------------------------------------------- cabelo, chapéu, pelos

def _cabelo_tras(f: dict, m: dict) -> str:
    tipo, cor = f["cabelo"]["tipo"], f["cabelo"]["cor"]
    W, H = m["W"], m["H"]
    if tipo == "longo":
        pts = [(-0.05 * W, -1.02 * H), (-0.62 * W, -0.75 * H), (-0.66 * W, -0.05 * H), (-0.48 * W, 0.42 * H),
               (-0.05 * W, 0.30 * H), (0.05 * W, -0.30 * H)]
        return traco.luz_diagonal(pts, cor)
    if tipo == "coque":
        return traco.luz_diagonal(_elipse(-0.22 * W, -1.0 * H, 0.2 * W, 0.17 * W, 12), cor)
    return ""


def _cabelo_frente(f: dict, m: dict) -> str:
    tipo, cor = f["cabelo"]["tipo"], f["cabelo"]["cor"]
    W, H, cr, fx = m["W"], m["H"], m["cr"], m["fx"]
    if tipo == "careca":
        if f["idade"] >= 2:      # tufos de lado
            tufos = ""
            for k in range(3):
                y0 = -0.66 * H + k * 0.07 * H
                tufos += traco.pena([(-cr * 0.98, y0), (-cr * 1.1, y0 + 0.03 * H), (-cr * 1.0, y0 + 0.07 * H)], 4.0, cor)
            return tufos
        return ""
    calota = [(-cr * 1.08, -0.42 * H), (-cr * 1.12, -0.78 * H), (-cr * 0.55, -1.06 * H), (fx * 0.6, -1.08 * H),
              (cr * 0.85 + fx, -0.92 * H), (cr * 1.02 + fx * 0.8, -0.72 * H), (cr * 0.5 + fx, -0.80 * H),
              (0.0, -0.84 * H), (-cr * 0.55, -0.72 * H), (-cr * 0.78, -0.45 * H)]
    s = traco.luz_diagonal(calota, cor)
    if tipo == "cacheado":
        for k in range(9):
            a = math.pi * (1.05 + k * 0.11)
            x, y = math.cos(a) * cr * 1.08 + fx * 0.3, -0.62 * H + math.sin(a) * H * 0.45
            s += traco.luz_diagonal(_elipse(x, y, 0.1 * W, 0.1 * W, 9), cor, contorno=2.4)
    return s


def _chapeu(f: dict, m: dict) -> str:
    tipo = f["chapeu"]
    if not tipo:
        return ""
    W, H, cr, fx = m["W"], m["H"], m["cr"], m["fx"]
    topo = -1.0 * H
    if tipo == "coroa":
        bx, larg = fx * 0.4, cr * 0.95
        pts = [(bx - larg, topo + 0.06 * H), (bx - larg * 1.05, topo - 0.2 * H), (bx - larg * 0.5, topo - 0.08 * H),
               (bx, topo - 0.26 * H), (bx + larg * 0.5, topo - 0.08 * H), (bx + larg * 1.05, topo - 0.2 * H),
               (bx + larg, topo + 0.06 * H)]
        s = traco.luz_diagonal(pts, OURO, suave=False)
        for k, cor in ((-0.5, "#b8324a"), (0.0, "#2d6a8e"), (0.5, "#b8324a")):
            s += traco.forma(_elipse(bx + k * larg, topo - 0.01 * H, 0.035 * W, 0.035 * W, 8), cor, contorno=1.8)
        return s
    if tipo == "cartola":
        return (traco.luz_diagonal([(-cr * 0.7, topo + 0.04 * H), (-cr * 0.62, topo - 0.55 * H),
                                    (cr * 0.7 + fx, topo - 0.55 * H), (cr * 0.78 + fx, topo + 0.04 * H)], "#2a2622", suave=False)
                + traco.forma([(-cr * 1.15, topo + 0.02 * H), (cr * 1.25 + fx, topo + 0.02 * H),
                               (cr * 1.25 + fx, topo + 0.08 * H), (-cr * 1.15, topo + 0.08 * H)], "#2a2622", suave=False))
    if tipo == "bone":
        return (traco.luz_diagonal([(-cr * 1.05, -0.74 * H), (-cr * 0.6, -1.1 * H), (cr * 0.7 + fx, -1.05 * H),
                                    (cr * 1.0 + fx, -0.76 * H)], "#c8553d")
                + traco.forma([(cr * 0.6 + fx, -0.80 * H), (cr * 1.6 + fx, -0.78 * H), (cr * 1.5 + fx, -0.72 * H),
                               (cr * 0.6 + fx, -0.74 * H)], "#c8553d"))
    if tipo == "lenco":
        return traco.luz_diagonal([(-cr * 1.12, -0.6 * H), (-cr * 0.7, -1.06 * H), (cr * 0.7 + fx, -1.06 * H),
                                   (cr * 1.08 + fx, -0.72 * H), (-cr * 0.4, -0.78 * H), (-cr * 1.35, -0.45 * H)], "#c8553d")
    # touca de cozinheiro: faixa + gomos fofos
    s = ""
    for k, (dx, r) in enumerate(((-0.45, 0.32), (0.05, 0.38), (0.5, 0.3))):
        s += traco.luz_diagonal(_elipse(fx * 0.4 + dx * cr * 1.4, topo - 0.32 * H + k % 2 * -0.05 * H, r * W, r * W * 0.9, 12),
                                "#f8f4ea")
    s += traco.luz_diagonal([(-cr * 1.0, topo + 0.08 * H), (-cr * 0.95, topo - 0.2 * H), (cr * 0.95 + fx, topo - 0.2 * H),
                             (cr * 1.0 + fx, topo + 0.08 * H)], "#f8f4ea", suave=False)
    return s


def _pelos(f: dict, m: dict) -> str:
    W, H, fx, ma, qu = m["W"], m["H"], m["fx"], m["ma"], m["qu"]
    cor = f["cabelo"]["cor"]
    s = ""
    if f["barba"]:
        fundo = 0.35 * H if f["barba"] == "longa" else 0.06 * H
        s += traco.luz_diagonal([(-ma * 0.85, -0.42 * H), (-ma, -0.2 * H), (-qu, fundo * 0.6), (fx * 0.3, fundo),
                                 (qu + fx * 0.8, fundo * 0.7), (ma + fx * 0.6, -0.2 * H), (ma * 0.9 + fx, -0.32 * H),
                                 (fx + 0.12 * W, -0.30 * H), (fx - 0.05 * W, -0.15 * H), (-ma * 0.5, -0.30 * H)], cor)
    return s


def _bigode(f: dict, m: dict) -> str:
    if not f["bigode"]:
        return ""
    W, H, fx = m["W"], m["H"], m["fx"]
    cx, cy = fx + 0.14 * W, -0.30 * H
    cor = f["cabelo"]["cor"]
    if f["bigode"] == "fino":
        return traco.pena([(cx - 0.18 * W, cy + 0.03 * H), (cx, cy - 0.01 * H), (cx + 0.18 * W, cy + 0.03 * H)], 4.5, cor)
    pts = [(cx - 0.26 * W, cy + 0.06 * H), (cx - 0.14 * W, cy - 0.04 * H), (cx, cy - 0.02 * H), (cx + 0.15 * W, cy - 0.04 * H),
           (cx + 0.27 * W, cy + 0.06 * H), (cx + 0.12 * W, cy + 0.05 * H), (cx, cy + 0.03 * H), (cx - 0.12 * W, cy + 0.05 * H)]
    return traco.luz_diagonal(pts, cor, contorno=3.0)


def _rugas(f: dict, m: dict) -> str:
    W, H, fx = m["W"], m["H"], m["fx"]
    n = (0, 1, 3, 5)[f["idade"]]
    marcas = [
        [(fx + 0.32 * W, -0.33 * H), (fx + 0.30 * W, -0.25 * H), (fx + 0.33 * W, -0.18 * H)],      # sulco da bochecha
        [(fx + 0.33 * W, -0.60 * H), (fx + 0.40 * W, -0.57 * H)],                                    # pés de galinha
        [(fx + 0.33 * W, -0.53 * H), (fx + 0.40 * W, -0.54 * H)],
        [(fx - 0.15 * W, -0.80 * H), (fx + 0.05 * W, -0.82 * H), (fx + 0.22 * W, -0.80 * H)],      # testa
        [(fx - 0.10 * W, -0.86 * H), (fx + 0.18 * W, -0.86 * H)],
    ]
    return "".join(traco.linha_fina(p, 2.6) for p in marcas[:n])


def _bochechas(f: dict, m: dict, expressao: str) -> str:
    if not (f["sexo"] == "f" or f["idade"] == 0 or expressao == "alegria"):
        return ""
    W, H, fx = m["W"], m["H"], m["fx"]
    cor = misturar(f["pele"], "#e0566a", 0.45)
    return "".join(f'<ellipse cx="{x:.1f}" cy="{-0.33 * H:.1f}" rx="{0.08 * W:.1f}" ry="{0.05 * W:.1f}" fill="{cor}" opacity="0.55"/>'
                   for x in (fx + 0.33 * W, fx - 0.18 * W))


# --------------------------------------------------------------------------- montagem

def svg(f: dict, expressao: str, boca: str | None, piscando: bool, olhar: tuple[float, float] = (0, 0)) -> str:
    """Cabeça inteira como <g>. `f` já validada; `boca` = forma de BOCAS (fala) ou None (a da expressão)."""
    if expressao not in EXPRESSOES:
        raise ValueError(f"A expressão '{expressao}' não existe. Use: {', '.join(EXPRESSOES)}.")
    if boca is not None and boca not in BOCAS:
        raise ValueError(f"A boca '{boca}' não existe. Use: {', '.join(BOCAS)}.")
    m = _medidas(f)
    W, H, fx = m["W"], m["H"], m["fx"]
    ey = -0.55 * H
    olhos = [(fx + 0.17 * W, 1.0, 1, False), (fx - 0.15 * W, 0.86, -1, True)]
    partes = [
        f'<g data-parte="cabelo_tras">{_cabelo_tras(f, m)}</g>',
        f'<g data-parte="orelha">{_orelha(f, m)}</g>',
        f'<g data-parte="rosto">{traco.luz_diagonal(_contorno(m), f["pele"], contorno=4.2)}</g>',
        _bochechas(f, m, expressao), _rugas(f, m),
        f'<g data-parte="barba">{_pelos(f, m)}</g>',
    ]
    for cx, esc, fora, tras in olhos:
        partes.append(_olho(f, m, cx, ey, esc, expressao, piscando, olhar, fora))
        partes.append(_sobrancelha(f, m, cx, ey, esc, expressao, fora, tras))
    partes.append(_nariz(f, m))
    forma_boca = boca or _BOCA_DA_EXPRESSAO[expressao]
    partes.append(f'<g data-parte="boca">{_boca(f, m, forma_boca, expressao)}</g>')
    partes.append(_bigode(f, m))
    partes.append(f'<g data-parte="cabelo">{_cabelo_frente(f, m)}</g>')
    partes.append(f'<g data-parte="chapeu">{_chapeu(f, m)}</g>')
    return f'<g data-parte="cabeca">{"".join(partes)}</g>'


AMOSTRA_FICHAS = [
    {"id": "rainha", "sexo": "f", "pele": "#f0c7a0", "nariz": "ponta", "chapeu": "coroa", "cilios": True,
     "batom": "#b8324a", "cabelo": {"tipo": "coque", "cor": "#8a4b2a"},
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
