"""Banco SQLite do estúdio."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator
from uuid import uuid4

from . import config

ESQUEMA = """
CREATE TABLE IF NOT EXISTS personagem (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE,
    papel       TEXT NOT NULL DEFAULT '',
    descricao   TEXT NOT NULL DEFAULT '',
    nunca_faz   TEXT NOT NULL DEFAULT '',
    bordoes     TEXT NOT NULL DEFAULT '',
    prompt_arte TEXT NOT NULL DEFAULT '',
    cor         TEXT NOT NULL DEFAULT '#FFC83D',
    voz_id      INTEGER,
    voz_sexo    TEXT NOT NULL DEFAULT 'auto',
    voz_idade   TEXT NOT NULL DEFAULT 'auto',
    mascote     INTEGER NOT NULL DEFAULT 0,
    criado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS voz (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         TEXT NOT NULL UNIQUE,
    provedor     TEXT NOT NULL,
    voice_id     TEXT NOT NULL DEFAULT '',
    arquivo_ref  TEXT NOT NULL DEFAULT '',
    descricao    TEXT NOT NULL DEFAULT '',
    origem       TEXT NOT NULL DEFAULT 'criada',
    comercial    INTEGER NOT NULL DEFAULT 1,
    criado_em    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodio (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo       TEXT NOT NULL,
    tema         TEXT NOT NULL DEFAULT '',
    pilar        TEXT NOT NULL DEFAULT 'Escola',
    passo        INTEGER NOT NULL DEFAULT 1,
    status       TEXT NOT NULL DEFAULT 'rascunho',
    roteiro      TEXT NOT NULL DEFAULT '',
    elenco       TEXT NOT NULL DEFAULT '[]',
    origem       TEXT NOT NULL DEFAULT '',
    publicar_em  TEXT,
    youtube_id   TEXT NOT NULL DEFAULT '',
    criado_em    TEXT NOT NULL,
    alterado_em  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodio_roteiro (
    episodio_id INTEGER PRIMARY KEY,
    roteiro     TEXT NOT NULL,
    criado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS direcao_fala (
    episodio_id INTEGER NOT NULL,
    cena        INTEGER NOT NULL,
    linha       INTEGER NOT NULL,
    acao        TEXT NOT NULL DEFAULT '',
    prompt      TEXT NOT NULL DEFAULT '',
    desligado   INTEGER NOT NULL DEFAULT 0,
    alterado_em TEXT NOT NULL,
    PRIMARY KEY (episodio_id, cena, linha)
);

CREATE TABLE IF NOT EXISTS trabalho (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    episodio_id INTEGER,
    tipo        TEXT NOT NULL,
    estado      TEXT NOT NULL DEFAULT 'na_fila',
    progresso   REAL NOT NULL DEFAULT 0,
    detalhe     TEXT NOT NULL DEFAULT '',
    criado_em   TEXT NOT NULL,
    alterado_em TEXT NOT NULL
);
"""


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    config.garantir_pastas()
    # A fila grava enquanto o painel lê o mesmo arquivo. Sem WAL e sem espera,
    # isso virava "database is locked" no meio da produção: o timeout e o
    # busy_timeout fazem a conexão esperar em vez de falhar na hora.
    con = sqlite3.connect(config.BANCO, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout = 10000")
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


# Esquema 4 (API do agente): eventos persistentes, idempotência, checkpoints
# humanos, pedidos de publicação, métricas e a tabela trabalho usada de verdade.
ESQUEMA_VERSAO = 11

# Esquema 11: nível do personagem e o lugar a que ele pertence (o peixeiro é da
# feira). "fixo" é o elenco do canal; os outros nascem das histórias.
CATEGORIAS = ("fixo", "coadjuvante", "apoio", "figurante")

ESQUEMA_8 = """
CREATE TABLE IF NOT EXISTS movimento_arte (
    personagem TEXT NOT NULL,
    movimento TEXT NOT NULL REFERENCES movimento(chave),
    definicao_json TEXT NOT NULL,
    PRIMARY KEY (personagem, movimento)
);
"""

ESQUEMA_6 = """
CREATE TABLE IF NOT EXISTS movimento (
    chave TEXT PRIMARY KEY,
    definicao_json TEXT NOT NULL
);
"""

ESQUEMA_4 = """
CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evento (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    em           TEXT NOT NULL,
    tipo         TEXT NOT NULL,
    nivel        TEXT NOT NULL DEFAULT 'info',
    trabalho_id  INTEGER,
    episodio_id  INTEGER,
    texto        TEXT NOT NULL DEFAULT '',
    dados        TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS evento_tipo ON evento (tipo);

CREATE TABLE IF NOT EXISTS idempotencia (
    chave        TEXT NOT NULL,
    rota         TEXT NOT NULL,
    corpo_hash   TEXT NOT NULL,
    status       INTEGER NOT NULL,
    resposta     TEXT NOT NULL,
    criado_em    TEXT NOT NULL,
    PRIMARY KEY (chave, rota)
);

CREATE TABLE IF NOT EXISTS checkpoint (
    episodio_id  INTEGER NOT NULL,
    etapa        TEXT NOT NULL,
    estado       TEXT NOT NULL DEFAULT 'pendente',
    por          TEXT NOT NULL DEFAULT '',
    nota         TEXT NOT NULL DEFAULT '',
    video_sha256 TEXT NOT NULL DEFAULT '',
    em           TEXT NOT NULL,
    PRIMARY KEY (episodio_id, etapa)
);

CREATE TABLE IF NOT EXISTS pedido_publicacao (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    episodio_id   INTEGER NOT NULL,
    formato       TEXT NOT NULL,
    privacidade   TEXT NOT NULL,
    publicar_em   TEXT,
    video_sha256  TEXT NOT NULL,
    titulo        TEXT NOT NULL DEFAULT '',
    descricao     TEXT NOT NULL DEFAULT '',
    estado        TEXT NOT NULL DEFAULT 'aguardando_aprovacao',
    criado_por    TEXT NOT NULL DEFAULT '',
    aprovado_por  TEXT NOT NULL DEFAULT '',
    aprovado_em   TEXT,
    video_id      TEXT NOT NULL DEFAULT '',
    erro          TEXT NOT NULL DEFAULT '',
    criado_em     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS metrica (
    video_id          TEXT NOT NULL,
    episodio_id       INTEGER,
    data              TEXT NOT NULL,
    views             INTEGER,
    horas_assistidas  REAL,
    retencao_media    REAL,
    ctr               REAL,
    likes             INTEGER,
    comentarios       INTEGER,
    inscritos_ganhos  INTEGER,
    fonte             TEXT NOT NULL DEFAULT 'manual',
    coletado_em       TEXT NOT NULL,
    PRIMARY KEY (video_id, data)
);

-- Índices das consultas quentes: trabalho por episódio (fila, resumo e retrato
-- do episódio), evento por data (limpeza de 30 dias e visão geral), pedidos de
-- publicação por episódio e métricas por vídeo (o prefixo da chave primária já
-- cobre video_id; o índice fica explícito para quem consulta só por ele).
CREATE INDEX IF NOT EXISTS trabalho_episodio ON trabalho (episodio_id);
CREATE INDEX IF NOT EXISTS evento_em ON evento (em);
CREATE INDEX IF NOT EXISTS pedido_publicacao_episodio ON pedido_publicacao (episodio_id);
CREATE INDEX IF NOT EXISTS metrica_video ON metrica (video_id);
"""

# Colunas que a tabela trabalho ganhou no esquema 4 (ADD COLUMN idempotente).
_COLUNAS_TRABALHO = {
    "titulo": "TEXT NOT NULL DEFAULT ''",
    "etapas_json": "TEXT NOT NULL DEFAULT '[]'",
    "parametros_json": "TEXT NOT NULL DEFAULT '{}'",
    "erro": "TEXT NOT NULL DEFAULT ''",
    "resultado_json": "TEXT NOT NULL DEFAULT '{}'",
    "terminou_em": "TEXT",
}


# Esquema 9/10: o formato do vídeo (sketch, novelinha, completo), o lugar do
# episódio na série e a IDENTIDADE da série. "serie_numero" é 0 em sketch.
# "serie_id" é o que separa duas novelinhas de mesmo nome (ou uma renomeada):
# o nome é para ler, a id é para agrupar.
_COLUNAS_EPISODIO = {
    "serie": "TEXT NOT NULL DEFAULT ''",
    "serie_numero": "INTEGER NOT NULL DEFAULT 0",
    "formato": "TEXT NOT NULL DEFAULT 'sketch'",
    "serie_id": "TEXT NOT NULL DEFAULT ''",
    # estilo do vídeo: "2d" (clássico, como sempre) ou "2-5d" (câmera 3D, motor do PC)
    "estilo": "TEXT NOT NULL DEFAULT '2d'",
    # modelo de vídeo (app/servicos/modelos.py): e-se-fosse, nanquim, criando
    "modelo": "TEXT NOT NULL DEFAULT 'e-se-fosse'",
}

# Esquema 5: cada personagem escolhe como é desenhado ("imagem" = IA, como
# antes; "vetor" = esqueleto vetorial animado por código).
_COLUNAS_PERSONAGEM = {
    "arte_tipo": "TEXT NOT NULL DEFAULT 'imagem'",
    "voz_edge": "TEXT NOT NULL DEFAULT ''",
    "categoria": "TEXT NOT NULL DEFAULT 'fixo'",
    "lugar": "TEXT NOT NULL DEFAULT ''",
}


def _migrar(con: sqlite3.Connection) -> None:
    con.executescript(ESQUEMA_4 + ESQUEMA_6 + ESQUEMA_8)
    for tabela, colunas in (("trabalho", _COLUNAS_TRABALHO), ("personagem", _COLUNAS_PERSONAGEM),
                            ("episodio", _COLUNAS_EPISODIO)):
        existentes = {r["name"] for r in con.execute(f"PRAGMA table_info({tabela})").fetchall()}
        for coluna, tipo in colunas.items():
            if coluna not in existentes:
                con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
    _preencher_serie_id(con)
    # o Seu Tião nasceu de uma história (ep7) antes de existir categoria
    con.execute("UPDATE personagem SET categoria = 'coadjuvante', lugar = 'escola' "
                "WHERE nome = 'Seu Tião' AND categoria = 'fixo' AND lugar = ''")
    con.execute("INSERT INTO meta (chave, valor) VALUES ('esquema_banco', ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (str(ESQUEMA_VERSAO),))


def _preencher_serie_id(con: sqlite3.Connection) -> None:
    """Dá uma id a cada novelinha que já existia antes do esquema 10.

    Uma id por nome antigo: é o máximo que o banco antigo sabia. Daqui para
    frente cada série nasce com a sua, então renomear não funde mais nada.
    """
    antigas = con.execute(
        "SELECT DISTINCT serie FROM episodio WHERE formato = 'novelinha'"
        " AND serie <> '' AND (serie_id IS NULL OR serie_id = '')").fetchall()
    for linha in antigas:
        con.execute("UPDATE episodio SET serie_id = ? WHERE serie = ?"
                    " AND (serie_id IS NULL OR serie_id = '')", (uuid4().hex, linha["serie"]))


def esquema() -> int:
    with conectar() as con:
        linha = con.execute("SELECT valor FROM meta WHERE chave = 'esquema_banco'").fetchone()
    return int(linha["valor"]) if linha else 0


def iniciar() -> None:
    with conectar() as con:
        con.executescript(ESQUEMA)
        _migrar(con)
        from .servicos.vetor.movimentos import MOVIMENTOS

        con.executemany(
            "INSERT INTO movimento (chave, definicao_json) VALUES (?, ?) "
            "ON CONFLICT(chave) DO UPDATE SET definicao_json = excluded.definicao_json "
            "WHERE movimento.definicao_json <> excluded.definicao_json",
            [(chave, json.dumps(mov, ensure_ascii=False)) for chave, mov in MOVIMENTOS.items()],
        )
        if con.execute("SELECT COUNT(*) AS n FROM personagem").fetchone()["n"] == 0:
            _semear(con)


def listar_movimentos() -> dict[str, Any]:
    with conectar() as con:
        linhas = con.execute("SELECT chave, definicao_json FROM movimento ORDER BY chave").fetchall()
    return {linha["chave"]: json.loads(linha["definicao_json"]) for linha in linhas}


def dic(linha: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(linha) if linha is not None else None


def dics(linhas) -> list[dict[str, Any]]:
    return [dict(l) for l in linhas]


ELENCO_INICIAL = [
    ("Léo", "Protagonista (garoto)", "Ansioso e dramático. Entra em pânico com tudo, mas sempre tenta resolver.",
     "Nunca é malvado nem debocha de ninguém.", "“Deixa comigo!” · “Ai meu Deus do céu”",
     "anxious young boy, blue backwards baseball cap, orange hair peeking out, yellow t-shirt, blue jeans, wide worried eyes, a sweat drop", "#FFD84A", 0),
    ("Bolinha", "Mascote (vira-lata)", "Vira-lata caótica. Fala pouco, late no meio das frases e olha pra câmera antes de cada confusão.",
     "Nunca faz nada por maldade: tudo acontece sem querer.", "“Au… plim!”",
     "chaotic scruffy beige mutt dog, floppy ears, one brown eye patch, huge mismatched googly eyes, tongue out", "#E8C98F", 1),
    ("Dona Sônia", "Professora", "Professora cansada que já viu de tudo. Responde com ironia calma.",
     "Nunca humilha aluno.", "“Senta que lá vem história”",
     "tired female teacher, brown messy bun with a pencil in it, round glasses, purple blouse, holding a huge stack of papers and a coffee mug", "#9B7BE0", 0),
    ("Tucano", "Colega folgado", "Menino preguiçoso que nunca faz a parte dele no trabalho em grupo, mas tem ideias absurdas.",
     "Nunca trai os amigos.", "“Relaxa que dá tempo”",
     "lazy disinterested teenage boy, messy black hair, dark circles under half-closed tired eyes, oversized grey hoodie, hands in pockets", "#6B7084", 0),
    ("Mel", "Colega elétrica", "Garota hiperativa e barulhenta. Fala rápido e resolve tudo correndo.",
     "Nunca desiste no meio.", "“EU SEI, EU SEI, EU SEI!”",
     "hyperactive girl with messy orange pigtails, round glasses, green t-shirt with a yellow lightning bolt, blue pants, huge excited grin with tongue out", "#5BC85B", 0),
    ("Seu Jorge", "Vizinho rabugento", "Senhor que reclama de tudo e aparece sempre na pior hora.",
     "Nunca é violento: só resmunga.", "“No meu tempo não era assim”",
     "grumpy bald old man with grey side hair, bushy angry eyebrows, red plaid flannel shirt, grey pants, pointing a finger while scolding", "#E5534B", 0),
    ("Narrador", "Voz do episódio", "Narrador do episódio. Fala com o espectador em segunda pessoa, só liga as cenas.",
     "Nunca explica o que já se vê na tela.", "“Chamado resolvido. Por quem?”",
     "", "#ECEDF3", 0),
]


def _semear(con: sqlite3.Connection) -> None:
    ts = agora()
    for nome, papel, desc, nunca, bordoes, arte, cor, mascote in ELENCO_INICIAL:
        con.execute(
            "INSERT INTO personagem (nome, papel, descricao, nunca_faz, bordoes, prompt_arte, cor, mascote, criado_em)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (nome, papel, desc, nunca, bordoes, arte, cor, mascote, ts),
        )
    exemplo = {
        "tema": "E se o professor fosse um NPC?",
        "pilar": "Escola",
        "elenco": ["Léo", "Dona Sônia", "Bolinha"],
    }
    con.execute(
        "INSERT INTO episodio (titulo, tema, pilar, passo, status, elenco, criado_em, alterado_em)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("E se o professor fosse um NPC?", exemplo["tema"], "Escola", 1, "rascunho",
         json.dumps(exemplo["elenco"], ensure_ascii=False), ts, ts),
    )
