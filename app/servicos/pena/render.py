"""Render do motor pena: prepara voz e som, e faz ficha, folha de quadros, teste, prévia e vídeo final.

Determinístico: a mesma cena (com as mesmas falas) dá os mesmos quadros. Os quadros saem em paralelo
(no máximo 4 processos) e em blocos, na ordem, direto para o ffmpeg.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import multiprocessing
import os
import subprocess
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Callable

from PIL import Image, ImageDraw

from .. import conferencia_fala, montagem
from . import cabeca, cena as cena_mod, cenario, conferir, esqueleto, personagem, quadro, sonoplastia, tempos, traco

ETAPAS = ("ficha", "folha", "teste", "previa", "final")
FPS = 30
TESTE_S = 10.0
BLOCO = 60
RABO_S = 0.15            # depois da última palavra: o Edge deixa ~0,8 s de silêncio que só alongaria o plano
MAX_PROCESSOS = 4
LARGURA = {"teste": 720, "previa": 720, "final": 1080}
VERMELHO = (200, 40, 36)


# --------------------------------------------------------------------------- preparo

def _chave(texto: str, perfil) -> str:
    return hashlib.sha1(repr((texto, perfil.como_dict())).encode()).hexdigest()[:12]


async def _fala(texto: str, ficha: dict, pasta: Path) -> tuple[Path, list, float]:
    """mp3 da fala (com cache por texto+voz), marcas das palavras e duração."""
    perfil = tempos.perfil_da_ficha(ficha)
    mp3 = pasta / "falas" / f"{_chave(texto, perfil)}.mp3"
    marcas_arq = mp3.with_suffix(".tempos.json")
    if mp3.exists() and marcas_arq.exists():
        marcas = [tuple(m) for m in json.loads(marcas_arq.read_text(encoding="utf-8"))]
    else:
        marcas = await tempos.falar_com_tempos(texto, perfil, mp3)
    wav = mp3.with_suffix(".wav")
    if not wav.exists():
        montagem.mp3_para_wav(mp3, wav)
    dur = montagem.duracao_wav(wav)
    if marcas:
        dur = min(dur, marcas[-1][1] + RABO_S)
    return mp3, marcas, dur


async def preparar(cena: dict, pasta: Path) -> dict:
    """Valida, gera as falas e os sons, resolve os tempos e mixa. Grava cena_resolvida.json e audio.wav."""
    c = cena_mod.validar(cena)
    pasta.mkdir(parents=True, exist_ok=True)
    fichas = {f["id"]: f for f in c["elenco"]}
    fichas["narrador"] = c["narrador"]
    falas, marcas, duracoes, avisos = [], [], [], []
    ouvir = conferencia_fala.disponivel()
    for i, p in enumerate(c["planos"]):
        texto = p["fala"]["texto"]
        mp3, m, dur = await _fala(texto, fichas[p["fala"].get("quem", "narrador")], pasta)
        falas.append(mp3)
        marcas.append(m or None)
        duracoes.append(dur)
        if ouvir:
            laudo = await asyncio.to_thread(conferencia_fala.conferir, mp3.with_suffix(".wav"), texto)
            if laudo.get("faltou"):
                avisos.append({"codigo": "FALA_COMEU_PALAVRA", "plano": i + 1,
                               "texto": "A voz comeu palavra: " + ", ".join(laudo["faltou"]) + ". Reescreva a fala."})
    r = cena_mod.resolver(cena, marcas, duracoes)
    sons = await sonoplastia.gerar(sonoplastia.eventos(r), fichas, pasta)
    audio = pasta / "audio.wav"
    await asyncio.to_thread(sonoplastia.mixar, [(p["fala_inicio"], f) for p, f in zip(r["planos"], falas)],
                            [(e["t"], e["arquivo"]) for e in sons], [], cena_mod.duracao_total(r), audio)
    (pasta / "cena_resolvida.json").write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
    return {"cena_r": r, "audio": audio, "avisos": avisos}


# --------------------------------------------------------------------------- ficha e folha

def _txt(d: ImageDraw.ImageDraw, xy, texto: str, tam: int, cor=(29, 26, 23), ancora="la") -> None:
    d.text(xy, texto, font=montagem._fonte(tam), fill=cor, anchor=ancora)


def ficha(cena_r: dict, destino: Path) -> Path:
    """Elenco nas 8 expressões e de corpo inteiro, cenários usados e a paleta com os códigos."""
    elenco = list(cena_r["fichas"].values())
    cel, corpo_w, linha_h = 200, 260, 300
    usados = list(dict.fromkeys((p["cenario"], p["luz"]) for p in cena_r["planos"]))
    larg = corpo_w + cel * len(cabeca.EXPRESSOES)
    cen_w = 220
    alt = 60 + linha_h * len(elenco) + 60 + int(cen_w * 16 / 9) + 40 + 140
    folha_img = Image.new("RGB", (larg, alt), "#f6efe0")
    d = ImageDraw.Draw(folha_img)
    _txt(d, (20, 16), f"Ficha — {cena_r.get('titulo', '')}", 30)
    for i, f in enumerate(elenco):
        y0 = 60 + i * linha_h
        partes = [f'<g transform="translate({corpo_w / 2},{linha_h - 30}) scale(0.42)">'
                  f'{personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "dir")}</g>']
        for k, e in enumerate(cabeca.EXPRESSOES):
            partes.append(f'<g transform="translate({corpo_w + k * cel + cel / 2},{linha_h - 70}) scale(0.95)">'
                          f'{cabeca.svg(f, e, None, False)}</g>')
        img = traco.raster(traco.svg("".join(partes), larg, linha_h), larg)
        folha_img.paste(img, (0, y0), img)
        _txt(d, (12, y0 + 6), f["id"], 22)
        for k, e in enumerate(cabeca.EXPRESSOES):
            _txt(d, (corpo_w + k * cel + cel / 2, y0 + linha_h - 40), e, 18, ancora="ma")
    y = 60 + linha_h * len(elenco) + 20
    _txt(d, (20, y), "Cenários", 24)
    for k, (nome, luz) in enumerate(usados):
        cam = cenario.camadas(nome, luz, cena_r["paleta"], cena_r["semente"])
        doc = traco.svg(cam["ceu"] + cam["fundo"] + cam["meio"] + cam["frente"], quadro.L, quadro.A)
        im = traco.raster(doc, cen_w).convert("RGB")
        x = 20 + k * (cen_w + 20)
        if x + cen_w > larg:
            break
        folha_img.paste(im, (x, y + 36))
        _txt(d, (x, y + 40 + im.height), f"{nome} ({luz})", 16)
    y = alt - 120
    _txt(d, (20, y), "Paleta", 24)
    for k, cor in enumerate(cena_r["paleta"]):
        d.rectangle((20 + k * 170, y + 36, 170 + k * 170, y + 86), fill=cor, outline=(29, 26, 23), width=3)
        _txt(d, (20 + k * 170, y + 92), cor, 16)
    destino.parent.mkdir(parents=True, exist_ok=True)
    folha_img.save(destino)
    return destino


def folha(cena_r: dict, destino: Path, avisos: list[dict] | None = None) -> Path:
    """Um quadro por plano (no meio do plano), numerado, com os avisos daquele plano em vermelho."""
    avisos = conferir.avisos(cena_r) if avisos is None else avisos
    planos = cena_r["planos"]
    larg, cols = 300, min(4, max(1, len(planos)))
    alt_q = int(larg * quadro.A / quadro.L)
    texto_h = 90
    linhas = (len(planos) + cols - 1) // cols
    img = Image.new("RGB", (cols * larg, linhas * (alt_q + texto_h)), "#26221e")
    d = ImageDraw.Draw(img)
    for i, p in enumerate(planos):
        x, y = (i % cols) * larg, (i // cols) * (alt_q + texto_h)
        img.paste(quadro.quadro(cena_r, (p["inicio"] + p["fim"]) / 2, larg), (x, y))
        d.rectangle((x + 6, y + 6, x + 46, y + 40), fill=(29, 26, 23))
        _txt(d, (x + 26, y + 23), str(i + 1), 24, (255, 216, 74), "mm")
        meus = [a["codigo"] for a in avisos if a["plano"] == i + 1]
        for k, cod in enumerate(meus[:4]):
            _txt(d, (x + 8, y + alt_q + 6 + k * 20), cod, 16, VERMELHO)
        if not meus:
            _txt(d, (x + 8, y + alt_q + 6), f"{p['fim'] - p['inicio']:.1f} s", 16, (200, 190, 170))
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


# --------------------------------------------------------------------------- vídeo

_CENA: dict | None = None


def _iniciar(cena_r: dict) -> None:
    global _CENA
    _CENA = cena_r


def _quadro_bytes(args: tuple[float, int]) -> tuple[tuple[int, int], bytes]:
    t, largura = args
    q = quadro.quadro(_CENA, t, largura)
    return q.size, q.tobytes()


def _quadros(cena_r: dict, tempos_s: list[float], largura: int, processos: int):
    """Gera os quadros na ordem, em blocos, num pool de no máximo 4 processos (1 = no próprio processo)."""
    if processos <= 1:
        _iniciar(cena_r)
        for t in tempos_s:
            tam, dados = _quadro_bytes((t, largura))
            yield Image.frombytes("RGB", tam, dados)
        return
    # spawn: o render roda numa thread do servidor, e fork com threads vivas pode travar o processo filho
    with ProcessPoolExecutor(max_workers=processos, initializer=_iniciar, initargs=(cena_r,),
                             mp_context=multiprocessing.get_context("spawn")) as pool:
        for k in range(0, len(tempos_s), BLOCO):
            for tam, dados in pool.map(_quadro_bytes, [(t, largura) for t in tempos_s[k:k + BLOCO]]):
                yield Image.frombytes("RGB", tam, dados)


def video(cena_r: dict, audio: Path, destino: Path, largura: int, de_s: float = 0.0, ate_s: float | None = None,
          fps: int = FPS, processos: int | None = None, progresso: Callable[[float, str], None] | None = None) -> Path:
    total = cena_mod.duracao_total(cena_r)
    ate_s = total if ate_s is None else min(ate_s, total)
    n = max(1, int(round((ate_s - de_s) * fps)))
    tempos_s = [de_s + i / fps for i in range(n)]
    processos = max(1, min(MAX_PROCESSOS, processos or os.cpu_count() or 1))

    def contando():
        for i, q in enumerate(_quadros(cena_r, tempos_s, largura, processos)):
            if progresso and i % fps == 0:
                progresso(i / n, f"quadro {i} de {n}")
            yield q

    with tempfile.TemporaryDirectory() as tmp:
        som = Path(audio)
        if de_s > 0:
            som = Path(tmp) / "trecho.wav"
            subprocess.run([montagem.ffmpeg(), "-y", "-loglevel", "error", "-ss", f"{de_s:.3f}", "-i", str(audio),
                            str(som)], check=True)
        montagem.montar_video(contando(), som, destino, fps=fps)
    return destino


# --------------------------------------------------------------------------- etapas

async def rodar(cena: dict, pasta: Path, etapa: str, progresso: Callable[[float, str], None] | None = None,
                processos: int | None = None) -> dict:
    """Roda uma etapa. teste = 10 s a 720; prévia = tudo a 720; final = tudo a 1080."""
    if etapa not in ETAPAS:
        raise ValueError(f"A etapa '{etapa}' não existe. Use: {', '.join(ETAPAS)}.")
    avisar = progresso or (lambda f, t: None)
    avisar(0.0, "preparando voz e som")
    prep = await preparar(cena, pasta)
    r = prep["cena_r"]
    avisos = prep["avisos"] + await asyncio.to_thread(conferir.avisos, r)
    arquivos: dict[str, str] = {}
    avisar(0.2, f"fazendo {etapa}")
    if etapa == "ficha":
        arquivos["ficha"] = str(await asyncio.to_thread(ficha, r, pasta / "ficha.png"))
    elif etapa == "folha":
        arquivos["folha"] = str(await asyncio.to_thread(folha, r, pasta / "folha.png", avisos))
    else:
        ate = TESTE_S if etapa == "teste" else None
        sub = lambda f, t: avisar(0.2 + 0.8 * f, t)   # noqa: E731
        arquivos[etapa] = str(await asyncio.to_thread(video, r, prep["audio"], pasta / f"{etapa}.mp4", LARGURA[etapa],
                                                      0.0, ate, FPS, processos, sub))
    avisar(1.0, "pronto")
    return {"arquivos": arquivos, "avisos": avisos}
