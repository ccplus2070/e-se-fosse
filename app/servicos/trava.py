"""Trava entre processos: um trabalho pesado por vez na máquina inteira.

A fila do painel já roda um trabalho por vez, mas `produzir.py`, `piloto.py`
e `gerar_arte.py` rodam em OUTRO processo e não enxergam a fila. Dois renders
juntos disputam a placa de vídeo e escrevem nas mesmas pastas. Esta trava é
um arquivo em dados/ que os dois lados respeitam.
"""
from __future__ import annotations

import json
import os
import threading
import time
from contextlib import contextmanager
from typing import Iterator

from .. import config

# Uma produção longa leva bem menos que isso; trava mais velha é de processo
# que morreu sem limpar (queda de luz, Ctrl+C no meio do ffmpeg).
VELHA_DEPOIS_DE_S = 6 * 3600

_local = threading.local()
_contagem = 0
_mutex = threading.Lock()


class OcupadoErro(RuntimeError):
    pass


def _arquivo():
    return config.DADOS / ".trabalho-pesado.lock"


def quem_esta_usando() -> dict | None:
    alvo = _arquivo()
    if not alvo.exists():
        return None
    try:
        dados = json.loads(alvo.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        dados = {}
    if time.time() - alvo.stat().st_mtime > VELHA_DEPOIS_DE_S:
        return None
    return dados


@contextmanager
def trabalho_pesado(descricao: str) -> Iterator[None]:
    """Segura a máquina para um trabalho pesado. Reentrante no mesmo processo."""
    global _contagem
    with _mutex:
        if _contagem > 0:
            _contagem += 1
            dono = False
        else:
            dono = True
    if dono:
        alvo = _arquivo()
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if alvo.exists() and quem_esta_usando() is None:
            alvo.unlink(missing_ok=True)       # trava velha de processo morto
        try:
            fd = os.open(str(alvo), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            outro = quem_esta_usando() or {}
            raise OcupadoErro(
                f"Já tem um trabalho pesado rodando: {outro.get('descricao', '?')} "
                f"(processo {outro.get('pid', '?')}, desde {outro.get('desde', '?')}). "
                "Espere terminar ou acompanhe em Trabalhos no painel. Se nada estiver "
                f"rodando de verdade, apague {alvo}.") from None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "descricao": descricao[:120],
                       "desde": time.strftime("%Y-%m-%d %H:%M:%S")}, f, ensure_ascii=False)
        with _mutex:
            _contagem = 1
    try:
        yield
    finally:
        with _mutex:
            _contagem -= 1
            ultimo = _contagem == 0
        if ultimo:
            _arquivo().unlink(missing_ok=True)
