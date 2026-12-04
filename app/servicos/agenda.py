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
            "SELECT id, titulo, pilar, status, publicar_em, youtube_id, modelo FROM episodio "
            "WHERE publicar_em IS NOT NULL ORDER BY publicar_em").fetchall())


def ocupados() -> set[str]:
    return {e["publicar_em"][:16] for e in _agendados() if e.get("publicar_em")}


MAX_SEGUIDOS = 2   # um modelo não ocupa o 3º dia seguido se outro modelo tem vídeo pronto esperando


def _shorts_por_dia(cfg: dict[str, Any]) -> dict[str, str]:
    """Data → modelo do Short daquele dia (os longos ficam de fora)."""
    longos = {DIAS[d] for d in cfg["dias_longo"]}
    saida: dict[str, str] = {}
    for e in _agendados():
        quando = str(e["publicar_em"])
        try:
            dia = datetime.fromisoformat(quando[:16])
        except ValueError:
            continue
        if quando[11:16] == cfg["hora_longo"] and dia.weekday() in longos:
            continue
        saida.setdefault(quando[:10], e.get("modelo") or "e-se-fosse")
    return saida


def _outro_modelo_esperando(modelo: str) -> bool:
    with banco.conectar() as con:
        return con.execute("SELECT 1 FROM episodio WHERE status = 'pronto' AND publicar_em IS NULL "
                           "AND modelo != ? LIMIT 1", (modelo,)).fetchone() is not None


def proximo_horario(longo: bool = False, depois_de: datetime | None = None,
                    modelo: str | None = None) -> datetime:
    """Próxima vaga livre: Short todo dia; longo só nos dias de longo.

    Com `modelo` (Short): pula a vaga que faria o 3º dia seguido do mesmo modelo, mas só quando outro modelo
    tem vídeo pronto esperando vaga; sem isso pega a primeira vaga, para não abrir buraco na fila."""
    cfg = config.carregar()["canal"]
    h, m = (int(x) for x in (cfg["hora_longo"] if longo else cfg["horario_short"]).split(":"))
    livres = ocupados()
    permitidos = {DIAS[d] for d in cfg["dias_longo"]} if longo else set(range(7))
    alternar = bool(modelo) and not longo and _outro_modelo_esperando(modelo)
    por_dia = _shorts_por_dia(cfg) if alternar else {}
    quando = (depois_de or datetime.now()).replace(hour=h, minute=m, second=0, microsecond=0)
    for _ in range(120):
        quando += timedelta(days=1)
        if quando.weekday() not in permitidos or quando.isoformat(timespec="minutes") in livres:
            continue
        if alternar and all(por_dia.get((quando - timedelta(days=k)).date().isoformat()) == modelo
                            for k in range(1, MAX_SEGUIDOS + 1)):
            continue
        return quando
    return quando


def _repeticoes(dias_l: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Trechos da fila com 3+ Shorts seguidos do mesmo modelo (aviso na Agenda)."""
    saida, atual, desde, n = [], None, None, 0
    for d in dias_l + [{"data": "", "short": None}]:
        mod = (d["short"] or {}).get("modelo")
        if mod and mod == atual:
            n += 1
            continue
        if atual and n > MAX_SEGUIDOS:
            saida.append({"modelo": atual, "dias": n, "desde": desde})
        atual, desde, n = mod, d["data"], 1 if mod else 0
    return saida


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
            "short": ({"episodio_id": short["id"], "titulo": short["titulo"], "modelo": short.get("modelo") or "e-se-fosse",
                       "hora": str(short["publicar_em"])[11:16], "estado": short["status"]}
                      if short else None),
            "longo": ({"episodio_id": longo["id"], "titulo": longo["titulo"], "modelo": longo.get("modelo") or "e-se-fosse",
                       "hora": str(longo["publicar_em"])[11:16], "estado": longo["status"]}
                      if longo else None),
            "dia_de_longo": d.weekday() in longos,
            "vaga": not short,
        })
    proximos = [{"episodio_id": e["id"], "titulo": e["titulo"], "modelo": e.get("modelo") or "e-se-fosse",
                 "publicar_em": com_fuso(e["publicar_em"]),
                 "formato": "longo" if str(e["publicar_em"])[11:16] == cfg["hora_longo"] else "short"}
                for e in _agendados() if str(e["publicar_em"])[:10] > hoje.isoformat()][:7]
    return {"minimo_dias": minimo, "dias_cobertos": cobertos, "buracos": buracos,
            "regra10": "ok" if cobertos >= min(minimo, dias) else "violada",
            "dias": dias_l, "proximos": proximos, "repeticao": _repeticoes(dias_l)}
