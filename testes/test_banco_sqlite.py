"""SQLite: WAL, busy_timeout e os índices das consultas quentes.

A fila grava enquanto o painel lê o mesmo banco; sem WAL e sem espera a
conexão falhava com "database is locked" no meio da produção.
"""
from __future__ import annotations

from app import banco

ESPERADOS = {
    "trabalho": "trabalho_episodio",
    "evento": "evento_em",
    "pedido_publicacao": "pedido_publicacao_episodio",
    "metrica": "metrica_video",
}


def _pragmas() -> dict:
    with banco.conectar() as con:
        return {
            "journal_mode": con.execute("PRAGMA journal_mode").fetchone()[0].lower(),
            "busy_timeout": con.execute("PRAGMA busy_timeout").fetchone()[0],
            "synchronous": con.execute("PRAGMA synchronous").fetchone()[0],
            "foreign_keys": con.execute("PRAGMA foreign_keys").fetchone()[0],
        }


def test_banco_abre_com_wal_e_espera_em_vez_de_falhar(dados_temporarios):
    banco.iniciar()

    p = _pragmas()

    assert p["journal_mode"] == "wal"
    assert p["busy_timeout"] >= 5000
    assert p["synchronous"] == 1          # NORMAL
    assert p["foreign_keys"] == 1


def test_indices_das_consultas_quentes_existem(dados_temporarios):
    banco.iniciar()

    with banco.conectar() as con:
        for tabela, indice in ESPERADOS.items():
            nomes = {r["name"] for r in con.execute(f"PRAGMA index_list({tabela})").fetchall()}
            assert indice in nomes, f"falta {indice} em {tabela}: {sorted(nomes)}"


def test_indice_de_evento_por_data_e_usado(dados_temporarios):
    banco.iniciar()

    with banco.conectar() as con:
        plano = " ".join(r["detail"] for r in con.execute(
            "EXPLAIN QUERY PLAN SELECT * FROM evento WHERE em < '2026-01-01'").fetchall())

    assert "evento_em" in plano, plano
