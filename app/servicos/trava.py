"""Trava entre processos: um trabalho pesado por vez na máquina inteira.

A fila do painel já roda um trabalho por vez, mas `produzir.py`, `piloto.py`
e `gerar_arte.py` rodam em OUTRO processo e não enxergam a fila. Dois renders
juntos disputam a placa de vídeo e escrevem nas mesmas pastas. Esta trava é
um arquivo em dados/ que os dois lados respeitam.

Quem é o dono: o arquivo guarda `pid`, `boot_id` (eventos.BOOT_ID, muda a
cada vez que um processo liga), `maquina` e a hora de início do processo.
Só o PID não basta: no Docker o servidor é SEMPRE o processo 1, então depois
de um reinício a trava do processo morto parecia ser nossa. Agora:

- trava com o nosso boot_id vale só enquanto alguém aqui dentro a segura;
- trava de outro boot com o nosso PID é de um processo anterior (obsoleta);
- trava de outro PID na mesma máquina vale só se esse processo estiver vivo;
- trava de outra máquina/contêiner não dá para conferir: vale até 6 h.

Cancelar: a produção segura a trava em volta de `asyncio.to_thread(...)`.
Cancelar a task não para a thread; ela continua com a trava até terminar de
verdade e só então o arquivo some. A fila espera essa sobra (esperar_sobra)
antes de começar o próximo trabalho, em vez de falhar com "ocupado".
"""
from __future__ import annotations

import asyncio
import contextvars
import json
import os
import socket
import threading
import time
from contextlib import contextmanager
from typing import Any, Iterator

from .. import config
from . import eventos

# Uma produção longa leva bem menos que isso; trava mais velha é de processo
# que morreu sem limpar (queda de luz, Ctrl+C no meio do ffmpeg). Só vale
# para trava de outra máquina, que não dá para conferir de outro jeito.
VELHA_DEPOIS_DE_S = 6 * 3600
# Arquivo recém-criado por outro processo ainda pode estar vazio (criou e
# não escreveu): até aqui ele é respeitado mesmo sem PID.
RECEM_CRIADA_S = 60
# Quanto a fila espera a thread de um trabalho cancelado soltar a trava.
ESPERAR_SOBRA_S = 15 * 60

INICIO_PROCESSO = time.strftime("%Y-%m-%d %H:%M:%S")

_contagem = 0
_mutex = threading.RLock()
# True dentro de um trabalho_pesado (passa para asyncio.to_thread, que copia
# o contexto): é o que separa "chamada aninhada" de "trabalho novo".
_dentro: contextvars.ContextVar[bool] = contextvars.ContextVar("trava_dentro", default=False)


class OcupadoErro(RuntimeError):
    pass


def _arquivo():
    return config.DADOS / ".trabalho-pesado.lock"


def _meu_pid() -> int:
    return os.getpid()


def _maquina() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return ""


def _vivo(pid: int) -> bool:
    """O processo `pid` ainda existe nesta máquina? Não mata nada.

    No Windows, os.kill(pid, 0) ENCERRA o processo; por isso usa a API do
    sistema para só perguntar.
    """
    if pid <= 0:
        return False
    if pid == _meu_pid():
        return True
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            alca = k32.OpenProcess(0x1000, False, pid)     # PROCESS_QUERY_LIMITED_INFORMATION
            if not alca:
                return ctypes.get_last_error() == 5         # acesso negado: existe
            try:
                codigo = wintypes.DWORD()
                if not k32.GetExitCodeProcess(alca, ctypes.byref(codigo)):
                    return True
                return codigo.value == 259                  # STILL_ACTIVE
            finally:
                k32.CloseHandle(alca)
        except (OSError, OverflowError, AttributeError):
            return True        # na dúvida, respeita a trava
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def _ler() -> tuple[dict[str, Any], float] | None:
    """(dados, idade em segundos) do arquivo, ou None se não existe."""
    alvo = _arquivo()
    try:
        idade = time.time() - alvo.stat().st_mtime
        texto = alvo.read_text("utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return {}, 0.0
    try:
        dados = json.loads(texto)
    except ValueError:
        dados = {}
    return (dados if isinstance(dados, dict) else {}), idade


def _avaliar(dados: dict[str, Any], idade: float) -> tuple[str, str]:
    """('nossa' | 'outro' | 'obsoleta', motivo)."""
    if dados.get("boot_id") and dados.get("boot_id") == eventos.BOOT_ID:
        if _contagem > 0:
            return "nossa", "este processo está com a trava"
        return "obsoleta", "trava deste processo sem nenhum trabalho segurando"
    if idade > VELHA_DEPOIS_DE_S:
        return "obsoleta", "trava com mais de 6 h"
    try:
        pid = int(dados.get("pid") or 0)
    except (TypeError, ValueError):
        pid = 0
    if pid and pid == _meu_pid():
        return "obsoleta", (f"processo {pid} anterior a este (o servidor reiniciou; "
                            "no Docker o servidor é sempre o processo 1)")
    maquina = str(dados.get("maquina") or "")
    if maquina and maquina != _maquina():
        return "outro", f"trava de outra máquina/contêiner ({maquina})"
    if pid <= 0:
        if idade <= RECEM_CRIADA_S:
            return "outro", "trava sendo criada agora"
        return "obsoleta", "trava sem processo dono"
    if not _vivo(pid):
        return "obsoleta", f"o processo {pid} não existe mais"
    return "outro", f"o processo {pid} está vivo"


def quem_esta_usando() -> dict | None:
    """Quem segura a máquina agora, ou None se está livre (ou a trava é obsoleta)."""
    lido = _ler()
    if lido is None:
        return None
    dados, idade = lido
    estado, _ = _avaliar(dados, idade)
    return dados if estado in ("nossa", "outro") else None


def de_outro_processo(dados: dict | None) -> bool:
    """A trava é de outro processo (não deste servidor)?"""
    return bool(dados) and dados.get("boot_id") != eventos.BOOT_ID


def limpar_obsoleta() -> dict | None:
    """Apaga a trava se ela for comprovadamente obsoleta e registra o evento
    trava.liberada. Só mexe em dados/.trabalho-pesado.lock. Devolve o que foi
    liberado (ou None se não havia nada a liberar)."""
    with _mutex:
        lido = _ler()
        if lido is None:
            return None
        dados, idade = lido
        estado, motivo = _avaliar(dados, idade)
        if estado != "obsoleta":
            return None
        # outro processo pode ter trocado o arquivo entre a leitura e agora
        de_novo = _ler()
        if de_novo is not None and de_novo[0] != dados:
            return None
        _arquivo().unlink(missing_ok=True)
    liberada = {"pid": dados.get("pid"), "descricao": dados.get("descricao"),
                "desde": dados.get("desde"), "boot_id_antigo": dados.get("boot_id"),
                "motivo": motivo}
    eventos.publicar("trava.liberada",
                     f"Trava de trabalho pesado liberada ({dados.get('descricao') or '?'}): {motivo}.",
                     "aviso", dados=liberada)
    return liberada


def _mensagem_ocupado(dados: dict[str, Any], idade: float) -> str:
    alvo = _arquivo()
    _, motivo = _avaliar(dados, idade)
    texto = (f"Já tem um trabalho pesado rodando: {dados.get('descricao', '?')} "
             f"(processo {dados.get('pid', '?')}, desde {dados.get('desde', '?')}). "
             "Espere terminar ou acompanhe em Trabalhos no painel.")
    if not dados.get("pid"):
        return texto + " A trava acabou de ser criada: tente de novo em alguns segundos."
    maquina = str(dados.get("maquina") or "")
    if maquina and maquina != _maquina():
        return texto + (f" A trava é de outra máquina/contêiner ({maquina}) e daqui não dá para "
                        f"conferir se o processo ainda vive. Se nada estiver rodando lá, apague {alvo}.")
    return texto + (f" O processo {dados.get('pid')} está vivo ({motivo}). Se ele não for um render "
                    f"de verdade, feche-o ou apague {alvo}.")


def _mensagem_sobra() -> str:
    lido = _ler()
    descricao = (lido[0].get("descricao") if lido else None) or "trabalho anterior"
    return (f"O trabalho cancelado ainda está terminando uma parte em segundo plano ({descricao}). "
            "Espere alguns minutos e peça de novo. Se não soltar, reinicie o estúdio: a trava "
            "deste processo é liberada sozinha ao ligar.")


def sobra_neste_processo() -> bool:
    """Uma thread de um trabalho cancelado ainda segura a trava aqui dentro?"""
    return _contagem > 0 and not _dentro.get()


async def esperar_sobra(prazo_s: float | None = None, passo_s: float = 0.25) -> None:
    """Espera (sem travar o painel) a thread de um trabalho cancelado soltar a trava."""
    fim = time.monotonic() + (ESPERAR_SOBRA_S if prazo_s is None else prazo_s)
    while sobra_neste_processo():
        if time.monotonic() >= fim:
            raise OcupadoErro(_mensagem_sobra())
        await asyncio.sleep(passo_s)


def _tomar(descricao: str) -> None:
    """Cria o arquivo da trava (chamado com _mutex seguro e _contagem == 0)."""
    alvo = _arquivo()
    alvo.parent.mkdir(parents=True, exist_ok=True)
    limpar_obsoleta()
    for tentativa in range(2):
        try:
            fd = os.open(str(alvo), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            lido = _ler()
            if tentativa == 0 and (lido is None or limpar_obsoleta()):
                continue
            dados, idade = lido or ({}, 0.0)
            raise OcupadoErro(_mensagem_ocupado(dados, idade)) from None
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"pid": _meu_pid(), "descricao": descricao[:120],
                       "desde": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "boot_id": eventos.BOOT_ID, "maquina": _maquina(),
                       "inicio_processo": INICIO_PROCESSO}, f, ensure_ascii=False)
        return


def _soltar() -> None:
    """Apaga o arquivo se ele ainda é nosso (chamado com _mutex seguro)."""
    lido = _ler()
    if lido is None:
        return
    dados = lido[0]
    if not dados or dados.get("boot_id") == eventos.BOOT_ID:
        _arquivo().unlink(missing_ok=True)


async def em_thread(funcao, /, *args, **kwargs):
    """asyncio.to_thread que leva a trava junto para a thread.

    Dentro de um trabalho_pesado, cancelar a task não para a thread (ffmpeg,
    desenho, vetorização...). Sem isto a trava sumia no cancelamento enquanto
    a thread ainda usava a placa, e o próximo render começava junto. Com isto a
    thread segura a trava até terminar de verdade e a fila espera essa sobra.
    Fora de um trabalho_pesado é só asyncio.to_thread.
    """
    if _contagem <= 0 or not _dentro.get():
        return await asyncio.to_thread(funcao, *args, **kwargs)
    lido = _ler()
    descricao = ((lido[0].get("descricao") if lido else None) or "trabalho pesado") +         " (parte em segundo plano)"

    def _rodar():
        with trabalho_pesado(descricao):
            return funcao(*args, **kwargs)

    return await asyncio.to_thread(_rodar)


@contextmanager
def trabalho_pesado(descricao: str) -> Iterator[None]:
    """Segura a máquina para um trabalho pesado.

    Reentrante para chamadas aninhadas (a mesma task, ou uma thread aberta
    de dentro dela com asyncio.to_thread). Um trabalho NOVO enquanto a thread
    de um cancelado ainda roda recebe OcupadoErro; a fila evita isso com
    esperar_sobra().
    """
    global _contagem
    with _mutex:
        if _contagem > 0:
            if not _dentro.get():
                raise OcupadoErro(_mensagem_sobra())
            _contagem += 1
        else:
            _tomar(descricao)
            _contagem = 1
    marca = _dentro.set(True)
    try:
        yield
    finally:
        try:
            _dentro.reset(marca)
        except ValueError:
            _dentro.set(False)
        with _mutex:
            _contagem -= 1
            if _contagem <= 0:
                _contagem = 0
                _soltar()
