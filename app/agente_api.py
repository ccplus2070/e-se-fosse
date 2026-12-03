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

def _git_dos_arquivos(pasta) -> str:
    """Commit atual lendo .git direto (o container não tem o programa git; o compose monta .git)."""
    git = pasta / ".git"
    try:
        head = (git / "HEAD").read_text("utf-8").strip()
        if not head.startswith("ref:"):
            return head[:7]
        ref = head.split(":", 1)[1].strip()
        arq = git / ref
        if arq.exists():
            return arq.read_text("utf-8").strip()[:7]
        for linha in (git / "packed-refs").read_text("utf-8").splitlines():
            if linha.endswith(" " + ref):
                return linha.split()[0][:7]
    except OSError:
        pass
    return ""


def _git_curto() -> str:
    import os
    if os.environ.get("ESTUDIO_GIT"):
        return os.environ["ESTUDIO_GIT"][:12]
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=config.RAIZ,
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return _git_dos_arquivos(config.RAIZ)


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


class PedidoSalaAgente(BaseModel):
    pilar: str = "Escola"
    quantas: int = 6


@rota.get("/sala", response_model=Resposta, operation_id="agente_sala", responses=ERROS,
          summary="Sala de roteiristas: a última rodada de ideias engraçadas, ranqueadas")
def ver_sala_agente() -> dict[str, Any]:
    from .servicos import sala_roteiristas
    s = sala_roteiristas.ler_atual() or {}
    return {"ok": True, "ao_vivo": s.get("ao_vivo", False), "pilar": s.get("pilar"),
            "ideias": [{k: i.get(k) for k in ("id", "titulo", "premissa", "gancho", "virada", "final", "elenco",
                                               "nota", "titulos_alternativos")} for i in s.get("ideias") or []]}


@rota.post("/sala", status_code=202, response_model=Resposta, operation_id="agente_sala_chamar",
           responses=ERROS, summary="Abrir a Sala de roteiristas (brainstorm + votação das IAs)")
async def chamar_sala_agente(p: PedidoSalaAgente, idempotency_key: str | None = Header(None)):
    from .servicos import producao, sala_roteiristas, tarefas

    async def fazer():
        async def rodar():
            return await sala_roteiristas.rodar(p.pilar, max(2, min(p.quantas, 12)), producao._elenco(),
                                               producao._anteriores())
        return 202, {"ok": True, "tarefa": tarefas.rodar("sala-roteiristas", "Sala de roteiristas", rodar)}
    return await idempotente(idempotency_key, "sala_chamar", p.model_dump(), fazer)


class PedidoAtelieAgente(BaseModel):
    personagem: str
    tipo: str                    # angulo | boca | sequencia | refazer
    alvo: str                    # ex.: "perfil", "feliz-C", "angulo-perfil-D", "cair", "panico-A"
    nota: str = ""               # o que corrigir (vira o pedido de desenho)


@rota.get("/atelie", response_model=Resposta, operation_id="agente_atelie", responses=ERROS,
          summary="Ateliê do elenco: o que falta em cada personagem, fila e propostas")
def ver_atelie_agente() -> dict[str, Any]:
    from .servicos import atelie
    r = atelie.resumo()
    faltas = {p["nome"]: {"completo": i["completo"], "faltas": [f["rotulo"] for f in i["faltas"]][:20]}
              for p in atelie.elenco_do_banco().values() if (i := atelie.inventario(p))["tem_frente"]}
    return {"ok": True, "elenco": faltas, "fila": r["fila"], "parado": r["parado"],
            "propostas": [{k: p[k] for k in ("id", "personagem", "tipo", "alvo", "nota", "estado")} for p in r["propostas"]]}


@rota.post("/atelie/pedidos", status_code=201, response_model=Resposta, operation_id="agente_atelie_pedir",
           responses=ERROS, summary="Pedir uma melhoria ao Ateliê (o Julio aprova no painel)")
async def pedir_atelie_agente(p: PedidoAtelieAgente, idempotency_key: str | None = Header(None)):
    from .servicos import atelie

    async def fazer():
        if p.personagem not in atelie.elenco_do_banco():
            raise ErroEstudio(404, "PERSONAGEM_NAO_EXISTE", f"'{p.personagem}' não está no elenco.", "Use GET /atelie.")
        try:
            t = atelie.pedir(p.personagem, p.tipo, p.alvo, origem="agente", nota=p.nota)
        except ValueError as erro:
            raise ErroEstudio(400, "PEDIDO_INVALIDO", str(erro), "tipo: angulo|boca|sequencia|refazer") from None
        return 201, {"ok": True, "pedido": t}
    return await idempotente(idempotency_key, "atelie_pedir", p.model_dump(), fazer)


@rota.get("/pc/demanda", operation_id="agente_pc_demanda", include_in_schema=False)
def pc_demanda() -> dict:
    """Para o porteiro do PC: há trabalho pesado esperando ou rodando? (liga/desliga o Docker)"""
    from .servicos import pc_noturno
    pc_noturno.porteiro_chamou()
    return pc_noturno.demanda()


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
              "trava": dono if trava.de_outro_processo(dono) else None}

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
    estilo: str = "2d"          # 2d (clássico) ou 2-5d (câmera 3D, renderiza no PC)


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
        ep, avisos = episodios.criar(e.tema, e.pilar, e.elenco, e.origem, rigoroso=True, estilo=e.estilo)
        tarefa = _tarefa_roteiro(ep["id"]) if e.escrever_roteiro else None
        return 201, {"ok": True, "avisos": avisos, "tarefa_roteiro": tarefa,
                     "episodio": {k: ep[k] for k in ("id", "tema", "titulo", "pilar", "status", "elenco", "estilo")}}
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
                                              "youtube_id", "alterado_em", "nota_ia", "alteracao_ia")}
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
    rel = roteirista.conferir(normalizado, set(episodios.elenco_valido()),
                             episodios.figurantes_cadastrados())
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


# --------------------------------------------------------------------------- #
# Checkpoints, Desenhista, produzir, laudo e galeria
# --------------------------------------------------------------------------- #

class DecisaoAgente(BaseModel):
    nota: str = ""


class PedidoDesenhoAgente(BaseModel):
    rascunho: bool = True
    refazer: bool = False
    cenas: list[int] = []


class PedidoProducaoAgente(BaseModel):
    rascunho: bool = True
    longo: bool = False
    estilo: str | None = None   # 2d ou 2-5d; sem estilo, o do episódio


class Checkpoints(Resposta):
    checkpoints: list[dict[str, Any]]


@rota.get("/episodios/{eid}/checkpoints", response_model=Checkpoints,
          operation_id="agente_checkpoints", responses=ERROS,
          summary="Pontos de aprovação humana do episódio")
def ver_checkpoints(eid: int) -> dict[str, Any]:
    from .servicos import checkpoints, episodios
    episodios.ler(eid)
    return {"ok": True, "checkpoints": checkpoints.listar(eid)}


@rota.post("/episodios/{eid}/checkpoints/{etapa}/aprovar", response_model=Resposta,
           operation_id="agente_aprovar_checkpoint", responses=ERROS,
           summary="Aprovar uma etapa (previa e publicacao: só o Julio)")
def aprovar_checkpoint(eid: int, etapa: str, d: DecisaoAgente, pedido: Request) -> dict[str, Any]:
    """roteiro exige conformidade sem erro; arte exige laudo sem reprovação."""
    from .servicos import checkpoints, episodios
    episodios.ler(eid)
    return {"ok": True, **checkpoints.decidir(eid, etapa, True, papel(pedido), d.nota)}


@rota.post("/episodios/{eid}/checkpoints/{etapa}/reprovar", response_model=Resposta,
           operation_id="agente_reprovar_checkpoint", responses=ERROS,
           summary="Reprovar uma etapa com a nota do que refazer")
def reprovar_checkpoint(eid: int, etapa: str, d: DecisaoAgente, pedido: Request) -> dict[str, Any]:
    from .servicos import checkpoints, episodios
    episodios.ler(eid)
    return {"ok": True, **checkpoints.decidir(eid, etapa, False, papel(pedido), d.nota)}


@rota.post("/episodios/{eid}/desenhar", status_code=202, response_model=Resposta,
           operation_id="agente_desenhar", responses=ERROS,
           summary="Chamar o Desenhista (todas as cenas ou só algumas)")
async def desenhar(eid: int, p: PedidoDesenhoAgente, idempotency_key: str | None = Header(None)):
    """Gemini só se o ComfyUI falhar (com teto); erro de licença não cai no
    Gemini. Ao terminar, o checkpoint da arte reabre."""
    from .servicos import trabalhos

    async def fazer():
        t = trabalhos.pedir_desenhista(eid, p.rascunho, p.refazer, p.cenas)
        return 202, {"ok": True, "trabalho": t.como_dict()}
    return await idempotente(idempotency_key, f"desenhar:{eid}", p.model_dump(), fazer)


def _url_dados(caminho: str) -> str:
    from pathlib import Path
    try:
        rel = Path(caminho).resolve().relative_to(config.DADOS.resolve())
        return "/api/arquivo/" + rel.as_posix()
    except ValueError:
        return ""


def _resumo_laudo(laudo: dict[str, Any]) -> dict[str, Any]:
    itens = []
    pendencias = []
    for it in laudo.get("itens", []):
        ctx = it.get("contexto") or {}
        origem = it.get("origem") or {}
        modelo = origem.get("modelo", "")
        licenca = ""
        if modelo:
            from .servicos import comfyui
            licenca = comfyui.licenca_do_modelo(modelo)["licenca"]
        status = ("reaproveitada" if it.get("reaproveitada") else
                  "aprovada" if it.get("aprovada") else "reprovada")
        nome = str(it.get("destino", "")).replace("\\", "/").rsplit("/", 1)[-1]
        itens.append({"cena": ctx.get("cena"), "personagem": ctx.get("personagem"),
                      "arquivo": nome, "url": _url_dados(it.get("destino", "")), "status": status,
                      "tentativas": len(it.get("tentativas") or []),
                      "problemas": [p.get("texto") for p in it.get("problemas") or []],
                      "provedor": origem.get("provedor", ""), "modelo": modelo, "licenca": licenca})
        pendencias += [f"{nome}: {p}" for p in it.get("pendentes") or []]
    return {"total": laudo.get("total", len(itens)), "aprovadas": laudo.get("aprovadas", 0),
            "reprovadas": len(laudo.get("reprovadas") or []),
            "gasto_gemini_usd": laudo.get("gasto_gemini_usd", 0.0),
            "pendencias_manuais": pendencias, "itens": itens}


@rota.get("/episodios/{eid}/desenhos", response_model=Resposta, operation_id="agente_desenhos",
          responses=ERROS, summary="Laudo do Desenhista, com link de cada imagem")
def desenhos(eid: int) -> dict[str, Any]:
    from .servicos import checkpoints, episodios
    episodios.ler(eid)
    laudo = checkpoints.laudo_desenhista(eid)
    if not laudo:
        raise ErroEstudio(404, "SEM_LAUDO", "O Desenhista ainda não rodou neste episódio.",
                          "Use POST /api/agente/episodios/{id}/desenhar.")
    return {"ok": True, **_resumo_laudo(laudo)}


@rota.post("/episodios/{eid}/produzir", status_code=202, response_model=Resposta,
           operation_id="agente_produzir", responses=ERROS,
           summary="Produzir (sempre 1080p, qualidade final)")
async def produzir(eid: int, p: PedidoProducaoAgente, idempotency_key: str | None = Header(None)):
    """Final (rascunho=false): confere checkpoints (409) e regra 19 (422) antes
    de enfileirar. Já na fila: devolve o mesmo trabalho com ja_na_fila=true."""
    from .servicos import trabalhos

    async def fazer():
        await trabalhos.conferir_licencas(eid)      # sem rascunho: toda produção é a final (1080p)
        t, ja = trabalhos.pedir_producao(eid, False, p.longo, p.estilo)
        return 202, {"ok": True, "ja_na_fila": ja, "trabalho": t.como_dict()}
    return await idempotente(idempotency_key, f"produzir:{eid}", p.model_dump(), fazer)


@rota.get("/episodios/{eid}/laudo", response_model=Resposta, operation_id="agente_laudo",
          responses=ERROS, summary="Tudo para recomendar a aprovação, num laudo só")
def laudo(eid: int) -> dict[str, Any]:
    import json as _json

    from .painel_api import _arquivos_saida, _pasta_do_episodio
    from .servicos import checkpoints, conformidade, episodios, galeria, gastos
    ep = episodios.ler(eid)
    pasta = _pasta_do_episodio(eid)
    arquivos = _arquivos_saida(pasta)
    try:
        from .servicos import trabalhos
        roteiro, _ = trabalhos.roteiro_e_pasta(eid)
        conf_roteiro = conformidade.conferir_roteiro(roteiro)
    except ErroEstudio:
        conf_roteiro = None
    conf_pacote = conformidade.conferir_pacote(eid) if arquivos else None
    videos = {}
    for a in arquivos:
        if a["tipo"] == "video":
            alvo = pasta / "saida" / a["nome"]
            videos[a["nome"].replace(".mp4", "")] = {"duracao_s": a.get("duracao"), "mb": a["mb"],
                                                    "sha256": galeria.sha256(alvo), "url": a["url"]}
    pub = None
    if pasta and (pasta / "saida" / "publicacao.json").exists():
        pub = _json.loads((pasta / "saida" / "publicacao.json").read_text("utf-8"))
    vozes = []
    if pasta and (pasta / "audio").exists():
        for o in sorted((pasta / "audio").glob("*.origem.json")):
            try:
                vozes.append({"arquivo": o.name.replace(".origem.json", ""), **_json.loads(o.read_text("utf-8"))})
            except (OSError, ValueError):
                continue
    lau = checkpoints.laudo_desenhista(eid)
    cps = checkpoints.listar(eid)
    motivos = []
    if not videos.get("short"):
        motivos.append("falta o short.mp4")
    else:
        from .servicos import publicacao as _pub
        res = _pub.resolucao(pasta / "saida" / "short.mp4")
        if res:
            videos["short"]["resolucao"] = f"{res[0]}x{res[1]}"
            if min(res) < _pub.RESOLUCAO_MINIMA:
                motivos.append(f"short em {res[0]}x{res[1]} (rascunho): produza o final em 1080p")
    if conf_roteiro and not conf_roteiro["ok"]:
        motivos.append(f"roteiro reprovado nas regras {conf_roteiro['reprovadas']}")
    if conf_pacote and not conf_pacote["ok"]:
        motivos.append(f"pacote reprovado nas regras {conf_pacote['reprovadas']}")
    for c in cps:
        if c["etapa"] in ("roteiro", "arte") and c["estado"] != "aprovado":
            motivos.append(f"checkpoint {c['etapa']} {c['estado']}")
    return {"ok": True, "episodio": {k: ep.get(k) for k in ("id", "titulo", "pilar", "status")},
            "conformidade": {"roteiro": conf_roteiro, "pacote": conf_pacote},
            "desenhos": _resumo_laudo(lau) if lau else None, "videos": videos,
            "publicacao": pub, "capas": [a for a in arquivos if a["tipo"] in ("capa", "imagem")],
            "vozes": vozes, "gasto_usd": gastos.resumo()["por_episodio"].get(str(eid), 0.0),
            "checkpoints": cps, "pronto_para_pedir_publicacao": not motivos, "motivos": motivos}


ORDENS_GALERIA = ("recentes", "antigos", "titulo", "duracao")


def _dur_short(g: dict[str, Any]) -> float:
    return next((a.get("duracao_s") or 0 for a in g["arquivos"] if a["nome"] == "short.mp4"), 0) or 0


@rota.get("/galeria", response_model=Resposta, operation_id="agente_galeria", responses=ERROS,
          summary="Vídeos e capas com link, duração, data/hora e sha256")
def galeria_agente(arquivados: bool = Query(False),
                   ordem: str = Query("recentes", description="recentes|antigos|titulo|duracao (a mesma do painel)")
                   ) -> dict[str, Any]:
    """`produzido_em` (ISO, hora local) é a data do vídeo mais novo do episódio; cada arquivo tem
    `alterado_em`. `ordem` ordena como a Galeria do painel: recentes (padrão), antigos, título
    ou duração do Short (maior primeiro)."""
    from .servicos import galeria
    if ordem not in ORDENS_GALERIA:
        raise ErroEstudio(422, "ORDEM_INVALIDA", f"Ordem '{ordem}' não existe.",
                          f"Use uma destas: {', '.join(ORDENS_GALERIA)}.")
    pastas = []
    for g in galeria.listar():
        arqs = []
        for a in g["arquivos"]:
            alvo = config.EPISODIOS / g["pasta"] / "saida" / a["nome"]
            arqs.append({**{k: a.get(k) for k in ("nome", "rotulo", "tipo", "proporcao", "url", "mb", "alterado_em")},
                         "duracao_s": a.get("duracao"), "sha256": galeria.sha256(alvo)})
        pastas.append({**{k: g.get(k) for k in ("pasta", "titulo", "pilar", "cenas", "falas", "completo",
                                                 "produzido_em")},
                       "arquivos": arqs})
    if ordem == "recentes":
        pastas.sort(key=lambda g: g["produzido_em"] or "", reverse=True)
    elif ordem == "antigos":
        pastas.sort(key=lambda g: g["produzido_em"] or "9")
    elif ordem == "titulo":
        pastas.sort(key=lambda g: (g["titulo"] or "").casefold())
    else:
        pastas.sort(key=_dur_short, reverse=True)
    saida = {"ok": True, "ordem": ordem, "episodios": pastas, "resumo": galeria.resumo()}
    if arquivados:
        saida["arquivados"] = galeria.listar_arquivados()
    return saida


@rota.post("/galeria/{pasta}/arquivar", response_model=Resposta, operation_id="agente_arquivar",
           responses=ERROS, summary="Arquivar (reversível)")
def arquivar(pasta: str) -> dict[str, Any]:
    from .servicos import galeria
    try:
        r = galeria.arquivar(pasta)
    except (FileNotFoundError, ValueError) as erro:
        raise ErroEstudio(404, "PASTA_NAO_EXISTE", str(erro), "Liste com GET /api/agente/galeria.") from erro
    eventos.publicar("episodio.arquivado", f"Pasta {pasta} arquivada.", dados={"pasta": pasta})
    return {"ok": True, **(r or {})}


@rota.post("/galeria/{pasta}/restaurar", response_model=Resposta, operation_id="agente_restaurar",
           responses=ERROS, summary="Restaurar o que foi arquivado")
def restaurar(pasta: str) -> dict[str, Any]:
    from .servicos import galeria
    try:
        r = galeria.restaurar(pasta)
    except (FileNotFoundError, FileExistsError, ValueError) as erro:
        raise ErroEstudio(409, "NAO_DA_PARA_RESTAURAR", str(erro), "Confira o nome da pasta.") from erro
    return {"ok": True, **(r or {})}


# --------------------------------------------------------------------------- #
# Agenda (regra 10) e publicação (pedido → aprovação do Julio → envio)
# --------------------------------------------------------------------------- #

class AgendaPedido(BaseModel):
    publicar_em: str | None = None
    limpar: bool = False


class PedidoPublicacaoAgente(BaseModel):
    formato: str = "short"
    privacidade: str = "private"
    publicar_em: str | None = None


class AprovacaoAgente(BaseModel):
    video_sha256: str = ""
    nota: str = ""


@rota.get("/agenda", response_model=Resposta, operation_id="agente_agenda", responses=ERROS,
          summary="Fila de 7 dias, buracos, prontos sem data e sugestão")
def ver_agenda(dias: int = Query(7, ge=1, le=60)) -> dict[str, Any]:
    from datetime import datetime as _dt

    from .servicos import agenda
    f = agenda.fila_7_dias(dias)
    with banco.conectar() as con:
        sem_data = banco.dics(con.execute(
            "SELECT id, titulo, pilar FROM episodio WHERE publicar_em IS NULL AND status = 'pronto' "
            "ORDER BY alterado_em").fetchall())
    # sugestão: cada pronto sem data na próxima vaga livre, na ordem
    sugestao = []
    ocupadas: set[str] = set()
    depois = None
    for ep in sem_data:
        quando = agenda.proximo_horario(False, depois)
        while quando.isoformat(timespec="minutes") in ocupadas:
            quando = agenda.proximo_horario(False, quando)
        ocupadas.add(quando.isoformat(timespec="minutes"))
        depois = quando
        sugestao.append({"episodio_id": ep["id"], "publicar_em": agenda.com_fuso(quando.isoformat(timespec="minutes"))})
    return {"ok": True, "regra10": {"minimo_dias": f["minimo_dias"], "cobertos": f["dias_cobertos"],
                                     "status": f["regra10"]},
            "buracos": f["buracos"], "dias": f["dias"], "prontos_sem_data": sem_data,
            "sugestao": sugestao, "agora": _dt.now().astimezone().isoformat(timespec="seconds")}


@rota.put("/episodios/{eid}/agenda", response_model=Resposta, operation_id="agente_agendar",
          responses=ERROS, summary="Agendar (ou tirar da agenda)")
def agendar(eid: int, a: AgendaPedido) -> dict[str, Any]:
    """Recusa horário no passado (400) e vaga ocupada (409)."""
    from datetime import datetime as _dt

    from .servicos import agenda, episodios
    episodios.ler(eid)
    if a.limpar:
        with banco.conectar() as con:
            con.execute("UPDATE episodio SET publicar_em = NULL, alterado_em = ? WHERE id = ?",
                        (banco.agora(), eid))
        return {"ok": True, "publicar_em": None}
    if not a.publicar_em:
        raise ErroEstudio(400, "SEM_HORARIO", "Mande publicar_em ou limpar=true.",
                          "Ex.: {\"publicar_em\": \"2026-12-02T08:00-03:00\"}.")
    try:
        quando = agenda.sem_fuso(a.publicar_em)
    except ValueError as erro:
        raise ErroEstudio(400, "HORARIO_INVALIDO", f"Horário inválido: {a.publicar_em}.",
                          "Use ISO 8601, ex.: 2026-12-02T08:00-03:00.") from erro
    if _dt.fromisoformat(quando) <= _dt.now():
        raise ErroEstudio(400, "HORARIO_NO_PASSADO", f"{a.publicar_em} já passou.",
                          "Escolha um horário futuro (veja a sugestão em GET /api/agente/agenda).")
    with banco.conectar() as con:
        outro = con.execute("SELECT id, titulo FROM episodio WHERE publicar_em = ? AND id != ?",
                            (quando, eid)).fetchone()
        if outro:
            raise ErroEstudio(409, "VAGA_OCUPADA", f"Esse horário já é do episódio {outro['id']} "
                              f"({outro['titulo']}).", "Escolha outra vaga.")
        con.execute("UPDATE episodio SET publicar_em = ?, alterado_em = ? WHERE id = ?",
                    (quando, banco.agora(), eid))
    return {"ok": True, "publicar_em": agenda.com_fuso(quando)}


@rota.get("/episodios/{eid}/publicacao", response_model=Resposta, operation_id="agente_publicacao",
          responses=ERROS, summary="Pedidos de publicação e o que já subiu")
def ver_publicacao(eid: int) -> dict[str, Any]:
    from .servicos import episodios, publicacao
    episodios.ler(eid)
    return {"ok": True, **publicacao.listar(eid)}


@rota.post("/episodios/{eid}/publicacao/pedidos", status_code=201, response_model=Resposta,
           operation_id="agente_pedir_publicacao", responses=ERROS,
           summary="Pedir publicação (o Julio aprova no painel)")
def pedir_publicacao(eid: int, p: PedidoPublicacaoAgente, pedido: Request) -> dict[str, Any]:
    """Confere o pacote e as travas do upload sem abrir o OAuth. Sem auditoria
    do Google, público/não listado/agendado = 422."""
    from .servicos import episodios, publicacao
    episodios.ler(eid)
    return {"ok": True, "pedido": publicacao.pedir(eid, p.formato, p.privacidade, p.publicar_em,
                                                   papel(pedido))}


@rota.post("/episodios/{eid}/publicacao/pedidos/{pid}/aprovar", response_model=Resposta,
           operation_id="agente_aprovar_publicacao", responses=ERROS,
           summary="Aprovar um pedido (só o Julio, com X-Estudio-Aprovacao)")
def aprovar_publicacao(eid: int, pid: int, a: AprovacaoAgente, pedido: Request) -> dict[str, Any]:
    from .servicos import publicacao
    return {"ok": True, "pedido": publicacao.aprovar(eid, pid, a.video_sha256, papel(pedido))}


@rota.post("/episodios/{eid}/publicacao/pedidos/{pid}/enviar", status_code=202, response_model=Resposta,
           operation_id="agente_enviar_publicacao", responses=ERROS,
           summary="Enviar um pedido já aprovado pelo Julio")
async def enviar_publicacao(eid: int, pid: int, idempotency_key: str | None = Header(None)):
    from .servicos import publicacao

    async def fazer():
        return 202, {"ok": True, "tarefa": publicacao.enviar(eid, pid)}
    return await idempotente(idempotency_key, f"enviar:{eid}:{pid}", {"pid": pid}, fazer)


@rota.post("/episodios/{eid}/publicacao/pedidos/{pid}/cancelar", response_model=Resposta,
           operation_id="agente_cancelar_publicacao", responses=ERROS,
           summary="Cancelar um pedido antes do envio")
def cancelar_publicacao(eid: int, pid: int) -> dict[str, Any]:
    from .servicos import publicacao
    return {"ok": True, "pedido": publicacao.cancelar(eid, pid)}


# --------------------------------------------------------------------------- #
# Gastos, ajustes (lista branca), radar e métricas
# --------------------------------------------------------------------------- #

class Metricas(BaseModel):
    fonte: str = "manual"
    itens: list[dict[str, Any]]


class PedidoTemas(BaseModel):
    quantos: int = 5


@rota.get("/gastos", response_model=Resposta, operation_id="agente_gastos", responses=ERROS,
          summary="Gasto do dia, teto, por dia e por episódio")
def ver_gastos(dias: int = Query(7, ge=1, le=90)) -> dict[str, Any]:
    """Toda imagem paga passa pelo teto em US$ e pelo limite de imagens antes
    de gastar: o que bater primeiro bloqueia o dia."""
    from datetime import date, timedelta

    from .servicos import gastos, imagem_ia
    cfg = config.carregar()["imagem"]
    imagem_ia.gasto_total()       # migra o contador antigo, se ainda houver
    lanc = gastos.lancamentos()
    por_dia = []
    for i in range(dias - 1, -1, -1):
        d = (date.today() - timedelta(days=i)).isoformat()
        do_dia = [l for l in lanc if str(l.get("quando", "")).startswith(d)]
        por_dia.append({"data": d, "usd": round(sum(l["custo_usd"] for l in do_dia), 4),
                        "imagens": sum(int(l.get("quantidade", 1)) for l in do_dia)})
    r = gastos.resumo()
    limite = int(cfg.get("limite_diario_gemini") or 0)
    hoje_img = por_dia[-1]["imagens"]
    teto = r["teto_dia_usd"]
    return {"ok": True, **r, "por_dia": por_dia, "limite_imagens": limite, "imagens_hoje": hoje_img,
            "bloqueado_hoje": bool((teto > 0 and r["hoje_usd"] >= teto) or (limite and hoje_img >= limite))}


@rota.get("/ajustes", response_model=Resposta, operation_id="agente_ajustes", responses=ERROS,
          summary="Ler os ajustes (chaves só como true/false)")
def ver_ajustes() -> dict[str, Any]:
    from .servicos import ajustes_agente
    cfg = config.carregar()
    cfg["_segredos"] = {n: config.tem_segredo(n)
                        for n in ("gemini", "gemini_gratis", "deepseek", "elevenlabs", "anthropic", "voicestudio", "youtube")}
    return {"ok": True, "ajustes": cfg, "agente_pode_mudar": list(ajustes_agente.PERMITIDAS)}


@rota.patch("/ajustes", response_model=Resposta, operation_id="agente_ajustar", responses=ERROS,
            summary="Mudar ajustes da lista branca")
def ajustar(mudancas: dict[str, Any], pedido: Request) -> dict[str, Any]:
    """Chaves com ponto: {"canal.horario_short": "08:00", "desenhista.tentativas": 4}.
    Fora da lista = 403 AJUSTE_SO_JULIO; fora da faixa = 400."""
    from .servicos import ajustes_agente
    por = {"agente": "grokbot", "humano": "julio", "painel": "julio"}.get(papel(pedido), "agente")
    return {"ok": True, **ajustes_agente.aplicar(mudancas, por)}


@rota.get("/radar", response_model=Resposta, operation_id="agente_radar", responses=ERROS,
          summary="Ranking dos virais e idade da última coleta")
def ver_radar() -> dict[str, Any]:
    from datetime import date

    from .painel_api import ver_radar as radar_painel
    r = radar_painel()
    idade = (date.today() - date.fromisoformat(r["data"])).days if r.get("data") else None
    return {"ok": True, **r, "idade_dias": idade}


@rota.post("/radar/coletar", status_code=202, response_model=Resposta,
           operation_id="agente_radar_coletar", responses=ERROS, summary="Rodar o radar (tarefa leve)")
async def coletar_radar(idempotency_key: str | None = Header(None)):
    from .servicos import radar, tarefas

    def avisar(resultado):
        eventos.publicar("radar.coletado", f"Radar: {resultado.get('videos', 0)} vídeos de canais vigiados, "
                         f"{resultado.get('descobertos', 0)} descobertos.", dados={
                             k: resultado.get(k) for k in ("vigiados", "videos", "descobertos")})

    async def fazer():
        t = tarefas.rodar("radar", "Radar de virais", lambda: radar.coletar(), ao_terminar=avisar)
        return 202, {"ok": True, "tarefa": t}
    return await idempotente(idempotency_key, "radar_coletar", {}, fazer)


@rota.post("/radar/temas", response_model=Resposta, operation_id="agente_radar_temas",
           responses=ERROS, summary="Transformar os virais em temas nossos (já filtrados)")
async def temas_radar(p: PedidoTemas) -> dict[str, Any]:
    """Cada tema já passou pelo filtro de marca (regra 2) e de compra (regra 3)."""
    import re as _re

    from .servicos import conformidade, marcas, producao, radar
    ranking = {v.get("titulo"): v for v in radar.ultimo_ranking()}
    if not ranking:
        raise ErroEstudio(400, "SEM_RANKING", "Ainda não há ranking do radar.",
                          "Rode POST /api/agente/radar/coletar primeiro.")
    try:
        temas = await radar.temas_do_radar(producao._elenco(), max(1, min(p.quantos, 10)))
    except Exception as erro:
        raise ErroEstudio(502, "IA_NAO_RESPONDEU", f"A IA não respondeu: {str(erro)[:160]}",
                          "Tente de novo; se repetir, confira o provedor de roteiro.") from erro
    aprovados, descartados = [], []
    for t in temas:
        texto = f"{t.get('tema', '')} {t.get('formato', '')}"
        if marcas.achar(texto) or any(_re.search(pd, texto, _re.IGNORECASE) for pd, _ in conformidade.DINHEIRO):
            descartados.append({**t, "motivo": "marca ou pedido de compra"})
            continue
        fonte = ranking.get(t.get("origem")) or {}
        aprovados.append({**t, "fonte": {"video_id": fonte.get("video_id"), "canal": fonte.get("canal")},
                          "pontuacao": fonte.get("outlier")})
    return {"ok": True, "temas": aprovados, "descartados": descartados}


@rota.post("/metricas", response_model=Resposta, operation_id="agente_registrar_metricas",
           responses=ERROS, summary="Registrar métricas do YouTube (upsert por vídeo e dia)")
def registrar_metricas(m: Metricas) -> dict[str, Any]:
    from .servicos import metricas
    return {"ok": True, "gravados": metricas.registrar(m.itens, m.fonte)}


@rota.get("/metricas", response_model=Resposta, operation_id="agente_metricas", responses=ERROS,
          summary="Série, agregados por episódio e por pilar, top 5")
def ver_metricas(episodio_id: int | None = Query(None), desde: str = Query(""),
                 ate: str = Query("")) -> dict[str, Any]:
    from .servicos import metricas
    return {"ok": True, **metricas.consultar(episodio_id, desde, ate)}


# --------------------------------------------------------------------------- #
# Portal de análises (o que olhar 48 h depois de postar)
# --------------------------------------------------------------------------- #

class MetricasExtra(BaseModel):
    """Campos do Studio que a tabela de métricas não tinha. Porcentagem ou fração."""
    fonte: str = "manual"
    itens: list[dict[str, Any]]


class Curva(BaseModel):
    video_id: str
    pontos: list[Any]
    fonte: str = "manual"


class Experimento(BaseModel):
    variavel: str = ""
    hipotese: str = ""
    metrica_alvo: str = ""
    resultado_d2: str | None = None
    resultado_d7: str | None = None
    proximo_teste: str | None = None


@rota.get("/analises", response_model=Resposta, operation_id="agente_analises", responses=ERROS,
          summary="Portal de análises: normal do canal, outliers, prisão, diagnóstico de 48 h, degrau, temas")
def ver_analises() -> dict[str, Any]:
    from .servicos import analises
    return {"ok": True, **analises.painel()}


class PropostaDoAgente(BaseModel):
    """Proposta do Grok para os gerentes. Nasce pendente: só o Julio aprova, no painel."""
    papel: str = "estudio"
    tipo: str = "acao"
    titulo: str
    detalhe: str = ""
    motivo: str = ""
    prioridade: str = "media"
    fonte: str = ""
    tema: str = ""
    pilar: dict[str, Any] | None = None


@rota.get("/consultoria", response_model=Resposta, operation_id="agente_consultoria", responses=ERROS,
          summary="Gerentes do estúdio: relatórios, propostas pendentes e aprovadas (a fazer)")
def ver_consultoria() -> dict[str, Any]:
    from .servicos import consultoria
    return {"ok": True, **consultoria.painel()}


@rota.get("/consultoria/contexto", response_model=Resposta, operation_id="agente_consultoria_contexto",
          responses=ERROS, summary="Retrato do painel que os gerentes analisam (métricas, conferência, produção)")
def ver_contexto_consultoria() -> dict[str, Any]:
    from .servicos import consultoria
    return {"ok": True, "contexto": consultoria.contexto()}


@rota.post("/consultoria/propostas", response_model=Resposta, operation_id="agente_criar_proposta",
           responses=ERROS, summary="Criar uma proposta (pendente). Aprovar é só com o Julio, no painel")
def criar_proposta_agente(p: PropostaDoAgente) -> dict[str, Any]:
    from .servicos import consultoria
    return {"ok": True, "proposta": consultoria.criar_proposta(p.papel, "grok", p.model_dump())}


@rota.post("/consultoria/rodar", response_model=Resposta, operation_id="agente_rodar_consultoria",
           responses=ERROS, summary="Pedir uma análise dos gerentes (Gemini); no máximo 1 a cada 6 h")
async def rodar_consultoria_agente() -> dict[str, Any]:
    from datetime import datetime, timedelta
    from .servicos import consultoria
    ult = consultoria.ultima_rodada()
    if ult and datetime.fromisoformat(ult) > datetime.now() - timedelta(hours=6):
        raise ErroEstudio(429, "CONSULTORIA_RECENTE", "Os gerentes rodaram há menos de 6 h.",
                          "Leia o relatório atual em GET /api/agente/consultoria.")
    return {"ok": True, **await consultoria.rodar()}


class RelatorioDoAgente(BaseModel):
    """O Grok assumindo um papel de gerente: resumo + até 5 propostas (todas nascem pendentes)."""
    papel: str
    resumo: str
    propostas: list[dict[str, Any]] = []
    fontes: list[dict[str, str]] = []


@rota.get("/consultoria/papeis", response_model=Resposta, operation_id="agente_papeis_gerentes",
          responses=ERROS, summary="Papéis que o agente pode assumir (foco, tipos de proposta, regras do canal)")
def ver_papeis_gerentes() -> dict[str, Any]:
    from .servicos import consultoria
    return {"ok": True, "papeis": consultoria.PAPEIS, "tipos": list(consultoria.TIPOS),
            "prioridades": list(consultoria.PRIORIDADES), "regras_e_metas": consultoria._referencias(),
            "como_usar": ("1) GET /consultoria/contexto; 2) analise como o papel escolhido; "
                          "3) POST /consultoria/relatorios com resumo e até 5 propostas. "
                          "Nada muda sem o Julio aprovar no painel.")}


@rota.post("/consultoria/relatorios", response_model=Resposta, operation_id="agente_enviar_relatorio",
           responses=ERROS, summary="Entregar um relatório como Gerente de Qualidade ou de Estúdio (autor grok)")
def enviar_relatorio_agente(r: RelatorioDoAgente) -> dict[str, Any]:
    from .servicos import consultoria
    if r.papel not in consultoria.PAPEIS:
        raise ErroEstudio(400, "PAPEL_INVALIDO", f"Papel '{r.papel}' não existe.", "Use qualidade ou estudio.")
    if not r.resumo.strip():
        raise ErroEstudio(400, "RELATORIO_VAZIO", "O relatório veio sem resumo.", "Escreva 3 a 6 frases citando números.")
    return {"ok": True, **consultoria._gravar(r.papel, "grok", r.resumo, r.propostas, r.fontes)}


@rota.post("/consultoria/validar/{pid}", response_model=Resposta, operation_id="agente_validar_pilar",
           responses=ERROS, summary="Validar no YouTube uma proposta de pilar novo (demanda, abertura, curto)")
async def validar_pilar_agente(pid: int) -> dict[str, Any]:
    import asyncio
    from .servicos import consultoria
    return {"ok": True, **await asyncio.to_thread(consultoria.validar_proposta, pid)}


@rota.get("/radar/moldes", response_model=Resposta, operation_id="agente_moldes", responses=ERROS,
          summary="Moldes dos virais: estrutura do roteiro dos outliers do radar (gancho, degraus, virada)")
def ver_moldes() -> dict[str, Any]:
    from .servicos import moldes
    return {"ok": True, "moldes": moldes.listar(12), "faltam_quebrar": len(moldes.candidatos())}


@rota.post("/radar/moldes", status_code=202, response_model=Resposta, operation_id="agente_quebrar_moldes",
           responses=ERROS, summary="Quebrar o roteiro de até 3 outliers novos do radar (Gemini, centavos)")
async def quebrar_moldes_agente() -> dict[str, Any]:
    from .servicos import moldes, tarefas
    if not moldes.candidatos():
        raise ErroEstudio(400, "SEM_OUTLIER_NOVO", "Nenhum outlier novo para quebrar.",
                          "Rode POST /api/agente/radar/coletar antes.")
    return {"ok": True, "tarefa": tarefas.rodar("moldes", "Moldes dos virais", lambda: moldes.quebrar_varios())}


@rota.get("/pilares", response_model=Resposta, operation_id="agente_pilares", responses=ERROS,
          summary="Pilares disponíveis (fixos, sátiras e os novos aprovados)")
def ver_pilares() -> dict[str, Any]:
    from .servicos import pilares
    return {"ok": True, "todos": list(pilares.todos()), "extras": pilares.extras()}


@rota.get("/tiktok/estatisticas", response_model=Resposta, operation_id="agente_tiktok_estatisticas",
          responses=ERROS, summary="Números do TikTok (perfil e vídeos públicos); só leitura")
def ver_tiktok_estatisticas() -> dict[str, Any]:
    from .servicos import tiktok
    return {"ok": True, "estado": tiktok.estado(), **tiktok.estatisticas()}


@rota.get("/publico/pedidos", response_model=Resposta, operation_id="agente_pedidos_publico", responses=ERROS,
          summary="Pedidos do público: ideias 'e se' agrupadas e votos (só leitura; quem aprova é o Julio)")
def ver_pedidos_publico() -> dict[str, Any]:
    from .servicos import pedidos_publico
    return {"ok": True, **pedidos_publico.grupos()}


@rota.post("/publico/coletar", response_model=Resposta, operation_id="agente_coletar_pedidos", responses=ERROS,
           summary="Ler os comentários dos vídeos publicados e ligar vídeos do Studio aos episódios")
def coletar_pedidos_publico() -> dict[str, Any]:
    from .servicos import metricas_youtube, pedidos_publico
    try:
        ligados = pedidos_publico.vincular_videos()
        r = pedidos_publico.coletar()
    except metricas_youtube.SemAutorizacao as erro:
        raise ErroEstudio(409, "SEM_LEITURA_DO_CANAL", str(erro),
                          "O Julio precisa refazer o login do Analytics (metricas_youtube autorizar).")
    return {"ok": True, **r, "videos_ligados": ligados}


@rota.post("/analises/extra", response_model=Resposta, operation_id="agente_registrar_analises_extra",
           responses=ERROS, summary="Registrar continuaram assistindo, duração média, impressões, tráfego…")
def registrar_analises_extra(m: MetricasExtra) -> dict[str, Any]:
    from .servicos import analises
    return {"ok": True, "gravados": analises.registrar_extra(m.itens, m.fonte)}


@rota.post("/analises/curva", response_model=Resposta, operation_id="agente_registrar_curva",
           responses=ERROS, summary="Registrar a curva de retenção ([fração do vídeo, retenção])")
def registrar_curva(c: Curva) -> dict[str, Any]:
    from .servicos import analises
    return {"ok": True, "pontos": analises.registrar_curva(c.video_id, c.pontos, c.fonte)}


@rota.get("/analises/experimento/{eid}", response_model=Resposta, operation_id="agente_experimento",
          responses=ERROS, summary="Ficha do experimento de um episódio")
def ver_experimento(eid: int) -> dict[str, Any]:
    from .servicos import analises
    return {"ok": True, "experimento": analises.experimento(eid), "variaveis": list(analises.VARIAVEIS)}


@rota.post("/analises/experimento/{eid}", response_model=Resposta, operation_id="agente_gravar_experimento",
           responses=ERROS, summary="Gravar a ficha do experimento (UMA variável por vídeo)")
def gravar_experimento(eid: int, e: Experimento) -> dict[str, Any]:
    from .servicos import analises
    dados = {k: v for k, v in e.model_dump().items() if v is not None}
    return {"ok": True, "experimento": analises.gravar_experimento(eid, dados)}


@rota.get("/episodios/{eid}/conferencia", response_model=Resposta, operation_id="agente_conferencia",
          responses=ERROS, summary="Conferência automática do último render (ritmo, close, som, volume)")
def ver_conferencia(eid: int) -> dict[str, Any]:
    from .servicos import conferencia_video
    for pasta in sorted(config.EPISODIOS.glob(f"ep{eid:03d}-*")):
        laudo = conferencia_video.ler(pasta / "saida")
        if laudo:
            return {"ok": True, "conferencia": laudo}
    return {"ok": True, "conferencia": None}



# --------------------------------------------------------------------------- #
# Banco de imagens e desenho vetorial (leitura)
# --------------------------------------------------------------------------- #

@rota.get("/banco-imagens", response_model=Resposta, operation_id="agente_banco_imagens",
          responses=ERROS, summary="Tudo o que já foi desenhado: vetor ou imagem, origem e licença")
def banco_imagens(tipo: str = Query("", description="vetor|imagem"), categoria: str = Query(""),
                  personagem: str = Query(""), episodio: str = Query(""), busca: str = Query("")) -> dict[str, Any]:
    """Cada item: tipo (vetor|imagem), categoria, personagem, episódio,
    origem (código, vetorizado, ComfyUI, Gemini), licença e url."""
    from .servicos import banco_imagens as bi
    return {"ok": True, **bi.consultar(tipo, categoria, personagem, episodio, busca)}


@rota.get("/vetor", response_model=Resposta, operation_id="agente_vetor", responses=ERROS,
          summary="Personagens vetoriais, quais estão em uso e os movimentos disponíveis")
def vetor() -> dict[str, Any]:
    """`acao_visual` do roteiro e o diretor de cena escolhem o movimento; o
    nome passa por `apelidos` (mastigar → comer). Quem é vetor não gasta
    imagem: o Desenhista pula esse personagem."""
    from .servicos.vetor import efeitos, escolha, movimentos, objetos, personagens as vp, render
    tipos = escolha.tipos()
    return {"ok": True,
            # bibliotecas que o roteiro usa em cada fala: "objeto" (na mão) e "efeito" (animado)
            "objetos": objetos.prontos(), "efeitos": list(efeitos.EFEITOS),
            "personagens": [{"nome": n, "origem": (vp.spec(n) or {}).get("origem"),
                             "em_uso": tipos.get(n) == "vetor",
                             # "arte original": boneco com as peças da arte do canal (vetor/boneco_arte.py);
                             # "simplificado": o vetor da etapa 1
                             "desenho": "arte original" if render.boneco_da_arte(n) else "simplificado"}
                            for n in escolha.disponiveis()],
            "tipo_por_personagem": tipos,
            "movimentos": sorted(movimentos.catalogo(persistido=True)["movimentos"]), "apelidos": movimentos.APELIDOS}


@rota.get("/biblioteca", response_model=Resposta, operation_id="agente_biblioteca", responses=ERROS,
          summary="Tudo o que dá para reaproveitar: cenários, objetos, efeitos, expressões e movimentos")
def biblioteca() -> dict[str, Any]:
    """Consulte ANTES de escrever ou revisar um roteiro: usar o que já existe não gasta desenho.

    - cenarios: id → nome, descrição, origem (fabrica|historia), episódio que criou e as horas
      (dia/tarde/noite/roxo) que já têm imagem;
    - objetos: id → nome, descrição, tamanho, pronto (já desenhado e vetorizado);
    - efeitos: nome → duração, âncora no corpo, som;
    - expressoes: personagem → emoções com rosto desenhado (as outras usam a mais parecida);
    - movimentos: os do esqueleto (campo "movimento"/acao_visual).
    """
    from .servicos import banco_imagens as imagens, cenarios
    from .servicos.produtor import apelido
    from .servicos.vetor import arte, efeitos, escolha, movimento_arte, movimentos, objetos
    lista_cen = {}
    for id_, c in cenarios.listar().items():
        horas = sorted({h for h in ("dia", "tarde", "noite", "roxo")
                        if cenarios.imagem(id_, h, "h").exists()})
        lista_cen[id_] = {**{k: c.get(k) for k in ("nome", "descricao", "origem", "episodio")}, "horas": horas}
    prontos = set(objetos.prontos())
    lista_obj = {id_: {**{k: o.get(k) for k in ("nome", "descricao", "tamanho", "episodio")},
                       "pronto": id_ in prontos} for id_, o in objetos.catalogo().items()}
    tipos = escolha.tipos()
    exps = {}
    for nome in escolha.disponiveis():
        if tipos.get(nome) == "vetor":
            exps[nome] = sorted((arte.carregar(apelido(nome)) or {}).get("expressoes", {}))
    return {"ok": True, "cenarios": lista_cen, "objetos": lista_obj,
            "efeitos": {k: {c: v for c, v in e.items() if c != "desenho"} for k, e in efeitos.EFEITOS.items()},
            "sequencias_imagem": {nome: seq for nome in tipos
                                  if (seq := imagens.sequencias_personagem(nome))},
            "expressoes": exps, "movimentos": sorted(movimentos.catalogo(persistido=True)["movimentos"]),
            "variantes_arte_movimentos": movimento_arte.listar(),
            "limites_por_episodio": {"novos_personagens": 2, "novos_cenarios": cenarios.MAX_NOVOS,
                                     "novos_objetos": objetos.MAX_NOVOS, "efeitos_por_cena": 1}}


PECAS_ARTE = ("cabecas", "bracos", "roupa")


@rota.get("/vetor/arte", response_model=Resposta, operation_id="agente_vetor_arte", responses=ERROS,
          summary="Arte do canal vetorizada por partes: o que cada personagem já tem e o que falta")
def vetor_arte() -> dict[str, Any]:
    """Peças por personagem: cabeças (por expressão), braço + manga, roupa (sem as mangas) e pernas.
    Com todas, o boneco da arte original entra nos vídeos de quem está como vetor. `falta` diz o que
    rodar em POST /api/agente/vetor/arte/{slug}/vetorizar. Marcar axila (manga colada no corpo) e
    tirar cabeça ("Não usar") são só do Julio, no painel."""
    from .servicos.vetor import arte, boneco_arte
    saida = []
    for p in arte.personagens():
        falta = [n for n, tem in (("cabecas", p["cabecas"]), ("bracos", p["bracos"] == 2),
                                  ("roupa", p["roupa"])) if not tem]
        saida.append({**p, "falta": falta, "boneco_completo": boneco_arte.carregar(p["slug"]) is not None})
    return {"ok": True, "personagens": saida, "pecas": list(PECAS_ARTE),
            "camadas": "quadril → pernas → pescoço → roupa → braço + manga → cabeça"}


class PedidoVetorizarArte(BaseModel):
    pecas: list[str] | None = None      # vazio: tudo o que falta


@rota.post("/vetor/arte/{slug}/vetorizar", status_code=202, response_model=Resposta,
           operation_id="agente_vetorizar_arte", responses=ERROS,
           summary="Vetorizar a arte de um personagem (cabeças, braço + manga, roupa + pernas)")
async def vetorizar_arte(slug: str, p: PedidoVetorizarArte | None = None,
                         idempotency_key: str | None = Header(None)):
    """Tarefa leve (acompanhe em GET /api/agente/trabalhos?tipo=tarefa). Roda as peças na ordem
    cabeças → braços → roupa (a roupa já separa as pernas). Não apaga nada: cabeça tirada pelo
    Julio continua de fora. Se a manga encosta no corpo sem vão, a tarefa falha pedindo a axila
    marcada à mão: avise o Julio para marcar no painel (Vetorizar a arte › Marcar axilas)."""
    import asyncio

    from .servicos import tarefas
    from .servicos.vetor import arte
    pedidas = (p.pecas if p else None)
    ruins = [x for x in (pedidas or []) if x not in PECAS_ARTE]
    if ruins or pedidas == []:
        raise ErroEstudio(422, "PECA_INVALIDA", f"Peça inválida: {', '.join(ruins) or '(nenhuma)'}.",
                          f"Use uma ou mais destas: {', '.join(PECAS_ARTE)} (ou mande vazio: tudo o que falta).")
    atual = next((x for x in arte.personagens() if x["slug"] == slug), None)
    if atual is None:
        raise ErroEstudio(404, "PERSONAGEM_SEM_ARTE", f"'{slug}' não tem arte para vetorizar.",
                          "Liste com GET /api/agente/vetor/arte (use o slug, ex.: dona-sonia).")
    falta = [n for n, tem in (("cabecas", atual["cabecas"]), ("bracos", atual["bracos"] == 2),
                              ("roupa", atual["roupa"])) if not tem]
    pecas = pedidas or falta
    if not pecas:
        raise ErroEstudio(409, "PECA_JA_EXISTE", f"{slug} já tem todas as peças.",
                          "Nada a fazer. Refazer é do Julio, no painel (Banco de imagens › Vetorizar a arte).")
    ja = [n for n, tem in (("cabecas", atual["cabecas"]), ("bracos", atual["bracos"] == 2),
                           ("roupa", atual["roupa"])) if tem and n in pecas]
    if ja:      # o agente vetoriza o que é novo; refazer o que o Julio já conferiu é dele, no painel
        raise ErroEstudio(409, "PECA_JA_EXISTE", f"{slug} já tem: {', '.join(ja)}.",
                          "Peça só o que está em `falta` (GET /api/agente/vetor/arte). Refazer é do Julio, "
                          "no painel (Banco de imagens › Vetorizar a arte).")
    ordem = [x for x in PECAS_ARTE if x in pecas]
    funcoes = {"cabecas": arte.vetorizar_cabecas, "bracos": arte.vetorizar_bracos, "roupa": arte.vetorizar_roupa}

    def rodar_tudo() -> dict[str, Any]:
        feito: dict[str, Any] = {}
        for peca in ordem:
            man = funcoes[peca](slug)
            if peca == "cabecas":
                feito[peca] = {"cabecas": len(man["itens"]), "descartadas": sorted(man["descartados"])}
            elif peca == "bracos":
                feito[peca] = {l: {"sem_manga": d["sem_manga"], "marcada": d.get("marcada", False)}
                               for l, d in man["lados"].items()}
            else:
                feito[peca] = {"pernas": man.get("pernas", False)}
        return {"slug": slug, **feito}

    async def fazer_em_fundo():
        return await asyncio.to_thread(rodar_tudo)

    def avisar(r):
        eventos.publicar("arte.vetorizada", f"{slug}: arte vetorizada ({', '.join(ordem)}).", "bom", dados=r)

    async def fazer():
        t = tarefas.rodar(f"arte:{slug}", f"Vetorizar a arte de {slug}", fazer_em_fundo, ao_terminar=avisar)
        return 202, {"ok": True, "tarefa": t, "pecas": ordem}
    return await idempotente(idempotency_key, "vetorizar_arte", {"slug": slug, "pecas": ordem}, fazer)
