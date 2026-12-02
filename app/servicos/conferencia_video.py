"""Conferência automática do vídeo pronto, ANTES da prévia chegar ao Julio.

Mede o que as aulas da Criadores IA mostraram que decide um Short (e que dá para
medir por código), compara com a meta e grava `saida/conferencia.json`:

  ritmo          trocas de imagem a cada 10 s (meta ~13; corte, zoom de impacto,
                 flash, efeito) — pela linha do tempo e pelo vídeo de verdade
  rosto          % do tempo com rosto em close (meta 1/3 a 1/2)
  1º quadro      o rosto enche a tela no primeiro quadro (capa no feed)
  tela parada    trechos sem mudança na imagem (ffmpeg freezedetect)
  buraco de som  silêncio entre falas que cai 10 dB ou mais (o som nunca "some")
  loudness       ~-14 LUFS, o nível em que o YouTube toca
  duração        35 a 60 s
  fala           (opcional) o whisper ouve o vídeo e compara com o roteiro

Nada aqui reprova sozinho: cada item volta "ok" ou "aviso" com o número e o
que fazer. Quem decide continua sendo o checkpoint da prévia.
"""
from __future__ import annotations

from .. import config

import json
import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Any

import numpy as np

from . import camera, montagem

META_TROCAS_10S = 13.0
MIN_TROCAS_10S = 10.0
META_CLOSE = (0.30, 0.60)
MAX_PARADO_S = 1.5
QUEDA_DB = 10.0
DURACAO_SHORT = (35.0, 60.0)
LOUDNESS = (-15.5, -12.5)


def _item(chave: str, nome: str, ok: bool, valor: Any, meta: str, dica: str = "") -> dict[str, Any]:
    return {"chave": chave, "nome": nome, "status": "ok" if ok else "aviso",
            "valor": valor, "meta": meta, "dica": "" if ok else dica}


# --------------------------------------------------------------------------- #
# Pela linha do tempo (sabemos exatamente o que está na tela em cada instante)
# --------------------------------------------------------------------------- #

def ritmo_da_linha(linha: list[dict[str, Any]]) -> dict[str, Any]:
    """Trocas de imagem, tempo de close e segundo de cada troca, a partir da linha do tempo."""
    duracao = float(linha[-1]["fim"]) if linha else 0.0
    trocas: list[float] = []
    close = 0.0
    for b in linha:
        if b["tipo"] == "quadro0":
            close += b["fim"] - b["inicio"]           # o rosto enche a tela
            continue
        trocas.append(float(b["inicio"]))
        if b["tipo"] == "final":
            # painel de comentário sobe e a palavra é digitada enquanto o pedido é
            # falado; depois disto só a emenda no primeiro quadro (sem gancho mudo)
            d = b["fim"] - b["inicio"]
            trocas += [b["inicio"] + 0.45,
                       b["inicio"] + max(0.45, min(0.95, d - 0.4)),
                       b["fim"] - 0.35]
            continue
        if b["tipo"] != "cena":
            continue
        cena = b["cena"]
        tomadas = b.get("_tomadas") or camera.tomadas_da_cena(
            cena, b["inicio"], b["fim"], b.get("falas", []),
            bool(cena.get("acoes") or cena.get("objetos_cena")),
            len(cena.get("personagens", [])), b.get("reacoes"))
        for tm in tomadas[1:]:
            trocas.append(tm.inicio)
        close += sum(tm.fim - tm.inicio for tm in tomadas if tm.tipo == "fala")
        d = b["fim"] - b["inicio"]
        if cena.get("palavra_chave"):
            trocas.append(b["inicio"] + 0.24 * d)
        if cena.get("onomatopeia"):
            trocas.append(b["inicio"] + 0.5 * d)
        from .produtor import fala_do_roteiro
        for fa in b.get("falas", []):
            if fa.get("efeito") or fala_do_roteiro(cena, b, fa).get("efeito"):
                trocas.append(fa["inicio"])
    trocas = sorted(set(round(x, 2) for x in trocas))
    por_10s = len(trocas) / max(1.0, duracao) * 10
    # maior trecho sem nenhuma troca
    marcos = [0.0] + trocas + [duracao]
    maior_vazio = max((b - a for a, b in zip(marcos, marcos[1:])), default=0.0)
    return {"duracao": round(duracao, 2), "trocas": len(trocas), "trocas_por_10s": round(por_10s, 1),
            "pct_close": round(close / max(0.001, duracao), 3), "maior_sem_troca_s": round(maior_vazio, 2)}


# --------------------------------------------------------------------------- #
# Pelo arquivo pronto
# --------------------------------------------------------------------------- #

def medir_video(mp4: Path) -> dict[str, Any]:
    """Cortes de verdade (mudança de cena) e trechos de tela parada, numa passada do ffmpeg."""
    cmd = [montagem.ffmpeg(), "-hide_banner", "-nostats", "-i", str(mp4), "-an",
           "-vf", "scale=360:-2,freezedetect=n=0.002:d=0.8,select='gt(scene\\,0.18)',showinfo",
           "-f", "null", "-"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    log = r.stderr
    cortes = [float(m) for m in re.findall(r"pts_time:([0-9.]+)", log)]
    inicios = [float(m) for m in re.findall(r"freeze_start: ([0-9.]+)", log)]
    duracoes = [float(m) for m in re.findall(r"freeze_duration: ([0-9.]+)", log)]
    return {"cortes_detectados": len(cortes),
            "parado_s": round(sum(duracoes), 2),
            "parados": [{"inicio": round(i, 2), "duracao": round(d, 2)} for i, d in zip(inicios, duracoes)]}


def medir_audio(wav: Path, linha: list[dict[str, Any]]) -> dict[str, Any]:
    """Buracos de som entre falas: o nível cai QUEDA_DB ou mais abaixo do nível das falas."""
    onda = montagem._ler_wav(wav)
    if onda.ndim > 1:
        onda = onda.mean(axis=1)
    janela = int(montagem.TAXA * 0.05)
    n = len(onda) // janela
    if n == 0:
        return {"buracos": [], "loudness": None}
    blocos = onda[: n * janela].reshape(n, janela).astype(np.float64)
    db = 20 * np.log10(np.sqrt((blocos ** 2).mean(axis=1)) + 1e-9)
    falas = [(fa["inicio"], fa["fim"]) for b in linha for fa in b.get("falas", [])]
    if not falas:
        return {"buracos": [], "loudness": montagem._loudness(wav)}
    em_fala = np.zeros(n, dtype=bool)
    for a, b in falas:
        em_fala[int(a / 0.05): int(b / 0.05)] = True
    ref = float(np.median(db[em_fala])) if em_fala.any() else float(np.median(db))
    inicio_conteudo = linha[0]["fim"] if linha and linha[0]["tipo"] == "quadro0" else 0.0
    fim_conteudo = linha[-1]["fim"]
    buracos, atual = [], None
    for i in range(n):
        t = i * 0.05
        baixo = (not em_fala[i]) and db[i] < ref - QUEDA_DB and inicio_conteudo <= t < fim_conteudo
        if baixo and atual is None:
            atual = t
        elif not baixo and atual is not None:
            if t - atual >= 0.3:
                buracos.append({"inicio": round(atual, 2), "duracao": round(t - atual, 2)})
            atual = None
    return {"buracos": buracos, "nivel_fala_db": round(ref, 1), "loudness": montagem._loudness(wav)}


def _normalizar(texto: str) -> list[str]:
    t = unicodedata.normalize("NFKD", texto.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", t)


def conferir_falas(mp4: Path, linha: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Ouve o vídeo pronto com o whisper (se instalado) e acha fala trocada ou coberta.

    Devolve None quando o faster-whisper não está instalado (o item fica "manual")."""
    try:
        from faster_whisper import WhisperModel  # type: ignore
    except Exception:
        return None
    modelo = WhisperModel("small", device="auto", compute_type="int8")
    segmentos, _ = modelo.transcribe(str(mp4), language="pt", word_timestamps=False)
    ouvido = _normalizar(" ".join(s.text for s in segmentos))
    problemas = []
    texto_ouvido = " ".join(ouvido)
    for b in linha:
        for fa in b.get("falas", []):
            palavras = _normalizar(fa.get("texto", ""))
            if len(palavras) < 2:
                continue
            achadas = sum(1 for p in palavras if p in ouvido)
            if achadas / len(palavras) < 0.6:
                problemas.append({"segundo": round(fa["inicio"], 1), "personagem": fa.get("personagem"),
                                  "texto": fa.get("texto"), "ouvidas": f"{achadas}/{len(palavras)}"})
    return {"problemas": problemas, "palavras_ouvidas": len(texto_ouvido.split())}


# --------------------------------------------------------------------------- #
# Tudo junto
# --------------------------------------------------------------------------- #

def conferir(linha: list[dict[str, Any]], mp4: Path | None = None, mix: Path | None = None,
             ouvir: bool = True) -> dict[str, Any]:
    r = ritmo_da_linha(linha)
    itens = [
        _item("ritmo", "Trocas de imagem a cada 10 s", r["trocas_por_10s"] >= MIN_TROCAS_10S,
              r["trocas_por_10s"], f"≥ {MIN_TROCAS_10S:.0f} (ideal ~{META_TROCAS_10S:.0f})",
              "Cenas com pouca fala ficam paradas: divida a cena, ponha palavra_chave/onomatopeia "
              "ou um efeito."),
        _item("sem_troca", "Maior trecho sem troca", r["maior_sem_troca_s"] <= 2.0,
              r["maior_sem_troca_s"], "≤ 2 s", "Tela parada é onde a pessoa desliza."),
        _item("close", "Tempo com rosto em close", META_CLOSE[0] <= r["pct_close"] <= META_CLOSE[1],
              f"{r['pct_close'] * 100:.0f}%", "30% a 60%",
              "Pouco close: cenas encenadas demais ou um personagem só. Mais falas curtas "
              "entre dois personagens aumentam o close."),
        _item("duracao", "Duração do Short", DURACAO_SHORT[0] <= r["duracao"] <= DURACAO_SHORT[1],
              r["duracao"], "35 a 60 s", "Fora da faixa: corte ou acrescente uma escalada."),
    ]
    resultado: dict[str, Any] = {"ritmo": r}
    if mp4 is not None and mp4.exists():
        try:
            v = medir_video(mp4)
            resultado["video"] = v
            try:
                from .montagem import descricao_video
                d = descricao_video(mp4)
                if d:
                    lado = min(d["largura"], d["altura"])
                    itens.append(_item("resolucao", "Resolução para publicar", lado >= 1080,
                                       f"{d['largura']}x{d['altura']}", "≥ 1080p (1080x1920)",
                                       "É o rascunho (720p): produza o final antes de pedir publicação."))
            except Exception:
                pass
            itens.append(_item("parado", "Tela parada (vídeo pronto)", v["parado_s"] <= MAX_PARADO_S,
                               v["parado_s"], f"≤ {MAX_PARADO_S} s no total",
                               "Trechos: " + ", ".join(f"{p['inicio']}s" for p in v["parados"][:5])))
        except Exception as erro:  # ffmpeg ausente ou vídeo estranho: não trava a produção
            resultado["video_erro"] = str(erro)[:200]
    if mix is not None and mix.exists():
        try:
            a = medir_audio(mix, linha)
            resultado["audio"] = a
            itens.append(_item("buraco_som", "Buracos de som entre falas", not a["buracos"],
                               len(a["buracos"]), "0 (sempre música ou efeito por baixo)",
                               "Em: " + ", ".join(f"{b['inicio']}s" for b in a["buracos"][:5])))
            if a.get("loudness") is not None:
                lu = a["loudness"]
                itens.append(_item("loudness", "Volume (LUFS)", LOUDNESS[0] <= lu <= LOUDNESS[1],
                                   round(lu, 1), "-14 ± 1,5", "Refaça a mixagem."))
        except Exception as erro:
            resultado["audio_erro"] = str(erro)[:200]
    if ouvir and mp4 is not None and mp4.exists():
        try:
            fal = conferir_falas(mp4, linha)
        except Exception as erro:
            fal = {"erro": str(erro)[:200], "problemas": []}
        if fal is None:
            itens.append({"chave": "falas", "nome": "Falas iguais ao roteiro", "status": "manual",
                          "valor": "—", "meta": "assista com som",
                          "dica": "Instale o faster-whisper para conferir sozinho."})
        else:
            resultado["falas"] = fal
            itens.append(_item("falas", "Falas iguais ao roteiro", not fal.get("problemas"),
                               len(fal.get("problemas", [])), "0 falas trocadas ou cobertas",
                               "; ".join(f"{p['segundo']}s {p['personagem']}" for p in fal["problemas"][:5])))
    itens.append({"chave": "olho", "nome": "Assistir 2 vezes (com e sem som)", "status": "manual",
                  "valor": "—", "meta": "legenda em cima do rosto, personagem cortado, momento parado",
                  "dica": "Anote o segundo e o problema: \"no 12 s a legenda cobre a boca\"."})
    avisos = sum(1 for i in itens if i["status"] == "aviso")
    resultado.update({"itens": itens, "avisos": avisos, "aprovado": avisos == 0})
    return resultado


def gravar(pasta_saida: Path, resultado: dict[str, Any]) -> Path:
    destino = pasta_saida / "conferencia.json"
    config.gravar_json(destino, resultado, ensure_ascii=False, indent=2)
    return destino


def ler(pasta_saida: Path) -> dict[str, Any] | None:
    alvo = pasta_saida / "conferencia.json"
    if not alvo.exists():
        return None
    try:
        return json.loads(alvo.read_text("utf-8"))
    except (OSError, ValueError):
        return None
