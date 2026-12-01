"""TikTok: envia o Short do episódio para a caixa de entrada da conta como RASCUNHO.

Caminho oficial (Content Posting API, escopo video.upload): o vídeo chega no app
do TikTok como rascunho; o Julio abre, cola a legenda que o estúdio sugere e
publica. Antes da auditoria do app no TikTok, publicar direto não é permitido,
e o rascunho já deixa a decisão final com uma pessoa (regra do canal).

Login (OAuth v2): o painel abre a página de autorização do TikTok; o TikTok volta
para o site público (taesefosse-site/retorno.html), que repassa o código para
GET /api/tiktok/retorno aqui no PC. O token fica com as outras chaves, fora do
projeto (config.guardar_segredo), e é renovado sozinho.

Chaves (Ajustes ou portal): tiktok_client_key e tiktok_client_secret.
"""
from __future__ import annotations

import json
import secrets
import time
import urllib.parse
from pathlib import Path
from typing import Any

import httpx

from .. import config
from ..erros import ErroEstudio

AUTORIZAR = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN = "https://open.tiktokapis.com/v2/oauth/token/"
API = "https://open.tiktokapis.com/v2"
RETORNO = "https://ccplus2070.github.io/taesefosse-site/retorno.html"
ESCOPOS = "user.info.basic,video.upload,user.info.stats,video.list"
_estados: dict[str, float] = {}       # state do OAuth -> quando foi criado (10 min)


def _chaves() -> tuple[str, str]:
    chave, segredo = config.segredo("tiktok_client_key"), config.segredo("tiktok_client_secret")
    if not chave or not segredo:
        raise ErroEstudio(409, "TIKTOK_SEM_CHAVES", "Faltam o Client Key e o Client Secret do TikTok.",
                          "Cole os dois no portal (Análises › TikTok) ou em Ajustes › Chaves.")
    return chave, segredo


def _token() -> dict[str, Any] | None:
    bruto = config.segredo("tiktok_token")
    try:
        return json.loads(bruto) if bruto else None
    except ValueError:
        return None


def _guardar_token(dados: dict[str, Any]) -> None:
    dados = {**dados, "obtido_em": int(time.time())}
    if not config.guardar_segredo("tiktok_token", json.dumps(dados)):
        raise ErroEstudio(500, "TIKTOK_TOKEN", "Não consegui guardar o login do TikTok.", "Veja as permissões da pasta de chaves.")


def estado() -> dict[str, Any]:
    tok = _token()
    tem_chaves = bool(config.segredo("tiktok_client_key") and config.segredo("tiktok_client_secret"))
    return {"chaves": tem_chaves, "conectado": bool(tok and tok.get("refresh_token")),
            "escopos": (tok or {}).get("scope", ""), "conta": (tok or {}).get("conta", "")}


def link_de_login() -> str:
    chave, _ = _chaves()
    agora = time.time()
    for s, t in list(_estados.items()):
        if agora - t > 600:
            _estados.pop(s, None)
    estado_ = secrets.token_urlsafe(24)
    _estados[estado_] = agora
    q = {"client_key": chave, "scope": ESCOPOS, "response_type": "code", "redirect_uri": RETORNO,
         "state": estado_}
    return AUTORIZAR + "?" + urllib.parse.urlencode(q)


def receber_codigo(code: str, state: str, cliente: httpx.Client | None = None) -> dict[str, Any]:
    if not state or _estados.pop(state, None) is None:
        raise ErroEstudio(400, "TIKTOK_ESTADO", "Esse retorno do TikTok não foi pedido por este painel (ou expirou).",
                          "Clique de novo em Conectar TikTok no portal.")
    chave, segredo = _chaves()
    c = cliente or httpx.Client(timeout=30)
    r = c.post(TOKEN, data={"client_key": chave, "client_secret": segredo, "code": code,
                            "grant_type": "authorization_code", "redirect_uri": RETORNO},
               headers={"Content-Type": "application/x-www-form-urlencoded"})
    dados = r.json()
    if r.status_code != 200 or "access_token" not in dados:
        raise ErroEstudio(502, "TIKTOK_LOGIN", f"O TikTok recusou o login: {dados.get('error_description') or dados}",
                          "Confira o Redirect URI no app do TikTok e tente de novo.")
    try:
        info = c.get(f"{API}/user/info/", params={"fields": "display_name"},
                     headers={"Authorization": f"Bearer {dados['access_token']}"}).json()
        dados["conta"] = info.get("data", {}).get("user", {}).get("display_name", "")
    except Exception:
        dados["conta"] = ""
    _guardar_token(dados)
    return estado()


def _acesso(cliente: httpx.Client) -> str:
    tok = _token()
    if not tok or not tok.get("refresh_token"):
        raise ErroEstudio(409, "TIKTOK_DESCONECTADO", "O TikTok ainda não está conectado.",
                          "Clique em Conectar TikTok no portal (Análises).")
    validade = int(tok.get("obtido_em", 0)) + int(tok.get("expires_in", 0)) - 300
    if time.time() < validade:
        return tok["access_token"]
    chave, segredo = _chaves()
    r = cliente.post(TOKEN, data={"client_key": chave, "client_secret": segredo, "grant_type": "refresh_token",
                                  "refresh_token": tok["refresh_token"]},
                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    novo = r.json()
    if r.status_code != 200 or "access_token" not in novo:
        raise ErroEstudio(409, "TIKTOK_DESCONECTADO", "O login do TikTok expirou.", "Conecte de novo no portal.")
    _guardar_token({**novo, "conta": tok.get("conta", "")})
    return novo["access_token"]


def legenda(eid: int) -> str:
    """Legenda para colar no app: título, pergunta do fim e hashtags (no TikTok elas ajudam)."""
    from . import publicacao
    meta = {}
    alvo = publicacao._pasta(eid) / "saida" / "publicacao.json"
    if alvo.exists():
        meta = json.loads(alvo.read_text("utf-8"))
    partes = [meta.get("titulo") or "", meta.get("comentario_fixado") or ""]
    tags = [h if h.startswith("#") else f"#{h}" for h in (meta.get("hashtags") or [])]
    tags += ["#animação", "#humor", "#esefosse"]
    vistos, finais = set(), []
    for t in tags:
        if t.lower() not in vistos:
            vistos.add(t.lower())
            finais.append(t)
    return "\n".join(p for p in partes if p) + "\n\n" + " ".join(finais[:6])


def enviar_rascunho(eid: int, cliente: httpx.Client | None = None) -> dict[str, Any]:
    """Manda o short.mp4 do episódio para a caixa de entrada do TikTok (rascunho)."""
    from . import publicacao
    video: Path = publicacao._video(eid, "short", "tiktok")
    tamanho = video.stat().st_size
    if tamanho > 64 * 1024 * 1024:
        raise ErroEstudio(413, "TIKTOK_VIDEO_GRANDE", "O vídeo passa de 64 MB.", "Renderize de novo o Short.")
    c = cliente or httpx.Client(timeout=120)
    acesso = _acesso(c)
    ini = c.post(f"{API}/post/publish/inbox/video/init/",
                 headers={"Authorization": f"Bearer {acesso}", "Content-Type": "application/json; charset=UTF-8"},
                 json={"source_info": {"source": "FILE_UPLOAD", "video_size": tamanho,
                                       "chunk_size": tamanho, "total_chunk_count": 1}})
    corpo = ini.json()
    erro = corpo.get("error", {})
    if ini.status_code != 200 or (erro.get("code") not in (None, "ok")):
        raise ErroEstudio(502, "TIKTOK_ENVIO", f"O TikTok recusou o envio: {erro.get('message') or corpo}",
                          "Confira se a conta está nos usuários de teste do Sandbox e se o escopo video.upload está ativo.")
    dados = corpo["data"]
    up = c.put(dados["upload_url"], content=video.read_bytes(),
               headers={"Content-Type": "video/mp4", "Content-Length": str(tamanho),
                        "Content-Range": f"bytes 0-{tamanho - 1}/{tamanho}"})
    if up.status_code not in (200, 201):
        raise ErroEstudio(502, "TIKTOK_ENVIO", f"O envio do arquivo falhou ({up.status_code}).", "Tente de novo.")
    from . import eventos
    eventos.publicar("tiktok.rascunho", f"Episódio {eid} enviado ao TikTok como rascunho", episodio_id=eid,
                     dados={"publish_id": dados.get("publish_id")})
    return {"publish_id": dados.get("publish_id"), "legenda": legenda(eid),
            "proximo_passo": "Abra o TikTok › caixa de entrada (notificação), edite, cole a legenda e publique."}


CAMPOS_VIDEO = "id,title,video_description,create_time,duration,view_count,like_count,comment_count,share_count,share_url"


def estatisticas(cliente: httpx.Client | None = None, maximo: int = 60) -> dict[str, Any]:
    """Números do perfil e de cada vídeo público (escopos user.info.stats e video.list).

    O texto dos comentários não vem: a API do TikTok só entrega a contagem."""
    tok = _token() or {}
    escopos = set((tok.get("scope") or "").split(","))
    faltam = [e for e in ("user.info.stats", "video.list") if e not in escopos]
    if faltam:
        raise ErroEstudio(409, "TIKTOK_SEM_ESCOPO", "O login do TikTok não tem permissão de ler as estatísticas.",
                          "Clique em Conectar TikTok de novo (agora ele pede também " + ", ".join(faltam) + ").")
    c = cliente or httpx.Client(timeout=30)
    acesso = _acesso(c)
    cab = {"Authorization": f"Bearer {acesso}"}
    perfil = c.get(f"{API}/user/info/", headers=cab, params={
        "fields": "display_name,follower_count,following_count,likes_count,video_count"}).json()
    usuario = perfil.get("data", {}).get("user", {})
    videos: list[dict[str, Any]] = []
    cursor = None
    while len(videos) < maximo:
        corpo: dict[str, Any] = {"max_count": 20}
        if cursor:
            corpo["cursor"] = cursor
        r = c.post(f"{API}/video/list/", headers={**cab, "Content-Type": "application/json"},
                   params={"fields": CAMPOS_VIDEO}, json=corpo).json()
        dados = r.get("data", {})
        videos += dados.get("videos", []) or []
        if not dados.get("has_more"):
            break
        cursor = dados.get("cursor")
    for v in videos:
        vistas = v.get("view_count") or 0
        v["engajamento_pct"] = round(100 * ((v.get("like_count") or 0) + (v.get("comment_count") or 0)
                                            + (v.get("share_count") or 0)) / vistas, 1) if vistas else None
    views = sorted((v.get("view_count") or 0) for v in videos)
    normal = views[len(views) // 2] if views else 0
    for v in videos:
        v["multiplicador"] = round((v.get("view_count") or 0) / normal, 2) if normal else None
    return {"perfil": usuario, "videos": videos, "normal_views": normal}
