"""PC da noite: o servidor (.24) faz tudo, menos desenhar e montar vídeo, que esperam o PC.

Com ESTUDIO_ESPERAR_PC=1 (só no servidor), os trabalhos pesados (desenhista e produção)
ficam na fila até o ComfyUI do PC do Julio responder pela rede (Tailscale). Quando o
PC liga à noite, a fila anda sozinha; quando ele desliga, o que não começou espera
a próxima noite. Estatísticas, roteiros, gerentes, radar e comentários não esperam.

O estado é conferido a cada minuto por um laço próprio (o `_puxar` da fila não pode
esperar uma chamada de rede).
"""
from __future__ import annotations

import asyncio
import os
from datetime import datetime
from typing import Any

TIPOS_DO_PC = {"desenhista", "producao"}
INTERVALO_S = 60

_estado: dict[str, Any] = {"online": None, "desde": None, "ultima_checagem": None}


def ativo() -> bool:
    return (os.environ.get("ESTUDIO_ESPERAR_PC") or "").strip() == "1"


def online() -> bool:
    return bool(_estado["online"])


def precisa_esperar(tipo: str) -> bool:
    return ativo() and tipo in TIPOS_DO_PC and not online()


def estado() -> dict[str, Any]:
    from . import comfyui
    return {"ativo": ativo(), "online": online() if ativo() else None, "desde": _estado["desde"],
            "ultima_checagem": _estado["ultima_checagem"], "comfyui": comfyui._url(),
            "espera": sorted(TIPOS_DO_PC),
            "explicacao": ("Desenho e vídeo esperam o PC ligar (ComfyUI pela rede); o resto roda o tempo todo."
                           if ativo() else "Desligado: tudo roda nesta máquina, sem esperar o PC.")}


def marcar(no_ar: bool) -> bool:
    """Grava o estado; devolve True se mudou."""
    agora = datetime.now().isoformat(timespec="seconds")
    mudou = _estado["online"] is not None and bool(_estado["online"]) != no_ar
    if _estado["online"] is None or mudou:
        _estado["desde"] = agora
    _estado["online"] = no_ar
    _estado["ultima_checagem"] = agora
    return mudou or _estado["desde"] == agora


async def checar() -> bool:
    from . import comfyui
    no_ar = await asyncio.to_thread(comfyui.no_ar)
    mudou = marcar(no_ar)
    if mudou:
        from . import eventos
        if no_ar:
            eventos.publicar("pc.conectou", "O PC da noite conectou: desenho e vídeo podem rodar.", "bom")
        else:
            eventos.publicar("pc.desconectou", "O PC da noite desconectou: desenho e vídeo esperam a próxima vez.",
                             "aviso")
    if no_ar:
        from .producao import fila
        fila._puxar()
    return no_ar


async def laco() -> None:
    while True:
        try:
            await checar()
        except Exception:
            pass
        await asyncio.sleep(INTERVALO_S)
