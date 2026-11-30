"""Agenda do canal: fila de 7 dias (regra 10) e o próximo horário livre.

Short todo dia às canal.horario_short; longo em canal.dias_longo às
canal.hora_longo. A mesma lógica serve o painel, a API do agente, a
produção (agendar quando fica pronto) e o piloto.py.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from .. import banco, config

DIAS = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}


def _fuso() -> str:
    """Sufixo do fuso local (ex.: -03:00)."""
    return datetime.now().astimezone().strftime("%z")[:3] + ":" + \
        datetime.now().astimezone().strftime("%z")[3:]


def com_fuso(publicar_em: str | None) -> str | None:
    """'2026-12-01T08:00' (como o banco guarda) → '2026-12-01T08:00-03:00'."""
    if not publicar_em:
        return None
    texto = str(publicar_em)
    if len(texto) > 16 and (texto[16:17] in "+-" or texto.endswith("Z") or texto[19:20] in "+-"):
        return texto
    return texto[:16] + _fuso()


def sem_fuso(quando: str) -> str:
    """Aceita com ou sem fuso; devolve hora local no formato do banco."""
    dt = datetime.fromisoformat(str(quando).replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt.isoformat(timespec="minutes")


def _agendados() -> list[dict[str, Any]]:
    with banco.conectar() as con:
        return banco.dics(con.execute(
            "SELECT id, titulo, pilar, status, publicar_em, youtube_id FROM episodio "
            "WHERE publicar_em IS NOT NULL ORDER BY publicar_em").fetchall())


def ocupados() -> set[str]:
    return {e["publicar_em"][:16] for e in _agendados() if e.get("publicar_em")}


def proximo_horario(longo: bool = False, depois_de: datetime | None = None) -> datetime:
    """Próxima vaga livre: Short todo dia; longo só nos dias de longo."""
    cfg = config.carregar()["canal"]
    h, m = (int(x) for x in (cfg["hora_longo"] if longo else cfg["horario_short"]).split(":"))
    livres = ocupados()
    permitidos = {DIAS[d] for d in cfg["dias_longo"]} if longo else set(range(7))
    quando = (depois_de or datetime.now()).replace(hour=h, minute=m, second=0, microsecond=0)
    for _ in range(120):
        quando += timedelta(days=1)
        if quando.weekday() in permitidos and quando.isoformat(timespec="minutes") not in livres:
            return quando
    return quando


def fila_7_dias(dias: int = 7) -> dict[str, Any]:
    """Quantos dias à frente já têm Short agendado e onde estão os buracos."""
    cfg = config.carregar()["canal"]
    minimo = int(cfg.get("fila_minima_dias", 7))
    hoje = date.today()
    por_dia: dict[str, list[dict[str, Any]]] = {}
    for e in _agendados():
        por_dia.setdefault(str(e["publicar_em"])[:10], []).append(e)
    dias_l = []
    cobertos = 0
    buracos = []
    longos = {DIAS[d] for d in cfg["dias_longo"]}
    for i in range(1, dias + 1):
        d = hoje + timedelta(days=i)
        chave = d.isoformat()
        eps = por_dia.get(chave, [])
        short = next((e for e in eps if str(e["publicar_em"])[11:16] != cfg["hora_longo"]
                      or d.weekday() not in longos), None)
        longo = next((e for e in eps if str(e["publicar_em"])[11:16] == cfg["hora_longo"]
                      and d.weekday() in longos), None)
        if short:
            cobertos += 1
        else:
            buracos.append(chave)
        dias_l.append({
            "data": chave,
            "short": ({"episodio_id": short["id"], "titulo": short["titulo"],
                       "hora": str(short["publicar_em"])[11:16], "estado": short["status"]}
                      if short else None),
            "longo": ({"episodio_id": longo["id"], "titulo": longo["titulo"],
                       "hora": str(longo["publicar_em"])[11:16], "estado": longo["status"]}
                      if longo else None),
            "dia_de_longo": d.weekday() in longos,
            "vaga": not short,
        })
    proximos = [{"episodio_id": e["id"], "titulo": e["titulo"],
                 "publicar_em": com_fuso(e["publicar_em"]),
                 "formato": "longo" if str(e["publicar_em"])[11:16] == cfg["hora_longo"] else "short"}
                for e in _agendados() if str(e["publicar_em"])[:10] > hoje.isoformat()][:7]
    return {"minimo_dias": minimo, "dias_cobertos": cobertos, "buracos": buracos,
            "regra10": "ok" if cobertos >= min(minimo, dias) else "violada",
            "dias": dias_l, "proximos": proximos}
