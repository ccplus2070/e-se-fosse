"""Tarefas leves em segundo plano: radar, publicação no YouTube, cenários.

A fila (fila.py) é para produção de vídeo, um trabalho por vez porque todos
disputam a placa de vídeo. Estas aqui são curtas ou só de rede, então rodam
ao lado da fila. O painel acompanha cada uma pela chave.
"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from . import eventos, registro

_estado: dict[str, dict[str, Any]] = {}
_tarefas: dict[str, asyncio.Task] = {}


def estado(chave: str) -> dict[str, Any]:
    return _estado.get(chave, {"chave": chave, "estado": "parado"})


async def cancelar(chave: str) -> bool:
    """Para a tarefa que está rodando (a IA para de ser esperada). False se não havia nada rodando."""
    e, t = _estado.get(chave), _tarefas.get(chave)
    if not e or e["estado"] != "rodando":
        return False
    if t and not t.done():
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
    e["estado"] = "cancelado"
    e["fim"] = eventos.agora_iso()
    registro.anotar(f"{e['rotulo']}: parado por você", "aviso", chave)
    return True


def todas() -> list[dict[str, Any]]:
    return sorted(_estado.values(), key=lambda e: e.get("inicio") or "", reverse=True)


def rodar(chave: str, rotulo: str, fazer: Callable[[], Awaitable[Any]], *,
          episodio_id: int | None = None,
          ao_terminar: Callable[[Any], Any] | None = None) -> dict[str, Any]:
    """Começa a tarefa, a não ser que a mesma chave já esteja rodando.

    Precisa ser chamada de dentro do loop (rota `async def`): usa create_task.
    ao_terminar(resultado) roda depois do sucesso (ex.: conferir o roteiro);
    se ele falhar, a tarefa continua "pronto" e o erro vai para o registro.
    """
    atual = _estado.get(chave)
    if atual and atual["estado"] == "rodando":
        return atual
    e = {"chave": chave, "rotulo": rotulo, "estado": "rodando", "episodio_id": episodio_id,
         "inicio": eventos.agora_iso(), "fim": None, "resultado": None, "erro": ""}
    _estado[chave] = e
    registro.anotar(f"{rotulo}: começou", "info", chave)
    eventos.publicar("tarefa.comecou", f"{rotulo}: começou", episodio_id=episodio_id,
                     dados={"chave": chave})

    async def _executar() -> None:
        try:
            e["resultado"] = await fazer()
            e["estado"] = "pronto"
            registro.anotar(f"{rotulo}: pronto", "bom", chave)
            eventos.publicar("tarefa.pronto", f"{rotulo}: pronto", "bom",
                             episodio_id=episodio_id, dados={"chave": chave})
            if ao_terminar:
                try:
                    r = ao_terminar(e["resultado"])
                    if asyncio.iscoroutine(r):
                        await r
                except Exception as erro:
                    registro.anotar(f"{rotulo}: depois de pronto, falhou: {erro}", "aviso", chave)
        except asyncio.CancelledError:
            e["estado"] = "cancelado"
            raise
        except (Exception, SystemExit) as erro:   # publicar.py avisa com SystemExit
            e["estado"] = "falhou"
            e["erro"] = str(erro)[:600] or type(erro).__name__
            registro.anotar(f"{rotulo} falhou: {e['erro']}", "erro", chave)
            eventos.publicar("tarefa.falhou", f"{rotulo} falhou: {e['erro'][:200]}", "erro",
                             episodio_id=episodio_id, dados={"chave": chave, "erro": e["erro"]})
        finally:
            e["fim"] = eventos.agora_iso()

    _tarefas[chave] = asyncio.create_task(_executar())
    return e
