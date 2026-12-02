"""Cliente do motor 2,5D: o serviço que roda no Docker do PC (motor25d/, porta 8191).

O estúdio monta o pacote (roteiro cronometrado, artes do elenco, cenário, vozes e som) e manda para o
motor, que devolve o MP4. O render é pesado (Chromium + three.js) e por isso roda só no PC: o .24
pede o PC ao porteiro (pc_noturno.pedir_pc) e espera o serviço responder.

URL: ESTUDIO_MOTOR25D_URL (no .24, o IP Tailscale do PC); sem ela, http://127.0.0.1:8191.
Formato do pacote: motor25d/README.md.
"""
from __future__ import annotations

import asyncio
import base64
import os
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

NOME_OK = re.compile(r"^[A-Za-z0-9._-]{1,120}$")


class ErroMotor(RuntimeError):
    """O motor 2,5D não respondeu ou o render falhou."""


def url() -> str:
    return (os.environ.get("ESTUDIO_MOTOR25D_URL") or "http://127.0.0.1:8191").rstrip("/")


def no_ar(timeout: float = 4) -> bool:
    try:
        return httpx.get(f"{url()}/saude", timeout=timeout).status_code == 200
    except Exception:
        return False


async def esperar(limite_s: int = 600, intervalo_s: int = 10) -> bool:
    """Pede o PC ao porteiro e espera o motor responder (o porteiro liga o Docker sozinho)."""
    from . import pc_noturno
    fim = time.monotonic() + limite_s
    while True:
        if await asyncio.to_thread(no_ar):
            return True
        pc_noturno.pedir_pc("render 2,5D", ("motor25d",))
        if time.monotonic() >= fim:
            return False
        await asyncio.sleep(intervalo_s)


def _codificar(arquivos: dict[str, Path]) -> dict[str, str]:
    saida = {}
    for nome, caminho in arquivos.items():
        if not NOME_OK.match(nome) or nome.startswith("."):
            raise ErroMotor(f"Nome de arquivo recusado pelo motor: {nome}")
        saida[nome] = base64.b64encode(Path(caminho).read_bytes()).decode("ascii")
    return saida


async def renderizar(pacote: dict[str, Any], arquivos: dict[str, Path], destino: Path, *,
                     ao_andar: Callable[[float, str], Awaitable[None] | None] | None = None,
                     espera_pc_s: int = 600, intervalo_s: float = 5) -> dict[str, Any]:
    """Manda o pacote, acompanha o render e grava o MP4 em destino. Devolve {segundos, quadros}."""
    if not await esperar(espera_pc_s):
        raise ErroMotor("O motor 2,5D do PC não respondeu. O PC está ligado? (o porteiro liga o Docker sozinho)")
    corpo = {"pacote": pacote, "arquivos": await asyncio.to_thread(_codificar, arquivos)}

    async def avisar(fracao: float, texto: str) -> None:
        if ao_andar:
            r = ao_andar(fracao, texto)
            if asyncio.iscoroutine(r):
                await r

    async with httpx.AsyncClient(timeout=httpx.Timeout(120, read=600)) as cli:
        r = await cli.post(f"{url()}/trabalhos", json=corpo)
        if r.status_code != 202:
            raise ErroMotor(f"O motor recusou o pacote: {r.status_code} {r.text[:200]}")
        tid = r.json()["id"]
        try:
            while True:
                await asyncio.sleep(intervalo_s)
                e = (await cli.get(f"{url()}/trabalhos/{tid}")).json()
                if e.get("estado") == "falhou":
                    raise ErroMotor(f"O render 2,5D falhou: {e.get('erro', '')[:300]}")
                if e.get("estado") == "pronto":
                    break
                total = e.get("total") or 0
                if e.get("estado") == "montando":
                    await avisar(0.97, "juntando os quadros com o som")
                elif total:
                    await avisar(min(0.96, e.get("quadro", 0) / total), f"quadro {e.get('quadro', 0)} de {total}")
                else:
                    await avisar(0.0, "na fila do motor" if e.get("estado") == "na_fila" else "abrindo o cenário")
            destino.parent.mkdir(parents=True, exist_ok=True)
            async with cli.stream("GET", f"{url()}/trabalhos/{tid}/video") as v:
                if v.status_code != 200:
                    raise ErroMotor(f"Não consegui baixar o vídeo do motor: {v.status_code}")
                with destino.open("wb") as f:
                    async for parte in v.aiter_bytes():
                        f.write(parte)
        finally:
            try:
                await cli.delete(f"{url()}/trabalhos/{tid}")
            except Exception:
                pass
    await avisar(1.0, "pronto")
    return {"segundos": e.get("segundos"), "quadros": e.get("total"), "arquivo": str(destino)}
