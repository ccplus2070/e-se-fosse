"""Desenho dos personagens e cenários, no traço do canal.

Enquanto a IA de imagem não está liberada, o estúdio desenha sozinho: traço à
mão com contorno preto grosso, cores chapadas e olhos grandes. Serve para testar
o fluxo inteiro e continua útil depois como base de enquadramento.

Tudo sai em PNG com fundo transparente (personagens) ou cenário completo.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

PRETO = (26, 26, 26, 255)
BRANCO = (255, 255, 255, 255)

# --------------------------------------------------------------------------- #
# Traço
# --------------------------------------------------------------------------- #


# Traço limpo e grosso, estilo vetorial de jogo: sem tremido.
CONTORNO = 7


def _elipse(d: ImageDraw.ImageDraw, caixa, cor, contorno=CONTORNO, semente=0) -> None:
    x0, y0, x1, y1 = caixa
    d.ellipse([x0, y0, x1, y1], fill=cor, outline=PRETO if contorno else None,
              width=contorno or 1)


def _retangulo(d: ImageDraw.ImageDraw, caixa, cor, contorno=CONTORNO, raio=8, semente=0) -> None:
    x0, y0, x1, y1 = caixa
    d.rounded_rectangle([x0, y0, x1, y1], radius=raio, fill=cor,
                        outline=PRETO if contorno else None, width=contorno or 1)


# --------------------------------------------------------------------------- #
# Personagens
# --------------------------------------------------------------------------- #

BOCAS = {
    # Rhubarb A-F, simplificado: fechada, pouco aberta, aberta, bico, larga, O
    "A": ("linha", 0.5), "B": ("oval", 0.25), "C": ("oval", 0.55),
    "D": ("oval", 0.85), "E": ("bico", 0.4), "F": ("oval", 1.0),
}

PALETA_PELE = {"clara": (246, 207, 160, 255), "media": (214, 160, 110, 255),
               "escura": (150, 100, 62, 255)}


def desenhar_humano(destino: Path, *, pele="clara", camisa=(255, 216, 74, 255),
                    calca=(86, 119, 184, 255), cabelo=(63, 127, 224, 255),
                    bone=True, emocao="neutro", boca="A", largura=420, altura=620,
                    penteado="curto", oculos=False, porte=1.0, barba=False,
                    bigode=False) -> Path:
    """Personagem humano de corpo inteiro, fundo transparente.

    penteado: curto | coque | maria-chiquinha | careca | grisalho | espetado
    porte: 1.0 criança/jovem, 1.15 adulto alto, 0.88 baixinho
    """
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = largura / 2
    cor_pele = PALETA_PELE.get(pele, PALETA_PELE["clara"])
    LARG = 86 * porte          # meia largura do tronco
    CAB = 92 * porte           # meia largura da cabeça

    # pernas
    _retangulo(d, (cx - 72, altura - 250, cx - 18, altura - 40), calca, raio=10, semente=1)
    _retangulo(d, (cx + 18, altura - 250, cx + 72, altura - 40), calca, raio=10, semente=2)
    # sapatos
    _retangulo(d, (cx - 86, altura - 52, cx - 10, altura - 16), (43, 43, 43, 255), raio=14, semente=3)
    _retangulo(d, (cx + 10, altura - 52, cx + 86, altura - 16), (43, 43, 43, 255), raio=14, semente=4)
    # tronco
    _retangulo(d, (cx - LARG, altura - 400, cx + LARG, altura - 232), camisa, raio=16, semente=5)
    # braços
    braco_alto = emocao in ("feliz", "panico", "empolgado")
    for lado in (-1, 1):
        x0 = cx + lado * LARG
        if braco_alto:
            d.line([(x0, altura - 380), (x0 + lado * 62, altura - 470)], fill=PRETO, width=26)
            d.line([(x0, altura - 380), (x0 + lado * 62, altura - 470)], fill=cor_pele, width=14)
            _elipse(d, (x0 + lado * 62 - 16, altura - 486, x0 + lado * 62 + 16, altura - 454),
                    cor_pele, semente=6 + lado)
        else:
            d.line([(x0, altura - 380), (x0 + lado * 46, altura - 270)], fill=PRETO, width=26)
            d.line([(x0, altura - 380), (x0 + lado * 46, altura - 270)], fill=cor_pele, width=14)
            _elipse(d, (x0 + lado * 46 - 16, altura - 286, x0 + lado * 46 + 16, altura - 254),
                    cor_pele, semente=6 + lado)
    # cabeça
    topo = altura - 560
    _elipse(d, (cx - CAB, topo, cx + CAB, topo + 180), cor_pele, semente=7)
    # cabelo / boné / penteado
    if bone:
        d.pieslice([cx - CAB - 4, topo - 18, cx + CAB + 4, topo + 110], 180, 360,
                   fill=cabelo, outline=PRETO, width=7)
        _retangulo(d, (cx - CAB - 62, topo + 30, cx - CAB + 10, topo + 56), cabelo, raio=10, semente=8)
    elif penteado == "careca":
        d.arc([cx - CAB - 4, topo - 6, cx + CAB + 4, topo + 140], 185, 230, fill=cabelo, width=16)
        d.arc([cx - CAB - 4, topo - 6, cx + CAB + 4, topo + 140], 310, 355, fill=cabelo, width=16)
    elif penteado == "coque":
        d.pieslice([cx - CAB - 4, topo - 8, cx + CAB + 4, topo + 104], 180, 360,
                   fill=cabelo, outline=PRETO, width=7)
        _elipse(d, (cx - 34, topo - 62, cx + 34, topo + 6), cabelo, semente=81)
        d.line([(cx + 20, topo - 56), (cx + 64, topo - 84)], fill=(230, 126, 34, 255), width=9)
    elif penteado == "maria-chiquinha":
        d.pieslice([cx - CAB - 4, topo - 10, cx + CAB + 4, topo + 108], 180, 360,
                   fill=cabelo, outline=PRETO, width=7)
        for lado in (-1, 1):
            _elipse(d, (cx + lado * CAB - 30, topo + 10, cx + lado * CAB + 30, topo + 96),
                    cabelo, semente=82 + lado)
    elif penteado == "espetado":
        d.pieslice([cx - CAB - 4, topo - 10, cx + CAB + 4, topo + 100], 180, 360,
                   fill=cabelo, outline=PRETO, width=7)
        for k in range(-2, 3):
            px = cx + k * 32
            d.polygon([(px - 16, topo + 8), (px, topo - 46), (px + 16, topo + 8)],
                      fill=cabelo, outline=PRETO, width=5)
    elif penteado == "grisalho":
        for lado in (-1, 1):
            _elipse(d, (cx + lado * CAB - 34, topo + 26, cx + lado * CAB + 24, topo + 108),
                    cabelo, semente=84 + lado)
        d.arc([cx - CAB, topo + 6, cx + CAB, topo + 120], 192, 348, fill=cabelo, width=14)
    else:
        d.pieslice([cx - CAB - 4, topo - 10, cx + CAB + 4, topo + 100], 180, 360,
                   fill=cabelo, outline=PRETO, width=7)

    # olhos
    arregalado = emocao in ("panico", "susto", "surpresa")
    r_olho = 30 if arregalado else 22
    for lado in (-1, 1):
        ox = cx + lado * 38 * porte
        oy = topo + 86
        _elipse(d, (ox - r_olho, oy - r_olho, ox + r_olho, oy + r_olho), BRANCO, contorno=6, semente=9 + lado)
        pr = 10 if arregalado else 8
        d.ellipse((ox - pr + lado * 3, oy - pr, ox + pr + lado * 3, oy + pr), fill=PRETO)
        d.ellipse((ox - pr + lado * 3 + 2, oy - pr + 2, ox - pr + lado * 3 + 7, oy - pr + 7), fill=BRANCO)

    if oculos:
        for lado in (-1, 1):
            ox = cx + lado * 38 * porte
            d.ellipse((ox - r_olho - 10, topo + 86 - r_olho - 10,
                       ox + r_olho + 10, topo + 86 + r_olho + 10), outline=PRETO, width=6)
        d.line([(cx - 10, topo + 86), (cx + 10, topo + 86)], fill=PRETO, width=6)

    if bigode:
        d.ellipse((cx - 44, topo + 118, cx + 44, topo + 140), fill=cabelo, outline=PRETO, width=4)
    if barba:
        d.pieslice([cx - CAB + 10, topo + 90, cx + CAB - 10, topo + 196], 0, 180,
                   fill=cabelo, outline=PRETO, width=5)

    # boca
    tipo, abertura = BOCAS.get(boca, BOCAS["A"])
    by = topo + 140
    if tipo == "linha":
        d.arc([cx - 34, by - 20, cx + 34, by + 16], 10, 170, fill=PRETO, width=8)
    elif tipo == "bico":
        _elipse(d, (cx - 14, by - 12, cx + 14, by + 16), (122, 31, 43, 255), semente=11)
    else:
        h = 14 + 34 * abertura
        _elipse(d, (cx - 26, by - h / 2, cx + 26, by + h / 2), (122, 31, 43, 255), semente=12)

    if emocao in ("bravo", "irritado"):
        for lado in (-1, 1):
            ox = cx + lado * 38 * porte
            d.line([(ox - lado * 26, topo + 48), (ox + lado * 22, topo + 66)],
                   fill=PRETO, width=9)

    # sinais de emoção
    if emocao in ("panico", "susto"):
        for i, (dx, dy) in enumerate(((-120, 40), (118, 54), (-132, 90))):
            gx, gy = cx + dx, topo + dy
            d.polygon([(gx, gy), (gx + 11, gy + 18), (gx, gy + 30), (gx - 11, gy + 18)],
                      fill=(126, 200, 255, 255), outline=PRETO, width=4)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


def desenhar_cachorro(destino: Path, *, cor=(232, 201, 143, 255), escura=(185, 130, 76, 255),
                      lingua=True, largura=420, altura=380) -> Path:
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = largura / 2
    # rabo (sai de dentro do corpo)
    d.line([(cx + 96, altura - 128), (cx + 168, altura - 206)], fill=PRETO, width=26)
    d.line([(cx + 96, altura - 128), (cx + 166, altura - 204)], fill=cor, width=14)
    # corpo
    _elipse(d, (cx - 118, altura - 190, cx + 126, altura - 20), cor, semente=21)
    # patas
    for dx in (-90, -40, 40, 90):
        _retangulo(d, (cx + dx - 18, altura - 70, cx + dx + 18, altura - 12),
                   escura if dx < 0 else cor, raio=8, semente=22 + int(dx))
    # orelhas
    _elipse(d, (cx - 142, altura - 330, cx - 72, altura - 212), escura, semente=23)
    _elipse(d, (cx + 72, altura - 330, cx + 142, altura - 212), escura, semente=24)
    # cabeça
    _elipse(d, (cx - 96, altura - 350, cx + 96, altura - 170), cor, semente=25)
    # mancha no olho
    _elipse(d, (cx + 6, altura - 310, cx + 86, altura - 232), escura, contorno=0, semente=26)
    # olhos grandes e tortos
    _elipse(d, (cx - 74, altura - 300, cx - 14, altura - 240), BRANCO, semente=27)
    _elipse(d, (cx + 8, altura - 312, cx + 82, altura - 238), BRANCO, semente=28)
    d.ellipse((cx - 52, altura - 282, cx - 30, altura - 258), fill=PRETO)
    d.ellipse((cx + 30, altura - 296, cx + 56, altura - 268), fill=PRETO)
    # focinho
    _elipse(d, (cx - 18, altura - 232, cx + 18, altura - 208), PRETO, contorno=0, semente=29)
    d.arc([cx - 44, altura - 224, cx + 44, altura - 180], 20, 160, fill=PRETO, width=8)
    if lingua:
        _elipse(d, (cx - 14, altura - 196, cx + 16, altura - 150), (255, 107, 138, 255), semente=30)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


# --------------------------------------------------------------------------- #
# Cenários
# --------------------------------------------------------------------------- #

CEUS = {"dia": (127, 209, 255, 255), "tarde": (255, 158, 94, 255),
        "roxo": (142, 91, 232, 255), "noite": (46, 44, 92, 255)}

CORES_CASA = [(255, 179, 199, 255), (184, 233, 134, 255), (127, 200, 248, 255),
              (255, 212, 59, 255), (201, 182, 255, 255), (255, 138, 101, 255)]


def desenhar_cenario(destino: Path, *, tipo="rua", hora="dia", largura=1920, altura=1080,
                     raios=True) -> Path:
    """Cenário cheio: céu, raios, casas com letreiro, árvores e rua."""
    img = Image.new("RGBA", (largura, altura), CEUS.get(hora, CEUS["dia"]))
    d = ImageDraw.Draw(img, "RGBA")
    r = random.Random(hash((tipo, hora)) & 0xFFFF)

    if raios:
        cx, cy = largura / 2, altura * 0.45
        for i in range(14):
            a = 2 * math.pi * i / 14
            p1 = (cx + 3000 * math.cos(a - 0.05), cy + 3000 * math.sin(a - 0.05))
            p2 = (cx + 3000 * math.cos(a + 0.05), cy + 3000 * math.sin(a + 0.05))
            d.polygon([(cx, cy), p1, p2], fill=(255, 255, 255, 36))

    # nuvens
    for _ in range(3):
        nx, ny = r.randint(0, largura - 300), r.randint(40, int(altura * 0.22))
        for dx, raio in ((0, 46), (54, 62), (112, 44)):
            _elipse(d, (nx + dx, ny, nx + dx + raio * 2, ny + raio * 1.4), BRANCO, semente=r.randint(0, 999))

    chao = int(altura * 0.78)

    if tipo in ("corredor-escola", "escola"):
        d.rectangle([0, 0, largura, chao], fill=(236, 226, 202, 255))
        d.rectangle([0, int(altura * 0.46), largura, chao], fill=(146, 190, 170, 255))
        d.line([(0, int(altura * 0.46)), (largura, int(altura * 0.46))], fill=PRETO, width=8)
        larg_p = int(largura / 6)
        for i in range(6):
            x0 = i * larg_p + 18
            _retangulo(d, (x0, int(altura * 0.22), x0 + larg_p - 46, int(altura * 0.74)),
                       (112, 164, 214, 255) if i % 2 else (214, 112, 112, 255), raio=6, semente=60 + i)
            d.ellipse([x0 + larg_p - 70, int(altura * 0.47), x0 + larg_p - 56, int(altura * 0.50)],
                      fill=(255, 212, 59, 255), outline=PRETO, width=3)
        d.rectangle([0, chao, largura, altura], fill=(222, 222, 228, 255))
        for gx in range(0, largura, 140):
            d.line([(gx, chao), (gx, altura)], fill=(200, 200, 208, 255), width=5)
        d.line([(0, chao), (largura, chao)], fill=PRETO, width=8)
    elif tipo in ("sala-de-aula", "casa", "quarto"):
        parede = (246, 235, 211, 255) if tipo != "quarto" else (201, 182, 255, 255)
        d.rectangle([0, 0, largura, chao], fill=parede)
        # rodapé e faixa, em vez de listras que viram grade
        faixa = int(altura * 0.60)
        d.rectangle([0, faixa, largura, chao], fill=(226, 212, 184, 255))
        d.line([(0, faixa), (largura, faixa)], fill=PRETO, width=6)
        # janela com céu
        _retangulo(d, (largura * 0.05, altura * 0.16, largura * 0.28, altura * 0.46),
                   (158, 216, 255, 255), raio=6, semente=41)
        d.line([(largura * 0.165, altura * 0.16), (largura * 0.165, altura * 0.46)], fill=PRETO, width=6)
        d.line([(largura * 0.05, altura * 0.31), (largura * 0.28, altura * 0.31)], fill=PRETO, width=6)
        _elipse(d, (largura * 0.08, altura * 0.20, largura * 0.15, altura * 0.26), BRANCO, contorno=4)

        if tipo == "sala-de-aula":
            lx0, ly0 = largura * 0.36, altura * 0.13
            lx1, ly1 = largura * 0.90, altura * 0.50
            _retangulo(d, (lx0, ly0, lx1, ly1), (58, 94, 70, 255), raio=8, semente=42)
            _retangulo(d, (lx0 - 10, ly1, lx1 + 10, ly1 + altura * 0.03),
                       (168, 120, 74, 255), raio=4, semente=43)
            for i, escrito in enumerate(("2 + 2 = ?", "LIÇÃO DE CASA", "pág. 40")):
                d.text((lx0 + largura * 0.03, ly0 + altura * 0.06 + i * altura * 0.09),
                       escrito, fill=(235, 235, 220, 255))
            _retangulo(d, (lx0 + 20, ly1 + 6, lx0 + 62, ly1 + 20), BRANCO, contorno=3, raio=4)
            cxr, cyr = largura * 0.315, altura * 0.10
            _elipse(d, (cxr - 32, cyr - 32, cxr + 32, cyr + 32), BRANCO, contorno=6)
            d.line([(cxr, cyr), (cxr, cyr - 20)], fill=PRETO, width=5)
            d.line([(cxr, cyr), (cxr + 15, cyr + 8)], fill=PRETO, width=5)
            for i, (px, cor) in enumerate(((0.015, (255, 212, 59, 255)),
                                           (0.935, (255, 138, 101, 255)))):
                _retangulo(d, (largura * px, altura * 0.07, largura * px + 72, altura * 0.07 + 96),
                           cor, raio=6, semente=44 + i)
            _retangulo(d, (largura * 0.925, altura * 0.24, largura * 0.995, altura * 0.47),
                       (190, 225, 190, 255), raio=4, semente=46)

        d.rectangle([0, chao, largura, altura], fill=(197, 143, 86, 255))
        d.line([(0, chao), (largura, chao)], fill=PRETO, width=8)
        for gx in range(0, largura + 200, 170):
            d.line([(gx, chao), (gx - 70, altura)], fill=(176, 126, 74, 255), width=5)

        if tipo == "sala-de-aula":
            # carteiras, para a sala não ficar vazia
            for fila, escala in enumerate((0.62, 0.85)):
                larg_c = int(largura * 0.13 * escala)
                alt_c = int(altura * 0.11 * escala)
                y = int(chao + altura * 0.02 + fila * altura * 0.10)
                for k in range(-1, 7):
                    x = int(k * larg_c * 1.45 + fila * larg_c * 0.7)
                    _retangulo(d, (x, y, x + larg_c, y + int(alt_c * 0.32)),
                               (222, 184, 135, 255), raio=4, semente=50 + k)
                    for perna in (x + 10, x + larg_c - 18):
                        d.rectangle([perna, y + int(alt_c * 0.32), perna + 9, y + alt_c],
                                    fill=(120, 120, 128, 255), outline=PRETO, width=3)
    else:
        # prédios ao fundo
        x = -40
        while x < largura:
            w = r.randint(120, 220)
            h = r.randint(int(altura * 0.18), int(altura * 0.34))
            _retangulo(d, (x, chao - h - 90, x + w, chao - 90),
                       r.choice([(228, 217, 255, 255), (255, 227, 236, 255)]), raio=4, semente=r.randint(0, 999))
            for jy in range(int(chao - h - 60), int(chao - 120), 54):
                for jx in range(int(x + 20), int(x + w - 30), 48):
                    d.rectangle([jx, jy, jx + 24, jy + 24], fill=(255, 247, 214, 255), outline=PRETO, width=3)
            x += w + r.randint(10, 40)
        # casas e lojas
        x = -30
        letreiros = {"escola": ["ESCOLA", "CANTINA"], "recreio": ["QUADRA", "CANTINA"],
                     "praca": ["SORVETE", "PIPOCA"]}.get(tipo, ["PADARIA", "SORVETE"])
        i = 0
        while x < largura:
            w = r.randint(200, 320)
            h = r.randint(int(altura * 0.16), int(altura * 0.26))
            cor = CORES_CASA[i % len(CORES_CASA)]
            _retangulo(d, (x, chao - h, x + w, chao), cor, raio=4, semente=r.randint(0, 999))
            d.polygon([(x - 18, chao - h), (x + w / 2, chao - h - 70), (x + w + 18, chao - h)],
                      fill=(229, 83, 75, 255), outline=PRETO, width=7)
            if i < len(letreiros):
                lx, ly = x + 30, chao - h + 26
                _retangulo(d, (lx, ly, lx + 150, ly + 36), (255, 212, 59, 255), raio=6, semente=r.randint(0, 999))
                d.text((lx + 28, ly + 12), letreiros[i], fill=PRETO)
            for jx in range(int(x + 30), int(x + w - 60), 90):
                _retangulo(d, (jx, chao - h * 0.55, jx + 54, chao - h * 0.2),
                           (127, 200, 248, 255), raio=4, semente=r.randint(0, 999))
            x += w + r.randint(0, 30)
            i += 1
        # árvores
        for tx in (largura * 0.2, largura * 0.68, largura * 0.93):
            _retangulo(d, (tx - 10, chao - 110, tx + 10, chao), (156, 107, 63, 255), raio=4, semente=51)
            _elipse(d, (tx - 70, chao - 220, tx + 70, chao - 90), (91, 200, 91, 255), semente=52)
        # calçada e rua
        d.rectangle([0, chao, largura, chao + 26], fill=(217, 217, 227, 255))
        d.line([(0, chao), (largura, chao)], fill=PRETO, width=8)
        d.rectangle([0, chao + 26, largura, altura], fill=(91, 95, 115, 255))
        for fx in range(40, largura, 180):
            d.rounded_rectangle([fx, altura - 70, fx + 90, altura - 56], radius=6, fill=(255, 212, 59, 255))

    if hora == "tarde":
        img.alpha_composite(Image.new("RGBA", img.size, (255, 106, 0, 28)))
    elif hora == "noite":
        img.alpha_composite(Image.new("RGBA", img.size, (20, 20, 70, 70)))

    destino.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(destino, quality=92)
    return destino


def contorno_branco(personagem: Image.Image, espessura: int = 8) -> Image.Image:
    """Contorno branco em volta do personagem, para ele saltar do cenário."""
    alfa = personagem.split()[-1]
    grosso = alfa.filter(ImageFilter.MaxFilter(espessura * 2 + 1))
    halo = Image.new("RGBA", personagem.size, (255, 255, 255, 0))
    halo.putalpha(grosso)
    branco = Image.new("RGBA", personagem.size, (255, 255, 255, 255))
    branco.putalpha(grosso)
    saida = Image.alpha_composite(branco, personagem)
    return saida
