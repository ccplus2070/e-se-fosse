"""Vetorização da ARTE ORIGINAL do canal, por partes. Passo 1: a cabeça.

Das artes de cada personagem (dados/personagens/<slug>/*.png, 1024x1024, fundo
transparente) separa a cabeça de cada desenho e vetoriza (vtracer). O traço fica
o do canal; a cabeça vira uma peça que gira no pescoço e troca de expressão.

Saída: dados/vetores/arte/<slug>/cabecas/<arquivo>.svg e cabecas.json, com:
  pescoco [x, y]   ponto onde a cabeça gira (meio da gola), em coordenadas da arte
  expressoes       expressão -> arquivo (neutro, falando, feliz, surpresa, panico)
  itens            arquivo -> {x, y, w, h, caminhos} (onde a peça encaixa na arte)
  descartados      arquivo -> motivo (mão no rosto, objeto encostado, sem roupa...)

Como separa (sem cor fixa: cada personagem tem a sua roupa e a sua pele):
  1. cor da roupa = mediana no meio do tronco; gola = 1ª linha com roupa;
  2. cor da pele = cor mais comum acima da gola (fora preto e branco);
  3. cabeça = o maior pedaço acima da gola, menos roupa e menos a pele que só
     começa perto da gola (pescoço, ombros, braços);
  4. linhas pretas: só a grossura do contorno a partir da cabeça (ESPESSURA px).
     Perto do ombro, queixo e ombro correm colados; o resto da faixa é da roupa.
  5. descarta cabeças fora do tamanho normal do personagem (mão ou objeto colado).
Vetorização: recorte sobre magenta (cor-chave) com folga; tudo o que é magenta sai.
"""
from __future__ import annotations

import json
import math
import re
import tempfile
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from ... import config

ESPESSURA = 9                 # grossura do contorno preto da arte do canal (px na arte 1024)
MEIA_GROSSURA_ACESSORIO = 10  # mancha preta com meia grossura >= isto é acessório (gravata), não traço
TOLERANCIA_TAMANHO = 0.10     # cabeça fora de ±10% do tamanho normal = mão/objeto colado
FOLGA_CONTORNO = 18           # cabelo e boca mudam um pouco entre expressões
SOBRA_MAXIMA = 2500           # px fora do contorno da cabeça neutra: acima disso é mão ou objeto
FOLGA_PELE = 4                # mão no rosto: pele que sai do contorno da cabeça neutra…
PELE_FORA_MAXIMA = 900        # …acima disso (px) é mão (boca aberta e queixo mexem pouco)
EXPRESSOES = ("neutro", "falando", "feliz", "surpresa", "panico", "triste", "bravo", "empolgado")
MAGENTA = (255, 0, 255)


# ------------------------------------------------------------------ utilidades
def rotular(m: np.ndarray) -> tuple[np.ndarray, int]:
    """Pedaços ligados (vizinhança 4)."""
    h, w = m.shape
    rot = np.zeros((h, w), np.int32)
    n = 0
    for y0, x0 in zip(*np.nonzero(m)):
        if rot[y0, x0]:
            continue
        n += 1
        rot[y0, x0] = n
        fila = deque([(y0, x0)])
        while fila:
            y, x = fila.popleft()
            for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not rot[yy, xx]:
                    rot[yy, xx] = n
                    fila.append((yy, xx))
    return rot, n


def dilatar(m: np.ndarray, r: int) -> np.ndarray:
    m = m.copy()
    for _ in range(r):
        n = m.copy()
        n[1:] |= m[:-1]; n[:-1] |= m[1:]; n[:, 1:] |= m[:, :-1]; n[:, :-1] |= m[:, 1:]
        m = n
    return m


def _erodir(m: np.ndarray, r: int) -> np.ndarray:
    return ~dilatar(~m, r)


def distancia(origem: np.ndarray, maximo: int) -> np.ndarray:
    """Passos de 1 px até a origem (até 'maximo'; além disso, maximo + 1)."""
    d = np.full(origem.shape, maximo + 1, np.int32)
    d[origem] = 0
    atual = origem.copy()
    for k in range(1, maximo + 1):
        prox = dilatar(atual, 1)
        d[prox & ~atual] = k
        atual = prox
    return d


def _canais(im: np.ndarray):
    return tuple(im[..., i].astype(int) for i in range(4))


def _perto(im: np.ndarray, cor, limite: int) -> np.ndarray:
    r, g, b, _ = _canais(im)
    return (np.abs(r - cor[0]) + np.abs(g - cor[1]) + np.abs(b - cor[2])) < limite


# ------------------------------------------------------------------ análise de um desenho
def analisar(im: np.ndarray) -> dict[str, Any] | None:
    """Cor da roupa, gola e cor da pele de um desenho. None se não achar roupa."""
    r, g, b, a = _canais(im)
    opaco = a > 40
    preto = opaco & (np.maximum(np.maximum(r, g), b) < 95)
    branco = opaco & (np.minimum(np.minimum(r, g), b) > 235)
    ys, xs = np.nonzero(opaco)
    if not len(ys):
        return None
    topo, base = int(ys.min()), int(ys.max())
    cx = int(np.median(xs))
    # roupa: a cor MAIS COMUM no meio do tronco (55% da altura da figura), sem preto e branco.
    # Mais comum, e não mediana: o símbolo do peito (o raio da Mel) não pode virar "a roupa".
    yc = topo + int((base - topo) * 0.55)
    caixa = (slice(max(0, yc - 45), yc + 45), slice(max(0, cx - 70), cx + 70))
    sel = opaco[caixa] & ~preto[caixa] & ~branco[caixa]
    if sel.sum() < 50:
        return None
    roupas = _cores_comuns(im[caixa][sel])
    roupa = roupas[0]
    e_roupa = opaco & ~preto & np.any(np.stack([_perto(im, c, 90) for c in roupas]), axis=0)
    # gola: 1ª linha (de cima) com roupa BEM NO MEIO do corpo, embaixo do queixo. Nas laterais não
    # vale: o capuz do Tucano aparece dos lados do rosto, na altura das bochechas.
    # E só o maior pedaço de roupa (a peça de verdade): a borda do cabelo preto tem pixels cinza
    # que se confundiam com o moletom cinza do Tucano.
    # (dilatado antes: no xadrez do Seu Jorge as linhas pretas picam a camisa em quadradinhos)
    rot, n = rotular(dilatar(e_roupa[::2, ::2], 4))
    if not n:
        return None
    maior = rot == (np.argmax(np.bincount(rot.ravel())[1:]) + 1)
    e_roupa = e_roupa & np.repeat(np.repeat(maior, 2, axis=0), 2, axis=1)[:e_roupa.shape[0], :e_roupa.shape[1]]
    faixa = slice(max(0, cx - 60), cx + 60)
    linhas = np.nonzero(e_roupa[:, faixa].sum(axis=1) > 25)[0]
    if not len(linhas):
        return None
    gola = int(linhas[0])
    # pele: a cor mais comum acima da gola (fora preto, branco e roupa)
    sel = opaco[:gola] & ~preto[:gola] & ~branco[:gola] & ~e_roupa[:gola]
    if not sel.any():
        return None
    pele = _cor_mais_comum(im[:gola][sel])
    # meia largura do tronco na altura da cintura da roupa (para achar a axila depois)
    ys_r = np.nonzero(e_roupa.any(axis=1))[0]
    y_cint = int(gola + 0.7 * (ys_r.max() - gola)) if len(ys_r) else gola
    linha = opaco[y_cint]          # a silhueta: o símbolo do peito (raio da Mel) não pode cortar a medida
    xe = xd = cx
    while xe > 0 and linha[xe - 1]:
        xe -= 1
    while xd < len(linha) - 1 and linha[xd + 1]:
        xd += 1
    return {"roupa": roupa, "roupas": roupas, "pele": pele, "gola": gola, "topo": topo, "cx": cx,
            "meia_largura": max(20, (xd - xe) // 2)}


def _cores_comuns(pixels: np.ndarray, minimo: float = 0.10, maximo: int = 3) -> list[tuple[int, int, int]]:
    """As cores (até 3) que cobrem pelo menos 10% da amostra: xadrez tem vários vermelhos."""
    q = (pixels[:, :3] // 24).astype(int)
    chave = q[:, 0] * 4096 + q[:, 1] * 64 + q[:, 2]
    conta = np.bincount(chave)
    saida = []
    for k in np.argsort(conta)[::-1][:maximo]:
        if conta[k] < minimo * len(chave) and saida:
            break
        sel = chave == k
        saida.append(tuple(int(np.median(pixels[:, i][sel])) for i in range(3)))
    return saida


def _cor_mais_comum(pixels: np.ndarray) -> tuple[int, int, int]:
    """Cor mais comum (em faixas de 16 por canal) e a mediana dos pixels dessa faixa."""
    q = (pixels[:, :3] // 16).astype(int)
    chave = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    mesma = chave == np.bincount(chave).argmax()
    return tuple(int(np.median(pixels[:, i][mesma])) for i in range(3))


def mascara_cabeca(im: np.ndarray, info: dict[str, Any]) -> np.ndarray:
    """Só a cabeça: sem roupa, sem pescoço/ombros/braços, com o contorno do queixo inteiro."""
    r, g, b, a = _canais(im)
    gola, topo = info["gola"], info["topo"]
    opaco = a > 30
    preto = opaco & (np.maximum(np.maximum(r, g), b) < 95)
    d_roupa = np.min(np.stack([np.abs(r - c[0]) + np.abs(g - c[1]) + np.abs(b - c[2])
                               for c in info.get("roupas") or [info["roupa"]]]), axis=0)
    d_pele = np.abs(r - info["pele"][0]) + np.abs(g - info["pele"][1]) + np.abs(b - info["pele"][2])
    roupa = opaco & ~preto & (d_roupa < 90) & (d_roupa < d_pele)
    pele = opaco & ~preto & (d_pele < 110) & ~roupa
    limite = gola + 40                             # um pouco abaixo da gola (maria-chiquinha, capuz)
    m = np.zeros(im.shape[:2], bool)
    m[:limite] = opaco[:limite]
    rot, n = rotular(m)
    if not n:
        return m
    m = rot == (np.argmax(np.bincount(rot.ravel())[1:]) + 1)
    # pele que só começa perto da gola é corpo (pescoço, ombros, braços de quem usa vestido)
    rp, n_p = rotular(pele & m)
    corpo = np.zeros_like(m)
    perto_da_gola = gola - 0.25 * (gola - topo)
    for k in range(1, n_p + 1):
        if np.nonzero(rp == k)[0].min() > perto_da_gola:
            corpo |= rp == k
    cor = m & ~preto & ~roupa & ~corpo
    # tira o que é mais fino que 5 px: é a borda suavizada dos traços (cor entre o preto e a pele),
    # que não é pele nem roupa e puxava junto os riscos do pescoço e do ombro
    cor &= dilatar(_erodir(cor, 2), 2)
    contorno = preto & m & (distancia(cor, ESPESSURA + 5) <= ESPESSURA + 2)
    # linha do ombro: tudo o que é traço fino ABAIXO do queixo sai. Por coluna, o limite é o ponto mais
    # baixo da cabeça (com vizinhas, para o contorno dos lados não sumir) + a grossura do contorno.
    ys_cor = np.where(cor, np.arange(cor.shape[0])[:, None], -1).max(axis=0)
    viz = np.max(np.stack([np.roll(ys_cor, k) for k in range(-14, 15)]), axis=0)
    abaixo = np.arange(cor.shape[0])[:, None] > (viz + ESPESSURA + 2)[None, :]
    contorno &= ~abaixo
    # massa preta grossa = parte do personagem, não traço: cabelo preto (Tucano), gravatinha (Dona Sônia)
    d_dentro = distancia(~preto | ~m, MEIA_GROSSURA_ACESSORIO + 1)
    grosso = dilatar(preto & m & (d_dentro >= MEIA_GROSSURA_ACESSORIO), MEIA_GROSSURA_ACESSORIO) & preto & m
    cabelo = dilatar(preto & m & (d_dentro >= 7), 7) & preto & m
    cabelo[int(gola - 0.12 * (gola - topo)):] = False
    cabeca = cor | contorno | cabelo
    # acessório grosso só fica se encostar na cabeça
    rg, ng = rotular(grosso & ~cabeca)
    for k in range(1, ng + 1):
        pedaco = rg == k
        if (dilatar(pedaco, 2) & cabeca).any():
            cabeca |= pedaco
    return cabeca


def pele_da_cabeca(im: np.ndarray, info: dict[str, Any], mascara: np.ndarray) -> np.ndarray:
    """Pixels de pele dentro da cabeça (para achar mão no rosto)."""
    r, g, b, a = _canais(im)
    d_pele = np.abs(r - info["pele"][0]) + np.abs(g - info["pele"][1]) + np.abs(b - info["pele"][2])
    return mascara & (a > 30) & (d_pele < 70)


# ------------------------------------------------------------------ vetorizar
def _fundo(caminho: str) -> bool:
    cor = re.search(r'fill="#([0-9A-Fa-f]{6})"', caminho)
    if not cor:
        return False
    v = int(cor.group(1), 16)
    r, g, b = v >> 16, (v >> 8) & 255, v & 255
    return r > 180 and b > 150 and g < r - 70 and g < b - 50      # magenta e a franja rosada


def vetorizar(im: np.ndarray, mascara: np.ndarray) -> dict[str, Any]:
    """Recorta a peça sobre magenta (com folga), vetoriza e tira o magenta. Devolve o SVG interno."""
    import vtracer
    ys, xs = np.nonzero(mascara)
    x0, y0 = max(0, int(xs.min()) - 4), max(0, int(ys.min()) - 4)
    x1, y1 = int(xs.max()) + 5, int(ys.max()) + 5
    # folga grande: o magenta tem que ser a cor dominante do recorte, senão o vtracer pinta o fundo
    # (retângulo) com a cor mais comum da peça (pele, preto...)
    folga = max(24, int(0.4 * max(x1 - x0, y1 - y0)))
    parte = im[y0:y1, x0:x1].copy()
    parte[..., 3] = np.where(mascara[y0:y1, x0:x1], parte[..., 3], 0)
    al = parte[..., 3:4].astype(float) / 255
    rgb = (parte[..., :3].astype(float) * al).astype(np.uint8)      # borda meio transparente -> preto
    rgb[parte[..., 3] < 20] = MAGENTA
    h, w = rgb.shape[:2]
    tela = np.zeros((h + 2 * folga, w + 2 * folga, 3), np.uint8)
    tela[:] = MAGENTA
    tela[folga:folga + h, folga:folga + w] = rgb
    with tempfile.TemporaryDirectory() as tmp:
        png, svg = Path(tmp) / "p.png", Path(tmp) / "p.svg"
        Image.fromarray(tela).save(png)
        cfg = vtracer.Config(hierarchical="stacked", mode="spline", filter_speckle=5, color_precision=6,
                             layer_difference=24, corner_threshold=60, length_threshold=4.0,
                             splice_threshold=45, path_precision=2)
        vtracer.convert_file(str(png), str(svg), cfg)
        texto = svg.read_text("utf-8")
    caminhos = [c for c in re.findall(r"<path\b[^>]*/>", texto) if not _fundo(c)]
    return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0, "caminhos": len(caminhos),
            "svg": f'<g transform="translate({-folga},{-folga})">' + "".join(caminhos) + "</g>"}


# ------------------------------------------------------------------ por personagem
def pasta_arte(slug: str) -> Path:
    return config.DADOS / "vetores" / "arte" / slug


def _expressao_do_arquivo(stem: str) -> str | None:
    base = stem.split("-")[0]
    return base if base in EXPRESSOES else None


def vetorizar_cabecas(slug: str, so: list[str] | None = None) -> dict[str, Any]:
    """Vetoriza a cabeça de cada desenho do personagem e grava a biblioteca de cabeças.

    Cabeças que o Julio tirou (nao_usar) continuam fora numa nova rodada.
    """
    _validar(slug)
    origem = config.PERSONAGENS / slug
    tiradas = set((carregar(slug) or {}).get("nao_usadas", {}))
    if not origem.is_dir():
        raise FileNotFoundError(f"Sem artes em {origem}")
    # com `so` (expressão nova), a neutra entra só como referência (mão no rosto, tamanho)
    arquivos = sorted(p for p in origem.glob("*.png")
                      if not p.stem.startswith("referencia") and p.stem not in tiradas
                      and (not so or p.stem in so or p.stem.startswith("neutro")))
    base = next((p for p in arquivos if p.stem.startswith("neutro")), arquivos[0] if arquivos else None)
    if base is None:
        raise FileNotFoundError(f"{slug}: nenhum desenho .png")
    im_base = np.array(Image.open(base).convert("RGBA"))
    info_base = analisar(im_base)
    if info_base is None:
        raise ValueError(f"{slug}: não achei roupa no desenho {base.name} (é um bicho?)")

    candidatos: dict[str, tuple[np.ndarray, np.ndarray, dict]] = {}
    descartados: dict[str, str] = {}
    for arq in arquivos:
        im = np.array(Image.open(arq).convert("RGBA"))
        info = analisar(im)
        if info is None or abs(info["gola"] - info_base["gola"]) > 25:
            descartados[arq.stem] = "pose diferente (a gola não está no lugar de sempre)"
            continue
        info = {**info, "roupa": info_base["roupa"], "roupas": info_base["roupas"],
                "pele": info_base["pele"]}                                            # cores do personagem
        m = mascara_cabeca(im, info)
        if m.sum() < 1000:
            descartados[arq.stem] = "cabeça não encontrada"
            continue
        candidatos[arq.stem] = (im, m, info)

    # mão no rosto / objeto colado: o que passa muito do contorno da cabeça neutra do personagem
    if base.stem in candidatos:
        ref = dilatar(candidatos[base.stem][1], FOLGA_CONTORNO)
        ref_pele = dilatar(candidatos[base.stem][1], FOLGA_PELE)
        for k in list(candidatos):
            im_k, m_k, info_k = candidatos[k]
            dy = info_k["gola"] - info_base["gola"]
            m = np.roll(m_k, -dy, axis=0)
            pele = np.roll(pele_da_cabeca(im_k, info_k, m_k), -dy, axis=0)
            if int((m & ~ref).sum()) > SOBRA_MAXIMA or int((pele & ~ref_pele).sum()) > PELE_FORA_MAXIMA:
                descartados[k] = "mão ou objeto encostado na cabeça"
                del candidatos[k]

    # tamanho normal da cabeça (mediana): fora disso, há mão no rosto ou objeto colado
    caixas = {k: _caixa(m) for k, (_, m, _) in candidatos.items()}
    if not caixas:
        raise ValueError(f"{slug}: nenhuma cabeça aproveitável")
    lw = float(np.median([c[2] - c[0] for c in caixas.values()]))
    lh = float(np.median([c[3] - c[1] for c in caixas.values()]))
    destino = pasta_arte(slug) / "cabecas"
    destino.mkdir(parents=True, exist_ok=True)
    if not so:     # rodada completa: tira os SVGs que ESTE serviço gerou antes (nunca a arte original)
        for k in (carregar(slug) or {}).get("itens", {}):
            (destino / f"{k}.svg").unlink(missing_ok=True)
    itens: dict[str, Any] = {}
    for k, (im, m, info) in candidatos.items():
        if so and k not in so:                           # referência: já está na biblioteca
            continue
        x0, y0, x1, y1 = caixas[k]
        if abs((x1 - x0) / lw - 1) > TOLERANCIA_TAMANHO or abs((y1 - y0) / lh - 1) > TOLERANCIA_TAMANHO:
            descartados[k] = "mão ou objeto encostado na cabeça"
            continue
        v = vetorizar(im, m)
        (destino / f"{k}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v["w"]} {v["h"]}">{v["svg"]}</svg>', "utf-8")
        itens[k] = {"x": v["x"], "y": v["y"], "w": v["w"], "h": v["h"], "caminhos": v["caminhos"],
                    "dy": info["gola"] - info_base["gola"], "svg": v["svg"]}

    expressoes: dict[str, str] = {}
    for k in sorted(itens):
        e = _expressao_do_arquivo(k)
        if e and e not in expressoes:
            expressoes[e] = k
    manifesto = {
        "personagem": slug, "versao": 1, "origem": "vetorizado", "licenca": "própria",
        "pescoco": [info_base["cx"], info_base["gola"]],
        "cores": {"roupa": info_base["roupas"], "pele": info_base["pele"]},
        "expressoes": expressoes,
        "itens": {k: {c: v for c, v in it.items() if c != "svg"} for k, it in itens.items()},
        "descartados": descartados,
    }
    antigo = carregar(slug)
    if antigo and antigo.get("nao_usadas"):              # o que o Julio tirou continua fora
        manifesto["nao_usadas"] = antigo["nao_usadas"]
        for k in antigo["nao_usadas"]:
            manifesto["descartados"][k] = "o Julio tirou (não usar)"
    if antigo and so:                                    # rodou só alguns arquivos: junta com o que existia
        antigo["itens"].update(manifesto["itens"])
        for k in manifesto["itens"]:
            antigo["descartados"].pop(k, None)
        antigo["descartados"].update(descartados)
        antigo["expressoes"] = {**manifesto["expressoes"], **antigo["expressoes"]}
        manifesto = antigo
    _gravar(slug, manifesto)
    return manifesto


def _caixa(m: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(m)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def carregar(slug: str) -> dict[str, Any] | None:
    arq = pasta_arte(slug) / "cabecas.json"
    try:
        return json.loads(arq.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def cabecas_svg(slug: str) -> list[Path]:
    pasta = pasta_arte(slug) / "cabecas"
    return sorted(pasta.glob("*.svg")) if pasta.exists() else []


# ================================================================== passo 2: braço + manga
# Cava (curva da manga, desenho do Julio no Léo), em proporção da altura da manga h:
# sobe da axila e bojuda para o peito (até 0,34 h), terminando no contorno do ombro.
CAVA_BOJO = 0.34
JUNTA_OMBRO = (0.13, 0.74)      # ombro: (para dentro, para cima) em proporção de h, a partir da axila
ALTURA_MANGA = 0.11            # axila marcada à mão: altura máxima da cava, em proporção da figura


def axilas(im: np.ndarray, info: dict[str, Any], cabeca: np.ndarray) -> dict[str, tuple[int, int]]:
    """Axila de cada lado: descendo da gola, 1ª linha com corpo | vão | braço."""
    opaco = im[..., 3] > 40
    gola, cx = info["gola"], info["cx"]
    base = int(np.nonzero(opaco.any(axis=1))[0].max())
    saida = {}
    for lado, passo in (("e", -1), ("d", 1)):
        for y in range(gola + 10, gola + int(0.45 * (base - gola))):
            linha = opaco[y] & ~cabeca[y]
            x = cx
            while 0 < x < len(linha) - 1 and linha[x]:            # atravessa o corpo
                x += passo
            inicio_vao = x
            while 0 < x < len(linha) - 1 and not linha[x]:        # o vão
                x += passo
            vao = abs(x - inicio_vao)
            largo = abs(inicio_vao - cx) >= 0.7 * info.get("meia_largura", 0)   # não é o vão do pescoço
            xb = x                                                   # o outro lado tem que ser braço:
            while 0 < xb < len(linha) - 1 and linha[xb] and abs(xb - x) < 40:   # 12 px ou mais
                xb += passo
            # …e continua para baixo (a ponta da maria-chiquinha da Mel acaba antes)
            yb = min(opaco.shape[0] - 1, y + 40)
            continua = (opaco[yb, max(0, x - 25):x + 25] & ~cabeca[yb, max(0, x - 25):x + 25]).any()
            braco_largo = abs(xb - x) >= 12 and continua
            if largo and braco_largo and 2 <= vao < 120 and linha[x] and abs(x - cx) < 0.45 * im.shape[1]:
                saida[lado] = (inicio_vao - passo, y)              # último pixel do corpo
                break
    return saida


def cava_de(axila: tuple[int, int], topo_ombro: int, lado: str) -> list[tuple[float, float]]:
    """Curva da cava: da axila até acima do ombro (o polígono precisa passar do contorno)."""
    ax, ay = axila
    h = max(30, ay - topo_ombro)
    dentro = 1 if lado == "e" else -1
    pts = []
    for i in range(13):
        t = i / 12
        bojo = CAVA_BOJO * h * math.sin(math.pi * min(1.0, t * 1.15)) ** 1.2 if t < 0.87 else 0
        pts.append((ax + dentro * bojo, ay - t * h))
    pts.append((ax - dentro * 0.15 * h, ay - h - 0.5 * h))       # passa do contorno do ombro
    return pts


def seguir_traco(im: np.ndarray, inicio: tuple[int, int], limite: int = 700) -> list[tuple[int, int]]:
    """Desce pela linha preta que separa a manga do corpo (moletom sem vão), a partir da axila marcada.

    Em cada linha, fica no trecho preto mais perto do anterior; para quando sai do preto ou chega no
    fundo (fim da manga). Devolve os pontos do meio do traço, de 4 em 4 px.
    """
    r, g, b, a = _canais(im)
    preto = (a > 40) & (np.maximum(np.maximum(r, g), b) < 95)
    x, y0 = int(inicio[0]), int(inicio[1])
    # a marcação é à mão: começa no preto mais perto (até 14 px) do clique
    jx, jy = max(0, x - 14), max(0, y0 - 14)
    ys, xs = np.nonzero(preto[jy: y0 + 15, jx: x + 15])
    if len(xs):
        k = int(np.argmin((xs + jx - x) ** 2 + (ys + jy - y0) ** 2))
        x, y0 = jx + int(xs[k]), jy + int(ys[k])
    pts = [(x, y0)]
    for y in range(y0 + 1, min(im.shape[0], y0 + limite)):
        janela = preto[y, max(0, x - 8): x + 9]
        if not janela.any() or (a[y, max(0, x - 8): x + 9] <= 40).any():
            break
        xs_ = np.nonzero(janela)[0] + max(0, x - 8)
        x = int(round(xs_[np.abs(xs_ - x) <= 4].mean())) if (np.abs(xs_ - x) <= 4).any() else int(xs_[np.argmin(np.abs(xs_ - x))])
        if (y - y0) % 4 == 0:
            pts.append((x, y))
    pts.append((x, y + 12))                    # passa do fim, para separar de vez
    return pts


def separar_bracos(im: np.ndarray, info: dict[str, Any], cabeca: np.ndarray,
                   manuais: dict[str, Any] | None = None) -> dict[str, Any]:
    """Braço + manga de cada lado (máscaras), cava, junta do ombro e ponta onde a manga termina.

    `manuais`: axilas marcadas à mão ({"e": [x, y], "d": [x, y]}) para quem não tem vão entre manga e
    corpo; do lado marcado, o corte também desce pela linha preta da manga (seguir_traco).
    """
    from PIL import ImageDraw as _D
    opaco = im[..., 3] > 40
    ax = axilas(im, info, cabeca)
    for lado, p in (manuais or {}).items():
        ax[lado] = (int(p[0]), int(p[1]))
    saida: dict[str, Any] = {"axilas": ax}
    livre = opaco & ~dilatar(cabeca, 2)
    altura = int(np.nonzero(opaco.any(axis=1))[0].max()) - info["topo"]
    for lado in ("e", "d"):
        if lado not in ax:
            continue
        axx, axy = ax[lado]
        col = livre[:, int(axx)]
        topo = int(np.nonzero(col[:axy])[0].min()) if col[:axy].any() else axy - 90
        trilha: list[tuple[int, int]] = []
        if lado in (manuais or {}):
            # capuz/ombro caído: a coluna da axila sobe até o capuz; limita a manga ao tamanho normal
            topo = max(topo, axy - int(ALTURA_MANGA * altura))
            trilha = seguir_traco(im, (axx, axy))
        cava = cava_de((axx, axy), topo, lado)
        # corta a figura na cava (linha de 3 px) e pega o pedaço do lado de fora que tem o braço
        corte = Image.new("L", (im.shape[1], im.shape[0]), 0)
        _D.Draw(corte).line([(round(x), round(y)) for x, y in cava], fill=255, width=3)
        if len(trilha) > 1:
            _D.Draw(corte).line(trilha, fill=255, width=3)
        corte_m = np.array(corte) > 0
        sem_corte = livre & ~corte_m
        rot, n = rotular(sem_corte[: int(axy + 0.9 * (im.shape[0] - axy))])
        dentro = 1 if lado == "e" else -1
        semente = (axy + 30, int(axx) - dentro * 20)       # logo abaixo da axila, do lado do braço
        ys, xs = np.nonzero(rot)
        if not n:
            continue
        # o pedaço do braço: o que tem pixels do lado de fora da axila e mais longe do centro
        melhor, melhor_area = None, 0
        for k in range(1, n + 1):
            m = rot == k
            yy, xx = np.nonzero(m)
            fora = ((xx - axx) * -dentro > 0) & (yy > axy - 0.5 * (axy - topo))
            if fora.sum() > melhor_area and ((xx - info["cx"]) * -dentro > 0).mean() > 0.8:
                melhor, melhor_area = m, int(fora.sum())
        if melhor is None:
            continue
        braco = np.zeros(opaco.shape, bool)
        braco[: melhor.shape[0]] = melhor
        braco |= dilatar(braco, 2) & corte_m & opaco     # a linha do corte volta para a manga
        h = axy - topo
        junta = (axx + dentro * JUNTA_OMBRO[0] * h, axy - JUNTA_OMBRO[1] * h)
        # sem manga (vestido da Dona Sônia): quase nada de roupa no braço -> sem contorno de cava
        r, g, b, _ = _canais(im)
        d_roupa = np.min(np.stack([np.abs(r - c[0]) + np.abs(g - c[1]) + np.abs(b - c[2])
                                   for c in info.get("roupas") or [info["roupa"]]]), axis=0)
        sem_manga = float(((d_roupa < 90) & braco).sum()) / max(1, braco.sum()) < 0.05
        if sem_manga:     # o braço é só a pele dele + o contorno (nada do vestido); junta no alto dele
            d_pele = np.abs(r - info["pele"][0]) + np.abs(g - info["pele"][1]) + np.abs(b - info["pele"][2])
            preto_ = opaco & (np.maximum(np.maximum(r, g), b) < 95)
            pele_b = braco & opaco & ~preto_ & (d_pele < 110)
            rp, n_p = rotular(pele_b)
            if n_p:
                maior_p = rp == (np.argmax(np.bincount(rp.ravel())[1:]) + 1)
                braco = maior_p | (preto_ & braco & (distancia(maior_p, ESPESSURA + 4) <= ESPESSURA + 2))
            yb, xb = np.nonzero(braco)
            topo_b = yb.min()
            junta = (float(xb[yb < topo_b + 12].mean()), float(topo_b + 14))
        saida[lado] = {"mascara": braco, "cava": cava, "junta": junta, "topo": topo, "h": h,
                       "semente": semente, "sem_manga": sem_manga, "trilha": trilha}
    return saida
def vetorizar_bracos(slug: str) -> dict[str, Any]:
    """Braço + manga (peça única, por cima da roupa) de cada lado, a partir do desenho neutro.

    Grava dados/vetores/arte/<slug>/bracos/braco_{e,d}.svg e bracos.json com a junta do ombro
    (onde a peça gira), a cava (o contorno arredondado da manga, desenhado na própria peça) e
    se é sem manga (vestido: o braço é todo pele e não leva contorno de cava).
    """
    _validar(slug)
    origem = config.PERSONAGENS / slug
    base = next(iter(sorted(origem.glob("neutro-*.png"))), None)
    if base is None:
        raise FileNotFoundError(f"{slug}: falta o desenho neutro (neutro-A.png).")
    im = np.array(Image.open(base).convert("RGBA"))
    info = analisar(im)
    if info is None:
        raise ValueError(f"{slug}: não achei roupa no desenho neutro (é um bicho?).")
    partes = separar_bracos(im, info, mascara_cabeca(im, info), carregar_axilas(slug))
    faltam = [l for l in ("e", "d") if l not in partes]
    if faltam:
        raise ValueError(f"{slug}: não achei a axila ({', '.join(faltam)}). A manga encosta no corpo sem "
                         "vão; marque a axila à mão.")
    manuais = carregar_axilas(slug) or {}
    destino = pasta_arte(slug) / "bracos"
    destino.mkdir(parents=True, exist_ok=True)
    man: dict[str, Any] = {"personagem": slug, "versao": 1, "origem": "vetorizado", "licenca": "própria",
                           "arte": base.stem, "lados": {}}
    for lado in ("e", "d"):
        p = partes[lado]
        v = vetorizar(im, p["mascara"])
        cava = [] if p["sem_manga"] else [(round(x, 1), round(y, 1)) for x, y in p["cava"][:12]]
        traco = ""
        if cava:            # contorno arredondado da manga, na própria peça (em coordenadas do recorte)
            pts = " ".join(f"{x - v['x']:.1f},{y - v['y']:.1f}" for x, y in cava)
            traco = (f'<polyline points="{pts}" fill="none" stroke="#000" stroke-width="{ESPESSURA}" '
                     f'stroke-linecap="round" stroke-linejoin="round"/>')
        (destino / f"braco_{lado}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v["w"]} {v["h"]}">{v["svg"]}{traco}</svg>',
            "utf-8")
        man["lados"][lado] = {"x": int(v["x"]), "y": int(v["y"]), "w": int(v["w"]), "h": int(v["h"]),
                              "caminhos": v["caminhos"],
                              "junta": [round(float(p["junta"][0]), 1), round(float(p["junta"][1]), 1)],
                              "axila": [int(c) for c in partes["axilas"][lado]],
                              "cava": [(float(x), float(y)) for x, y in cava], "sem_manga": bool(p["sem_manga"]),
                              "marcada": lado in manuais}
    (pasta_arte(slug) / "bracos.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
    return man


def vetorizar_roupa(slug: str) -> dict[str, Any]:
    """Passo 3: a roupa completa SEM as mangas (o resto do corpo: tronco, gola, pescoço, calça, sapato).

    Do lado de cada manga, a roupa é fechada com uma LINHA RETA da axila ao ombro, com contorno
    (ideia do Julio): a roupa vai um pouco por baixo da manga e a manga, por cima, esconde. Parado,
    fica igual ao desenho; com o braço levantado, a roupa já está fechada.
    """
    _validar(slug)
    origem = config.PERSONAGENS / slug
    base = next(iter(sorted(origem.glob("neutro-*.png"))), None)
    if base is None:
        raise FileNotFoundError(f"{slug}: falta o desenho neutro (neutro-A.png).")
    im = np.array(Image.open(base).convert("RGBA"))
    info = analisar(im)
    if info is None:
        raise ValueError(f"{slug}: não achei roupa no desenho neutro (é um bicho?).")
    cab = mascara_cabeca(im, info)
    partes = separar_bracos(im, info, cab, carregar_axilas(slug))
    if not all(l in partes for l in ("e", "d")):
        raise ValueError(f"{slug}: não achei a axila. A manga encosta no corpo sem vão; marque a axila à mão.")
    opaco = im[..., 3] > 20
    yy, xx = np.mgrid[0:im.shape[0], 0:im.shape[1]]
    # acima da gola, o que encosta na cabeça é da cabeça (pontas do contorno): não fica solto na roupa
    corpo = opaco & ~cab & ~((yy < info["gola"] - 4) & dilatar(cab, 6))
    linhas: dict[str, list[list[float]]] = {}
    trilhas: dict[str, list[list[float]]] = {}
    for lado in ("e", "d"):
        p = partes[lado]
        ax, ay = partes["axilas"][lado]
        if p["sem_manga"]:                            # vestido: o braço todo sai, sem linha…
            r_, g_, b_, _ = _canais(im)
            preto_ = opaco & (np.maximum(np.maximum(r_, g_), b_) < 95)
            roupa_cor = corpo & ~preto_ & ~p["mascara"]
            # …mas o contorno entre o braço e o vestido fica na roupa (senão sobra recorte branco)
            borda = (p["mascara"] & preto_ & (distancia(roupa_cor, ESPESSURA + 4) <= ESPESSURA + 2)
                     & (yy <= ay + 4))           # só no ombro: o braço colado no vestido não deixa fantasma
            corpo &= ~(p["mascara"] & ~borda)
            continue
        dentro = 1 if lado == "e" else -1
        topo = p["topo"]
        x_topo = ax + dentro * 0.04 * (ay - topo)     # quase vertical, levemente para dentro
        # x da linha reta em cada altura; o que é braço do lado de fora dela (ou abaixo da axila) sai
        t = np.clip((ay - yy) / max(1, ay - topo), 0, 1)
        x_linha = ax + (x_topo - ax) * t
        fora = ((xx - x_linha) * dentro < 0) | (yy > ay + 2)
        corpo &= ~(p["mascara"] & fora)
        corpo &= ~(fora & (yy <= ay + 2) & (yy >= topo - 10) & (np.abs(xx - ax) < 0.9 * (ay - topo)) & ~p["mascara"]
                   & _perto_do(p["mascara"], 3))     # sobra da manga encostada no corte
        linhas[lado] = [[float(ax), float(ay)], [round(float(x_topo), 1), float(topo + ESPESSURA / 2)]]
        if p.get("trilha"):                          # axila marcada: o traço da manga vira o lado da roupa
            trilhas[lado] = [[float(x), float(y)] for x, y in p["trilha"][:-1]]
    destino = pasta_arte(slug)
    destino.mkdir(parents=True, exist_ok=True)
    pernas = separar_pernas(im, info, corpo)
    if pernas:
        corpo &= ~pernas["todas"]
        gravar_pernas(slug, im, pernas, base.stem)
    else:                                   # pernas juntas (saia longa): ficam na roupa
        (destino / "pernas.json").unlink(missing_ok=True)
        for velho in (destino / "pernas").glob("perna_*.svg") if (destino / "pernas").exists() else ():
            velho.unlink()
    rot_c, n_c = rotular(corpo)                    # sobras soltas (contorno do braço): ficariam boiando
    if n_c > 1:
        tamanhos = np.bincount(rot_c.ravel())
        corpo &= tamanhos[rot_c] >= 150
    v = vetorizar(im, corpo)
    traco = "".join(
        f'<polyline points="{a[0] - v["x"]:.1f},{a[1] - v["y"]:.1f} {b[0] - v["x"]:.1f},{b[1] - v["y"]:.1f}" '
        f'fill="none" stroke="#000" stroke-width="{ESPESSURA}" stroke-linecap="round"/>'
        for a, b in linhas.values())
    traco += "".join(
        '<polyline points="' + " ".join(f'{x - v["x"]:.1f},{y - v["y"]:.1f}' for x, y in pts) + '" '
        f'fill="none" stroke="#000" stroke-width="{ESPESSURA}" stroke-linecap="round" stroke-linejoin="round"/>'
        for pts in trilhas.values())
    (destino / "roupa.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v["w"]} {v["h"]}">{v["svg"]}{traco}</svg>', "utf-8")
    man = {"personagem": slug, "versao": 1, "origem": "vetorizado", "licenca": "própria", "arte": base.stem,
           "x": int(v["x"]), "y": int(v["y"]), "w": int(v["w"]), "h": int(v["h"]), "caminhos": v["caminhos"],
           "linhas_manga": linhas, "trilhas_manga": trilhas, "pernas": bool(pernas),
           # pescoço: pele por baixo da cabeça, para ela poder inclinar sem abrir buraco
           "pescoco": [int(info["cx"]), int(info["gola"])], "pele": list(info["pele"])}
    (destino / "roupa.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
    return man


# ================================================================== passo 4: as pernas
# Cada perna é uma peça que gira no quadril, desenhada ATRÁS da roupa: a barra da camiseta (ou do
# vestido) esconde o topo dela. A peça ganha uma aba escondida acima do corte, para não abrir buraco
# quando gira; na calça, um enchimento do quadril (atrás das pernas) tapa o gancho.
ABA_PERNA = 32


def separar_pernas(im: np.ndarray, info: dict[str, Any], corpo: np.ndarray) -> dict[str, Any] | None:
    """Máscaras das pernas (abaixo da barra da roupa), junta do quadril e enchimento. None se juntas."""
    r, g, b, _ = _canais(im)
    opaco = im[..., 3] > 40
    alt, larg = corpo.shape
    cx, gola = int(info["cx"]), int(info["gola"])
    preto = np.maximum(np.maximum(r, g), b) < 95
    d_roupa = np.min(np.stack([np.abs(r - c[0]) + np.abs(g - c[1]) + np.abs(b - c[2])
                               for c in info.get("roupas") or [info["roupa"]]]), axis=0)
    camisa = corpo & (d_roupa < 90) & ~preto
    camisa[: gola] = False
    # só o pano da roupa (borda da perna às vezes puxa para o roxo); dilata para o xadrez virar um pedaço só
    rc, nc = rotular(dilatar(camisa, 5))
    if not nc:
        return None
    camisa &= rc == (np.argmax(np.bincount(rc.ravel())[1:]) + 1)
    tem = camisa.any(axis=0)
    ultimo = np.where(tem, alt - 1 - np.argmax(camisa[::-1], axis=0), -1)
    centro = ultimo[max(0, cx - 15): cx + 16]
    centro = centro[centro > gola]
    if not len(centro):
        return None
    barra = int(np.median(centro)) + ESPESSURA + 2                 # a barra (contorno) fica na roupa
    gancho = next((y for y in range(barra, alt) if not opaco[y, max(0, cx - 3): cx + 4].any()), None)
    if gancho is None or gancho > alt - 40:
        return None
    barra_col = np.maximum(np.where(tem & (ultimo > gola), ultimo + ESPESSURA + 2, barra), barra - 25)
    vizinhas = np.pad(barra_col, 6, mode="edge")          # linha preta do xadrez: vale a coluna do lado
    barra_col = np.minimum(np.max(np.stack([vizinhas[i: i + larg] for i in range(13)]), axis=0), barra + 2)
    yy = np.arange(alt)[:, None]
    abaixo = corpo & (yy > barra_col[None, :]) & (yy > gola + 20)
    rot, n = rotular(abaixo)
    todas = np.zeros_like(corpo)
    for k in range(1, n + 1):                 # só o que desce até abaixo do gancho (as pernas de verdade)
        m = rot == k
        if m[gancho:].sum() > 200:
            todas |= m
    if not todas[gancho:].any():
        return None
    perto = dilatar(todas, 3)
    for k in range(1, n + 1):                 # pedacinho encostado na perna (separado por um fio) vai junto
        m = rot == k
        if not (m & todas).any() and (m & perto).any():
            todas |= m
    xx = np.arange(larg)[None, :]
    lados: dict[str, Any] = {}
    for lado, lado_m in (("e", xx < cx), ("d", xx >= cx)):
        m = todas & lado_m
        if m.sum() < 1500 or not m[gancho:].any():
            return None
        ys, xs = np.nonzero(m)
        topo = int(ys.min())
        com_cor = np.nonzero((m & ~preto).sum(axis=1) > 6)[0]     # 1ª linha com a cor da perna (não a barra)
        if not len(com_cor):
            return None
        y0 = int(com_cor[0])
        faixa = m[y0: y0 + 8] & ~preto[y0: y0 + 8]
        fy, fx = np.nonzero(faixa)
        cor = _cor_mais_comum(im[y0: y0 + 8][faixa][:, :3])
        lados[lado] = {"mascara": m, "topo": y0, "aba": [int(fx.min()), int(fx.max())],
                       "cor": cor, "junta": (float(fx.mean()), float(y0 + 10))}
    quadril = None
    if gancho - barra >= 15:                  # calça: enchimento entre a barra e o gancho
        dentro = _erodir(todas & ~preto, 2)
        forma = _erodir(todas, ESPESSURA // 2)       # com o contorno (traço do enchimento cai em cima dele)
        esq, dir_ = [], []
        for y in range(barra, gancho):
            xs = np.nonzero(forma[y])[0]
            if len(xs):
                esq.append((int(xs.min()), y)); dir_.append((int(xs.max()), y))
        if esq:
            topo_q = (esq[0][0], barra - ABA_PERNA), (dir_[0][0], barra - ABA_PERNA)
            pontos = [topo_q[0]] + esq + dir_[::-1] + [topo_q[1]]
            cor = _cor_mais_comum(im[barra:gancho][dentro[barra:gancho]][:, :3])
            quadril = {"pontos": pontos, "cor": cor}
    return {"lados": lados, "todas": todas, "barra": barra, "gancho": int(gancho), "quadril": quadril}


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


def gravar_pernas(slug: str, im: np.ndarray, pernas: dict[str, Any], arte_base: str) -> dict[str, Any]:
    destino = pasta_arte(slug) / "pernas"
    destino.mkdir(parents=True, exist_ok=True)
    man: dict[str, Any] = {"personagem": slug, "versao": 1, "origem": "vetorizado", "licenca": "própria",
                           "arte": arte_base, "barra": pernas["barra"], "gancho": pernas["gancho"], "lados": {}}
    for lado, p in pernas["lados"].items():
        v = vetorizar(im, p["mascara"])
        x0, x1 = p["aba"]
        # aba escondida embaixo da roupa: a cor da perna, do corte para cima
        aba = (f'<rect x="{x0 - v["x"]}" y="0" width="{x1 - x0 + 1}" height="{p["topo"] - v["y"] + ABA_PERNA + 6}" '
               f'fill="{_hex(p["cor"])}"/>')
        (destino / f"perna_{lado}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v["w"]} {v["h"] + ABA_PERNA}">{aba}'
            f'<g transform="translate(0,{ABA_PERNA})">{v["svg"]}</g></svg>', "utf-8")
        man["lados"][lado] = {"x": int(v["x"]), "y": int(v["y"]) - ABA_PERNA, "w": int(v["w"]),
                              "h": int(v["h"]) + ABA_PERNA, "caminhos": v["caminhos"],
                              "junta": [round(p["junta"][0], 1), round(p["junta"][1], 1)]}
    q = pernas["quadril"]
    # enchimento do quadril (atrás das pernas), com contorno: perna aberta mostra a costura do gancho
    man["quadril"] = ({"pontos": [[int(x), int(y)] for x, y in q["pontos"]], "cor": _hex(q["cor"]),
                       "contorno": ESPESSURA} if q else None)
    (pasta_arte(slug) / "pernas.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
    return man


def carregar_axilas(slug: str) -> dict[str, list[int]] | None:
    """Axilas marcadas à mão no painel (quem não tem vão entre a manga e o corpo)."""
    try:
        dados = json.loads((pasta_arte(slug) / "axilas.json").read_text("utf-8"))
        return {l: [int(dados[l][0]), int(dados[l][1])] for l in ("e", "d") if l in dados}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def marcar_axilas(slug: str, axilas_: dict[str, Any]) -> dict[str, Any]:
    """Grava as axilas marcadas à mão e refaz braço + manga, roupa e pernas do personagem."""
    _validar(slug)
    base = next(iter(sorted((config.PERSONAGENS / slug).glob("neutro-*.png"))), None)
    if base is None:
        raise FileNotFoundError(f"{slug}: falta o desenho neutro (neutro-A.png).")
    with Image.open(base) as im:
        larg, alt = im.size
    limpo: dict[str, list[int]] = {}
    for lado in ("e", "d"):
        p = axilas_.get(lado)
        if not (isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(c, (int, float)) for c in p)):
            raise ValueError("Marque as duas axilas (esquerda e direita).")
        x, y = int(round(p[0])), int(round(p[1]))
        if not (0 <= x < larg and 0 <= y < alt):
            raise ValueError("Axila fora do desenho.")
        limpo[lado] = [x, y]
    if limpo["e"][0] >= limpo["d"][0]:
        raise ValueError("A axila esquerda (da imagem) tem que ficar à esquerda da direita.")
    destino = pasta_arte(slug)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "axilas.json").write_text(json.dumps(limpo), "utf-8")
    bracos = vetorizar_bracos(slug)
    roupa = vetorizar_roupa(slug)
    return {"axilas": limpo, "bracos": bracos, "roupa": roupa}


def carregar_pernas(slug: str) -> dict[str, Any] | None:
    try:
        return json.loads((pasta_arte(slug) / "pernas.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def _perto_do(m: np.ndarray, r: int) -> np.ndarray:
    return dilatar(m, r)


def carregar_roupa(slug: str) -> dict[str, Any] | None:
    try:
        return json.loads((pasta_arte(slug) / "roupa.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def carregar_bracos(slug: str) -> dict[str, Any] | None:
    try:
        return json.loads((pasta_arte(slug) / "bracos.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


SLUG_OK = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
ARQUIVO_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,80}$")


def _validar(slug: str, arquivo: str | None = None) -> None:
    if not SLUG_OK.match(slug or ""):
        raise ValueError("Personagem inválido.")
    if arquivo is not None and not ARQUIVO_OK.match(arquivo or ""):
        raise ValueError("Arquivo inválido.")


def personagens() -> list[dict[str, Any]]:
    """Quem tem arte para vetorizar e quantas cabeças já tem."""
    saida = []
    if not config.PERSONAGENS.exists():
        return saida
    for pasta in sorted(p for p in config.PERSONAGENS.iterdir() if p.is_dir()):
        artes = [p for p in pasta.glob("*.png") if not p.stem.startswith("referencia")]
        if not artes:
            continue
        man = carregar(pasta.name) or {}
        bra = carregar_bracos(pasta.name) or {}
        neutro = next(iter(sorted(pasta.glob("neutro-*.png"))), None)
        saida.append({"slug": pasta.name, "artes": len(artes), "cabecas": len(man.get("itens", {})),
                      "descartadas": len(man.get("descartados", {})), "expressoes": man.get("expressoes", {}),
                      "bracos": len(bra.get("lados", {})), "roupa": carregar_roupa(pasta.name) is not None,
                      "pernas": (pasta_arte(pasta.name) / "pernas.json").exists(),
                      "neutro": neutro.name if neutro else None,
                      "axilas_marcadas": carregar_axilas(pasta.name) is not None})
    return saida


def nao_usar(slug: str, arquivo: str) -> dict[str, Any]:
    """Tira uma cabeça da biblioteca SEM apagar: o SVG vai para cabecas/nao-usadas/."""
    _validar(slug, arquivo)
    man = carregar(slug)
    if not man or arquivo not in man["itens"]:
        raise FileNotFoundError(f"{slug}: cabeça {arquivo} não está em uso.")
    pasta = pasta_arte(slug) / "cabecas"
    (pasta / "nao-usadas").mkdir(exist_ok=True)
    origem = pasta / f"{arquivo}.svg"
    if origem.exists():
        origem.replace(pasta / "nao-usadas" / f"{arquivo}.svg")
    man.setdefault("nao_usadas", {})[arquivo] = man["itens"].pop(arquivo)
    man["descartados"][arquivo] = "o Julio tirou (não usar)"
    man["expressoes"] = {e: k for e, k in man["expressoes"].items() if k != arquivo}
    for k in sorted(man["itens"]):                       # a expressão pega a próxima variação
        e = _expressao_do_arquivo(k)
        if e and e not in man["expressoes"]:
            man["expressoes"][e] = k
    _gravar(slug, man)
    return man


def usar(slug: str, arquivo: str) -> dict[str, Any]:
    """Traz de volta uma cabeça tirada com nao_usar()."""
    _validar(slug, arquivo)
    man = carregar(slug)
    if not man or arquivo not in man.get("nao_usadas", {}):
        raise FileNotFoundError(f"{slug}: {arquivo} não está entre as não usadas.")
    pasta = pasta_arte(slug) / "cabecas"
    guardado = pasta / "nao-usadas" / f"{arquivo}.svg"
    if guardado.exists():
        guardado.replace(pasta / f"{arquivo}.svg")
    man["itens"][arquivo] = man["nao_usadas"].pop(arquivo)
    man["descartados"].pop(arquivo, None)
    e = _expressao_do_arquivo(arquivo)
    if e and e not in man["expressoes"]:
        man["expressoes"][e] = arquivo
    _gravar(slug, man)
    return man


def _gravar(slug: str, man: dict[str, Any]) -> None:
    (pasta_arte(slug) / "cabecas.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), "utf-8")
