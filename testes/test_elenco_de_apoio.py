"""Elenco de apoio e figurantes: níveis de personagem, roteiro e produção."""
from __future__ import annotations

from app import banco


def _personagem(nome: str) -> dict:
    with banco.conectar() as con:
        return dict(con.execute("SELECT * FROM personagem WHERE nome = ?", (nome,)).fetchone())


def test_migracao_marca_seu_tiao_coadjuvante():
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO personagem (nome, papel, descricao, criado_em) "
                    "VALUES ('Seu Tião', 'Zelador mago', 'x', '2026-11-30')")
        banco._migrar(con)
    tiao, leo = _personagem("Seu Tião"), _personagem("Léo")
    assert (tiao["categoria"], tiao["lugar"]) == ("coadjuvante", "escola")
    assert (leo["categoria"], leo["lugar"]) == ("fixo", "")
    assert banco.esquema() == 11
    assert banco.CATEGORIAS == ("fixo", "coadjuvante", "apoio", "figurante")
