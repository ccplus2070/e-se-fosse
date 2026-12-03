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
import time
from datetime import datetime
from typing import Any

TIPOS_DO_PC = {"desenhista", "producao"}
INTERVALO_S = 60

_estado: dict[str, Any] = {"online": None, "desde": None, "ultima_checagem": None}
# Porteiro do PC: o Docker do Windows só fica ligado quando há trabalho pesado.
# Um pedido avulso (ex.: desenhar um personagem fora da fila) vale por PEDIDO_VALE_S.
PEDIDO_VALE_S = 600
_pedido: dict[str, Any] = {"em": 0.0, "motivo": ""}
# Serviços do Docker do PC. Cada pedido diz qual precisa: o porteiro liga SÓ esse
# (antes um desenho avulso ligava os quatro e o WSL segurava ~12 GB de RAM à toa).
SERVICOS = ("comfyui", "ouvido", "voz", "motor25d")
_pedidos: dict[str, dict[str, Any]] = {}
# O porteiro do PC chama /api/agente/pc/demanda a cada minuto. Se some por PORTEIRO_SUMIU_S,
# o painel avisa que o PC está desligado ou o porteiro parou (antes a produção só ficava "na fila").
PORTEIRO_SUMIU_S = 180
_porteiro: dict[str, Any] = {"visto": None}
_INICIO = time.time()
CONTROLE_PADRAO = {"modo": "automatico", "ligado_ate": None, "ocioso_min": 10, "atelie_pode_ligar": False}


def ativo() -> bool:
    return (os.environ.get("ESTUDIO_ESPERAR_PC") or "").strip() == "1"


def online() -> bool:
    return bool(_estado["online"])


def precisa_esperar(tipo: str) -> bool:
    return ativo() and tipo in TIPOS_DO_PC and not online()


def pedir_pc(motivo: str, servicos: tuple[str, ...] | list[str] = ("comfyui",)) -> None:
    """Avisa o porteiro do PC que alguém vai precisar destes serviços (vale por PEDIDO_VALE_S)."""
    import time
    agora = time.time()
    _pedido.update(em=agora, motivo=motivo)
    for s in servicos:
        if s in SERVICOS:
            _pedidos[s] = {"em": agora, "motivo": motivo}


def controle() -> dict[str, Any]:
    """Como o Julio quer o Docker do PC (Ajustes › Docker do PC)."""
    from datetime import datetime
    from .. import config
    c = {**CONTROLE_PADRAO, **(config.carregar().get("pc_docker") or {})}
    if c["modo"] == "ligado" and c.get("ligado_ate"):
        try:
            if datetime.fromisoformat(c["ligado_ate"]) <= datetime.now().astimezone():
                c = {**c, "modo": "automatico", "ligado_ate": None}      # acabou o "ligado por 1 h"
                salvar_controle(c)
        except ValueError:
            pass
    return c


def salvar_controle(c: dict[str, Any]) -> dict[str, Any]:
    from .. import config
    cfg = config.carregar()
    cfg["pc_docker"] = {k: c.get(k, v) for k, v in CONTROLE_PADRAO.items()}
    config.salvar(cfg)
    return cfg["pc_docker"]


def servicos_do_trabalho(t: dict[str, Any]) -> set[str]:
    if t.get("tipo") == "desenhista":
        return {"comfyui"}
    estilo = (t.get("parametros") or {}).get("estilo", "2d")
    return {"comfyui", "ouvido", "voz"} | ({"motor25d"} if estilo == "2-5d" else set())


def demanda() -> dict[str, Any]:
    """O que o porteiro do PC lê a cada minuto: quais serviços ligar, e se é para desligar tudo já."""
    import time
    from .producao import fila
    c = controle()
    pesados = [t for t in fila.ativos() if t.get("tipo") in TIPOS_DO_PC]
    agora = time.time()
    servicos: set[str] = set()
    for t in pesados:
        servicos |= servicos_do_trabalho(t)
    motivos = [f"{t['titulo']} ({'rodando' if t['estado'] == 'rodando' else 'na fila'})" for t in pesados]
    for s, p in _pedidos.items():
        if agora - p["em"] < PEDIDO_VALE_S:
            servicos.add(s)
            if p["motivo"] not in motivos:
                motivos.append(p["motivo"])
    desligar = False
    if c["modo"] == "desligado":
        servicos, desligar = set(), True
        motivos = ["Docker do PC desligado em Ajustes (produções esperam na fila)"]
    elif c["modo"] == "ligado":
        servicos = set(SERVICOS)
        motivos = [f"ligado em Ajustes até {str(c.get('ligado_ate') or '')[11:16]}"] + motivos
    return {"precisa": bool(servicos), "servicos": sorted(servicos), "motivos": motivos[:10],
            "desligar_agora": desligar, "ocioso_min": int(c["ocioso_min"]), "modo": c["modo"],
            "rodando": sum(1 for t in pesados if t["estado"] == "rodando"),
            "na_fila": sum(1 for t in pesados if t["estado"] == "na_fila"),
            "pc_online": _estado["online"]}


def esperar_pc(motivo: str, limite_s: int = 240) -> bool:
    """Fora da fila (ex.: arte do elenco): pede o PC e espera o ComfyUI responder. Síncrono."""
    import time
    from . import comfyui
    if not ativo():
        return True
    if controle()["modo"] == "desligado":
        return False
    pedir_pc(motivo, ("comfyui",))
    fim = time.time() + limite_s
    while True:
        if comfyui.no_ar():
            marcar(True)
            return True
        if time.time() >= fim:
            return False
        time.sleep(10)


def porteiro_chamou() -> None:
    _porteiro["visto"] = time.time()


def porteiro() -> dict[str, Any]:
    visto = _porteiro["visto"]
    return {"visto": datetime.fromtimestamp(visto).astimezone().isoformat(timespec="seconds") if visto else None,
            "vivo": bool(visto) and time.time() - visto < PORTEIRO_SUMIU_S}


def motivo_espera() -> str:
    """Por que desenho e vídeo não andam agora, em português de gente. Vazio quando não há espera."""
    if not ativo() or online():
        return ""
    if controle()["modo"] == "desligado":
        return "O Docker do PC está desligado em Ajustes › Docker do PC: a produção espera até você ligar."
    p = porteiro()
    if p["vivo"]:
        return "O PC está ligando o Docker (o porteiro já recebeu o pedido; leva de 1 a 3 min)."
    if not p["visto"] and time.time() - _INICIO < PORTEIRO_SUMIU_S:
        return "O estúdio acabou de reiniciar e está conferindo o PC (até 3 min)."
    desde = f" desde {p['visto'][11:16]}" if p["visto"] else ""
    return (f"O PC não responde{desde}: ele está desligado, sem a sua conta aberta, ou o porteiro do Docker parou. "
            "Ligue o PC e entre no Windows; a produção começa sozinha.")


def estado() -> dict[str, Any]:
    from . import comfyui
    return {"ativo": ativo(), "online": online() if ativo() else None, "desde": _estado["desde"],
            "ultima_checagem": _estado["ultima_checagem"], "comfyui": comfyui._url(),
            "porteiro": porteiro(), "motivo_espera": motivo_espera(),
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
