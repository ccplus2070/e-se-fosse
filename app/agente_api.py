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


# --------------------------------------------------------------------------- #
# Diagnóstico com cache (60 s) — o resumo nunca espera o teste dos provedores
# --------------------------------------------------------------------------- #

import asyncio as _asyncio  # noqa: E402
import time as _time  # noqa: E402

_cache_diag: dict[str, Any] = {"em": 0.0, "dados": None, "atualizando": False}

COMO_RESOLVER = {
    "comfyui": "Abra o ComfyUI (ou o container comfyui) e instale o FLUX.2 [klein] 4B.",
    "gemini": "O Julio guarda a chave do Gemini em Ajustes › Chaves.",
    "edge": "Confira a internet do estúdio: o Edge TTS é online.",
    "voicestudio": "Abra o VoiceStudio ou troque a voz para Edge TTS (só o Julio).",
    "elevenlabs": "Só com plano pago e chave guardada pelo Julio.",
    "oauth": "Salve a credencial OAuth como dados/youtube-client.json (Julio).",
}


async def _rodar_diagnostico() -> dict[str, Any]:
    from .servicos import diagnostico
    _cache_diag["atualizando"] = True
    try:
        dados = await diagnostico.tudo()
        anterior = _cache_diag["dados"]
        _cache_diag.update(em=_time.time(), dados=dados)
        if anterior is not None and _geral(anterior) != _geral(dados):
            eventos.publicar("diagnostico.mudou", f"Saúde do estúdio: {_geral(dados)}",
                             "aviso" if _geral(dados) != "ok" else "bom",
                             dados={"antes": _geral(anterior), "agora": _geral(dados)})
        return dados
    finally:
        _cache_diag["atualizando"] = False


def _geral(diag: dict[str, Any]) -> str:
    escolhidos = [i for g in diag.get("grupos", {}).values() for i in g.get("itens", [])
                  if g.get("escolhido") and i.get("id") == g.get("escolhido")]
    if any(i["estado"] == "falta" for i in escolhidos):
        return "falha"
    if any(i["estado"] != "ok" for g in diag.get("grupos", {}).values() for i in g.get("itens", [])):
        return "atencao"
    return "ok"


async def diagnostico_em_cache(fresco: bool = False) -> dict[str, Any] | None:
    """fresco=True espera o teste; senão devolve o guardado e atualiza por trás."""
    velho = _time.time() - _cache_diag["em"] > 60
    if fresco or (_cache_diag["dados"] is None and not _cache_diag["atualizando"] and fresco):
        return await _rodar_diagnostico()
    if (velho or _cache_diag["dados"] is None) and not _cache_diag["atualizando"]:
        _asyncio.create_task(_rodar_diagnostico())
    return _cache_diag["dados"]


class Diagnostico(Resposta):
    geral: str
    grupos: dict[str, Any] = {}
    atualizando: bool = False
    testado_ha_s: int | None = None


@rota.get("/diagnostico", response_model=Diagnostico, operation_id="agente_diagnostico",
          responses=ERROS, summary="Provedores testados (cache de 60 s)")
async def diagnostico(fresco: bool = Query(False, description="true = testa agora")) -> dict[str, Any]:
    """Cada item tem `id`, `estado` (ok|aviso|falta|bloqueado), `detalhe` e
    `como_resolver`. Chave nunca aparece: só se existe."""
    dados = await diagnostico_em_cache(fresco)
    if dados is None:
        return {"ok": True, "geral": "desconhecido", "grupos": {}, "atualizando": True}
    grupos = {}
    for nome, g in dados.get("grupos", {}).items():
        itens = []
        for i in g.get("itens", []):
            estado = "bloqueado" if "licença" in str(i.get("detalhe", "")).lower() and \
                i.get("estado") != "ok" else i.get("estado")
            itens.append({**{k: v for k, v in i.items() if k != "gasto"}, "estado": estado,
                          "como_resolver": COMO_RESOLVER.get(i.get("id", ""), "")})
        grupos[nome] = {**g, "itens": itens}
    return {"ok": True, "geral": _geral(dados), "grupos": grupos,
            "atualizando": bool(_cache_diag["atualizando"]),
            "testado_ha_s": int(_time.time() - _cache_diag["em"])}


# --------------------------------------------------------------------------- #
# Trabalhos
# --------------------------------------------------------------------------- #

class Trabalhos(Resposta):
    trabalhos: list[dict[str, Any]]
    ativos: int


class TrabalhoDetalhe(Resposta):
    trabalho: dict[str, Any]
    registro: list[dict[str, Any]] = []


def _registro_do(tid: int, linhas: int) -> list[dict[str, Any]]:
    from .servicos import registro
    return [l for l in registro.desde(0, 3000)["linhas"] if l["origem"] == f"#{tid}"][-linhas:]


def _tarefa_como_trabalho(t: dict[str, Any]) -> dict[str, Any]:
    return {"id": t["chave"], "tipo": "tarefa", "titulo": t.get("rotulo", t["chave"]),
            "estado": t["estado"], "episodio_id": t.get("episodio_id"),
            "criado_em": t.get("inicio"), "terminou_em": t.get("fim"), "erro": t.get("erro", ""),
            "progresso": 1.0 if t["estado"] == "pronto" else 0.0, "etapas": [], "parametros": {}}


@rota.get("/trabalhos", response_model=Trabalhos, operation_id="agente_trabalhos",
          responses=ERROS, summary="Trabalhos pesados (e tarefas leves com tipo=tarefa)")
def listar_trabalhos(estado: str = Query("", description="rodando|na_fila|falhou|pronto|cancelado|interrompido"),
                     tipo: str = Query("", description="producao|desenhista|tarefa"),
                     limite: int = Query(20, ge=1, le=200)) -> dict[str, Any]:
    from .servicos import tarefas
    from .servicos.fila import fila
    itens = [] if tipo == "tarefa" else fila.listar(200)
    if tipo in ("", "tarefa"):
        itens += [_tarefa_como_trabalho(t) for t in tarefas.todas()]
    if tipo and tipo != "tarefa":
        itens = [t for t in itens if t.get("tipo") == tipo]
    if estado:
        itens = [t for t in itens if t["estado"] == estado]
    return {"ok": True, "trabalhos": itens[:limite], "ativos": len(fila.ativos())}


@rota.get("/trabalhos/{tid}", response_model=TrabalhoDetalhe, operation_id="agente_trabalho",
          responses=ERROS, summary="Estado de um trabalho, com o fim do registro")
def ver_trabalho(tid: int, linhas: int = Query(50, ge=1, le=500)) -> dict[str, Any]:
    from .servicos.fila import fila
    t = fila.ver(tid)
    if t is None:
        raise ErroEstudio(404, "TRABALHO_NAO_EXISTE", f"Trabalho {tid} não existe.",
                          "Liste com GET /api/agente/trabalhos.")
    return {"ok": True, "trabalho": t.como_dict(), "registro": _registro_do(tid, linhas)}


@rota.post("/trabalhos/{tid}/cancelar", response_model=Resposta, operation_id="agente_cancelar",
           responses=ERROS, summary="Cancelar um trabalho na fila ou rodando")
def cancelar(tid: int) -> dict[str, Any]:
    from .servicos.fila import fila
    t = fila.ver(tid)
    if t is None:
        raise ErroEstudio(404, "TRABALHO_NAO_EXISTE", f"Trabalho {tid} não existe.",
                          "Liste com GET /api/agente/trabalhos.")
    if t.estado not in ("na_fila", "rodando"):
        raise ErroEstudio(409, "JA_TERMINOU", f"O trabalho {tid} já está '{t.estado}'.",
                          "Nada a cancelar.")
    return {"ok": True, "cancelado": fila.cancelar(tid)}


@rota.post("/trabalhos/{tid}/repetir", status_code=202, response_model=Resposta,
           operation_id="agente_repetir", responses=ERROS,
           summary="Repetir com os mesmos parâmetros (falhou, cancelado, interrompido)")
async def repetir(tid: int, idempotency_key: str | None = Header(None)):
    from .servicos import trabalhos

    async def fazer():
        novo = trabalhos.repetir(tid)
        return 202, {"ok": True, "trabalho": novo.como_dict(), "repete": tid}
    return await idempotente(idempotency_key, f"repetir:{tid}", {"tid": tid}, fazer)


# --------------------------------------------------------------------------- #
# Resumo: "como está o estúdio?" numa chamada
# --------------------------------------------------------------------------- #

class Resumo(Resposta):
    agora: str
    servidor: dict[str, Any]
    saude: dict[str, Any]
    fila: dict[str, Any]
    agenda_7_dias: dict[str, Any]
    pipeline: dict[str, Any]
    gasto_hoje: dict[str, Any]
    disco: dict[str, Any]
    alertas: list[dict[str, Any]]
    ultimo_evento: int


def _uma_vez_por_dia(chave: str) -> bool:
    """True só na primeira vez do dia (para eventos de alerta não repetirem)."""
    from datetime import date
    nome = f"alerta:{chave}:{date.today().isoformat()}"
    with banco.conectar() as con:
        if con.execute("SELECT 1 FROM meta WHERE chave = ?", (nome,)).fetchone():
            return False
        con.execute("INSERT INTO meta (chave, valor) VALUES (?, '1')", (nome,))
    return True


@rota.get("/resumo", response_model=Resumo, operation_id="agente_resumo", responses=ERROS,
          summary="Saúde, fila, próximos 7 dias, gasto e alertas")
async def resumo(fresco: bool = Query(False)) -> dict[str, Any]:
    import os
    import shutil

    from .servicos import agenda, gastos, imagem_ia, registro, trava
    from .servicos.fila import fila

    cfg = config.carregar()
    diag = await diagnostico_em_cache(fresco)
    alertas: list[dict[str, Any]] = []

    # ------------------------------------------------------------ saúde
    itens = []
    if diag:
        for g in diag.get("grupos", {}).values():
            for i in g.get("itens", []):
                if (g.get("escolhido") and i.get("id") == g.get("escolhido")) or \
                        i.get("id") in ("gemini", "oauth"):
                    itens.append({"id": i.get("id"), "estado": i.get("estado"),
                                  "detalhe": i.get("detalhe", "")})
                    if g.get("escolhido") and i.get("id") == g.get("escolhido") and \
                            i.get("estado") == "falta":
                        alertas.append({"codigo": "PROVEDOR_FORA", "nivel": "erro",
                                        "texto": f"{g.get('titulo')}: {i.get('nome')} fora do ar.",
                                        "acao": COMO_RESOLVER.get(i.get("id", ""), "")})
                    if "licença" in str(i.get("detalhe", "")).lower() and i.get("estado") != "ok":
                        alertas.append({"codigo": "LICENCA_BLOQUEADA", "nivel": "erro",
                                        "texto": str(i.get("detalhe"))[:200], "regra": 19})
    saude = {"geral": _geral(diag) if diag else "desconhecido", "itens": itens,
             "atualizando": bool(_cache_diag["atualizando"])}

    # ------------------------------------------------------------ fila
    rodando = next((t for t in fila.ativos() if t["estado"] == "rodando"), None)
    dono = trava.quem_esta_usando()
    fila_r = {"rodando": ({k: rodando[k] for k in ("id", "titulo", "etapa_atual", "progresso",
                                                    "episodio_id", "tipo")} if rodando else None),
              "esperando": sum(1 for t in fila.ativos() if t["estado"] == "na_fila"),
              "trava": dono if dono and int(dono.get("pid") or 0) != os.getpid() else None}

    # ------------------------------------------------------------ agenda
    a7 = agenda.fila_7_dias(7)
    agenda_r = {k: a7[k] for k in ("minimo_dias", "dias_cobertos", "buracos", "regra10", "proximos")}
    if a7["regra10"] == "violada":
        alertas.append({"codigo": "FILA_CURTA", "nivel": "aviso",
                        "texto": f"Só {a7['dias_cobertos']} de 7 dias agendados (regra 10).",
                        "acao": f"produzir {len(a7['buracos'])} Short(s)", "regra": 10})
        if _uma_vez_por_dia("agenda.buraco"):
            eventos.publicar("agenda.buraco", f"Buracos na fila de 7 dias: {', '.join(a7['buracos'])}",
                             "aviso", dados={"buracos": a7["buracos"]})

    # ------------------------------------------------------------ pipeline
    with banco.conectar() as con:
        eps = banco.dics(con.execute("SELECT id, status, youtube_id FROM episodio").fetchall())
        revisados = {r["episodio_id"] for r in con.execute(
            "SELECT episodio_id FROM episodio_roteiro").fetchall()}
        aguardando = con.execute("SELECT COUNT(*) n FROM pedido_publicacao "
                                 "WHERE estado = 'aguardando_aprovacao'").fetchone()["n"]
    pipeline = {"rascunho": sum(1 for e in eps if e["status"] == "rascunho" and e["id"] not in revisados),
                "roteiro_ok": sum(1 for e in eps if e["status"] == "rascunho" and e["id"] in revisados),
                "pronto": sum(1 for e in eps if e["status"] == "pronto"),
                "aguardando_aprovacao": aguardando,
                "publicado": sum(1 for e in eps if e["youtube_id"] or e["status"] == "publicado")}
    if aguardando:
        alertas.append({"codigo": "APROVACAO_PENDENTE", "nivel": "info",
                        "texto": f"{aguardando} pedido(s) de publicação esperando o Julio aprovar."})

    # ------------------------------------------------------------ gasto
    g = imagem_ia.gasto_total()
    teto = gastos.teto_do_dia()
    gasto_r = {"usd": g.get("hoje_usd", 0.0), "teto_usd": teto, "imagens_pagas": g["hoje"],
               "limite_imagens": int(cfg["imagem"].get("limite_diario_gemini") or 0)}
    if teto > 0 and gasto_r["usd"] >= teto:
        alertas.append({"codigo": "TETO_ATINGIDO", "nivel": "erro", "regra": 19,
                        "texto": f"Teto de gasto do dia atingido: US$ {gasto_r['usd']:.2f} de US$ {teto:.2f}."})
        if _uma_vez_por_dia("gasto.teto_atingido"):
            eventos.publicar("gasto.teto_atingido", alertas[-1]["texto"], "erro", dados=gasto_r)
    elif teto > 0 and gasto_r["usd"] >= 0.8 * teto:
        alertas.append({"codigo": "TETO_80", "nivel": "aviso",
                        "texto": f"Gasto do dia em {100 * gasto_r['usd'] / teto:.0f}% do teto."})
        if _uma_vez_por_dia("gasto.teto_80"):
            eventos.publicar("gasto.teto_80", alertas[-1]["texto"], "aviso", dados=gasto_r)

    # ------------------------------------------------------------ falhas, disco, config
    from datetime import datetime, timedelta, timezone
    limite_falha = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
    for t in fila.listar(50):
        if t["estado"] == "falhou" and (t.get("terminou_em") or "") >= limite_falha:
            alertas.append({"codigo": "TRABALHO_FALHOU", "nivel": "erro", "trabalho_id": t["id"],
                            "texto": f"“{t['titulo']}” falhou: {t.get('erro', '')[:120]}",
                            "acao": f"repetir {t['id']}"})
    livre = round(shutil.disk_usage(config.DADOS).free / 2**30, 1)
    if livre < 15:
        alertas.append({"codigo": "DISCO_POUCO", "nivel": "aviso", "texto": f"Só {livre} GB livres."})
    if cfg["voz"].get("provedor") != "edge" or cfg["imagem"].get("provedor") != "comfyui":
        alertas.append({"codigo": "CONFIG_DIVERGENTE", "nivel": "info",
                        "texto": "Ajustes diferentes das decisões do Julio (voz Edge, desenho ComfyUI)."})

    return {"ok": True, "agora": eventos.agora_iso(),
            "servidor": {"modo": "notebook" if os.environ.get("ESTUDIO_DENTRO_DOCKER") == "1" else "local",
                         "versao": f"{VERSAO_APP}+{_git_curto()}".rstrip("+"),
                         "no_ar_desde": registro.INICIO.astimezone().isoformat(timespec="seconds"),
                         "boot_id": eventos.BOOT_ID},
            "saude": saude, "fila": fila_r, "agenda_7_dias": agenda_r, "pipeline": pipeline,
            "gasto_hoje": gasto_r, "disco": {"livre_gb": livre}, "alertas": alertas,
            "ultimo_evento": eventos.ultimo()}


# --------------------------------------------------------------------------- #
# Episódios e roteiro
# --------------------------------------------------------------------------- #

class NovoEpisodioAgente(BaseModel):
    tema: str
    pilar: str = "Escola"
    elenco: list[str] = []
    origem: str = ""
    escrever_roteiro: bool = False


class RoteiroEnviado(BaseModel):
    roteiro: dict[str, Any]
    modo: str = "conferir_e_salvar"      # ou "so_conferir"


class SoConferir(BaseModel):
    roteiro: dict[str, Any]


class EpisodioCriado(Resposta):
    episodio: dict[str, Any]
    avisos: list[str] = []
    tarefa_roteiro: dict[str, Any] | None = None


class Conformidade(Resposta):
    fase: str
    reprovadas: list[Any]
    manuais: list[Any]
    avisos: list[Any] = []
    regras: list[dict[str, Any]]


def _tarefa_roteiro(eid: int) -> dict[str, Any]:
    from .servicos import episodios, tarefas
    return tarefas.rodar(f"roteiro-{eid}", f"Roteiro do episódio {eid}",
                         lambda: episodios.escrever_roteiro(eid), episodio_id=eid)


@rota.post("/episodios", status_code=201, response_model=EpisodioCriado,
           operation_id="agente_criar_episodio", responses=ERROS,
           summary="Criar episódio a partir de um tema")
async def criar_episodio(e: NovoEpisodioAgente, idempotency_key: str | None = Header(None)):
    """Marca registrada vira o clichê (regra 2, com aviso). Pedido de compra ou
    dinheiro recusa com 422 REGRA_3. Elenco e pilar são conferidos."""
    from .servicos import episodios

    async def fazer():
        ep, avisos = episodios.criar(e.tema, e.pilar, e.elenco, e.origem, rigoroso=True)
        tarefa = _tarefa_roteiro(ep["id"]) if e.escrever_roteiro else None
        return 201, {"ok": True, "avisos": avisos, "tarefa_roteiro": tarefa,
                     "episodio": {k: ep[k] for k in ("id", "tema", "titulo", "pilar", "status", "elenco")}}
    return await idempotente(idempotency_key, "criar_episodio", e.model_dump(), fazer)


class ListaEpisodios(Resposta):
    episodios: list[dict[str, Any]]


@rota.get("/episodios", response_model=ListaEpisodios, operation_id="agente_episodios",
          responses=ERROS, summary="Lista de episódios")
def listar_episodios(status: str = Query("", description="rascunho|pronto|publicado")) -> dict[str, Any]:
    from .main import listar_episodios as listar
    from .servicos import agenda
    itens = []
    for ep in listar():
        if status and ep.get("status") != status:
            continue
        itens.append({k: ep.get(k) for k in ("id", "titulo", "tema", "pilar", "status", "elenco",
                                              "youtube_id", "alterado_em")}
                     | {"publicar_em": agenda.com_fuso(ep.get("publicar_em"))})
    return {"ok": True, "episodios": itens}


@rota.get("/episodios/{eid}", response_model=Resposta, operation_id="agente_episodio",
          responses=ERROS, summary="Detalhe do episódio (roteiro, arquivos, publicação)")
def ver_episodio(eid: int) -> dict[str, Any]:
    from .painel_api import detalhe_episodio
    from .servicos import agenda, episodios
    episodios.ler(eid)
    d = detalhe_episodio(eid)
    d["publicar_em"] = agenda.com_fuso(d.get("publicar_em"))
    return {"ok": True, "episodio": d}


@rota.post("/episodios/{eid}/roteiro/escrever", status_code=202, response_model=Resposta,
           operation_id="agente_escrever_roteiro", responses=ERROS,
           summary="A IA escreve o roteiro (tarefa leve)")
async def escrever_roteiro(eid: int, idempotency_key: str | None = Header(None)):
    """Devolve 202 e a chave da tarefa. Ao terminar, sai o evento
    episodio.roteiro_escrito com o resumo da conformidade."""
    from .servicos import episodios
    episodios.ler(eid)

    async def fazer():
        return 202, {"ok": True, "tarefa": _tarefa_roteiro(eid)}
    return await idempotente(idempotency_key, f"escrever_roteiro:{eid}", {"eid": eid}, fazer)


@rota.put("/episodios/{eid}/roteiro", response_model=Resposta, operation_id="agente_enviar_roteiro",
          responses=ERROS, summary="Enviar um roteiro pronto (confere antes de salvar)")
def enviar_roteiro(eid: int, corpo: RoteiroEnviado, pedido: Request) -> dict[str, Any]:
    """Reprovado na conformidade = 422 e nada é salvo. A IA não reescreve:
    o agente corrige e reenvia. Salvar reabre o checkpoint do roteiro."""
    import copy

    from .servicos import conformidade, episodios, roteirista
    episodios.ler(eid)
    if corpo.modo not in ("conferir_e_salvar", "so_conferir"):
        raise ErroEstudio(400, "MODO_INVALIDO", f"Modo '{corpo.modo}' não existe.",
                          "Use conferir_e_salvar ou so_conferir.")
    parecer = conformidade.conferir_roteiro(corpo.roteiro)
    normalizado = copy.deepcopy(corpo.roteiro)
    rel = roteirista.conferir(normalizado, set(episodios.elenco_valido()))
    if not parecer["ok"]:
        raise ErroEstudio(422, "CONFORMIDADE_REPROVADA",
                          f"{len(parecer['reprovadas'])} regra(s) reprovada(s): "
                          f"{', '.join(str(r) for r in parecer['reprovadas'])}.",
                          "Veja detalhes.conformidade.regras[*].correcao, corrija e reenvie.",
                          detalhes={"conformidade": parecer})
    if rel.get("erros"):
        raise ErroEstudio(422, "ROTEIRO_INVALIDO", "; ".join(rel["erros"]),
                          "Confira o formato na seção 5 do docs/PROMPT-AGENTES.md.",
                          detalhes={"erros": rel["erros"]})
    salvo = corpo.modo == "conferir_e_salvar"
    if salvo:
        episodios.salvar_roteiro(eid, normalizado, papel(pedido))
    return {"ok": True, "salvo": salvo, "conformidade": parecer,
            "avisos_normalizacao": rel.get("avisos", []), "roteiro_normalizado": normalizado}


@rota.post("/conformidade", response_model=Conformidade, operation_id="agente_conformidade",
           responses=ERROS, summary="Conferir um roteiro regra por regra (não grava nada)")
def conferir(corpo: SoConferir) -> dict[str, Any]:
    from .servicos import conformidade
    return conformidade.conferir_roteiro(corpo.roteiro)


@rota.get("/episodios/{eid}/conformidade", response_model=Conformidade,
          operation_id="agente_conformidade_episodio", responses=ERROS,
          summary="Conferir o que está salvo (roteiro ou pacote)")
def conformidade_do_episodio(eid: int, fase: str = Query("roteiro", description="roteiro|pacote")):
    """Grava parecer-conformidade.json na pasta do episódio."""
    from .servicos import conformidade, trabalhos
    roteiro, pasta = trabalhos.roteiro_e_pasta(eid)
    if fase == "roteiro":
        parecer = conformidade.conferir_roteiro(roteiro)
    elif fase == "pacote" and hasattr(conformidade, "conferir_pacote"):
        parecer = conformidade.conferir_pacote(eid)
    else:
        raise ErroEstudio(400, "FASE_INVALIDA", f"Fase '{fase}' não existe.", "Use roteiro ou pacote.")
    conformidade.gravar_parecer(pasta if pasta.exists() else config.EPISODIOS / str(eid), parecer)
    if not parecer["ok"]:
        eventos.publicar("conformidade.reprovada", f"Episódio {eid} ({fase}): regras {parecer['reprovadas']}.",
                         "aviso", episodio_id=eid, dados={"fase": fase, "reprovadas": parecer["reprovadas"]})
    return parecer
