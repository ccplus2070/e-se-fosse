"""Tarefas leves em segundo plano: radar, publicação no YouTube, cenários.

A fila (fila.py) é para produção de vídeo, um trabalho por vez porque todos
disputam a placa de vídeo. Estas aqui são curtas ou só de rede, então rodam
ao lado da fila. O painel acompanha cada uma pela chave.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Awaitable, Callable

from . import registro

_estado: dict[str, dict[str, Any]] = {}
_tarefas: dict[str, asyncio.Task] = {}


def estado(chave: str) -> dict[str, Any]:
    return _estado.get(chave, {"chave": chave, "estado": "parado"})


def todas() -> list[dict[str, Any]]:
    return sorted(_estado.values(), key=lambda e: e.get("inicio") or "", reverse=True)


def rodar(chave: str, rotulo: str, fazer: Callable[[], Awaitable[Any]]) -> dict[str, Any]:
    """Começa a tarefa, a não ser que a mesma chave já esteja rodando.

    Precisa ser chamada de dentro do loop (rota `async def`): usa create_task.
    """
    atual = _estado.get(chave)
    if atual and atual["estado"] == "rodando":
        return atual
    e = {"chave": chave, "rotulo": rotulo, "estado": "rodando",
         "inicio": datetime.now().isoformat(timespec="seconds"), "fim": None,
         "resultado": None, "erro": ""}
    _estado[chave] = e
    registro.anotar(f"{rotulo}: começou", "info", chave)

    async def _executar() -> None:
        try:
            e["resultado"] = await fazer()
            e["estado"] = "pronto"
            registro.anotar(f"{rotulo}: pronto", "bom", chave)
        except asyncio.CancelledError:
            e["estado"] = "cancelado"
            raise
        except (Exception, SystemExit) as erro:   # publicar.py avisa com SystemExit
            e["estado"] = "falhou"
            e["erro"] = str(erro)[:600] or type(erro).__name__
            registro.anotar(f"{rotulo} falhou: {e['erro']}", "erro", chave)
        finally:
            e["fim"] = datetime.now().isoformat(timespec="seconds")

    _tarefas[chave] = asyncio.create_task(_executar())
    return e
