"""Galeria: lista o que cada episódio já produziu, separado por pasta."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .. import config
from . import montagem

# O ffmpeg aqui só lê o cabeçalho para medir a duração; com prazo, um arquivo
# corrompido não segura a tela.
TEMPO_FFMPEG = 120

TIPOS = {
    "short.mp4": ("Short", "video", "9:16"),
    "longo.mp4": ("Vídeo longo", "video", "16:9"),
    "short-outra.mp4": ("Short (a outra versão)", "video", "9:16"),
    "longo-outra.mp4": ("Vídeo longo (a outra versão)", "video", "16:9"),
    "completo.mp4": ("Novelinha completa", "video", "9:16"),
    "quadro0.png": ("Quadro 0 (capa no feed)", "imagem", "9:16"),
    "capa_a.png": ("Capa A", "capa", "16:9"),
    "capa_b.png": ("Capa B", "capa", "16:9"),
    "capa_c.png": ("Capa C", "capa", "16:9"),
}


_cache_duracao: dict[tuple[str, float, int], float | None] = {}
_cache_sha: dict[tuple[str, float, int], str] = {}


def sha256(arquivo: Path) -> str:
    """Hash do arquivo, calculado uma vez por versão (mtime + tamanho).

    É o que prende a aprovação de publicação a UM vídeo: outro render muda o
    hash e a aprovação antiga deixa de valer.
    """
    import hashlib
    est = arquivo.stat()
    chave = (str(arquivo), est.st_mtime, est.st_size)
    if chave not in _cache_sha:
        h = hashlib.sha256()
        with arquivo.open("rb") as f:
            for bloco in iter(lambda: f.read(1024 * 1024), b""):
                h.update(bloco)
        _cache_sha[chave] = h.hexdigest()
    return _cache_sha[chave]


def _duracao(arquivo: Path) -> float | None:
    """Duração do vídeo, medida uma vez por versão do arquivo.

    Abrir o ffmpeg para cada vídeo a cada visita deixava a Galeria e a Visão
    geral com 5 a 9 s de espera. O cache só mede de novo se o arquivo mudar.
    """
    try:
        est = arquivo.stat()
    except OSError:
        return None
    chave = (str(arquivo), est.st_mtime, est.st_size)
    if chave not in _cache_duracao:
        _cache_duracao[chave] = _medir_duracao(arquivo)
    return _cache_duracao[chave]


def _medir_duracao(arquivo: Path) -> float | None:
    """Duração do vídeo pelo ffmpeg, sem depender de outra biblioteca."""
    try:
        r = subprocess.run(
            [montagem.ffmpeg(), "-i", str(arquivo)],
            capture_output=True, text=True, errors="ignore", timeout=TEMPO_FFMPEG)
        for linha in (r.stderr or "").splitlines():
            if "Duration:" in linha:
                bruto = linha.split("Duration:")[1].split(",")[0].strip()
                h, m, s = bruto.split(":")
                return round(int(h) * 3600 + int(m) * 60 + float(s), 1)
    except Exception:
        pass
    return None


def _iso(mtime: float) -> str:
    """Data e hora locais, sem fuso ("2026-11-30T14:05"): o painel lê como hora local."""
    from datetime import datetime
    return datetime.fromtimestamp(mtime).isoformat(timespec="minutes")


def _mb(arquivo: Path) -> float:
    return round(arquivo.stat().st_size / (1024 * 1024), 2)


def _inteiro(valor: Any) -> int:
    """Número vindo do roteiro.json: um campo editado à mão não derruba a galeria."""
    try:
        return int(valor or 0)
    except (TypeError, ValueError):
        return 0


def listar() -> list[dict[str, Any]]:
    """Um item por episódio, com os arquivos que ele já tem."""
    saida: list[dict[str, Any]] = []
    if not config.EPISODIOS.exists():
        return saida

    for pasta in sorted(config.EPISODIOS.iterdir()):
        if not pasta.is_dir() or pasta.name == ARQUIVO:
            continue
        roteiro_arq = pasta / "roteiro.json"
        roteiro = {}
        if roteiro_arq.exists():
            try:
                roteiro = json.loads(roteiro_arq.read_text("utf-8"))
            except json.JSONDecodeError:
                pass

        pasta_saida = pasta / "saida"
        arquivos: list[dict[str, Any]] = []
        for nome, (rotulo, tipo, proporcao) in TIPOS.items():
            alvo = pasta_saida / nome
            if not alvo.exists():
                continue
            mtime = alvo.stat().st_mtime
            item = {
                "nome": nome, "rotulo": rotulo, "tipo": tipo, "proporcao": proporcao,
                "url": f"/api/arquivo/episodios/{pasta.name}/saida/{nome}",
                "mb": _mb(alvo),
                "alterado": mtime,
                "alterado_em": _iso(mtime),
            }
            if tipo == "video":
                item["duracao"] = _duracao(alvo)
            arquivos.append(item)

        audios = sorted((pasta / "audio").glob("*.wav")) if (pasta / "audio").exists() else []
        if not arquivos and not audios:
            # Só o roteiro ficou (vídeos apagados para refazer): não é card da Galeria.
            # O roteiro continua na pasta e aparece em Ideias › Roteiros prontos.
            continue
        # data do vídeo (ou, sem vídeo, do arquivo mais novo): é por ela que a galeria ordena
        videos = [a["alterado"] for a in arquivos if a["tipo"] == "video"]
        todos = videos or [a["alterado"] for a in arquivos]
        # O formato vem do roteiro que a produção deixou na pasta: é ele que
        # diz se o vídeo é sketch avulso ou episódio de novelinha (e de qual).
        saida.append({
            "produzido_em": _iso(max(todos)) if todos else None,
            "pasta": pasta.name,
            "titulo": roteiro.get("titulo", pasta.name),
            "pilar": roteiro.get("pilar", ""),
            "formato": str(roteiro.get("formato") or "sketch"),
            "serie": str(roteiro.get("serie") or ""),
            "serie_id": str(roteiro.get("serie_id") or ""),
            "serie_numero": _inteiro(roteiro.get("serie_numero")),
            "serie_total": _inteiro(roteiro.get("serie_total")),
            "cenas": len(roteiro.get("cenas", [])),
            "pergunta": roteiro.get("pergunta", ""),
            "gancho": roteiro.get("gancho", ""),
            "arquivos": arquivos,
            "falas": max(0, len(audios) - 1),  # o mix.wav não conta
            "completo": len(arquivos) >= 6,
        })
    return saida


ARQUIVO = "_arquivados"


def _pasta_segura(nome: str) -> Path:
    """Garante que o nome aponta para dentro de dados/episodios."""
    if not nome or "/" in nome or "\\" in nome or nome.startswith("."):
        raise ValueError("Nome de pasta inválido.")
    alvo = (config.EPISODIOS / nome).resolve()
    if not alvo.is_relative_to(config.EPISODIOS.resolve()):
        raise ValueError("Caminho fora da pasta de episódios.")
    return alvo


def arquivar(nome: str) -> dict[str, Any]:
    """Tira o episódio da galeria sem apagar nada. Dá para trazer de volta."""
    origem = _pasta_segura(nome)
    if not origem.is_dir():
        raise FileNotFoundError("Episódio não encontrado.")
    destino_pai = config.EPISODIOS / ARQUIVO
    destino_pai.mkdir(parents=True, exist_ok=True)
    destino = destino_pai / nome
    if destino.exists():
        destino = destino_pai / f"{nome}-{int(destino.stat().st_mtime)}"
    origem.rename(destino)
    return {"arquivado": nome, "em": str(destino)}


def restaurar(nome: str) -> dict[str, Any]:
    origem = (config.EPISODIOS / ARQUIVO / nome).resolve()
    if not origem.is_relative_to((config.EPISODIOS / ARQUIVO).resolve()):
        raise ValueError("Caminho inválido.")
    if not origem.is_dir():
        raise FileNotFoundError("Não está no arquivo.")
    destino = config.EPISODIOS / nome
    if destino.exists():
        raise FileExistsError("Já existe um episódio com esse nome.")
    origem.rename(destino)
    return {"restaurado": nome}


def listar_arquivados() -> list[dict[str, Any]]:
    pasta = config.EPISODIOS / ARQUIVO
    if not pasta.exists():
        return []
    saida = []
    for p in sorted(pasta.iterdir()):
        if not p.is_dir():
            continue
        titulo = p.name
        rj = p / "roteiro.json"
        if rj.exists():
            try:
                titulo = json.loads(rj.read_text("utf-8")).get("titulo", p.name)
            except json.JSONDecodeError:
                pass
        videos = len(list((p / "saida").glob("*.mp4"))) if (p / "saida").exists() else 0
        saida.append({"pasta": p.name, "titulo": titulo, "videos": videos,
                      "mb": round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
                                  / (1024 * 1024), 1)})
    return saida


def apagar(nome: str, do_arquivo: bool = False) -> dict[str, Any]:
    """Apaga de vez. Não dá para desfazer."""
    import shutil as _shutil

    base = config.EPISODIOS / ARQUIVO if do_arquivo else config.EPISODIOS
    alvo = (base / nome).resolve()
    if not alvo.is_relative_to(base.resolve()) or not alvo.is_dir():
        raise FileNotFoundError("Episódio não encontrado.")
    tamanho = round(sum(f.stat().st_size for f in alvo.rglob("*") if f.is_file())
                    / (1024 * 1024), 1)
    _shutil.rmtree(alvo)
    return {"apagado": nome, "mb_liberados": tamanho}


def resumo() -> dict[str, Any]:
    eps = listar()
    videos = sum(1 for e in eps for a in e["arquivos"] if a["tipo"] == "video")
    capas = sum(1 for e in eps for a in e["arquivos"] if a["tipo"] == "capa")
    segundos = sum(a.get("duracao") or 0 for e in eps for a in e["arquivos"]
                   if a["tipo"] == "video" and a["nome"] == "short.mp4")
    return {"episodios": len(eps), "videos": videos, "capas": capas,
            "minutos_short": round(segundos / 60, 1),
            "completos": sum(1 for e in eps if e["completo"])}
