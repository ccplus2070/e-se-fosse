"""Moldes dos virais: a estrutura do roteiro que funcionou, sem o conteúdo.

Ideia adaptada do "script-breakdown" do TubeLabHQ/youtube-research-skills (MIT),
mas com os nossos dados: o radar acha os outliers, o yt-dlp traz a legenda
automática (nada de vídeo é baixado) e o Gemini quebra em gancho, premissa,
degraus, virada e final, e diz como esse MOLDE vira um "E se…?" nosso.

Regra do canal: copia-se o formato, nunca o vídeo. Por isso a transcrição
só passa pelo Gemini e não é guardada; fica só o molde (e o que NÃO copiar).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config

MAX_POR_RODADA = 3
OUTLIER_MINIMO = 3.0
DURACAO_MAXIMA_S = 180          # Shorts e vídeos curtos; vídeo longo não é o nosso molde
LIMITE_TRANSCRICAO = 6000

FORMATO_DO_CANAL = (
    "Nosso formato: Shorts de 40 a 55 s, desenho animado de humor para 10 a 16 anos, sempre uma pergunta "
    "\"E se…?\" na tela nos 2 primeiros segundos, troca de imagem a cada ~1 s (close de quem fala e plano médio), "
    "3 a 5 cenas que escalam a situação, uma virada no fim, um painel pedindo comentário (\"e se fosse com "
    "você?\") e o último quadro emendando no primeiro (loop). Elenco próprio, nada de personagem de outra obra."
)


def _pasta() -> Path:
    p = config.RADAR / "moldes"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _arquivo(video_id: str) -> Path:
    seguro = re.sub(r"[^A-Za-z0-9_-]", "", video_id)[:20]
    return _pasta() / f"{seguro}.json"


# --------------------------------------------------------------------------- #
# Legenda (só texto, via yt-dlp)
# --------------------------------------------------------------------------- #

def _segundos(carimbo: str) -> float:
    partes = carimbo.strip().replace(",", ".").split(":")
    try:
        return round(sum(float(x) * 60 ** i for i, x in enumerate(reversed(partes))), 1)
    except ValueError:
        return 0.0


def ler_vtt(texto: str) -> list[tuple[float, str]]:
    """WEBVTT -> [(segundo, frase)], sem tags e sem as repetições da legenda automática."""
    saida: list[tuple[float, str]] = []
    inicio = 0.0
    ultima = ""
    for linha in texto.replace("\r\n", "\n").split("\n"):
        if "-->" in linha:
            inicio = _segundos(linha.split("-->")[0])
            continue
        limpa = re.sub(r"<[^>]+>", "", linha).strip()
        if not limpa or limpa.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or limpa.isdigit():
            continue
        if limpa == ultima or (saida and limpa in saida[-1][1]):
            continue
        ultima = limpa
        saida.append((inicio, limpa))
    return saida


def legenda(video_id: str) -> list[tuple[float, str]]:
    """Legenda em português (manual ou automática); sem legenda devolve []."""
    exe = shutil.which("yt-dlp")
    if not exe:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        try:
            subprocess.run(
                [exe, "--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "pt.*,pt,en.*",
                 "--sub-format", "vtt", "--no-warnings", "--quiet", "-o", str(Path(tmp) / "%(id)s.%(ext)s"),
                 f"https://www.youtube.com/watch?v={video_id}"],
                capture_output=True, text=True, timeout=120, encoding="utf-8", errors="ignore")
        except subprocess.TimeoutExpired:
            return []
        arquivos = sorted(Path(tmp).glob("*.vtt"), key=lambda p: (not p.name.split(".")[-2].startswith("pt"), p.name))
        if not arquivos:
            return []
        return ler_vtt(arquivos[0].read_text("utf-8", errors="ignore"))


def _transcricao(frases: list[tuple[float, str]]) -> str:
    texto = "\n".join(f"[{s:.0f}s] {t}" for s, t in frases)
    return texto[:LIMITE_TRANSCRICAO]


# --------------------------------------------------------------------------- #
# Quebra do roteiro (Gemini)
# --------------------------------------------------------------------------- #

def _regras_do_canal() -> str:
    arq = Path(__file__).resolve().parents[2] / "docs" / "PROMPT-AGENTES.md"
    if not arq.exists():
        return ""
    txt = arq.read_text("utf-8")
    ini = txt.find("## 2.")
    if ini < 0:
        return ""
    fim = txt.find("\n## 3.", ini)
    return txt[ini:fim if fim > 0 else ini + 4000][:4000]


def montar_prompt(video: dict[str, Any], transcricao: str) -> str:
    return (
        "Você é o roteirista-chefe do canal de desenho \"Tá, E Se Fosse!\". Este vídeo de outro canal está "
        f"performando {video.get('outlier', '?')}x acima do normal do próprio canal "
        f"({video.get('views', 0):,} views). Título: \"{video.get('titulo', '')}\" · canal {video.get('canal', '')}"
        f" · {video.get('duracao') or '?'} s.\n\n"
        "Quebre o ROTEIRO em estrutura, para aprendermos o MOLDE (nunca o conteúdo). Use os segundos da "
        "transcrição.\n\n"
        f"{FORMATO_DO_CANAL}\n\n"
        "REGRAS DO CANAL (não podem ser quebradas):\n" + _regras_do_canal() + "\n\n"
        "TRANSCRIÇÃO (legenda automática, pode ter erros):\n" + transcricao + "\n\n"
        "Responda SOMENTE com um JSON:\n"
        '{"resumo": "1 frase: do que o vídeo trata",\n'
        ' "gancho": {"segundo": 0, "como": "o que prende nos 3 primeiros segundos"},\n'
        ' "premissa": "a situação central, em forma de pergunta",\n'
        ' "degraus": [{"segundo": 0, "o_que_acontece": "curto", "por_que_segura": "curto"}],\n'
        ' "virada": {"segundo": 0, "como": "a surpresa do fim"},\n'
        ' "final": "como termina: pede comentário? emenda no começo?",\n'
        ' "ritmo": "falas curtas ou longas, quantos personagens, quantas trocas de cena",\n'
        ' "molde": "o FORMATO em 1 ou 2 frases, sem nada do conteúdo do autor",\n'
        ' "como_usar": "como aplicar o molde no nosso formato, com o nosso elenco",\n'
        ' "exemplo_tema": "E se …? (um tema NOVO nosso com esse molde)",\n'
        ' "pilar": "Escola|Família|Jogo|Brasil|Sátira",\n'
        ' "nao_copiar": "o que é do autor e não usamos (bordão, personagem, piada, título)",\n'
        ' "serve_para_short": true}\n'
        "3 a 6 degraus. Se a transcrição não deixa ver a estrutura, diga isso no resumo e devolva "
        "serve_para_short false.")


def candidatos(ranking: list[dict[str, Any]] | None = None, quantos: int = MAX_POR_RODADA) -> list[dict[str, Any]]:
    """Outliers curtos do último radar que ainda não foram quebrados."""
    from . import radar
    ranking = radar.ultimo_ranking() if ranking is None else ranking
    saida = []
    for v in ranking:
        vid = v.get("video_id")
        if not vid or _arquivo(vid).exists():
            continue
        if float(v.get("outlier") or 0) < OUTLIER_MINIMO:
            continue
        dur = v.get("duracao")
        if dur and float(dur) > DURACAO_MAXIMA_S:
            continue
        saida.append(v)
    saida.sort(key=lambda v: (-float(v.get("outlier") or 0), -int(v.get("views") or 0)))
    return saida[:quantos]


async def quebrar(video: dict[str, Any]) -> dict[str, Any]:
    """Um vídeo: legenda -> Gemini -> molde gravado em dados/radar/moldes/<id>.json."""
    import asyncio
    from . import consultoria
    vid = video["video_id"]
    frases = await asyncio.to_thread(legenda, vid)
    base = {"video_id": vid, "titulo": video.get("titulo", ""), "canal": video.get("canal", ""),
            "views": int(video.get("views") or 0), "outlier": video.get("outlier"),
            "duracao": video.get("duracao") or (round(frases[-1][0]) if frases else None),
            "criado_em": datetime.now().isoformat(timespec="minutes")}
    if len(frases) < 3:
        # sem legenda não dá para ver a estrutura; marca para não tentar de novo
        molde = {**base, "sem_legenda": True}
    else:
        resposta, _ = await consultoria._gemini(montar_prompt(base, _transcricao(frases)), busca_web=False)
        campos = ("resumo", "gancho", "premissa", "degraus", "virada", "final", "ritmo", "molde", "como_usar",
                  "exemplo_tema", "pilar", "nao_copiar", "serve_para_short")
        molde = {**base, **{k: resposta.get(k) for k in campos if k in resposta}, "falas": len(frases)}
    _arquivo(vid).write_text(json.dumps(molde, ensure_ascii=False, indent=2), "utf-8")
    return molde


async def quebrar_varios(quantos: int = MAX_POR_RODADA) -> dict[str, Any]:
    feitos, falhas = [], []
    for v in candidatos(quantos=max(1, min(quantos, MAX_POR_RODADA))):
        try:
            feitos.append(await quebrar(v))
        except Exception as erro:
            falhas.append({"video_id": v.get("video_id"), "erro": str(erro)[:200]})
    return {"moldes": feitos, "falhas": falhas,
            "com_estrutura": sum(1 for m in feitos if not m.get("sem_legenda"))}


def listar(limite: int = 12, so_com_estrutura: bool = True) -> list[dict[str, Any]]:
    pasta = config.RADAR / "moldes"
    if not pasta.exists():
        return []
    saida = []
    for arq in sorted(pasta.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            m = json.loads(arq.read_text("utf-8"))
        except json.JSONDecodeError:
            continue
        if so_com_estrutura and (m.get("sem_legenda") or not m.get("molde")):
            continue
        saida.append(m)
        if len(saida) >= limite:
            break
    return saida


def para_o_contexto(limite: int = 6) -> list[dict[str, Any]]:
    """Versão curta para os gerentes e para o 'Virar temas nossos' (economiza tokens)."""
    return [{"origem": m.get("titulo"), "outlier": m.get("outlier"), "molde": m.get("molde"),
             "gancho": (m.get("gancho") or {}).get("como") if isinstance(m.get("gancho"), dict) else m.get("gancho"),
             "degraus": len(m.get("degraus") or []), "como_usar": m.get("como_usar"),
             "nao_copiar": m.get("nao_copiar")}
            for m in listar(limite) if m.get("serve_para_short") is not False]
