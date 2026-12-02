"""Eventos: o que mudou no estúdio, guardado no banco (sobrevive a reinício).

O Grok Bot acompanha só pelo que mudou: GET /api/agente/eventos?desde=<id>.
O registro.py (em memória) continua para a tela; os pontos importantes
chamam também eventos.publicar(). Guarda 30 dias.

Tipos: servidor.ligou · trabalho.{na_fila,comecou,etapa,pronto,falhou,
cancelado,interrompido} · tarefa.{comecou,pronto,falhou} · episodio.{criado,
roteiro_escrito,roteiro_salvo,arquivado} · conformidade.reprovada ·
checkpoint.{pendente,aprovado,reprovado} · publicacao.{pedida,aprovada,
reprovada,enviada,falhou,invalidada} · gasto.{teto_80,teto_atingido} ·
diagnostico.mudou · radar.coletado · ajustes.{alterado,migrados} · agenda.buraco ·
trava.liberada ·
arte.vetorizada · cenario.criado · objeto.criado · expressao.criada ·
personagem.{vetorizado,precisa_axila}
"""
from __future__ import annotations

import fnmatch
import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from .. import banco

# muda a cada vez que o servidor liga: o agente sabe que houve reinício
BOOT_ID = uuid.uuid4().hex[:8]
RETER_DIAS = 30


def agora_iso() -> str:
    """Hora local COM fuso (ex.: 2026-11-30T08:00:12-03:00)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def publicar(tipo: str, texto: str = "", nivel: str = "info", *,
             trabalho_id: int | None = None, episodio_id: int | None = None,
             dados: dict[str, Any] | None = None) -> int | None:
    """Grava um evento. Nunca derruba quem chamou: evento é registro, não regra."""
    try:
        with banco.conectar() as con:
            cur = con.execute(
                "INSERT INTO evento (em, tipo, nivel, trabalho_id, episodio_id, texto, dados) "
                "VALUES (?,?,?,?,?,?,?)",
                (agora_iso(), tipo, nivel, trabalho_id, episodio_id, str(texto)[:500],
                 json.dumps(dados or {}, ensure_ascii=False, default=str)))
            return cur.lastrowid
    except Exception:
        return None


def ultimo() -> int:
    try:
        with banco.conectar() as con:
            linha = con.execute("SELECT MAX(id) AS n FROM evento").fetchone()
        return int(linha["n"] or 0)
    except Exception:
        return 0


def desde(id_desde: int = 0, limite: int = 200, tipos: str = "") -> dict[str, Any]:
    """Eventos depois de id_desde. tipos aceita curingas: "trabalho.*,publicacao.*".

    Se id_desde for maior que o último (banco trocado ou zerado), devolve
    tudo de novo com "reiniciado": true.
    """
    limite = max(1, min(int(limite or 200), 1000))
    fim = ultimo()
    reiniciado = id_desde > fim
    if reiniciado:
        id_desde = 0
    padroes = [t.strip() for t in (tipos or "").split(",") if t.strip()]
    with banco.conectar() as con:
        linhas = con.execute("SELECT * FROM evento WHERE id > ? ORDER BY id LIMIT ?",
                             (id_desde, limite * 5 if padroes else limite + 1)).fetchall()
    itens = []
    for l in banco.dics(linhas):
        if padroes and not any(fnmatch.fnmatch(l["tipo"], p) for p in padroes):
            continue
        try:
            l["dados"] = json.loads(l.get("dados") or "{}")
        except json.JSONDecodeError:
            l["dados"] = {}
        itens.append(l)
    mais = len(itens) > limite
    return {"ok": True, "boot_id": BOOT_ID, "ultimo": fim, "mais": mais,
            "reiniciado": reiniciado, "eventos": itens[:limite]}


def limpar(dias: int = RETER_DIAS) -> int:
    corte = (datetime.now().astimezone() - timedelta(days=dias)).isoformat(timespec="seconds")
    try:
        with banco.conectar() as con:
            return con.execute("DELETE FROM evento WHERE em < ?", (corte,)).rowcount
    except Exception:
        return 0
