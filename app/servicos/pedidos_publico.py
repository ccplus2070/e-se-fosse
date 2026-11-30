"""Pedidos do público: os comentários sugerem, o Julio decide o que vira vídeo.

Uma vez por dia (ou no botão do portal) o estúdio lê os comentários dos vídeos
publicados e separa dois tipos:

  ideia  comentário com "e se…" ("e se a merendeira fosse robô?"). Ideias
         parecidas se juntam num grupo; o peso é curtidas + número de pedidos.
  voto   resposta curta com a palavra que o fim do episódio pediu
         ("Comenta MÃE ou PAI" -> quem comentou "MÃE" votou em MÃE).

Filtro automático (regras do canal): marca registrada, pedido de dinheiro ou
compra, link, palavrão e texto curto demais ficam BLOQUEADOS com o motivo.

Nada é produzido sozinho: o grupo só vira episódio quando o Julio aprova no
portal (aprovar), e aí entra na fila de roteiro como qualquer tema.
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from .. import banco
from ..erros import ErroEstudio
from . import eventos

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedido_publico (
    comentario_id TEXT PRIMARY KEY,
    video_id      TEXT NOT NULL,
    episodio_id   INTEGER,
    autor         TEXT NOT NULL DEFAULT '',
    texto         TEXT NOT NULL,
    curtidas      INTEGER NOT NULL DEFAULT 0,
    publicado_em  TEXT NOT NULL DEFAULT '',
    tipo          TEXT NOT NULL,            -- ideia | voto
    ideia         TEXT NOT NULL DEFAULT '', -- o "e se…" extraído
    palavra       TEXT NOT NULL DEFAULT '', -- voto
    status        TEXT NOT NULL DEFAULT 'novo',  -- novo | bloqueado | aprovado | descartado
    motivo        TEXT NOT NULL DEFAULT '',
    episodio_gerado INTEGER,
    coletado_em   TEXT NOT NULL
);
"""
_prontos: set[str] = set()
PALAVROES = ("porra", "caralho", "merda", "puta", "fdp", "foda", "buceta", "cu ", "viado", "otario", "otário")
STOP = {"e", "se", "a", "o", "os", "as", "um", "uma", "de", "da", "do", "das", "dos", "fosse", "tivesse",
        "virasse", "que", "na", "no", "em", "pra", "para", "com", "seu", "sua", "meu", "minha", "voce",
        "você", "ser", "era", "fosse?", "ficasse"}


def garantir() -> None:
    from .. import config
    chave = str(config.BANCO)
    if chave in _prontos:
        return
    with banco.conectar() as con:
        con.executescript(_ESQUEMA)
    _prontos.add(chave)


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", str(t).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def palavras_pedidas(comentario: str) -> list[str]:
    """As palavras em MAIÚSCULA do pedido de comentário do episódio ("Comenta MÃE ou PAI")."""
    return [p for p in re.findall(r"[A-Za-zÀ-ÿ0-9]+", comentario or "") if len(p) > 1 and p.isupper()]


def extrair_ideia(texto: str) -> str:
    """O trecho "e se…" do comentário, ou vazio."""
    m = re.search(r"\b[eE]\s+se\b(.{6,140}?)([?!.\n]|$)", texto)
    if not m:
        return ""
    ideia = "E se" + m.group(1).rstrip(" ,;:")
    return ideia + "?" if len(m.group(1).split()) >= 2 else ""


def bloqueio(texto: str) -> str:
    """Motivo para bloquear o comentário (regras do canal), ou vazio."""
    from . import conformidade, marcas
    base = _norm(texto) + " "
    if re.search(r"https?://|www\.|\.com\b", base):
        return "tem link"
    if any(p in base for p in PALAVROES):
        return "palavrão"
    for padrao, nome in conformidade.DINHEIRO:
        if re.search(padrao, base):
            return nome
    achadas = marcas.achar(texto)
    if achadas:
        return "marca registrada: " + ", ".join(achadas)
    return ""


def classificar(texto: str, pedidas: list[str]) -> dict[str, str] | None:
    """{"tipo": "ideia"|"voto", ...} ou None quando o comentário não é pedido nem voto."""
    ideia = extrair_ideia(texto)
    if ideia:
        return {"tipo": "ideia", "ideia": ideia, "palavra": ""}
    curto = re.findall(r"[A-Za-zÀ-ÿ0-9]+", texto)
    if pedidas and 0 < len(curto) <= 4:
        alvo = {_norm(p): p for p in pedidas}
        for w in curto:
            if _norm(w) in alvo:
                return {"tipo": "voto", "ideia": "", "palavra": alvo[_norm(w)]}
    return None


# --------------------------------------------------------------------------- #
# Coleta
# --------------------------------------------------------------------------- #

def _comentario_do_episodio(eid: int) -> str:
    from . import direcao
    roteiro = direcao.ler_roteiro(eid) or {}
    return str(roteiro.get("comentario") or "")


def registrar(video_id: str, episodio_id: int | None, comentarios: list[dict[str, Any]]) -> int:
    """Guarda os comentários que são pedido ou voto. Reler o mesmo comentário só atualiza as curtidas."""
    garantir()
    pedidas = palavras_pedidas(_comentario_do_episodio(episodio_id)) if episodio_id else []
    novos = 0
    with banco.conectar() as con:
        for c in comentarios:
            cls = classificar(c.get("texto", ""), pedidas)
            if not cls:
                continue
            motivo = bloqueio(c["texto"])
            existe = con.execute("SELECT status FROM pedido_publico WHERE comentario_id=?", (c["id"],)).fetchone()
            if existe:
                con.execute("UPDATE pedido_publico SET curtidas=? WHERE comentario_id=?",
                            (int(c.get("curtidas") or 0), c["id"]))
                continue
            con.execute(
                "INSERT INTO pedido_publico (comentario_id, video_id, episodio_id, autor, texto, curtidas, "
                "publicado_em, tipo, ideia, palavra, status, motivo, coletado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (c["id"], video_id, episodio_id, c.get("autor", ""), c["texto"][:1000], int(c.get("curtidas") or 0),
                 c.get("publicado_em", ""), cls["tipo"], cls["ideia"], cls["palavra"],
                 "bloqueado" if motivo else "novo", motivo, eventos.agora_iso()))
            novos += 1
    return novos


def coletar(yt=None, paginas: int = 3) -> dict[str, Any]:
    """Lê os comentários de todos os vídeos publicados pelo estúdio (só leitura)."""
    from . import metricas_youtube
    yt = yt or metricas_youtube.servico_canal()
    with banco.conectar() as con:
        eps = banco.dics(con.execute("SELECT id, youtube_id FROM episodio WHERE youtube_id != ''").fetchall())
    lidos = novos = 0
    for ep in eps:
        token = None
        for _ in range(paginas):
            kw = dict(part="snippet", videoId=ep["youtube_id"], maxResults=100, order="relevance",
                      textFormat="plainText")
            if token:
                kw["pageToken"] = token
            try:
                r = yt.commentThreads().list(**kw).execute()
            except Exception as erro:      # comentários desligados, vídeo privado…
                print(f"    comentários de {ep['youtube_id']}: {str(erro)[:80]}")
                break
            itens = []
            for t in r.get("items", []):
                s = t["snippet"]["topLevelComment"]["snippet"]
                itens.append({"id": t["id"], "texto": s.get("textDisplay", ""), "autor": s.get("authorDisplayName", ""),
                              "curtidas": s.get("likeCount", 0), "publicado_em": s.get("publishedAt", "")})
            lidos += len(itens)
            novos += registrar(ep["youtube_id"], ep["id"], itens)
            token = r.get("nextPageToken")
            if not token:
                break
    if novos:
        eventos.publicar("publico.pedidos", f"{novos} pedido(s) novo(s) do público para você decidir",
                         dados={"lidos": lidos, "novos": novos})
    return {"videos": len(eps), "comentarios_lidos": lidos, "pedidos_novos": novos}


# --------------------------------------------------------------------------- #
# Leitura para o portal
# --------------------------------------------------------------------------- #

def _chave(ideia: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", _norm(ideia)) if w not in STOP and len(w) > 2}


def grupos(incluir_bloqueados: bool = False) -> dict[str, Any]:
    """Ideias parecidas juntas (peso = curtidas + pedidos) e a contagem de votos por episódio."""
    garantir()
    with banco.conectar() as con:
        ideias = banco.dics(con.execute(
            "SELECT * FROM pedido_publico WHERE tipo='ideia' AND status IN ('novo'" +
            (",'bloqueado'" if incluir_bloqueados else "") + ") ORDER BY curtidas DESC").fetchall())
        votos = banco.dics(con.execute(
            "SELECT p.episodio_id, e.titulo, p.palavra, COUNT(*) n, SUM(p.curtidas) curtidas FROM pedido_publico p "
            "LEFT JOIN episodio e ON e.id = p.episodio_id WHERE p.tipo='voto' AND p.status != 'bloqueado' "
            "GROUP BY p.episodio_id, p.palavra ORDER BY p.episodio_id, n DESC").fetchall())
        bloqueados = con.execute("SELECT COUNT(*) FROM pedido_publico WHERE status='bloqueado'").fetchone()[0]
    lista: list[dict[str, Any]] = []
    for it in ideias:
        k = _chave(it["ideia"])
        alvo = None
        for g in lista:
            inter = len(k & g["_chave"])
            if k and inter / max(1, min(len(k), len(g["_chave"]))) >= 0.6:
                alvo = g
                break
        if alvo is None:
            alvo = {"ideia": it["ideia"], "_chave": k, "pedidos": 0, "curtidas": 0, "comentarios": [],
                    "bloqueado": it["status"] == "bloqueado", "motivo": it["motivo"]}
            lista.append(alvo)
        alvo["pedidos"] += 1
        alvo["curtidas"] += it["curtidas"]
        alvo["comentarios"].append({k2: it[k2] for k2 in ("comentario_id", "autor", "texto", "curtidas", "video_id")})
    for g in lista:
        g.pop("_chave")
        g["peso"] = g["curtidas"] + 3 * g["pedidos"]
        g["ids"] = [c["comentario_id"] for c in g["comentarios"]]
        g["autor_principal"] = max(g["comentarios"], key=lambda c: c["curtidas"])["autor"]
    lista.sort(key=lambda g: -g["peso"])
    por_ep: dict[Any, dict[str, Any]] = {}
    for v in votos:
        e = por_ep.setdefault(v["episodio_id"], {"episodio_id": v["episodio_id"], "titulo": v["titulo"], "votos": []})
        e["votos"].append({"palavra": v["palavra"], "comentarios": v["n"], "curtidas": v["curtidas"] or 0})
    for e in por_ep.values():
        e["vencedora"] = e["votos"][0]["palavra"] if e["votos"] else ""
    return {"ideias": lista, "votos": list(por_ep.values()), "bloqueados": bloqueados}


def aprovar(ids: list[str], tema: str, pilar: str = "Escola") -> dict[str, Any]:
    """O Julio escolheu: o grupo vira episódio (entra na fila de roteiro) e os comentários ficam marcados."""
    from . import episodios
    garantir()
    if not ids:
        raise ErroEstudio(400, "SEM_COMENTARIOS", "Escolha ao menos um pedido.", "Mande os ids do grupo.")
    with banco.conectar() as con:
        linhas = banco.dics(con.execute(
            f"SELECT * FROM pedido_publico WHERE comentario_id IN ({','.join('?' * len(ids))})", ids).fetchall())
    if not linhas:
        raise ErroEstudio(404, "PEDIDO_NAO_EXISTE", "Esses pedidos não existem.", "Atualize a lista.")
    if any(l["status"] == "bloqueado" for l in linhas):
        raise ErroEstudio(409, "PEDIDO_BLOQUEADO", "Um dos pedidos foi bloqueado pelas regras do canal.",
                          "Escreva o tema com as suas palavras, sem marca, dinheiro ou link.")
    tema = " ".join((tema or linhas[0]["ideia"]).split())
    autor = max(linhas, key=lambda l: l["curtidas"])["autor"]
    ep, avisos = episodios.criar(tema, pilar, origem=f"publico:{autor}"[:120])
    with banco.conectar() as con:
        con.execute(f"UPDATE pedido_publico SET status='aprovado', episodio_gerado=? WHERE comentario_id IN "
                    f"({','.join('?' * len(ids))})", (ep["id"], *ids))
    agradecimento = f"Esse episódio foi ideia de {autor}! 🎉 Qual \"e se\" vem depois? Comenta aqui 👇"
    return {"episodio": ep, "avisos": avisos, "comentario_fixado_sugerido": agradecimento, "autor": autor}


def descartar(ids: list[str]) -> int:
    garantir()
    if not ids:
        return 0
    with banco.conectar() as con:
        cur = con.execute(f"UPDATE pedido_publico SET status='descartado' WHERE comentario_id IN "
                          f"({','.join('?' * len(ids))}) AND status IN ('novo','bloqueado')", ids)
        return cur.rowcount


def vincular_videos(yt=None) -> list[dict[str, Any]]:
    """Liga sozinho os vídeos do canal aos episódios sem youtube_id, pelo título.

    Para quando o Julio sobe pelo Studio: o título do vídeo bate com o titulo_feed,
    um dos titulos_teste ou o título do episódio."""
    from . import direcao, metricas_youtube
    yt = yt or metricas_youtube.servico_canal()
    canal = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    uploads = canal["contentDetails"]["relatedPlaylists"]["uploads"]
    videos: list[tuple[str, str]] = []
    token = None
    for _ in range(4):
        kw = dict(part="snippet", playlistId=uploads, maxResults=50)
        if token:
            kw["pageToken"] = token
        r = yt.playlistItems().list(**kw).execute()
        videos += [(i["snippet"]["resourceId"]["videoId"], i["snippet"]["title"]) for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    with banco.conectar() as con:
        eps = banco.dics(con.execute("SELECT id, titulo FROM episodio WHERE youtube_id = ''").fetchall())
        usados = {r[0] for r in con.execute("SELECT youtube_id FROM episodio WHERE youtube_id != ''").fetchall()}
    ligados = []
    for ep in eps:
        roteiro = direcao.ler_roteiro(ep["id"]) or {}
        nomes = {_norm(t).strip() for t in [ep["titulo"], roteiro.get("titulo", ""), roteiro.get("titulo_feed", ""),
                                            *(roteiro.get("titulos_teste") or [])] if t}
        for vid, titulo in videos:
            if vid in usados or _norm(titulo).strip() not in nomes:
                continue
            with banco.conectar() as con:
                con.execute("UPDATE episodio SET youtube_id=? WHERE id=?", (vid, ep["id"]))
            usados.add(vid)
            ligados.append({"episodio_id": ep["id"], "video_id": vid, "titulo": titulo})
            break
    return ligados


def resumo_json() -> str:
    return json.dumps(grupos(), ensure_ascii=False)
