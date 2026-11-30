"""API do agente (Grok Bot): /api/agente/*.

Reaproveita os serviços (fila, tarefas, registro, galeria, radar, direcao,
desenhista, gastos, publicar) e as funções de painel_api/main, sem copiar
código. As rotas antigas continuam para a tela.

Regras desta API (ver docs/GROKBOT.md):
- resposta sempre JSON: sucesso {"ok": true, ...}; erro no envelope de
  app/erros.py, com codigo, mensagem e como_resolver em português;
- POST que começa trabalho aceita Idempotency-Key (24 h);
- o agente nunca apaga, nunca vê chave e não aprova o que é "só Julio".
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from . import banco, config
from .erros import ErroEstudio
from .servicos import eventos

VERSAO_APP = "3.1.0"
VERSAO_API_AGENTE = "1"

rota = APIRouter(prefix="/api/agente", tags=["agente"])


# --------------------------------------------------------------------------- #
# Modelos de resposta (o OpenAPI do agente sai daqui)
# --------------------------------------------------------------------------- #

class Resposta(BaseModel):
    """Sucesso: ok=true e os campos de cada rota."""
    model_config = ConfigDict(extra="allow")
    ok: bool = True


class Erro(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool = False
    detail: str
    erro: dict[str, Any]


ERROS = {s: {"model": Erro} for s in (400, 401, 403, 404, 409, 422, 423, 429, 503)}


class Versao(Resposta):
    app: str
    git: str
    api_agente: str
    esquema_banco: int
    openapi_sha256: str


class Eventos(Resposta):
    boot_id: str
    ultimo: int
    mais: bool
    reiniciado: bool
    eventos: list[dict[str, Any]]


# --------------------------------------------------------------------------- #
# Idempotência: a mesma chave + mesma rota em 24 h devolve a mesma resposta
# --------------------------------------------------------------------------- #

def _hash_corpo(corpo: Any) -> str:
    return hashlib.sha256(json.dumps(corpo, sort_keys=True, ensure_ascii=False,
                                     default=str).encode("utf-8")).hexdigest()


async def idempotente(chave: str | None, rota_nome: str, corpo: Any,
                      fazer: Callable[[], Awaitable[tuple[int, dict[str, Any]]]]) -> JSONResponse:
    """Roda fazer() uma vez por (Idempotency-Key, rota). Sem chave, sempre roda."""
    if not chave:
        status, dados = await fazer()
        return JSONResponse(dados, status_code=status)
    chave = chave.strip()[:80]
    h = _hash_corpo(corpo)
    limite = (datetime.now().astimezone() - timedelta(hours=24)).isoformat(timespec="seconds")
    with banco.conectar() as con:
        con.execute("DELETE FROM idempotencia WHERE criado_em < ?", (limite,))
        guardado = con.execute("SELECT * FROM idempotencia WHERE chave = ? AND rota = ?",
                               (chave, rota_nome)).fetchone()
    if guardado:
        if guardado["corpo_hash"] != h:
            raise ErroEstudio(409, "IDEMPOTENCIA_CONFLITO",
                              "Esta Idempotency-Key já foi usada nesta rota com outro pedido.",
                              "Use uma chave nova para um pedido diferente.")
        return JSONResponse(json.loads(guardado["resposta"]), status_code=guardado["status"],
                            headers={"Idempotent-Replay": "true"})
    status, dados = await fazer()
    if status < 500:
        with banco.conectar() as con:
            con.execute("INSERT OR REPLACE INTO idempotencia VALUES (?,?,?,?,?,?)",
                        (chave, rota_nome, h, status, json.dumps(dados, ensure_ascii=False,
                                                                 default=str),
                         eventos.agora_iso()))
    return JSONResponse(dados, status_code=status)


def papel(pedido: Request) -> str:
    return getattr(pedido.state, "papel", "agente")


# --------------------------------------------------------------------------- #
# Versão
# --------------------------------------------------------------------------- #

def _git_curto() -> str:
    import os
    if os.environ.get("ESTUDIO_GIT"):
        return os.environ["ESTUDIO_GIT"][:12]
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=config.RAIZ,
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


_cache_openapi: dict[str, str] = {}


def openapi_agente(app) -> dict[str, Any]:
    """Só a parte do agente do OpenAPI (tag "agente") e os esquemas usados."""
    completo = app.openapi()
    caminhos = {c: ops for c, ops in completo.get("paths", {}).items()
                if c.startswith("/api/agente")}
    esquemas = completo.get("components", {}).get("schemas", {})
    texto = json.dumps(caminhos)
    usados = {n: s for n, s in esquemas.items() if f"#/components/schemas/{n}" in texto}
    # esquemas citados por outros esquemas
    mudou = True
    while mudou:
        mudou = False
        texto = json.dumps(usados)
        for n, s in esquemas.items():
            if n not in usados and f"#/components/schemas/{n}" in texto:
                usados[n] = s
                mudou = True
    return {"openapi": completo.get("openapi", "3.1.0"),
            "info": {"title": "Estúdio E Se Fosse — API do agente", "version": VERSAO_API_AGENTE,
                     "description": "API para o Grok Bot administrar o estúdio. Ver docs/GROKBOT.md."},
            "paths": dict(sorted(caminhos.items())),
            "components": {"schemas": dict(sorted(usados.items())),
                           "securitySchemes": completo.get("components", {}).get("securitySchemes", {})}}


@rota.get("/versao", response_model=Versao, operation_id="agente_versao", responses=ERROS,
          summary="Versão do código, do banco e da API do agente")
def versao(pedido: Request) -> dict[str, Any]:
    """O Grok Bot confere `api_agente` antes de usar a API."""
    if "sha" not in _cache_openapi:
        texto = json.dumps(openapi_agente(pedido.app), sort_keys=True, ensure_ascii=False)
        _cache_openapi["sha"] = hashlib.sha256(texto.encode("utf-8")).hexdigest()
    return {"ok": True, "app": VERSAO_APP, "git": _git_curto(), "api_agente": VERSAO_API_AGENTE,
            "esquema_banco": banco.esquema(), "openapi_sha256": _cache_openapi["sha"]}


# --------------------------------------------------------------------------- #
# Eventos
# --------------------------------------------------------------------------- #

@rota.get("/eventos", response_model=Eventos, operation_id="agente_eventos", responses=ERROS,
          summary="O que mudou desde o último evento visto")
def ver_eventos(desde: int = Query(0, ge=0), limite: int = Query(200, ge=1, le=1000),
                tipos: str = Query("", description="ex.: trabalho.*,publicacao.*")) -> dict[str, Any]:
    """Guarde `ultimo` e mande de volta em `desde`. `reiniciado=true` = o banco
    foi trocado e a lista voltou do começo."""
    return eventos.desde(desde, limite, tipos)
