"""Montagem do vídeo: junta cenas, vozes, som e legenda, e gera os arquivos.

Saídas de cada episódio, em dados/episodios/<id>/saida/:
  short.mp4   9:16, para o YouTube Shorts
  longo.mp4   16:9, para o vídeo longo
  capa_a/b/c.png  três miniaturas para testar no YouTube
  quadro0.png     o primeiro quadro, que é a capa no feed

Regras que a montagem aplica sozinha:
  - legenda nunca cobre rosto nem ação (procura área livre);
  - placar e relógio no canto superior esquerdo, fora dos botões do Shorts;
  - nada parado: a cena sempre tem zoom, tremida ou pulo;
  - pausa cômica antes da piada;
  - último quadro emenda no primeiro.
"""
from __future__ import annotations

import itertools
import json
import math
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import arte

TAXA = 44100
# 30 fps: animação de Short a 15 fps engasga e o YouTube recomprime pior.
FPS = 30


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        achado = shutil.which("ffmpeg")
        if not achado:
            raise RuntimeError("ffmpeg não encontrado. Rode: pip install imageio-ffmpeg")
        return achado


# Prazo de cada chamada do ffmpeg. A fila roda um trabalho por vez; sem prazo,
# um ffmpeg pendurado deixava a produção parada para sempre.
TEMPO_FFMPEG = 900       # converter, mixar e gravar
TEMPO_MEDICAO = 180      # loudness: só decodifica, não grava
# Montar o vídeo: o `tempo` vale SEM AVANÇO (nenhum quadro novo). Desenhar os quadros leva
# mais que 900 s num episódio longo (ep. 15, 03/12/2026) e o vigia matava um ffmpeg saudável.
TEMPO_TOTAL_VIDEO = 4 * 3600


def _rodar_ffmpeg(cmd: list[str], tempo: int = TEMPO_FFMPEG,
                  **kwargs: Any) -> subprocess.CompletedProcess:
    """Roda o ffmpeg com prazo, para a fila não esperar um processo pendurado."""
    try:
        return subprocess.run(cmd, timeout=tempo, **kwargs)
    except subprocess.TimeoutExpired as erro:
        raise RuntimeError(f"o ffmpeg passou de {tempo}s e foi interrompido "
                           f"(saída: {cmd[-1]})") from erro


# --------------------------------------------------------------------------- #
# Tipografia
# --------------------------------------------------------------------------- #

def _fonte(tamanho: int, negrito: bool = True) -> ImageFont.FreeTypeFont:
    nomes = (["arialbd.ttf", "seguibl.ttf", "segoeuib.ttf", "calibrib.ttf"] if negrito
             else ["arial.ttf", "segoeui.ttf", "calibri.ttf"])
    for nome in nomes:
        for base in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
            alvo = base / nome
            if alvo.exists():
                return ImageFont.truetype(str(alvo), tamanho)
    for alt in ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(alt, tamanho)
        except Exception:
            continue
    return ImageFont.load_default(tamanho)


def _texto_contornado(d: ImageDraw.ImageDraw, xy, texto, fonte, preenchimento,
                      contorno=(26, 26, 26), espessura=6, ancora="mm") -> None:
    d.text(xy, texto, font=fonte, fill=preenchimento, anchor=ancora,
           stroke_width=espessura, stroke_fill=contorno)


def _fonte_que_cabe(d: ImageDraw.ImageDraw, texto: str, tamanho: int,
                    largura_max: int) -> ImageFont.FreeTypeFont:
    """Diminui a fonte até o texto caber na largura, para nunca cortar letra."""
    f = _fonte(tamanho)
    while tamanho > 14 and d.textlength(texto, font=f) > largura_max:
        tamanho = int(tamanho * 0.92)
        f = _fonte(tamanho)
    return f


def _quebrar(texto: str, fonte, largura_max: int, d: ImageDraw.ImageDraw) -> list[str]:
    palavras = texto.split()
    linhas, atual = [], ""
    for p in palavras:
        teste = f"{atual} {p}".strip()
        if d.textlength(teste, font=fonte) <= largura_max or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


def _coracao(d: ImageDraw.ImageDraw, cx: float, cy: float, r: float, cor) -> None:
    d.ellipse((cx - r, cy - r * 0.8, cx, cy + r * 0.2), fill=cor)
    d.ellipse((cx, cy - r * 0.8, cx + r, cy + r * 0.2), fill=cor)
    d.polygon([(cx - r * 0.98, cy - r * 0.15), (cx + r * 0.98, cy - r * 0.15), (cx, cy + r * 1.05)], fill=cor)


def painel_comentario(quadro: Image.Image, f: "Formato", palavra: str, segundos: float,
                      canal: str = "E Se Fosse?") -> Image.Image:
    """Painel de comentário que sobe e "digita" a palavra pedida (CTA do fim do Short).

    0–0,35 s sobe da borda; depois cada letra entra a cada 0,12 s com cursor
    piscando; quando a palavra termina, um coração aparece no canto."""
    largura = int(f.largura * (0.84 if f.vertical else 0.48))
    altura = int(f.altura * (0.12 if f.vertical else 0.20))
    x = (f.largura - largura) // 2
    # no meio: a pergunta fica no alto e o mascote embaixo
    alvo_y = int(f.altura * (0.43 if f.vertical else 0.40))
    sobe = min(1.0, max(0.0, segundos / 0.35))
    sobe = 1 - (1 - sobe) ** 3
    y = int(f.altura + (alvo_y - f.altura) * sobe)

    base = quadro.convert("RGBA")
    camada = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    raio = int(altura * 0.22)
    d.rounded_rectangle((x + 8, y + 10, x + largura + 8, y + altura + 10), raio, fill=(0, 0, 0, 90))
    d.rounded_rectangle((x, y, x + largura, y + altura), raio, fill=(255, 255, 255, 250),
                        outline=(26, 26, 26, 255), width=max(3, altura // 40))
    av = int(altura * 0.56)
    ax, ay = x + int(altura * 0.22), y + (altura - av) // 2
    d.ellipse((ax, ay, ax + av, ay + av), fill=(255, 212, 59, 255), outline=(26, 26, 26, 255), width=3)
    d.text((ax + av / 2, ay + av / 2), "?", font=_fonte(int(av * 0.62)), fill=(26, 26, 26), anchor="mm")

    tx = ax + av + int(altura * 0.18)
    d.text((tx, y + altura * 0.30), f"@voce · {canal}", font=_fonte(int(altura * 0.17), negrito=False),
           fill=(110, 110, 110), anchor="lm")
    digitar = max(0.0, segundos - 0.45)
    n = min(len(palavra), int(digitar / 0.12))
    texto = palavra[:n]
    cursor = "|" if (n < len(palavra) or int(segundos * 2.5) % 2 == 0) else ""
    fonte = _fonte_que_cabe(d, palavra + "|", int(altura * 0.36), largura - (tx - x) - int(altura * 0.6))
    d.text((tx, y + altura * 0.66), texto + cursor, font=fonte, fill=(26, 26, 26), anchor="lm")
    if n >= len(palavra) and palavra:
        pop = min(1.0, (digitar - len(palavra) * 0.12) / 0.2)
        r = altura * 0.13 * (0.6 + 0.4 * pop)
        _coracao(d, x + largura - altura * 0.30, y + altura * 0.52, r, (235, 64, 90, 255))
    base.alpha_composite(camada)
    return base.convert("RGB")


# --------------------------------------------------------------------------- #
# Composição de um quadro
# --------------------------------------------------------------------------- #

@dataclass
class Formato:
    nome: str
    largura: int
    altura: int

    @property
    def vertical(self) -> bool:
        return self.altura > self.largura


SHORT = Formato("short", 1080, 1920)
LONGO = Formato("longo", 1920, 1080)
RASCUNHO_SHORT = Formato("short", 720, 1280)
RASCUNHO_LONGO = Formato("longo", 1280, 720)


def _zonas_proibidas(f: Formato) -> list[tuple[int, int, int, int]]:
    """Onde a interface do app cobre a tela. No Shorts: direita e base."""
    if not f.vertical:
        return [(0, int(f.altura * 0.92), f.largura, f.altura)]
    return [
        (int(f.largura * 0.80), int(f.altura * 0.35), f.largura, f.altura),   # botões
        (0, int(f.altura * 0.84), f.largura, f.altura),                        # título/canal
        (0, 0, f.largura, int(f.altura * 0.06)),                               # barra do topo
    ]


def _caixa_faixa(f: Formato, y: int, altura: int) -> tuple[int, int, int, int]:
    """A faixa que a legenda ocupa quando começa em y."""
    margem = int(f.largura * 0.05)
    return (margem, y, f.largura - margem, y + altura)


def _folga(caixa: tuple[int, int, int, int],
           proibidas: list[tuple[int, int, int, int]]) -> int:
    """0 se a caixa cruza alguma proibida; senão a menor distância até elas."""
    return min((_distancia(caixa, p) for p in proibidas), default=9999)


def _por_texto(d: ImageDraw.ImageDraw, f: Formato, texto: str, fonte,
               proibidas: list[tuple[int, int, int, int]],
               pontos: tuple[tuple[float, float], ...], contorno: int = 0,
               ) -> tuple[int, int, tuple[int, int, int, int], int] | None:
    """Onde cabe um texto sem cobrir ninguém.

    Mede a caixa REAL do desenho (a palavra nem sempre ocupa a largura toda) e
    devolve (x, y, caixa, folga) do primeiro ponto com folga suficiente; se
    nenhum tiver, o de maior folga.
    """
    suficiente = max(6, int(f.altura * 0.012))
    melhor = None
    for cx, cy in pontos:
        x, y = int(f.largura * cx), int(f.altura * cy)
        caixa = d.textbbox((x, y), texto, font=fonte, anchor="mm",
                           stroke_width=contorno)
        caixa = tuple(int(v) for v in caixa)  # type: ignore[assignment]
        folga = _folga(caixa, proibidas)
        if melhor is None or folga > melhor[3]:
            melhor = (x, y, caixa, folga)
        if folga >= suficiente:
            return x, y, caixa, folga
    return melhor


def _area_livre(f: Formato, ocupadas: list[tuple[int, int, int, int]],
                altura_bloco: int) -> tuple[int, int]:
    """Acha uma faixa horizontal livre para a legenda. Devolve (y_topo, largura)."""
    proibidas = _zonas_proibidas(f) + ocupadas
    margem = int(f.largura * 0.05)
    largura = f.largura - 2 * margem
    inicio = int(f.altura * 0.08)
    fim = int(f.altura * 0.82) - altura_bloco

    # Bloco alto demais para a faixa útil: desce para o fundo dela, nunca para o
    # topo, senão a legenda cai em cima do título e os dois textos se somam.
    if fim <= inicio:
        return max(0, int(f.altura * 0.82) - altura_bloco), largura

    passo = max(8, altura_bloco // 4)
    melhor, melhor_folga = fim, -1
    for y in range(inicio, fim, passo):
        caixa = (margem, y, margem + largura, y + altura_bloco)
        folga = min((_distancia(caixa, p) for p in proibidas), default=9999)
        if folga > melhor_folga:
            melhor, melhor_folga = y, folga
        if folga > altura_bloco:
            break
    # nada ficou livre: joga para o rodapé da faixa útil, longe do título
    if melhor_folga <= 0:
        melhor = fim
    return melhor, largura


def _distancia(a, b) -> int:
    """0 se as caixas se cruzam; senão a menor distância vertical."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    if ax1 < bx0 or bx1 < ax0:
        return 9999
    if ay1 < by0:
        return by0 - ay1
    if by1 < ay0:
        return ay0 - by1
    return 0


# O contorno branco usa filtro de máximo, que é caro. Como a peça redimensionada
# se repete entre quadros, o resultado fica guardado.
_cache_contorno: dict[tuple, Image.Image] = {}
_cache_peca: dict[tuple, tuple[Image.Image, Image.Image]] = {}


def _com_contorno(peca: Image.Image, espessura: int) -> Image.Image:
    chave = (id(peca), peca.size, espessura)
    pronto = _cache_contorno.get(chave)
    if pronto is None:
        pronto = arte.contorno_branco(peca, espessura)
        if len(_cache_contorno) > 200:
            _cache_contorno.clear()
        _cache_contorno[chave] = pronto
    return pronto


def compor_quadro(f: Formato, fundo: Image.Image, atores: list[dict[str, Any]],
                  *, legenda: str = "", cor_legenda=(255, 255, 255),
                  palavra_chave: str = "", onomatopeia: str = "",
                  hud: dict | None = None, titulo: str = "",
                  t: float = 0.0, tremida: float = 0.0) -> Image.Image:
    """Monta um quadro completo."""
    quadro = fundo.copy().convert("RGBA")
    d = ImageDraw.Draw(quadro)
    ocupadas: list[tuple[int, int, int, int]] = []
    # As caixas dos textos ficam à parte: se não houver faixa livre de tudo,
    # a legenda prefere desviar dos outros textos antes de desviar das pernas.
    textos: list[tuple[int, int, int, int]] = []

    for ator in atores:
        img: Image.Image = ator["imagem"]
        escala = ator.get("escala", 1.0)
        # Squash & stretch: estica e achata sem trocar o desenho nem o traço.
        escala_y = escala * ator.get("escala_y", 1.0)
        alvo_h = max(1, int(f.altura * ator.get("altura_rel", 0.45) * escala_y))
        alvo_w = max(1, int(img.width * alvo_h / img.height * ator.get("escala_x", 1.0)))
        chave_peca = (id(img), alvo_w, alvo_h)
        cacheada = _cache_peca.get(chave_peca)
        if cacheada is None:
            peca = img.resize((alvo_w, alvo_h), Image.LANCZOS)
            if len(_cache_peca) >= 96:
                _cache_peca.clear()
            # Mantém a origem viva enquanto seu id é usado como chave.
            _cache_peca[chave_peca] = (img, peca)
        else:
            _, peca = cacheada
        margem = 0
        if ator.get("giro"):
            # gira em volta do pé, não do centro: senão o personagem desliza
            margem = int(max(alvo_w, alvo_h) * 0.12)
            folgado = Image.new("RGBA", (alvo_w + margem * 2, alvo_h + margem * 2), (0, 0, 0, 0))
            folgado.alpha_composite(peca, (margem, margem))
            peca = folgado.rotate(ator["giro"], resample=Image.BICUBIC,
                                  center=(folgado.width / 2, folgado.height - margem))
            alvo_w, alvo_h = peca.size
        if ator.get("contorno"):
            peca = _com_contorno(peca, 7)
        x = int(f.largura * ator.get("x_rel", 0.5) - alvo_w / 2 + tremida)
        y = int(f.altura * ator.get("y_rel", 0.78) - alvo_h)
        if ator.get("pode_sair"):
            # objeto atravessando: pode entrar e sair pelas laterais
            pass
        elif ator.get("pode_cortar"):
            # figura cortada (close de rosto, por exemplo) GRUDA na borda de baixo
            # e sangra um pouco para fora: nunca pode ficar boiando no meio.
            y = f.altura - alvo_h + int(f.altura * ator.get("sangra", 0.03))
        else:
            # o pé nunca passa da linha do chão nem some para fora do quadro
            y = min(y, int(f.altura * ator.get("y_rel", 0.78)) - alvo_h)
            if y + alvo_h > f.altura:
                y = f.altura - alvo_h
        y += margem  # compensa a folga inferior da rotação em torno dos pés
        quadro.alpha_composite(peca, (max(-alvo_w, x), max(-alvo_h, y)))
        # Onde o desenho está de verdade dentro da imagem (o vetor tem folga
        # em volta para pulo e braço): é o que a legenda evita e onde vai a etiqueta.
        cx0, cy0, cx1, cy1 = ator.get("caixa") or (0.0, 0.0, 1.0, 1.0)
        bx0, by0 = x + int(alvo_w * cx0), y + int(alvo_h * cy0)
        bx1, by1 = x + int(alvo_w * cx1), y + int(alvo_h * cy1)
        ocupadas.append((bx0, by0, bx1, by0 + int((by1 - by0) * 0.45)))  # rosto = topo do corpo

        if ator.get("etiqueta"):
            fe = _fonte(max(14, int(f.altura * 0.016)))
            tx, ty = (bx0 + bx1) // 2, max(16, by0 - int(f.altura * 0.016))
            larg = d.textlength(ator["etiqueta"], font=fe) + 20
            d.rounded_rectangle([tx - larg / 2, ty - 14, tx + larg / 2, ty + 14],
                                radius=8, fill=(26, 26, 26, 220))
            d.text((tx, ty), ator["etiqueta"], font=fe, fill=(255, 255, 255), anchor="mm")

    if hud:
        fh = _fonte(max(16, int(f.altura * 0.019)))
        texto = f"{hud.get('rotulo', 'RESOLVIDOS')} {hud.get('valor', 0)}   {hud.get('relogio', '')}"
        larg = d.textlength(texto, font=fh) + 28
        d.rounded_rectangle([24, 24, 24 + larg, 24 + int(f.altura * 0.035)],
                            radius=10, fill=(26, 26, 26, 225))
        d.text((38, 24 + int(f.altura * 0.0175)), texto, font=fh,
               fill=(255, 212, 59), anchor="lm")
        caixa = (0, 0, int(24 + larg), int(24 + f.altura * 0.035))
        ocupadas.append(caixa)
        textos.append(caixa)

    if titulo:
        ft = _fonte(int(f.altura * (0.052 if f.vertical else 0.07)))
        linhas = _quebrar(titulo, ft, int(f.largura * 0.9), d)
        if len(linhas) > 3:
            ft = _fonte(int(f.altura * (0.040 if f.vertical else 0.055)))
            linhas = _quebrar(titulo, ft, int(f.largura * 0.9), d)
        alt = int(f.altura * 0.062)
        y0 = int(f.altura * 0.10)
        for i, linha in enumerate(linhas[:3]):
            _texto_contornado(d, (f.largura / 2, y0 + i * alt), linha, ft, (255, 212, 59),
                              espessura=max(5, int(f.altura * 0.006)))
        caixa = (0, y0 - alt, f.largura, y0 + len(linhas[:3]) * alt)
        ocupadas.append(caixa)
        textos.append(caixa)

    if palavra_chave:
        pulso = 1 + 0.05 * math.sin(t * 9)
        base = int(f.altura * (0.075 if f.vertical else 0.1) * pulso)
        esp = max(6, int(f.altura * 0.007))
        proibidas = ocupadas + _zonas_proibidas(f)
        pontos = ((0.5, 0.30), (0.5, 0.24), (0.5, 0.36), (0.5, 0.18), (0.5, 0.42),
                  (0.5, 0.50), (0.5, 0.12), (0.5, 0.58), (0.5, 0.08))
        # A palavra-chave tem que caber sem cobrir rosto, HUD, título nem a
        # onomatopeia: procura a melhor faixa e, se não houver, diminui a letra.
        posto = None
        for fator in (1.0, 0.86, 0.74, 0.64, 0.55):
            fp = _fonte_que_cabe(d, palavra_chave, int(base * fator),
                                 int(f.largura * 0.90))
            posto = _por_texto(d, f, palavra_chave, fp, proibidas, pontos, esp)
            if posto and posto[3] >= max(6, int(f.altura * 0.012)):
                break
        if posto:
            _, py, caixa, _ = posto
            _texto_contornado(d, (f.largura / 2, py), palavra_chave, fp, (255, 212, 59),
                              espessura=esp)
            ocupadas.append(caixa)
            textos.append(caixa)

    if onomatopeia:
        # A onomatopeia também é texto: foge do rosto, do HUD e da palavra-chave.
        proibidas = ocupadas + _zonas_proibidas(f)
        pontos = ((0.78, 0.22), (0.22, 0.22), (0.78, 0.36), (0.22, 0.36),
                  (0.78, 0.12), (0.22, 0.12), (0.5, 0.12), (0.78, 0.46),
                  (0.22, 0.46), (0.5, 0.46))
        for fator, larg in ((1.0, 0.50), (0.85, 0.42), (0.72, 0.36), (0.60, 0.30)):
            fo = _fonte_que_cabe(d, onomatopeia, int(f.altura * 0.07 * fator),
                                 int(f.largura * larg * 0.8))
            posto = _por_texto(d, f, onomatopeia, fo, proibidas, pontos, 6)
            if posto is None or posto[3] <= 0:
                continue        # nenhum lugar livre: tenta menor ou nem desenha
            ox, oy, caixa, _ = posto
            giro = math.sin(t * 5) * 6
            camada = Image.new("RGBA", (int(f.largura * larg),
                                       int(f.altura * 0.14 * fator)), (0, 0, 0, 0))
            dc = ImageDraw.Draw(camada)
            _texto_contornado(dc, (camada.width / 2, camada.height / 2), onomatopeia,
                              fo, (255, 79, 123), espessura=6)
            camada = camada.rotate(giro, expand=False, resample=Image.BICUBIC)
            quadro.alpha_composite(camada, (ox - camada.width // 2, oy - camada.height // 2))
            ocupadas.append(caixa)
            textos.append(caixa)
            break

    if legenda:
        fl = _fonte(int(f.altura * (0.033 if f.vertical else 0.042)))
        linhas = _quebrar(legenda, fl, int(f.largura * 0.86), d)
        if len(linhas) > 2:   # texto longo: diminui em vez de cortar a frase
            fl = _fonte(int(f.altura * (0.026 if f.vertical else 0.034)))
            linhas = _quebrar(legenda, fl, int(f.largura * 0.86), d)[:3]
        alt_linha = int(f.altura * (0.040 if f.vertical else 0.05))
        bloco = alt_linha * len(linhas) + int(f.altura * 0.02)
        y0, _ = _area_livre(f, ocupadas, bloco)
        if _folga(_caixa_faixa(f, y0, bloco), textos) <= 0:
            # Melhor encostar numa perna do que sobrepor dois textos.
            y0, _ = _area_livre(f, textos, bloco)
        for i, linha in enumerate(linhas):
            _texto_contornado(d, (f.largura / 2, y0 + alt_linha * (i + 0.5)), linha, fl,
                              cor_legenda, espessura=max(4, int(f.altura * 0.005)))

    return quadro.convert("RGB")


# --------------------------------------------------------------------------- #
# Áudio
# --------------------------------------------------------------------------- #

def _ler_wav(caminho: Path) -> np.ndarray:
    with wave.open(str(caminho), "rb") as f:
        bruto = f.readframes(f.getnframes())
        dados = np.frombuffer(bruto, dtype=np.int16).astype(np.float64) / 32768
        if f.getnchannels() == 2:
            dados = dados.reshape(-1, 2).mean(axis=1)
        if f.getframerate() != TAXA:
            n = int(len(dados) * TAXA / f.getframerate())
            dados = np.interp(np.linspace(0, len(dados), n, endpoint=False),
                              np.arange(len(dados)), dados)
    return dados


def mp3_para_wav(origem: Path, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    _rodar_ffmpeg([ffmpeg(), "-y", "-loglevel", "error", "-i", str(origem),
                   "-ar", str(TAXA), "-ac", "1", str(destino)], check=True)
    return destino


def duracao_wav(caminho: Path) -> float:
    with wave.open(str(caminho), "rb") as f:
        return f.getnframes() / f.getframerate()


def alterar_tom_wav(origem: Path, destino: Path, semitons: int) -> Path:
    """Muda a altura da voz e preserva o número de amostras da fala."""
    with wave.open(str(origem), "rb") as wav:
        taxa, amostras = wav.getframerate(), wav.getnframes()
    fator = 2 ** (semitons / 12)
    exe = ffmpeg()
    filtros = _rodar_ffmpeg([exe, "-hide_banner", "-filters"], tempo=30,
                            check=True, capture_output=True, text=True).stdout
    if any(linha.split()[1:2] == ["rubberband"] for linha in filtros.splitlines()):
        efeito = f"rubberband=pitch={fator:.8f}:formant=shifted"
    else:
        taxa_intermediaria = round(taxa * fator)
        efeito = f"asetrate={taxa_intermediaria},aresample={taxa},atempo={taxa / taxa_intermediaria:.8f}"
    with tempfile.TemporaryDirectory(dir=destino.parent) as tmp:
        novo = Path(tmp) / "voz.wav"
        _rodar_ffmpeg([exe, "-y", "-loglevel", "error", "-i", str(origem),
                       "-af", f"{efeito},apad,atrim=end_sample={amostras}", "-ar", str(taxa),
                       "-c:a", "pcm_s16le", str(novo)], tempo=60, check=True)
        novo.replace(destino)
    return destino


class Mixer:
    """Mistura tudo numa trilha só, posicionando cada som no tempo certo."""

    def __init__(self, duracao: float):
        self.dados = np.zeros(int(TAXA * duracao) + TAXA)

    def por(self, onda: np.ndarray, segundo: float, volume: float = 1.0) -> None:
        ini = int(TAXA * segundo)
        fim = ini + len(onda)
        if fim > len(self.dados):
            self.dados = np.pad(self.dados, (0, fim - len(self.dados)))
        self.dados[ini:fim] += onda * volume

    def em_loop(self, onda: np.ndarray, inicio: float, fim: float, volume: float,
                rampa_s: float = 0.5) -> None:
        if len(onda) == 0:
            return
        total = int(TAXA * (fim - inicio))
        if total <= 0:
            return
        repetido = np.tile(onda, int(total / len(onda)) + 1)[:total]
        # suaviza entrada e saída (curta quando é emenda entre cenas: sem "buraco")
        rampa = min(len(repetido) // 8, int(TAXA * rampa_s))
        if rampa > 0:
            repetido[:rampa] *= np.linspace(0, 1, rampa)
            repetido[-rampa:] *= np.linspace(1, 0, rampa)
        self.por(repetido, inicio, volume)

    def salvar(self, caminho: Path) -> Path:
        pico = float(np.max(np.abs(self.dados))) or 1.0
        dados = (self.dados / max(pico, 1.0) * 0.92 * 32767).astype(np.int16)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(caminho), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(TAXA)
            f.writeframes(dados.tobytes())
        return caminho


# --------------------------------------------------------------------------- #
# Render
# --------------------------------------------------------------------------- #

def _loudness(caminho: Path) -> float | None:
    """Loudness integrado (LUFS) do arquivo, medido pelo loudnorm."""
    r = _rodar_ffmpeg(
        [ffmpeg(), "-hide_banner", "-i", str(caminho),
         "-af", "loudnorm=print_format=json", "-f", "null", "-"],
        tempo=TEMPO_MEDICAO, capture_output=True, text=True)
    ini, fim = r.stderr.rfind("{"), r.stderr.rfind("}")
    if ini < 0 or fim <= ini:
        return None
    try:
        return float(json.loads(r.stderr[ini:fim + 1])["input_i"])
    except (KeyError, ValueError, json.JSONDecodeError):
        return None


def normalizar_audio(origem: Path, destino: Path, alvo: float = -14.0) -> Path:
    """Duas passadas de loudnorm: mede e aplica em modo linear.

    Uma passada só (dinâmica) erra o alvo em 2-3 LU. Em duas, o arquivo sai
    realmente no nível que o YouTube usa (~-14 LUFS), sem bombear o volume.
    """
    import json as _json

    filtro = f"loudnorm=I={alvo}:TP=-1.5:LRA=11"
    medicao = _rodar_ffmpeg(
        [ffmpeg(), "-hide_banner", "-i", str(origem),
         "-af", f"{filtro}:print_format=json", "-f", "null", "-"],
        tempo=TEMPO_MEDICAO, capture_output=True, text=True)
    texto = medicao.stderr
    ini, fim = texto.rfind("{"), texto.rfind("}")
    if ini < 0 or fim <= ini:
        raise RuntimeError("o loudnorm não devolveu a medição")
    dados = _json.loads(texto[ini:fim + 1])
    aplicado = (f"{filtro}:measured_I={dados['input_i']}:measured_TP={dados['input_tp']}"
                f":measured_LRA={dados['input_lra']}"
                f":measured_thresh={dados['input_thresh']}"
                f":offset={dados['target_offset']}:linear=true")
    destino.parent.mkdir(parents=True, exist_ok=True)
    _rodar_ffmpeg(
        [ffmpeg(), "-y", "-loglevel", "error", "-i", str(origem),
         "-af", aplicado, "-ar", str(TAXA), "-ac", "1", str(destino)],
        check=True)

    # Ajuste fino: o modo linear costuma ficar 1-2 LU abaixo do alvo. Mede o
    # resultado e aplica o ganho que falta, com limitador em -1,5 dBFS.
    for _ in range(2):
        atual = _loudness(destino)
        if atual is None:
            break
        diferenca = alvo - atual
        if abs(diferenca) < 0.4:
            break
        ajuste = destino.with_name(destino.stem + "-ajuste.wav")
        _rodar_ffmpeg(
            [ffmpeg(), "-y", "-loglevel", "error", "-i", str(destino),
             "-af", f"volume={diferenca:.2f}dB,alimiter=limit=0.841:level=false",
             "-ar", str(TAXA), "-ac", "1", str(ajuste)], check=True)
        ajuste.replace(destino)
    return destino


def _erro_do_ffmpeg(erros: Any) -> str:
    """Última linha do que o ffmpeg reclamou (ele fica em -loglevel error: é pouco e útil)."""
    try:
        erros.seek(0)
        texto = erros.read().decode("utf-8", "replace").strip()
    except (OSError, ValueError):
        return ""
    if not texto:
        return ""
    return ": " + texto.splitlines()[-1][:300]


def montar_video(quadros: Iterable[Image.Image], audio: Path, destino: Path,
                 fps: int = FPS, tempo: int = TEMPO_FFMPEG) -> Path:
    """Só substitui o vídeo publicado na pasta de saída depois de concluir o render."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent, prefix=".render-") as tmp:
        parcial = Path(tmp) / destino.name
        _codificar_video(quadros, audio, parcial, fps, tempo)
        parcial.replace(destino)
    return destino


def _codificar_video(quadros: Iterable[Image.Image], audio: Path, destino: Path,
                     fps: int, tempo: int) -> None:
    """Escreve os quadros direto no ffmpeg, sem salvar PNG no disco.

    Aceita um gerador: cada quadro é composto e enviado na hora, então a
    memória fica constante em vez de guardar o vídeo inteiro.

    O ffmpeg tem prazo com um vigia que mata o processo — inclusive quando ele
    para de ler e a escrita do quadro trava. `tempo` conta segundos SEM AVANÇO
    (nenhum quadro novo, ou o ffmpeg finalizando); TEMPO_TOTAL_VIDEO é o teto. Qualquer
    falha vira RuntimeError com a última linha do ffmpeg, e o arquivo pela
    metade é apagado, para a galeria não publicar um vídeo quebrado.
    """
    fluxo = iter(quadros)
    primeiro = next(fluxo)
    larg, alt = primeiro.size
    cmd = [
        ffmpeg(), "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{larg}x{alt}", "-r", str(fps), "-i", "-",
        "-i", str(audio),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "44100",
        "-shortest", "-movflags", "+faststart",
        str(destino),
    ]
    estourou = {"sim": False}
    with tempfile.TemporaryFile() as erros:      # stderr em arquivo: encher o pipe travaria o ffmpeg
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=erros)

        def _matar() -> None:
            estourou["sim"] = True
            proc.kill()

        inicio = time.monotonic()
        avanco = {"em": inicio}
        parar = threading.Event()

        def _vigiar() -> None:
            passo = min(1.0, max(0.01, min(tempo, TEMPO_TOTAL_VIDEO) / 5))
            while not parar.wait(passo):
                agora = time.monotonic()
                if agora - avanco["em"] > tempo or agora - inicio > TEMPO_TOTAL_VIDEO:
                    _matar()
                    return

        vigia = threading.Thread(target=_vigiar, daemon=True)
        vigia.cancel = parar.set                  # o finally abaixo chama vigia.cancel()
        vigia.start()
        try:
            for q in itertools.chain((primeiro,), fluxo):
                proc.stdin.write(q.tobytes())
                avanco["em"] = time.monotonic()
                if estourou["sim"]:
                    break
            proc.stdin.close()
            avanco["em"] = time.monotonic()
            proc.wait()
        except (BrokenPipeError, OSError) as erro:
            proc.kill()
            proc.wait()
            destino.unlink(missing_ok=True)
            raise RuntimeError(_mensagem(estourou, tempo, erros, destino)) from erro
        except BaseException:                # o gerador de quadros falhou: não deixa o ffmpeg vivo
            proc.kill()
            proc.wait()
            destino.unlink(missing_ok=True)
            raise
        finally:
            vigia.cancel()
        if proc.returncode != 0:
            destino.unlink(missing_ok=True)
            raise RuntimeError(_mensagem(estourou, tempo, erros, destino))


def _mensagem(estourou: dict[str, bool], tempo: int, erros: Any, destino: Path) -> str:
    if estourou["sim"]:
        return (f"o ffmpeg passou de {tempo}s e foi interrompido ao montar "
                f"{destino.name}{_erro_do_ffmpeg(erros)}")
    return f"ffmpeg falhou ao montar o vídeo ({destino.name}){_erro_do_ffmpeg(erros)}"


# --------------------------------------------------------------------------- #
# O completo da novelinha (concatenação dos Shorts já prontos)
# --------------------------------------------------------------------------- #

# O que precisa bater para a concatenação copiar os streams. Duração NÃO
# entra: cada episódio tem a sua, de propósito.
CAMPOS_DO_FORMATO = ("largura", "altura", "fps", "codec", "perfil", "pix_fmt",
                     "audio_codec", "taxa_audio", "canais")


def formato_do_video(d: dict[str, Any] | None) -> tuple | None:
    """A assinatura que decide cópia ou re-encode (None quando não deu para ler)."""
    if not d or not d.get("largura") or not d.get("altura"):
        return None
    return tuple(d.get(c) for c in CAMPOS_DO_FORMATO)


def descricao_video(caminho: Path) -> dict[str, Any] | None:
    """Formato, codecs e duração pelo cabeçalho do ffmpeg (None se não der para ler).

    A concatenação sem re-encode só vale quando os episódios têm a mesma
    assinatura (tamanho, fps exato, codec/perfil/pixel e áudio); é esta leitura
    que decide entre copiar e re-encodar. O fps fica com duas casas: 30 e 30.00
    são o mesmo, 29.97 e 30 não são.
    """
    try:
        r = _rodar_ffmpeg([ffmpeg(), "-i", str(caminho)], tempo=TEMPO_MEDICAO,
                          capture_output=True, text=True, errors="ignore")
    except Exception:
        return None
    dados: dict[str, Any] = {"largura": None, "altura": None, "fps": None, "duracao": None,
                             "codec": "", "perfil": "", "pix_fmt": "",
                             "audio_codec": "", "taxa_audio": None, "canais": ""}
    for linha in (r.stderr or "").splitlines():
        if "Video:" in linha and dados["largura"] is None:
            achado = re.search(r"(\d{2,5})x(\d{2,5})", linha)
            if achado:
                dados["largura"], dados["altura"] = int(achado.group(1)), int(achado.group(2))
            achado = re.search(r"([\d.]+)\s*fps", linha)
            if achado:
                dados["fps"] = round(float(achado.group(1)), 2)
            # "Video: h264 (High), yuv420p, 1080x1920…": codec, perfil e pixel
            resto = linha.split("Video:", 1)[1].strip()
            dados["codec"] = resto.split("(")[0].split(",")[0].strip()
            achado = re.search(r"\(([^)]+)\)", resto)
            dados["perfil"] = achado.group(1).strip() if achado else ""
            achado = re.search(r"\b(yuv\w+|rgb\w+|gray\w*|nv12|p010\w*)\b", resto)
            dados["pix_fmt"] = achado.group(1) if achado else ""
        elif "Audio:" in linha and not dados["audio_codec"]:
            resto = linha.split("Audio:", 1)[1].strip()
            # "aac (LC) (mp4a / 0x…)" é o mesmo aac em todo render: fica só o nome
            dados["audio_codec"] = resto.split("(")[0].split(",")[0].strip()
            achado = re.search(r"(\d+)\s*Hz", resto)
            dados["taxa_audio"] = int(achado.group(1)) if achado else None
            for canal in ("stereo", "mono", "5.1", "7.1"):
                if canal in resto:
                    dados["canais"] = canal
                    break
        elif "Duration:" in linha and dados["duracao"] is None:
            bruto = linha.split("Duration:")[1].split(",")[0].strip()
            try:
                h, m, s = bruto.split(":")
                dados["duracao"] = round(int(h) * 3600 + int(m) * 60 + float(s), 2)
            except ValueError:
                pass
    if not dados["largura"] or not dados["altura"]:
        return None
    return dados


def metadados_do_completo(resumo: dict[str, Any], canal: str = "E Se Fosse?") -> dict[str, Any]:
    """Título, descrição e hashtags do vídeo que junta a novelinha inteira.

    O completo é um vídeo de vídeo, não um episódio: a descrição lista os
    episódios na ordem, porque é isso que faz alguém que caiu no meio voltar
    para o começo.
    """
    serie = str(resumo.get("serie") or "Novelinha")
    eps = resumo.get("episodios") or []
    titulo = f"{serie} — a novelinha completa ({len(eps)} episódios)"[:100]
    linhas = [f"A novelinha “{serie}” inteira, do primeiro gancho ao último.", ""]
    for e in eps:
        linhas.append(f"{int(e.get('numero') or 0)}. {e.get('titulo') or ''}")
    linhas += ["", f"{len(eps)} episódios de cerca de um minuto, na ordem em que a história foi ao ar.",
               f"Canal {canal}: E se…?", "", "#esefosse #novelinha #animação"]
    return {"titulo": titulo, "descricao": "\n".join(linhas),
            "hashtags": ["#esefosse", "#novelinha", "#animação"],
            "serie": serie, "episodios": [int(e.get("numero") or 0) for e in eps]}


def _linha_da_lista(caminho: Path) -> str:
    """Uma linha do arquivo de concat: aspas simples com o escape do ffmpeg."""
    return "file '" + str(caminho.resolve().as_posix()).replace("'", "'\\''") + "'"


def montar_completo(videos: list[Path], destino: Path, tempo: int = TEMPO_FFMPEG) -> Path:
    """Só substitui o compilado da série depois de concluir a montagem."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destino.parent, prefix=".render-") as tmp:
        parcial = Path(tmp) / destino.name
        _codificar_completo(videos, parcial, tempo)
        parcial.replace(destino)
    return destino


def _codificar_completo(videos: list[Path], destino: Path, tempo: int) -> None:
    """Junta os Shorts da novelinha num vídeo só, na ordem dada.

    Copia os streams quando todos os episódios têm a mesma assinatura de vídeo
    e áudio (tamanho, fps exato, codec, perfil, pixel, codec/faixa/canais de
    áudio) — o caso normal, mesma receita de render. A duração de cada episódio
    é diferente de propósito (1:00, 1:12…), então ela não entra na comparação.
    Misturou rascunho com final (720x1280 com 1080x1920) ou outra receita de
    encode, re-encoda uma vez, ajustando tudo para o formato do primeiro.

    Falha vira RuntimeError e o parcial é apagado: a galeria não pode oferecer
    um completo pela metade como se estivesse pronto.
    """
    videos = [Path(v) for v in videos]
    if len(videos) < 2:
        raise ValueError("um completo precisa de pelo menos dois episódios")
    faltam = [v.name for v in videos if not v.exists()]
    if faltam:
        raise RuntimeError(f"falta o vídeo de {len(faltam)} episódio(s): {', '.join(faltam)}")

    descricoes = [descricao_video(v) for v in videos]
    primeiro = next((d for d in descricoes if d), None)
    # Compara a assinatura do formato (tamanho, fps, codec, perfil, pixel e
    # áudio): a duração muda de episódio para episódio e faria todo completo
    # cair no re-encode.
    formato = formato_do_video(primeiro)
    copia = formato is not None and all(formato_do_video(d) == formato for d in descricoes)

    lista = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False)
    try:
        lista.write("\n".join(_linha_da_lista(v) for v in videos) + "\n")
        lista.close()
        cmd = [ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
               "-i", lista.name]
        if copia:
            cmd += ["-c", "copy"]
        else:
            largura, altura = ((primeiro["largura"], primeiro["altura"]) if primeiro
                               else (SHORT.largura, SHORT.altura))
            fps = (primeiro or {}).get("fps") or FPS
            cmd += ["-vf", (f"scale={largura}:{altura}:force_original_aspect_ratio=decrease,"
                            f"pad={largura}:{altura}:(ow-iw)/2:(oh-ih)/2"),
                    "-r", str(fps),
                    "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "44100"]
        cmd += ["-movflags", "+faststart", str(destino)]
        try:
            r = _rodar_ffmpeg(cmd, tempo=tempo, capture_output=True, text=True, errors="ignore")
        except Exception:
            destino.unlink(missing_ok=True)
            raise
        if r.returncode != 0:
            destino.unlink(missing_ok=True)
            linhas = (r.stderr or "").strip().splitlines()
            detalhe = f": {linhas[-1][:300]}" if linhas else ""
            raise RuntimeError(f"ffmpeg falhou ao juntar a novelinha ({destino.name}){detalhe}")
    finally:
        Path(lista.name).unlink(missing_ok=True)
