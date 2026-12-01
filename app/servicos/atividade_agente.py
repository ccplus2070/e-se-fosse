"""Atividade do agente: cada chamada que o Grok faz na API fica registrada.

Serve para ver, no menu Integração, o que o Grok está fazendo: quais rotas
chama, quantas deram erro ou foram negadas (403), quanto demoram e, se ele
mandar o cabeçalho X-Estudio-Tarefa, com que intenção ("revisando métricas",
"relatório do gerente de estúdio").

Guarda só método, rota, status, tempo, origem e a intenção. Nunca grava
cabeçalhos de token, corpo do pedido ou resposta. Fica 30 dias, no máximo
20 mil linhas.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .. import banco, config

RETENCAO_DIAS = 30
MAX_LINHAS = 20_000

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS agente_chamada (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    em       TEXT NOT NULL,
    metodo   TEXT NOT NULL,
    caminho  TEXT NOT NULL,
    rota     TEXT NOT NULL,
    status   INTEGER NOT NULL,
    ms       INTEGER NOT NULL,
    origem   TEXT NOT NULL DEFAULT '',
    agente   TEXT NOT NULL DEFAULT '',
    tarefa   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS agente_chamada_em ON agente_chamada (em);
"""
_prontos: set[str] = set()
_gravadas = 0


def garantir() -> None:
    chave = str(config.BANCO)
    if chave not in _prontos:
        with banco.conectar() as con:
            con.executescript(_ESQUEMA)
        _prontos.add(chave)


def _limpo(texto: str | None, limite: int) -> str:
    from urllib.parse import unquote
    t = " ".join(unquote(str(texto or "")).split())   # o estudio.ps1 manda a intenção codificada (acentos)
    t = re.sub(r"[\x00-\x1f]", "", t)
    return t[:limite]


def rota_generica(caminho: str) -> str:
    """/api/agente/episodios/12/laudo -> /api/agente/episodios/{id}/laudo (para agrupar)."""
    return re.sub(r"/\d+(?=/|$)", "/{id}", caminho)


def origem_do(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    for chave, nome in (("estudio.ps1", "estudio.ps1"), ("python-requests", "python"), ("httpx", "python"),
                        ("curl", "curl"), ("powershell", "powershell"), ("node", "node"), ("mozilla", "navegador")):
        if chave in ua:
            return nome
    return _limpo(user_agent, 40) or "desconhecida"


def registrar(metodo: str, caminho: str, status: int, ms: int, *, rota: str = "", user_agent: str = "",
              agente: str = "", tarefa: str = "") -> None:
    global _gravadas
    garantir()
    with banco.conectar() as con:
        con.execute("INSERT INTO agente_chamada (em, metodo, caminho, rota, status, ms, origem, agente, tarefa) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (datetime.now().isoformat(timespec="seconds"), metodo.upper()[:8], _limpo(caminho, 200),
                     _limpo(re.sub(r"\{[^}]+\}", "{id}", rota or rota_generica(caminho)), 200), int(status), int(ms), origem_do(user_agent),
                     _limpo(agente, 40), _limpo(tarefa, 160)))
        _gravadas += 1
        if _gravadas % 200 == 1:                 # limpeza de vez em quando, sem pesar cada chamada
            limite = (datetime.now() - timedelta(days=RETENCAO_DIAS)).isoformat(timespec="seconds")
            con.execute("DELETE FROM agente_chamada WHERE em < ?", (limite,))
            con.execute("DELETE FROM agente_chamada WHERE id <= (SELECT MAX(id) FROM agente_chamada) - ?",
                        (MAX_LINHAS,))


def _grupo(rota: str) -> str:
    partes = rota.removeprefix("/api/agente").strip("/").split("/")
    return partes[0] or "geral"


def resumo(horas: int = 24, ultimas: int = 40) -> dict[str, Any]:
    """O que o agente fez nas últimas `horas`: totais, por rota, por grupo, erros e as últimas chamadas."""
    garantir()
    desde = (datetime.now() - timedelta(hours=max(1, min(horas, 24 * RETENCAO_DIAS)))).isoformat(timespec="seconds")
    with banco.conectar() as con:
        linhas = banco.dics(con.execute(
            "SELECT * FROM agente_chamada WHERE em >= ? ORDER BY id DESC", (desde,)).fetchall())
        ultima = con.execute("SELECT MAX(em) FROM agente_chamada").fetchone()[0]
    por_rota: dict[tuple[str, str], dict[str, Any]] = {}
    por_grupo: dict[str, int] = {}
    por_hora: dict[str, int] = {}
    tarefas: dict[str, dict[str, Any]] = {}
    for l in linhas:
        k = (l["metodo"], l["rota"])
        r = por_rota.setdefault(k, {"metodo": l["metodo"], "rota": l["rota"], "chamadas": 0, "erros": 0,
                                    "negadas": 0, "ms_total": 0, "ultima": l["em"]})
        r["chamadas"] += 1
        r["ms_total"] += l["ms"]
        r["erros"] += 1 if l["status"] >= 400 and l["status"] not in (401, 403) else 0
        r["negadas"] += 1 if l["status"] in (401, 403) else 0
        g = _grupo(l["rota"])
        por_grupo[g] = por_grupo.get(g, 0) + 1
        hora = l["em"][:13]
        por_hora[hora] = por_hora.get(hora, 0) + 1
        if l["tarefa"]:
            t = tarefas.setdefault(l["tarefa"], {"tarefa": l["tarefa"], "chamadas": 0, "inicio": l["em"],
                                                 "fim": l["em"], "agente": l["agente"]})
            t["chamadas"] += 1
            t["inicio"] = min(t["inicio"], l["em"])
            t["fim"] = max(t["fim"], l["em"])
    rotas = sorted(por_rota.values(), key=lambda r: -r["chamadas"])
    for r in rotas:
        r["ms_medio"] = round(r.pop("ms_total") / r["chamadas"])
    escritas = sum(1 for l in linhas if l["metodo"] != "GET")
    return {
        "horas": horas, "total": len(linhas), "escritas": escritas, "leituras": len(linhas) - escritas,
        "erros": sum(1 for l in linhas if l["status"] >= 400 and l["status"] not in (401, 403)),
        "negadas": sum(1 for l in linhas if l["status"] in (401, 403)),
        "ultima_chamada": ultima,
        "origens": sorted({l["origem"] for l in linhas}),
        "agentes": sorted({l["agente"] for l in linhas if l["agente"]}),
        "por_grupo": dict(sorted(por_grupo.items(), key=lambda x: -x[1])),
        "por_hora": [{"hora": h, "chamadas": n} for h, n in sorted(por_hora.items())],
        "rotas": rotas[:40],
        "tarefas": sorted(tarefas.values(), key=lambda t: t["fim"], reverse=True)[:15],
        "ultimas": linhas[:max(1, min(ultimas, 200))],
    }


def linhas(desde: int = 0, antes: int = 0, limite: int = 200, so_problemas: bool = False,
           busca: str = "") -> dict[str, Any]:
    """Linhas do console, da mais antiga para a mais nova.

    desde: só as novas (id > desde), para o "ao vivo". antes: as mais antigas que
    esse id, para rolar o histórico. Sem nenhum dos dois: as últimas `limite`.
    """
    garantir()
    limite = max(1, min(int(limite), 500))
    filtros, args = [], []
    if desde:
        filtros.append("id > ?")
        args.append(int(desde))
    if antes:
        filtros.append("id < ?")
        args.append(int(antes))
    if so_problemas:
        filtros.append("status >= 400")
    if busca:
        filtros.append("(caminho LIKE ? OR tarefa LIKE ? OR agente LIKE ?)")
        args += [f"%{busca[:60]}%"] * 3
    onde = (" WHERE " + " AND ".join(filtros)) if filtros else ""
    ordem = "ASC" if desde else "DESC"            # ao vivo: as próximas; histórico: as anteriores
    with banco.conectar() as con:
        itens = banco.dics(con.execute(
            f"SELECT * FROM agente_chamada{onde} ORDER BY id {ordem} LIMIT ?", (*args, limite)).fetchall())
        maior = con.execute("SELECT MAX(id) FROM agente_chamada").fetchone()[0] or 0
    if ordem == "DESC":
        itens.reverse()
    return {"linhas": itens, "ultimo_id": maior, "tem_mais_antigas": bool(itens) and len(itens) == limite and not desde}
