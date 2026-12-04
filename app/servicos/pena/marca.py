"""Marca dos canais desenhada pelo próprio motor: banner, avatar e modelos de capa.

Tudo sai do mesmo traço torto das personagens. O banner tem 2560x1440 e guarda título e rostos na área
que aparece em qualquer aparelho (1546x423 no meio). O avatar tem 800x800 e funciona recortado em círculo.
As capas (1080x1920) são feitas de um quadro da PRÓPRIA cena do vídeo, sem legenda: cada vídeo, uma capa.
"""
from __future__ import annotations

import math
import random
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import cabeca, cenario, esqueleto, objetos, personagem, quadro as quadro_mod, traco
from .cabeca import _elipse
from .cenario import _ret, _torto, casa, arvore, colina, cerca, nuvem, sol
from .paleta import TINTA, misturar

BANNER = (2560, 1440)
SEGURA = (507, 508, 1546, 423)          # x, y, largura, altura: o que aparece até no celular
AVATAR = 800
CAPA = (1080, 1920)
LAYOUTS = ("rosto", "duelo", "objeto")

CANAIS: dict[str, dict] = {
    "nanquim": {"nome": "Causos Tortos", "linhas": ("CAUSOS", "TORTOS"),
                "paleta": ["#7a2e3a", "#d9a43a", "#3f6b5a", "#c9b48a", "#f0e2c2"]},
    "criando": {"nome": "O Que Vai Virar?", "linhas": ("O QUE VAI", "VIRAR?"),
                "paleta": ["#2f6f86", "#e2733a", "#7aa95c", "#d8cfb8", "#f3ead2"]},
}


def _rgb(h: str) -> tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# --------------------------------------------------------------------------- letreiro torto

def _fonte(tamanho: int) -> ImageFont.FreeTypeFont:
    for alvo in (Path("C:/Windows/Fonts/impact.ttf"), Path("/usr/share/fonts/truetype/msttcorefonts/Impact.ttf")):
        if alvo.exists():
            return ImageFont.truetype(str(alvo), tamanho)
    from ..montagem import _fonte as fonte_painel
    return fonte_painel(tamanho)


def letreiro(texto: str, altura: int, cor: str, sombra: str, semente: str) -> Image.Image:
    """Uma linha de letras desencontradas: cada uma gira, sobe e desce um pouco. Contorno de tinta e sombra."""
    rng = random.Random(f"letreiro:{semente}:{texto}")
    letras: list[tuple[Image.Image, int]] = []
    for ch in texto:
        if ch == " ":
            letras.append((Image.new("RGBA", (int(altura * 0.28), 1)), 0))
            continue
        tam = int(altura * rng.uniform(0.9, 1.08))
        f = _fonte(tam)
        borda = max(3, int(tam * 0.075))
        caixa = f.getbbox(ch, stroke_width=borda)
        w, h = caixa[2] - caixa[0], caixa[3] - caixa[1]
        desloc = int(tam * 0.07)
        im = Image.new("RGBA", (w + desloc + 4, h + desloc + 4), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        orig = (-caixa[0] + 2, -caixa[1] + 2)
        d.text((orig[0] + desloc, orig[1] + desloc), ch, font=f, fill=_rgb(sombra), stroke_width=borda,
               stroke_fill=_rgb(TINTA))
        d.text(orig, ch, font=f, fill=_rgb(cor), stroke_width=borda, stroke_fill=_rgb(TINTA))
        im = im.rotate(rng.uniform(-8, 8), resample=Image.BICUBIC, expand=True)
        letras.append((im, int(altura * rng.uniform(-0.07, 0.07))))
    sobra = int(altura * 0.2)
    larg = sum(im.width for im, _ in letras) - int(altura * 0.04) * (len(letras) - 1)
    alt = max(im.height for im, _ in letras) + 2 * sobra
    saida = Image.new("RGBA", (max(1, larg), alt), (0, 0, 0, 0))
    x = 0
    for im, dy in letras:
        saida.alpha_composite(im, (x, (alt - im.height) // 2 + dy))
        x += im.width - int(altura * 0.04)
    return saida.crop(saida.getbbox() or (0, 0, 1, 1))


def titulo(linhas: tuple[str, ...], largura_max: int, altura_max: int, cor: str, sombra: str,
           semente: str) -> Image.Image:
    """As linhas do título empilhadas e tortas, no maior tamanho que couber na caixa."""
    alt = altura_max
    while True:
        ims = [letreiro(l, alt, cor, sombra, semente) for l in linhas]
        w = max(i.width for i in ims)
        h = sum(i.height for i in ims) - int(alt * 0.12) * (len(ims) - 1)
        if (w <= largura_max and h <= altura_max) or alt < 20:
            break
        alt = int(alt * min(0.95, max(largura_max / w, altura_max / h) * 0.99))
    saida = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    rng = random.Random(f"titulo:{semente}")
    for im in ims:
        x = (w - im.width) // 2 + int(rng.uniform(-0.04, 0.04) * w)
        saida.alpha_composite(im, (max(0, min(w - im.width, x)), y))
        y += im.height - int(alt * 0.12)
    return saida


# --------------------------------------------------------------------------- acabamento

def _papel(img: Image.Image, semente: str, grao: float = 7.0) -> Image.Image:
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    rng = np.random.default_rng(zlib.crc32(semente.encode()))
    arr += rng.normal(0, grao, arr.shape[:2])[..., None]
    arr *= quadro_mod._vinheta(arr.shape[1], arr.shape[0])
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _raios(cx: float, cy: float, r: float, n: int, a: str, b: str, semente: str) -> str:
    """Leque de raios tortos atrás do assunto (cartaz antigo)."""
    rng = random.Random(f"raios:{semente}")
    s = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{a}"/>'
    for k in range(0, n, 2):
        a0, a1 = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        pts = [(cx, cy)] + [(cx + math.cos(t) * r * rng.uniform(0.96, 1.04), cy + math.sin(t) * r * rng.uniform(0.96, 1.04))
                            for t in (a0, (a0 + a1) / 2, a1)]
        s += f'<path d="M{" L".join(f"{x:.1f} {y:.1f}" for x, y in pts)} Z" fill="{b}"/>'
    return s


def _faixa(cx: float, cy: float, w: float, h: float, cor: str) -> str:
    """Faixa de pano ondulada com pontas dobradas, onde o título assenta."""
    pts = [(cx - w / 2 + w * k / 6, cy - h / 2 + 22 * math.sin(k * 1.4)) for k in range(7)]
    pts += [(cx - w / 2 + w * k / 6, cy + h / 2 + 22 * math.sin(k * 1.4 + 0.6)) for k in range(6, -1, -1)]
    ponta_e = [(cx - w / 2 + 30, cy - h / 2 + 50), (cx - w / 2 - 120, cy - h / 2 + 40), (cx - w / 2 - 60, cy + 10),
               (cx - w / 2 - 130, cy + h / 2 + 50), (cx - w / 2 + 30, cy + h / 2 + 30)]
    ponta_d = [(2 * cx - x, y) for x, y in ponta_e]
    escuro = misturar(cor, TINTA, 0.35)
    return (traco.luz_diagonal(_torto(ponta_e, 8, "fe"), escuro, suave=False)
            + traco.luz_diagonal(_torto(ponta_d, 8, "fd"), escuro, suave=False)
            + traco.luz_diagonal(_torto(pts, 6, "faixa"), cor))


def _boneco(ficha: dict, x: float, pe: float, esc: float, pose: str, expr: str, virado: str,
            objeto: str | None = None) -> str:
    f = cabeca.validar_ficha(ficha)
    return (f'<g transform="translate({x:.1f},{pe:.1f}) scale({esc})">'
            f'{personagem.svg(f, esqueleto.POSES[pose], expr, None, False, virado, objeto=objeto)}</g>')


def _topo_da_cabeca(ficha: dict, pose: str, virado: str) -> float:
    f = cabeca.validar_ficha(ficha)
    return personagem.caixa_rosto(f, esqueleto.POSES[pose], virado)[1]


def _escala_para_caber(ficha: dict, pose: str, pe: float, topo_min: float) -> float:
    """Escala para a cabeça (com chapéu) não passar de `topo_min`."""
    alto = -_topo_da_cabeca(ficha, pose, "dir")
    return (pe - topo_min) / alto


# --------------------------------------------------------------------------- elenco de cada canal

def _elenco(canal: str) -> list[dict]:
    from .personagem import AMOSTRA_ELENCO
    rainha, cozinheiro, menina, vovo = AMOSTRA_ELENCO
    if canal == "nanquim":
        return [rainha, cozinheiro]
    return [menina, vovo]


# --------------------------------------------------------------------------- banners

def _fundo_vila(p: list[str], w: int, h: int, semente: str) -> str:
    rng = random.Random(f"vila:{semente}")
    base = 1130
    s = f'<rect width="{w}" height="{h}" fill="{misturar(p[4], "#bcd8e8", 0.35)}"/>'
    s += sol(2230, 250, 110) + nuvem(380, 230, 1.3) + nuvem(1500, 170, 1.0) + nuvem(2500, 420, 0.9)
    kx = w / cenario.L
    s += f'<g transform="scale({kx:.4f},0.8)">{colina(base / 0.8 - 330, misturar(p[2], p[4], 0.35), rng, 50)}</g>'
    x, k = -60.0, 0
    cores = [p[3], p[0], p[4], p[1], p[2]]
    while x < w:
        cw = rng.uniform(210, 290)
        s += casa(x, base, cw, rng.uniform(300, 430), cores[k % 5], cores[(k + 2) % 5])
        if k % 3 == 1:
            s += arvore(x + cw + 15, base + 10, 0.95, misturar(p[2], TINTA, 0.15))
        x += cw + rng.uniform(25, 60)
        k += 1
    s += traco.forma([(-20, base - 6), (w + 20, base - 18), (w + 20, h + 20), (-20, h + 20)],
                     misturar(p[3], "#9a8f80", 0.4), contorno=4)
    s += cerca(base + 60, misturar(p[1], cenario.MADEIRA, 0.4), 0, 520) + cerca(base + 60, misturar(p[1], cenario.MADEIRA, 0.4),
                                                                              2040, w)
    s = cenario._tingir(s, p[4], 0.18)
    return s


def _fundo_oficina(p: list[str], w: int, h: int, semente: str) -> str:
    rng = random.Random(f"oficina:{semente}")
    s = f'<rect width="{w}" height="{h}" fill="{misturar(p[0], p[4], 0.25)}"/>'
    x = 0.0
    while x < w:                                                  # tábuas tortas na parede
        x += rng.uniform(90, 150)
        s += traco.linha_fina([(x, 0), (x + rng.uniform(-20, 20), h / 2), (x + rng.uniform(-14, 14), h)], 3.0)
    s += _raios(w / 2, 720, 1500, 36, misturar(p[0], p[4], 0.25), misturar(p[0], p[4], 0.4), semente)
    voando = [("peca_engrenagem", 300, 330, 1.6, 10), ("ovo", 2290, 300, 1.8, -14), ("pena", 470, 1040, 1.6, -30),
              ("asa", 2080, 1050, 1.1, 12), ("livro", 2420, 760, 1.2, 9), ("carta", 140, 720, 1.3, -10),
              ("peca_engrenagem", 2230, 610, 0.9, 30), ("xicara", 820, 230, 1.1, 8), ("lupa", 1760, 230, 1.0, -40)]
    for nome, ox, oy, e, r in voando:
        # trilha pontilhada torta até o meio: as peças vão virar alguma coisa
        mx, my = (ox + w / 2) / 2 + rng.uniform(-120, 120), (oy + 720) / 2 + rng.uniform(-90, 90)
        alvo = (w / 2 + (ox - w / 2) * 0.42, 720 + (oy - 720) * 0.42)
        pts = traco.amostrar([(ox, oy), (mx, my), alvo], fechada=False, suave=True)
        s += "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{TINTA}" opacity="0.45"/>'
                     for px, py in pts[2:-1:3])
        s += objetos.solto(nome, ox, oy, e, r)
    s += cenario.bancada(-40, 1230, w + 80, cenario.MADEIRA)
    return cenario._tingir(s, p[4], 0.12)


def banner(canal: str) -> Image.Image:
    c = CANAIS[canal]
    p = c["paleta"]
    w, h = BANNER
    sx, sy, sw, sh = SEGURA
    a, b = _elenco(canal)
    if canal == "nanquim":
        fundo = _fundo_vila(p, w, h, canal)
        pe = 1360
        ea = _escala_para_caber(a, "segura", pe, sy + 20)
        eb = _escala_para_caber(b, "segura", pe, sy + 20)
        bonecos = (_boneco(a, sx + 170, pe, ea, "segura", "convencido", "dir", "galinha")
                   + _boneco(b, sx + sw - 170, pe, eb, "segura", "alegria", "esq", "concha"))
        cor_faixa, cor_txt, cor_sombra = p[0], p[1], misturar(p[0], TINTA, 0.4)
    else:
        fundo = _fundo_oficina(p, w, h, canal)
        pe = 1380
        ea = _escala_para_caber(a, "segura", pe, sy + 40)
        eb = _escala_para_caber(b, "conta_dedos", pe, sy + 10)
        bonecos = (_boneco(a, sx + 170, pe, ea, "segura", "choque", "dir", "lupa")
                   + _boneco(b, sx + sw - 170, pe, eb, "conta_dedos", "convencido", "esq"))
        cor_faixa, cor_txt, cor_sombra = p[1], p[4], p[0]
    faixa = _faixa(w / 2, sy + sh / 2, 1000, 330, cor_faixa)
    img = traco.raster(traco.svg(fundo + faixa + bonecos, w, h), w)
    t = titulo(c["linhas"], 900, sh - 40, cor_txt, cor_sombra, canal)
    img.alpha_composite(t, (int(w / 2 - t.width / 2), int(sy + sh / 2 - t.height / 2)))
    return _papel(img, f"banner:{canal}")


# --------------------------------------------------------------------------- avatares

def avatar(canal: str) -> Image.Image:
    p = CANAIS[canal]["paleta"]
    n = AVATAR
    if canal == "nanquim":
        rainha = cabeca.validar_ficha(_elenco(canal)[0])
        miolo = (_raios(n / 2, n / 2, n * 0.75, 28, p[1], misturar(p[1], p[0], 0.25), canal)
                 + f'<g transform="translate({n / 2:.0f},{n * 0.86:.0f}) scale(3.25)">'
                 f'{cabeca.svg(rainha, "convencido", None, False, (0.3, 0))}</g>')
    else:
        interrog = [(-120, -150), (-95, -240), (0, -290), (110, -245), (130, -150), (60, -70), (0, -10), (-4, 60)]
        miolo = (_raios(n / 2, n / 2, n * 0.75, 28, p[0], misturar(p[0], p[4], 0.2), canal)
                 + f'<g transform="translate({n / 2:.0f},{n / 2 + 60:.0f})">'
                 + traco.pena(_torto(interrog, 6, "q"), 150, TINTA)
                 + traco.pena(_torto(interrog, 6, "q"), 112, p[1])
                 + traco.linha_fina([(-80, -200), (-20, -250), (50, -240)], 10)
                 + objetos.solto("peca_engrenagem", 0, 170, 2.0, 12)
                 + objetos.solto("ovo", -230, 120, 1.4, -20) + objetos.solto("pena", 240, 80, 1.5, 25)
                 + "</g>")
    img = traco.raster(traco.svg(f'<rect width="{n}" height="{n}" fill="{p[4]}"/>' + miolo, n, n), n)
    return _papel(img, f"avatar:{canal}", grao=6)


# --------------------------------------------------------------------------- capas

def _seta(x0: float, y0: float, x1: float, y1: float, cor: str) -> str:
    """Seta torta e gorda apontando para (x1, y1)."""
    mx, my = (x0 + x1) / 2 + (y1 - y0) * 0.25, (y0 + y1) / 2 - (x1 - x0) * 0.25
    corpo = traco.pena([(x0, y0), (mx, my), (x1, y1)], 46, TINTA) + traco.pena([(x0, y0), (mx, my), (x1, y1)], 30, cor)
    a = math.atan2(y1 - my, x1 - mx)
    ponta = [(x1 + math.cos(a) * 60, y1 + math.sin(a) * 60), (x1 + math.cos(a + 2.3) * 70, y1 + math.sin(a + 2.3) * 70),
             (x1 + math.cos(a - 2.3) * 70, y1 + math.sin(a - 2.3) * 70)]
    return corpo + traco.forma(_torto(ponta, 5, "seta"), cor, contorno=6, suave=False)


def _balao(cx: float, cy: float, r: float, cor: str) -> str:
    """Balão de estouro (onomatopeia)."""
    pts = [(cx + math.cos(k * math.pi / 9) * r * (1.0 if k % 2 == 0 else 0.68),
            cy + math.sin(k * math.pi / 9) * r * 0.75 * (1.0 if k % 2 == 0 else 0.68)) for k in range(18)]
    return traco.forma(_torto(pts, 6, "balao"), cor, contorno=6, suave=False)


def capa(canal: str, layout: str, quadro_img: Image.Image, linhas: tuple[str, ...],
         rosto: tuple[float, float, float, float] | None = None, alvo: tuple[float, float] | None = None,
         grito: str = "") -> Image.Image:
    """Capa vertical feita de um quadro da cena (sem legenda). `rosto`: caixa em px para o layout "rosto";
    `alvo`: ponto em px que a seta aponta no layout "objeto"; `grito`: onomatopeia do layout "duelo"."""
    if layout not in LAYOUTS:
        raise ValueError(f"O layout '{layout}' não existe. Use: {', '.join(LAYOUTS)}.")
    c = CANAIS[canal]
    p = c["paleta"]
    W, H = CAPA
    img = quadro_img.convert("RGB").resize((W, int(quadro_img.height * W / quadro_img.width)))
    if layout == "rosto" and rosto:
        x, y, w, h = rosto
        k = min(2.0, W * 0.8 / max(w, 1))                     # rosto grande, ocupando o miolo
        cx, cy = x + w / 2, y + h / 2
        img = img.resize((int(img.width * k), int(img.height * k)))
        cx, cy = cx * k, cy * k
        esq = int(min(max(cx - W / 2, 0), img.width - W))
        topo = int(min(max(cy - H * 0.52, 0), img.height - H))
        img = img.crop((esq, topo, esq + W, topo + H))
    img = img.crop((0, 0, W, H)).convert("RGBA")
    deco = ""
    cor_t, sombra_t = (p[1], p[0]) if canal == "nanquim" else (p[4], p[1])
    if layout == "duelo":
        deco += traco.forma(_torto([(-20, 1500), (W + 20, 1350), (W + 20, 1550), (-20, 1700)], 6, "diag"), p[0], contorno=6,
                            suave=False)
        if grito:
            deco += _balao(W * 0.74, 470, 210, p[1])
    if layout == "objeto" and alvo:
        deco += _seta(W * 0.14, H * 0.34, alvo[0] - 210, alvo[1] - 230, "#d8322e")
    moldura = (f'<path d="M0 0 H{W} V{H} H0 Z M30 34 L{W - 28} 26 L{W - 36} {H - 30} L26 {H - 38} Z" '
               f'fill="{p[0] if canal == "nanquim" else p[1]}" fill-rule="evenodd" stroke="{TINTA}" stroke-width="8"/>')
    img.alpha_composite(traco.raster(traco.svg(deco + moldura, W, H), W))
    t = titulo(linhas, W - 140, 520 if layout != "duelo" else 330, cor_t, sombra_t, f"capa:{canal}:{layout}")
    ty = {"rosto": 90, "duelo": 1525 - t.height // 2, "objeto": 90}[layout]
    img.alpha_composite(t, ((W - t.width) // 2, ty))
    if layout == "duelo" and grito:
        g = letreiro(grito, 150, "#fbf3e0", "#d8322e", f"grito:{canal}")
        img.alpha_composite(g, (int(W * 0.74 - g.width / 2), int(470 - g.height / 2)))
    selo = letreiro(c["nome"].upper(), 58, p[4], p[0] if canal == "criando" else p[2], f"selo:{canal}")
    img.alpha_composite(selo, ((W - selo.width) // 2, H - selo.height - 70))
    return _papel(img, f"capa:{canal}:{layout}", grao=5)


# --------------------------------------------------------------------------- amostra

CENA_CRIANDO = {
    "titulo": "Amostra criando", "semente": 5, "paleta": CANAIS["criando"]["paleta"],
    "elenco": [], "planos": [
        {"fala": {"quem": "narrador", "texto": "Uma engrenagem, um ovo e uma pena."}, "cenario": "oficina",
         "enquadramento": "close", "foco": "menina",
         "atores": [{"id": "menina", "x": 0.45, "atos": [{"quando": 0, "pose": "segura", "expressao": "choque"}]}],
         "objetos": [{"tipo": "lupa", "na_mao": "menina", "entra": 0}]},
        {"fala": {"quem": "vovo", "texto": "Isso vai virar um pássaro!"}, "cenario": "oficina", "enquadramento": "medio",
         "atores": [{"id": "menina", "x": 0.3, "atos": [{"quando": 0, "pose": "susto", "expressao": "alegria"}]},
                    {"id": "vovo", "x": 0.72, "virado": "esq", "atos": [{"quando": 0, "pose": "aponta",
                                                                        "expressao": "convencido"}]}]},
        {"fala": {"quem": "narrador", "texto": "Ou não?"}, "cenario": "laboratorio_branco", "enquadramento": "objeto",
         "atores": [], "objetos": [{"tipo": "peca_engrenagem", "x": 0.5, "y": 0.6, "entra": 0, "escala": 2.4}]},
    ]}


def _capas_de_amostra(canal: str) -> list[Image.Image]:
    from . import cena as cena_mod
    if canal == "nanquim":
        cena = quadro_mod.AMOSTRA_CENA
        escolha = [(3, "rosto", ("MINHA", "COROA?!"), ""), (5, "duelo", ("SOPA DE", "COROA"), "ARGH!"),
                   (4, "objeto", ("CADÊ A", "COROA?"), "")]
    else:
        cena = {**CENA_CRIANDO, "elenco": _elenco("criando")}
        escolha = [(0, "rosto", ("O QUE É", "ISSO?"), ""), (1, "duelo", ("VAI VIRAR", "PÁSSARO?"), "UAU!"),
                   (2, "objeto", ("ISSO VAI", "VIRAR..."), "")]
    durs = [1.6] * len(cena["planos"])
    r = cena_mod.resolver(cena, [None] * len(durs), durs)
    capas = []
    for i, layout, linhas, grito in escolha:
        pl = r["planos"][i]
        t = pl["fala_inicio"] + pl["fala_dur"] * 0.6
        q = quadro_mod.quadro(r, t, CAPA[0], com_legenda=False)
        info = quadro_mod.svg_do_quadro(r, t, CAPA[0])[3]
        rosto = info["rostos"][0] if info["rostos"] else None
        alvo = None
        if layout == "objeto":
            ob = pl["objetos"][0]
            alvo = (ob["x"] * CAPA[0], ob["y"] * CAPA[1])
        capas.append(capa(canal, layout, q, linhas, rosto, alvo, grito))
    return capas


def gerar(canal: str, pasta: Path | None = None) -> Path:
    """Desenha banner, avatar e as 3 capas de modelo do canal e uma folha de prévia com a área segura marcada."""
    if canal not in CANAIS:
        raise ValueError(f"O canal '{canal}' não existe. Use: {', '.join(CANAIS)}.")
    pasta = pasta or Path("dados/laboratorio/marca") / canal
    pasta.mkdir(parents=True, exist_ok=True)
    b, av, capas = banner(canal), avatar(canal), _capas_de_amostra(canal)
    b.save(pasta / "banner.png")
    av.save(pasta / "avatar.png")
    for k, (im, layout) in enumerate(zip(capas, LAYOUTS), 1):
        im.save(pasta / f"capa_{k}_{layout}.png")
    # prévia: banner com a área segura tracejada, avatar no círculo, capas lado a lado
    larg = 1600
    bb = b.resize((larg, int(b.height * larg / b.width)))
    d = ImageDraw.Draw(bb)
    k = larg / BANNER[0]
    sx, sy, sw, sh = (v * k for v in SEGURA)
    for i in range(0, int(sw), 24):
        d.line([(sx + i, sy), (sx + min(i + 12, sw), sy)], fill=(255, 255, 255), width=3)
        d.line([(sx + i, sy + sh), (sx + min(i + 12, sw), sy + sh)], fill=(255, 255, 255), width=3)
    for i in range(0, int(sh), 24):
        d.line([(sx, sy + i), (sx, sy + min(i + 12, sh))], fill=(255, 255, 255), width=3)
        d.line([(sx + sw, sy + i), (sx + sw, sy + min(i + 12, sh))], fill=(255, 255, 255), width=3)
    lado = 380
    a = av.resize((lado, lado))
    mascara = Image.new("L", (lado, lado), 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, lado - 1, lado - 1), fill=255)
    cw = (larg - lado - 40) // 3
    ch = int(cw * CAPA[1] / CAPA[0])
    folha = Image.new("RGB", (larg, bb.height + 20 + ch), (40, 36, 32))
    folha.paste(bb, (0, 0))
    folha.paste(a, (0, bb.height + 20 + (ch - lado) // 2), mascara)
    for i, im in enumerate(capas):
        folha.paste(im.resize((cw, ch)), (lado + 40 + i * (cw + 0), bb.height + 20))
    destino = pasta / "previa.png"
    folha.save(destino)
    return destino


if __name__ == "__main__":
    import sys
    for nome in sys.argv[1:] or list(CANAIS):
        print(gerar(nome))
