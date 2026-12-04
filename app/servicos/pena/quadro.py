"""Monta um quadro: cenário (com vida) → atores e objetos → frente, câmera, desfoque, grão, vinheta e legenda.

Tudo é função de (cena resolvida, t): o mesmo t dá o mesmo quadro.
"""
from __future__ import annotations

import hashlib
import math
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFilter

from ..vetor import fala
from ..vetor.movimentos import suavizar
from . import cabeca, camera, cenario, esqueleto, legenda, objetos, personagem, traco

L, A = 1080, 1920
Y_PE = cenario.CHAO + 190
ESCALA_BASE = 1.25
DESFOQUE_FRENTE = 6
GRAO = 6
VINHETA = 0.18


def _semente(*partes) -> int:
    return int(hashlib.md5(repr(partes).encode()).hexdigest()[:8], 16)


def plano_no_tempo(cena_r: dict, t: float) -> tuple[int, dict]:
    idx = 0
    for i, p in enumerate(cena_r["planos"]):
        if p["inicio"] <= t:
            idx = i
    return idx, cena_r["planos"][idx]


def _piscando(aid: str, t: float) -> bool:
    import random
    rng = random.Random(f"pisca:{aid}")
    te = rng.uniform(0.5, 2.5)
    while te <= t:
        if t - te < 0.12:
            return True
        te += rng.uniform(2.5, 4.5)
    return False


def _boca(cena_r: dict, plano: dict, aid: str, t: float) -> str | None:
    if plano["fala"].get("quem", "narrador") != aid:
        return None
    for a, b, w in plano["palavras"]:
        if a <= t <= b:
            return cabeca.boca_do_visema(fala.boca(w, b - a, t - a))
    ini, fim = plano["fala_inicio"], plano["fala_inicio"] + plano["fala_dur"]
    return "fechada" if ini <= t <= fim else None


def _x_px(ator: dict) -> float:
    return ator["x"] * L


def ator_no_tempo(cena_r: dict, plano: dict, ator: dict, t: float) -> dict:
    """Pose, expressão, boca, piscar, olhar e objeto de um ator no segundo t."""
    aid = ator["id"]
    atos = ator.get("atos", [])
    pose = esqueleto.pose_no_tempo(atos, t)
    x = _x_px(ator)
    andar = ator.get("andar")
    if andar:                     # anda de "de" até x durante a primeira metade do plano
        u = (t - plano["inicio"]) / max(0.01, (plano["fim"] - plano["inicio"]) * 0.5)
        if u < 1:
            x = (andar["de"] + (ator["x"] - andar["de"]) * suavizar("inOut", u)) * L
            pose = esqueleto.andar(t)
    pose = esqueleto.respirar(pose, t, _semente(aid))
    expressao = "neutro"
    for ato in atos:
        if ato["t"] <= t and ato.get("expressao"):
            expressao = ato["expressao"]
    quem = plano["fala"].get("quem", "narrador")
    olhar = (0.0, 0.0)
    if quem != aid:
        falante = next((a for a in plano["atores"] if a["id"] == quem), None)
        if falante:
            olhar = (0.6 if _x_px(falante) > x else -0.6, 0.0)
    objeto = None
    for o in plano.get("objetos", []):
        if o.get("na_mao") == aid and o["entra_t"] <= t:
            objeto, lado = o["tipo"], o.get("lado", "d")
            break
    return {"pose": pose, "expressao": expressao, "boca": _boca(cena_r, plano, aid, t), "piscando": _piscando(aid, t),
            "olhar": olhar, "objeto": objeto, "lado": lado if objeto else "d", "x": x}


def _escala(ator: dict) -> float:
    return ESCALA_BASE * float(ator.get("escala", 1.0))


def _foco(cena_r: dict, plano: dict, t: float, estados: dict) -> tuple[float, float]:
    atores = plano["atores"]
    if plano["enquadramento"] == "objeto":
        for o in plano.get("objetos", []):
            if o.get("na_mao") and o["na_mao"] in estados:
                e = estados[o["na_mao"]]
                f = cena_r["fichas"][o["na_mao"]]
                ator = next(a for a in atores if a["id"] == o["na_mao"])
                hx, hy, _ = personagem.mao_absoluta(f, e["pose"], e["lado"], ator["virado"])
                return e["x"] + hx * _escala(ator), Y_PE + hy * _escala(ator)
            if not o.get("na_mao"):
                return o.get("x", 0.5) * L, o.get("y", 0.75) * A
    alvo = plano.get("foco")
    escolhidos = [a for a in atores if a["id"] == alvo] or atores
    if not escolhidos:
        return L / 2, A / 2
    pts = []
    for a in escolhidos:
        f = cena_r["fichas"][a["id"]]
        x, y, w, h = personagem.caixa_rosto(f, estados[a["id"]]["pose"], a["virado"])
        s = _escala(a)
        pts.append((estados[a["id"]]["x"] + (x + w / 2) * s, Y_PE + (y + h / 2) * s))
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _objeto_solto(o: dict, t: float) -> str:
    u = (t - o["entra_t"]) / 0.3
    if u < 0:
        return ""
    esc = float(o.get("escala", 1.0)) * (suavizar("back", u) if u < 1 else 1.0)
    return objetos.solto(o["tipo"], o.get("x", 0.5) * L, o.get("y", Y_PE / A) * A, max(0.001, esc))


def legenda_no_tempo(cena_r: dict, t: float) -> str | None:
    _, p = plano_no_tempo(cena_r, t)
    gs = legenda.grupos(p["palavras"])
    for i, (a, b, txt) in enumerate(gs):
        fim = gs[i + 1][0] if i + 1 < len(gs) else b + 0.3
        if a <= t < fim:
            return txt
    return None


def svg_do_quadro(cena_r: dict, t: float, largura: int) -> tuple[str, str, str, dict]:
    idx, p = plano_no_tempo(cena_r, t)
    altura = int(round(largura * A / L))
    camadas = cenario.camadas(p["cenario"], p["luz"], cena_r["paleta"], cena_r["semente"] + idx, t)
    vida = cenario.vida(p["cenario"], p["luz"], t, cena_r["semente"] + idx)
    estados = {a["id"]: ator_no_tempo(cena_r, p, a, t) for a in p["atores"]}
    foco = _foco(cena_r, p, t, estados)
    est = camera.estado(p, t, foco)
    vb = camera.enquadrar(est)
    atores_svg, rostos = "", []
    k = largura / vb[2]
    for a in p["atores"]:
        e = estados[a["id"]]
        f = cena_r["fichas"][a["id"]]
        s = _escala(a)
        atores_svg += (f'<g transform="translate({e["x"]:.1f},{Y_PE}) scale({s:.3f})">'
                       + personagem.svg(f, e["pose"], e["expressao"], e["boca"], e["piscando"], a["virado"],
                                        objeto=e["objeto"], lado_objeto=e["lado"], olhar=e["olhar"]) + "</g>")
        x, y, w, h = personagem.caixa_rosto(f, e["pose"], a["virado"])
        rostos.append(((e["x"] + x * s - vb[0]) * k, (Y_PE + y * s - vb[1]) * k, w * s * k, h * s * k))
    caixas_obj = []
    for o in p.get("objetos", []):
        if o.get("na_mao") and o["na_mao"] in estados and estados[o["na_mao"]]["objeto"]:
            e = estados[o["na_mao"]]
            ator = next(a for a in p["atores"] if a["id"] == o["na_mao"])
            s = _escala(ator)
            hx, hy, _ = personagem.mao_absoluta(cena_r["fichas"][ator["id"]], e["pose"], e["lado"], ator["virado"])
            oe = s * objetos.ESCALA_NA_MAO.get(o["tipo"], 1.0)
            cx, cy = e["x"] + hx * s, Y_PE + hy * s
        elif not o.get("na_mao") and t >= o["entra_t"]:
            atores_svg += _objeto_solto(o, t)
            oe = float(o.get("escala", 1.0))
            cx, cy = o.get("x", 0.5) * L, o.get("y", Y_PE / A) * A
        else:
            continue
        bx, by, bw, bh = objetos.caixa(o["tipo"])
        caixas_obj.append(((cx + bx * oe - vb[0]) * k, (cy + by * oe - vb[1]) * k, bw * oe * k, bh * oe * k))
    doc = lambda conteudo: traco.svg(conteudo, largura, altura, vb)   # noqa: E731
    info = {"plano": idx, "camera": est, "foco": foco, "rostos": rostos, "objetos": caixas_obj, "viewbox": vb, "estados": estados}
    return (doc(camadas["ceu"] + camadas["fundo"] + vida + camadas["meio"]), doc(atores_svg), doc(camadas["frente"]), info)


@lru_cache(maxsize=4)
def _vinheta(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2)
    return (1 - VINHETA * np.clip((d - 0.45) / 0.55, 0, 1) ** 1.6)[..., None]


def quadro(cena_r: dict, t: float, largura: int, com_legenda: bool = True) -> Image.Image:
    """O quadro final (RGB) no segundo t, com `largura` px (altura proporcional a 9:16). Sem legenda serve de capa."""
    fundo_svg, atores_svg, frente_svg, info = svg_do_quadro(cena_r, t, largura)
    k = largura / L
    fundo = traco.raster(fundo_svg, largura)
    if info["camera"]["desfoque_fundo"]:
        fundo = fundo.filter(ImageFilter.GaussianBlur(info["camera"]["desfoque_fundo"] * k))
    img = Image.alpha_composite(fundo, traco.raster(atores_svg, largura))
    frente = traco.raster(frente_svg, largura)
    if frente.getbbox():
        img = Image.alpha_composite(img, frente.filter(ImageFilter.GaussianBlur(DESFOQUE_FRENTE * k)))
    img = img.convert("RGB")
    borrao = info["camera"]["borrao"]
    if borrao > 0:
        img = img.filter(ImageFilter.BoxBlur(borrao * 14 * k))
    arr = np.asarray(img).astype(np.float32)
    rng = np.random.default_rng(_semente(cena_r["semente"], int(round(t * 30))))
    arr += rng.normal(0, GRAO, arr.shape[:2])[..., None]
    arr *= _vinheta(arr.shape[1], arr.shape[0])
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    txt = legenda_no_tempo(cena_r, t) if com_legenda else ""
    if txt:
        legenda.desenhar(img, txt, info["rostos"])
    return img


AMOSTRA_CENA = {
    "titulo": "Amostra", "semente": 2, "paleta": ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"],
    "elenco": [
        {**cabeca.AMOSTRA_FICHAS[0], "corpo": "medio",
         "roupa": {"cor": "#3d4a9a", "cor2": "#e0b23a", "padrao": "flores", "gola": "redonda", "comprimento": "vestido"}},
        {**cabeca.AMOSTRA_FICHAS[1], "corpo": "grande",
         "roupa": {"cor": "#f1ece0", "cor2": "#39405e", "padrao": "liso", "gola": "v", "comprimento": "curto"}}],
    "planos": [
        {"fala": {"quem": "narrador", "texto": "A rainha entrou na cozinha."}, "cenario": "cozinha", "enquadramento": "aberto",
         "atores": [{"id": "rainha", "x": 0.32, "andar": {"de": -0.1}}, {"id": "cozinheiro", "x": 0.72, "virado": "esq"}]},
        {"fala": {"quem": "rainha", "texto": "Que cheiro é esse?"}, "cenario": "cozinha", "enquadramento": "medio",
         "foco": "rainha", "atores": [{"id": "rainha", "x": 0.4, "atos": [{"quando": 0, "pose": "maos_na_cintura",
                                                                          "expressao": "convencido"}]}]},
        {"fala": {"quem": "cozinheiro", "texto": "Sopa de coroa, Majestade!"}, "cenario": "cozinha",
         "enquadramento": "close", "foco": "cozinheiro", "camera": {"soco": "@coroa"},
         "atores": [{"id": "cozinheiro", "x": 0.55, "virado": "esq",
                     "atos": [{"quando": 0, "pose": "segura", "expressao": "alegria"}]}],
         "objetos": [{"tipo": "concha", "na_mao": "cozinheiro", "entra": 0}]},
        {"fala": {"quem": "rainha", "texto": "MINHA COROA?!"}, "cenario": "sala_trono", "enquadramento": "reacao",
         "foco": "rainha", "atores": [{"id": "rainha", "x": 0.5, "atos": [{"quando": 0, "pose": "susto", "expressao": "choque"}]}]},
        {"fala": {"quem": "narrador", "texto": "A coroa boiava na panela."}, "cenario": "cozinha", "enquadramento": "objeto",
         "atores": [], "objetos": [{"tipo": "coroa", "x": 0.5, "y": 0.62, "entra": 0.1, "escala": 2.0}]},
        {"fala": {"quem": "rainha", "texto": "Argh! Cozinheiro!"}, "cenario": "sala_trono", "luz": "noite",
         "enquadramento": "medio", "foco": "rainha",
         "atores": [{"id": "rainha", "x": 0.38, "atos": [{"quando": 0, "pose": "bravo", "expressao": "raiva"}]},
                    {"id": "cozinheiro", "x": 0.75, "virado": "esq", "atos": [{"quando": 0.3, "pose": "encolhe",
                                                                             "expressao": "medo"}]}]},
    ],
}


def amostra(destino=None):
    from . import cena as cena_mod
    durs = [1.8, 1.4, 1.9, 1.2, 1.7, 1.6]
    r = cena_mod.resolver(AMOSTRA_CENA, [None] * len(durs), durs)
    larg = 360
    quadros = [quadro(r, p["fala_inicio"] + p["fala_dur"] * 0.45, larg) for p in r["planos"]]
    folha = Image.new("RGB", (larg * 3, int(larg * A / L) * 2), "#000000")
    for i, q in enumerate(quadros):
        folha.paste(q, ((i % 3) * larg, (i // 3) * q.height))
    destino = destino or traco.pasta_amostras() / "quadros.png"
    folha.save(destino)
    return destino


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["amostra"]:
        print(amostra())
