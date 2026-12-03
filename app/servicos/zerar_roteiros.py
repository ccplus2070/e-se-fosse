"""Zerar e refazer os roteiros dos episódios que ainda não foram publicados.

Os temas ficam; roteiro, direção, checkpoints, desenhos, vozes e vídeos saem (não batem
com o roteiro novo). Nada se perde: antes de apagar, tudo vai para
dados/.lixeira-zerar-<data>/ (as linhas do banco em banco.json e as pastas do episódio).
Depois o roteirista atual reescreve um episódio por vez, pela mesma tarefa do botão
"Refazer" (roteiro-<id>), então a gaveta do episódio mostra a reunião ao vivo.
Episódio publicado nunca entra.
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
from datetime import datetime
from typing import Any

from .. import banco, config
from . import registro, tarefas

CHAVE = "zerar-roteiros"
TABELAS = ("episodio_roteiro", "direcao_fala", "checkpoint")
PASSO_INICIAL = 2               # o mesmo que episodios.criar grava

# andamento do lote (em memória: some se o container reiniciar; os roteiros feitos ficam)
ESTADO: dict[str, Any] = {"total": 0, "feitos": 0, "ok": 0, "falhas": [], "atual": None,
                          "backup": "", "removidos": []}


class TrabalhoAtivo(RuntimeError):
    """Há produção ou desenho na fila: zerar moveria a pasta do episódio no meio do trabalho."""


def _publicado(ep: dict[str, Any]) -> bool:
    if ep.get("youtube_id"):
        return True
    if not config.EPISODIOS.exists():
        return False
    return any(any((p / "saida").glob("publicado-*.json"))
               for p in config.EPISODIOS.glob(f"ep{ep['id']:03d}-*") if p.is_dir())


def candidatos() -> list[dict[str, Any]]:
    """Episódios não publicados, do mais antigo para o mais novo."""
    with banco.conectar() as con:
        eps = banco.dics(con.execute("SELECT * FROM episodio ORDER BY id").fetchall())
    return [ep for ep in eps if not _publicado(ep)]


def _tema_normalizado(ep: dict[str, Any]) -> str:
    from .roteirista import _sem_acento
    texto = _sem_acento(ep.get("tema") or ep.get("titulo") or "")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", texto).split())


def zerar(agora: datetime | None = None) -> dict[str, Any]:
    """Backup e limpeza. Tema repetido vira um só (fica o de menor id)."""
    agora = agora or datetime.now()
    backup = config.DADOS / f".lixeira-zerar-{agora:%Y%m%d-%H%M%S}"
    (backup / "episodios").mkdir(parents=True, exist_ok=True)
    eps = candidatos()
    vistos: set[str] = set()
    manter, remover = [], []
    for ep in eps:
        chave = _tema_normalizado(ep)
        (remover if chave in vistos else manter).append(ep["id"])
        vistos.add(chave)
    with banco.conectar() as con:
        copia = {str(ep["id"]): {"episodio": ep, **{
            t: banco.dics(con.execute(f"SELECT * FROM {t} WHERE episodio_id = ?", (ep["id"],)).fetchall())
            for t in TABELAS}} for ep in eps}
        (backup / "banco.json").write_text(json.dumps(copia, ensure_ascii=False, indent=1, default=str), "utf-8")
        for ep in eps:
            for t in TABELAS:
                con.execute(f"DELETE FROM {t} WHERE episodio_id = ?", (ep["id"],))
            if ep["id"] in remover:
                con.execute("DELETE FROM episodio WHERE id = ?", (ep["id"],))
            else:
                con.execute("UPDATE episodio SET roteiro = '', passo = ?, status = 'rascunho', alterado_em = ? "
                            "WHERE id = ?", (PASSO_INICIAL, banco.agora(), ep["id"]))
    if config.EPISODIOS.exists():
        for ep in eps:
            pastas = [config.EPISODIOS / str(ep["id"]), *config.EPISODIOS.glob(f"ep{ep['id']:03d}-*")]
            for pasta in pastas:
                if pasta.is_dir():
                    shutil.move(str(pasta), str(backup / "episodios" / pasta.name))
    registro.anotar(f"Roteiros zerados: {len(manter)} episódio(s) para refazer, {len(remover)} repetido(s) "
                    f"removido(s). Backup em {backup.name}.", "aviso", CHAVE)
    return {"backup": str(backup), "episodios": manter, "removidos": remover}


async def refazer(ids: list[int]) -> dict[str, Any]:
    """Um episódio por vez, sem produção automática. Falha num não para os outros."""
    from . import episodios
    ESTADO.update(total=len(ids), feitos=0, ok=0, falhas=[], atual=None)
    for eid in ids:
        ESTADO["atual"] = eid
        chave = f"roteiro-{eid}"
        tarefas.rodar(chave, f"Roteiro do episódio {eid}",
                      lambda eid=eid: episodios.escrever_roteiro(eid, produzir_sozinho=False),
                      episodio_id=eid)
        tarefa = tarefas._tarefas.get(chave)
        try:
            if tarefa is not None:
                await tarefa
        except asyncio.CancelledError:
            await tarefas.cancelar(chave)          # parar o lote para também o episódio da vez
            ESTADO["atual"] = None
            raise
        estado = tarefas.estado(chave)
        ESTADO["feitos"] += 1
        if estado.get("estado") == "pronto":
            ESTADO["ok"] += 1
        else:
            ESTADO["falhas"].append({"id": eid, "erro": estado.get("erro") or estado.get("estado", "")})
    ESTADO["atual"] = None
    registro.anotar(f"Roteiros refeitos: {ESTADO['ok']} de {ESTADO['total']} "
                    f"({len(ESTADO['falhas'])} falha(s)).", "bom" if not ESTADO["falhas"] else "aviso", CHAVE)
    return dict(ESTADO)


def estado() -> dict[str, Any]:
    return {**{k: v for k, v in tarefas.estado(CHAVE).items() if k != "resultado"}, "lote": dict(ESTADO)}


def comecar() -> dict[str, Any]:
    """Zera e põe o lote para rodar. Com o lote já rodando, só devolve o andamento."""
    if tarefas.estado(CHAVE).get("estado") == "rodando":
        return estado()
    from .fila import fila
    ids = {ep["id"] for ep in candidatos()}
    ocupados = sorted({t["episodio_id"] for t in fila.ativos() if t.get("episodio_id") in ids})
    if ocupados:
        raise TrabalhoAtivo(f"Há produção ou desenho na fila dos episódios {', '.join(map(str, ocupados))}: "
                            "espere terminar (ou cancele em Produção) e zere de novo.")
    r = zerar()
    ESTADO.update(total=len(r["episodios"]), feitos=0, ok=0, falhas=[], atual=None,
                  backup=r["backup"], removidos=r["removidos"])
    tarefas.rodar(CHAVE, "Zerar e refazer roteiros", lambda: refazer(r["episodios"]))
    return estado()
