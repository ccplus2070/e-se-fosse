"""Pilares editoriais usados nas sugestões e nos roteiros."""

SATIRAS = {
    "Sátira > Filmes": "Escolha um clichê de cinema, como o escolhido, o filme de assombração "
                       "ou o vilão que explica o plano. Use o elenco original do canal.",
    "Sátira > Escola": "Exagere uma regra ou situação escolar reconhecível, como a chamada, "
                       "a prova surpresa, o trabalho em grupo ou o recreio.",
    "Sátira > Jogos": "Traga uma mecânica genérica para a vida do elenco, como uma missão, "
                      "um inventário, uma fase ou um tutorial que insiste em aparecer.",
    "Sátira > Contos e lendas": "Leve uma regra de conto ou do folclore para o cotidiano "
                               "do elenco. Crie sua própria versão visual e suas próprias falas.",
}
PILARES = ("Escola", "Família", "Jogo", "Brasil", "Sátira", *SATIRAS)


# --------------------------------------------------------------------------- #
# Pilares novos aprovados pelo Julio (propostos pelos gerentes ou pelo Grok)
# --------------------------------------------------------------------------- #

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS pilar_extra (
    nome        TEXT PRIMARY KEY,
    descricao   TEXT NOT NULL DEFAULT '',
    proposta_id INTEGER,
    criado_em   TEXT NOT NULL
);
"""
_prontos: set[str] = set()


def _garantir() -> None:
    from .. import banco, config
    chave = str(config.BANCO)
    if chave not in _prontos:
        with banco.conectar() as con:
            con.executescript(_ESQUEMA)
        _prontos.add(chave)


def extras() -> list[dict]:
    from .. import banco
    _garantir()
    with banco.conectar() as con:
        return banco.dics(con.execute("SELECT nome, descricao, criado_em FROM pilar_extra ORDER BY criado_em").fetchall())


def todos() -> tuple[str, ...]:
    return (*PILARES, *[p["nome"] for p in extras() if p["nome"] not in PILARES])


def orientacao(pilar: str) -> str:
    """O que o roteirista deve fazer neste pilar (sátiras fixas ou pilar novo aprovado)."""
    if pilar in SATIRAS:
        return SATIRAS[pilar]
    return next((p["descricao"] for p in extras() if p["nome"] == pilar), "")


def adicionar(nome: str, descricao: str, proposta_id: int | None = None) -> dict:
    from .. import banco
    from ..erros import ErroEstudio
    from datetime import datetime
    nome = " ".join(str(nome or "").split())[:60]
    if not nome:
        raise ErroEstudio(400, "PILAR_VAZIO", "O pilar novo não tem nome.", "Dê um nome curto ao pilar.")
    _garantir()
    with banco.conectar() as con:
        con.execute("INSERT INTO pilar_extra (nome, descricao, proposta_id, criado_em) VALUES (?,?,?,?) "
                    "ON CONFLICT(nome) DO UPDATE SET descricao=excluded.descricao",
                    (nome, str(descricao or "")[:600], proposta_id, datetime.now().isoformat(timespec="seconds")))
    return {"nome": nome, "descricao": descricao}
