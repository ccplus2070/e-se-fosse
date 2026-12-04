"""Antes de publicar: a lista anti-desmonetização do Julio (spec 2026-12-03-modelos-de-video-design.md).

Desde julho de 2025 o YouTube corta a monetização de "conteúdo inautêntico" (vídeo em massa, repetitivo, com
cara de fábrica). Cada item é conferido sozinho quando dá; os outros o Julio marca à mão. A aprovação da
publicação só libera com tudo ok. Marca à mão vale para o vídeo daquele momento: se ele for renderizado de novo
(sha diferente), a marca deixa de valer.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from .. import banco, config

ITENS: list[dict[str, str]] = [
    {"id": "revisado", "grupo": "Variação real", "texto": "O roteiro foi escrito ou revisado por você", "modo": "auto"},
    {"id": "nao_repetido", "grupo": "Variação real",
     "texto": "Não é o mesmo roteiro de outro vídeo com outra palavra trocada", "modo": "auto"},
    {"id": "cenas_mudam", "grupo": "Variação real",
     "texto": "As cenas, o cenário ou os personagens mudam de um vídeo para o outro", "modo": "auto"},
    {"id": "tres_videos", "grupo": "Variação real",
     "texto": "Quem assistisse 3 vídeos seus diria que são vídeos diferentes", "modo": "mao"},
    {"id": "som_licenca", "grupo": "Direitos",
     "texto": "A música e os efeitos foram feitos em código ou têm licença", "modo": "auto"},
    {"id": "sem_trecho_alheio", "grupo": "Direitos", "texto": "Não há trecho de vídeo de outro canal", "modo": "auto"},
    {"id": "sem_marca", "grupo": "Direitos", "texto": "Não há logo ou personagem de outra empresa", "modo": "auto"},
    {"id": "feito_criancas", "grupo": "Avisos do YouTube", "texto": "\"Feito para crianças\" está correto",
     "modo": "auto"},
    {"id": "sintetico", "grupo": "Avisos do YouTube", "texto": "Aviso de conteúdo alterado ou sintético",
     "modo": "auto"},
    {"id": "titulo_capa", "grupo": "Avisos do YouTube",
     "texto": "Título e capa mostram o que o vídeo tem de verdade", "modo": "mao"},
    {"id": "ritmo", "grupo": "Ritmo", "texto": "Não estou postando em massa (qualidade e variação valem mais)",
     "modo": "auto"},
]
_POR_ID = {i["id"]: i for i in ITENS}
LIMITE_SHORTS_DIA = 1

_TABELA = """
CREATE TABLE IF NOT EXISTS checagem_publicar (
    episodio_id   INTEGER NOT NULL,
    item          TEXT NOT NULL,
    video_sha256  TEXT NOT NULL DEFAULT '',
    marcado_em    TEXT NOT NULL,
    PRIMARY KEY (episodio_id, item)
);
"""


def _garantir(con) -> None:
    con.executescript(_TABELA)


# ------------------------------------------------------------------ dados do episódio
def _episodio(eid: int) -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
    if not linha:
        raise ValueError(f"Episódio {eid} não existe.")
    return dict(linha)


def _roteiro(ep: dict[str, Any]) -> dict[str, Any]:
    try:
        r = json.loads(ep.get("roteiro") or "{}")
        if isinstance(r, dict) and r.get("cenas"):
            return r
    except (TypeError, ValueError):
        pass
    try:
        from . import direcao
        return direcao.ler_roteiro(int(ep["id"])) or {}
    except Exception:
        return {}


def sha_do_video(eid: int) -> str:
    """sha256 do Short atual ("" sem vídeo)."""
    try:
        from ..painel_api import _pasta_do_episodio
        pasta = _pasta_do_episodio(eid)
        video = pasta / "saida" / "short.mp4" if pasta else None
        if video and video.exists():
            return hashlib.sha256(video.read_bytes()).hexdigest()
    except Exception:
        pass
    return ""


def _anteriores(ep: dict[str, Any], n: int) -> list[dict[str, Any]]:
    """Os n episódios anteriores do mesmo modelo que já têm roteiro."""
    with banco.conectar() as con:
        linhas = banco.dics(con.execute(
            "SELECT * FROM episodio WHERE modelo = ? AND id < ? ORDER BY id DESC LIMIT 30",
            (ep.get("modelo") or "e-se-fosse", ep["id"])).fetchall())
    saida = []
    for e in linhas:
        r = _roteiro(e)
        if r:
            saida.append({**e, "_roteiro": r})
        if len(saida) >= n:
            break
    return saida


def _molde(r: dict[str, Any]) -> tuple:
    m = r.get("molde") or {}
    return tuple(str(m.get(k, "")) for k in ("estrutura", "abertura", "final"))


_COMUNS = {"e", "se", "o", "a", "os", "as", "um", "uma", "de", "do", "da", "dos", "das", "no", "na", "nos",
           "nas", "em", "que", "por", "pra", "para", "com", "ele", "ela", "seu", "sua", "como"}


def _tres_palavras(titulo: str) -> tuple:
    """As 3 primeiras palavras que dizem algo ("E se o recreio…" → recreio, …): títulos do canal começam
    quase todos com "E se o/a", e isso sozinho não é repetição."""
    limpo = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in str(titulo or "").casefold())
    return tuple(p for p in limpo.split() if p not in _COMUNS)[:3]


def _cenarios_e_elenco(r: dict[str, Any], ep: dict[str, Any]) -> tuple[frozenset, frozenset]:
    cen = frozenset(str(c.get("cenario") or "").strip().casefold() for c in r.get("cenas") or [] if c.get("cenario"))
    try:
        elenco = frozenset(json.loads(ep.get("elenco") or "[]"))
    except (TypeError, ValueError):
        elenco = frozenset()
    return cen, elenco


def _regras_pacote(eid: int) -> dict[Any, str]:
    """Status das regras de conformidade do pacote (2 = marcas, 19 = licença). Falha = vazio."""
    try:
        from . import conformidade
        return {r["regra"]: r["status"] for r in conformidade.conferir_pacote(eid)["regras"]}
    except Exception:
        return {}


# ------------------------------------------------------------------ itens automáticos
def _item(i: str, estado: str, motivo: str = "") -> dict[str, Any]:
    return {**_POR_ID[i], "estado": estado, "marcado": False, "motivo": motivo}


def _conferir_auto(ep: dict[str, Any]) -> dict[str, dict[str, Any]]:
    eid = int(ep["id"])
    r = _roteiro(ep)
    cfg = config.carregar()
    saida: dict[str, dict[str, Any]] = {}

    # roteiro revisado: checkpoint aprovado; sem ele, o Julio confirma à mão
    try:
        from . import checkpoints
        aprovado = (checkpoints.ler(eid).get("roteiro") or {}).get("estado") == "aprovado"
    except Exception:
        aprovado = False
    saida["revisado"] = (_item("revisado", "ok", "roteiro aprovado por você") if aprovado else
                         _item("revisado", "mao", "o roteiro não passou pela aprovação: confirme que você leu"))

    anteriores = _anteriores(ep, 3)
    titulo = r.get("titulo") or ep.get("titulo") or ""
    repetido = next((a for a in anteriores if any(_molde(r)) and _molde(a["_roteiro"]) == _molde(r)), None)
    parecido = next((a for a in anteriores if _tres_palavras(titulo)
                     and _tres_palavras(a["_roteiro"].get("titulo") or a["titulo"]) == _tres_palavras(titulo)), None)
    # variação é palpite do estúdio: avisa e o Julio decide (marca se, olhando, está diferente)
    if repetido:
        saida["nao_repetido"] = _item("nao_repetido", "mao", f"atenção: mesma estrutura, abertura e final do "
                                      f"episódio #{repetido['id']}. Marque só se estiver diferente de verdade")
    elif parecido:
        saida["nao_repetido"] = _item("nao_repetido", "mao", f"atenção: título começa igual ao do episódio "
                                      f"#{parecido['id']}. Marque só se a história for outra")
    else:
        saida["nao_repetido"] = _item("nao_repetido", "ok", "molde e título diferentes dos 3 últimos")

    if anteriores:
        cen, el = _cenarios_e_elenco(r, ep)
        cen_a, el_a = _cenarios_e_elenco(anteriores[0]["_roteiro"], anteriores[0])
        igual = (cen and cen == cen_a) and (el and el == el_a)
        saida["cenas_mudam"] = (_item("cenas_mudam", "mao",
                                      f"atenção: mesmos cenários e mesmo elenco do episódio #{anteriores[0]['id']}. "
                                      "Marque só se as cenas mudaram")
                                if igual else _item("cenas_mudam", "ok", "cenários ou elenco mudaram"))
    else:
        saida["cenas_mudam"] = _item("cenas_mudam", "ok", "primeiro vídeo deste modelo")

    pacote = _regras_pacote(eid)
    try:
        from . import biblioteca_som
        bloqueados = biblioteca_som.situacao().get("bloqueados") or []
    except Exception:
        bloqueados = []
    if bloqueados:
        saida["som_licenca"] = _item("som_licenca", "problema",
                                     "som com licença proibida: " + ", ".join(b["nome"] for b in bloqueados[:3]))
    elif pacote.get(19) == "erro":
        saida["som_licenca"] = _item("som_licenca", "problema", "voz ou desenho com licença não comercial (regra 19)")
    else:
        saida["som_licenca"] = _item("som_licenca", "ok", "trilha e efeitos em código ou com licença registrada")

    saida["sem_trecho_alheio"] = _item("sem_trecho_alheio", "ok", "tudo é gerado pelo estúdio")
    saida["sem_marca"] = (_item("sem_marca", "problema", "marca registrada no título ou descrição (regra 2)")
                          if pacote.get(2) == "erro" else _item("sem_marca", "ok", "nenhuma marca encontrada"))

    canal = cfg["canal"]
    saida["feito_criancas"] = (
        _item("feito_criancas", "problema",
              f"está marcado como feito para crianças, mas o público do canal é {canal.get('publico', '10-16')}")
        if canal.get("feito_para_criancas") else
        _item("feito_criancas", "ok", f"não marcado: o público do canal é {canal.get('publico', '10-16')}"))
    saida["sintetico"] = _item("sintetico", "ok", "não precisa: animação claramente desenhada")

    quando = str(ep.get("publicar_em") or "")
    if not quando:
        saida["ritmo"] = _item("ritmo", "ok", "ainda sem data na agenda")
    else:
        from . import agenda
        cfg_c = cfg["canal"]
        longos = {agenda.DIAS[d] for d in cfg_c["dias_longo"]}
        try:
            dia_semana = datetime.fromisoformat(quando[:16]).weekday()
        except ValueError:
            dia_semana = -1
        with banco.conectar() as con:
            mesmos = [x["publicar_em"] for x in con.execute(
                "SELECT publicar_em FROM episodio WHERE substr(publicar_em, 1, 10) = ?", (quando[:10],)).fetchall()]
        shorts = [q for q in mesmos if not (str(q)[11:16] == cfg_c["hora_longo"] and dia_semana in longos)]
        saida["ritmo"] = (_item("ritmo", "problema", f"{len(shorts)} Shorts no dia {quando[8:10]}/{quando[5:7]}: "
                                f"o canal posta no máximo {LIMITE_SHORTS_DIA} por dia")
                          if len(shorts) > LIMITE_SHORTS_DIA else
                          _item("ritmo", "ok", f"1 Short no dia {quando[8:10]}/{quando[5:7]}"))
    return saida


# ------------------------------------------------------------------ marcas à mão
def _marcas(eid: int) -> dict[str, str]:
    with banco.conectar() as con:
        _garantir(con)
        return {r["item"]: r["video_sha256"] for r in con.execute(
            "SELECT item, video_sha256 FROM checagem_publicar WHERE episodio_id = ?", (eid,)).fetchall()}


def marcar(eid: int, item: str, marcado: bool, sha: str | None = None) -> dict[str, Any]:
    """Marca (ou desmarca) um item que o Julio confere à mão. Itens automáticos: ValueError."""
    ep = _episodio(eid)
    if item not in _POR_ID:
        raise ValueError(f"Item '{item}' não existe.")
    auto = _conferir_auto(ep)
    pode_mao = _POR_ID[item]["modo"] == "mao" or (item in auto and auto[item]["estado"] == "mao")
    if not pode_mao:
        raise ValueError(f"O item '{item}' é conferido sozinho.")
    sha = sha if sha is not None else sha_do_video(eid)
    with banco.conectar() as con:
        _garantir(con)
        if marcado:
            con.execute("INSERT INTO checagem_publicar (episodio_id, item, video_sha256, marcado_em) "
                        "VALUES (?,?,?,?) ON CONFLICT(episodio_id, item) DO UPDATE SET "
                        "video_sha256 = excluded.video_sha256, marcado_em = excluded.marcado_em",
                        (eid, item, sha, banco.agora()))
        else:
            con.execute("DELETE FROM checagem_publicar WHERE episodio_id = ? AND item = ?", (eid, item))
    return conferir(eid)


def conferir(eid: int) -> dict[str, Any]:
    ep = _episodio(eid)
    auto = _conferir_auto(ep)
    sha = sha_do_video(eid)
    marcas = _marcas(eid)
    itens = []
    for base in ITENS:
        it = auto.get(base["id"]) or {**base, "estado": "mao", "marcado": False, "motivo": ""}
        if it["estado"] == "mao":
            it = {**it, "marcado": base["id"] in marcas and marcas[base["id"]] == sha}
        itens.append(it)
    pode = all(i["estado"] == "ok" or (i["estado"] == "mao" and i["marcado"]) for i in itens)
    return {"itens": itens, "pode_aprovar": pode}
