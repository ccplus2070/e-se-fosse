"""Consultoria do estúdio: Gerente de Qualidade e Gerente de Estúdio.

A cada `intervalo_horas` (padrão 48 h) o Gemini lê o retrato do painel — métricas
das redes, conferência dos vídeos, o que está sendo produzido, falhas, custos,
pedidos do público e pilares — junto com as regras do canal (docs/ANALISES.md e
a seção 2 do PROMPT-AGENTES.md) e, se ligado, pesquisa na internet (busca do
Google embutida no Gemini). Cada gerente devolve um resumo e até 5 propostas.

Nada acontece sozinho: toda proposta nasce "pendente" e só vale quando o Julio
aprova no painel. Aprovar:
  novo_pilar -> o pilar entra na lista (pilares.adicionar) e no roteirista
  tema       -> vira episódio (episodios.criar)
  acao/ajuste-> fica "aprovada" (a fazer) até o Julio marcar "feita"

O Grok (API do agente) lê o contexto e os relatórios, cria propostas próprias e
pode pedir uma análise; aprovar é só no painel.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .. import banco, config
from ..erros import ErroEstudio
from . import eventos

PAPEIS = {
    "qualidade": {
        "nome": "Gerente de Qualidade",
        "foco": ("a qualidade de cada vídeo: conferência automática (trocas de imagem a cada 10 s, close, "
                 "tela parada, buracos de som, volume, falas), retenção (continuaram assistindo, duração "
                 "média, o degrau da curva e o que estava na tela), falhas do roteirista e da produção, e se "
                 "os roteiros seguem as regras do canal"),
    },
    "estudio": {
        "nome": "Gerente de Estúdio",
        "foco": ("a estratégia do canal: cadência de postagem, desempenho por pilar e tema, outliers que "
                 "merecem variações, pedidos do público, custo de IA, comparação entre YouTube, TikTok e "
                 "Instagram, e PILARES NOVOS que valem testar (com nome curto e a orientação para o roteirista)"),
    },
}
TIPOS = ("acao", "ajuste", "tema", "novo_pilar")
PRIORIDADES = ("alta", "media", "baixa")
INTERVALO_PADRAO_H = 48

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS consultoria_relatorio (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    papel      TEXT NOT NULL,
    autor      TEXT NOT NULL,
    resumo     TEXT NOT NULL,
    fontes     TEXT NOT NULL DEFAULT '[]',
    criado_em  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consultoria_proposta (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    relatorio_id INTEGER,
    papel        TEXT NOT NULL,
    autor        TEXT NOT NULL,
    tipo         TEXT NOT NULL,
    titulo       TEXT NOT NULL,
    detalhe      TEXT NOT NULL DEFAULT '',
    motivo       TEXT NOT NULL DEFAULT '',
    prioridade   TEXT NOT NULL DEFAULT 'media',
    dados        TEXT NOT NULL DEFAULT '{}',
    status       TEXT NOT NULL DEFAULT 'pendente',
    nota         TEXT NOT NULL DEFAULT '',
    criado_em    TEXT NOT NULL,
    decidido_em  TEXT
);
"""
_prontos: set[str] = set()


def garantir() -> None:
    chave = str(config.BANCO)
    if chave not in _prontos:
        with banco.conectar() as con:
            con.executescript(_ESQUEMA)
        _prontos.add(chave)


def ajustes() -> dict[str, Any]:
    c = config.carregar().get("consultoria") or {}
    return {"ligada": c.get("ligada", True), "intervalo_horas": int(c.get("intervalo_horas") or INTERVALO_PADRAO_H),
            "busca_web": c.get("busca_web", True), "modelo": c.get("modelo") or ""}


# --------------------------------------------------------------------------- #
# Retrato do painel (o que os gerentes e o Grok leem)
# --------------------------------------------------------------------------- #

def _seguro(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as erro:
        return {"indisponivel": str(erro)[:160]}


def contexto() -> dict[str, Any]:
    from . import analises, conferencia_video, pedidos_publico, pilares
    painel = _seguro(analises.painel)
    if isinstance(painel, dict) and "videos" in painel:
        painel = {**painel, "videos": [{k: v for k, v in vid.items() if k not in ("experimento",)}
                                       for vid in painel["videos"][:20]]}
    with banco.conectar() as con:
        eps = banco.dics(con.execute(
            "SELECT id, titulo, pilar, status, youtube_id, publicar_em, alterado_em FROM episodio "
            "ORDER BY alterado_em DESC LIMIT 25").fetchall())
        falhas = banco.dics(con.execute(
            "SELECT em, tipo, texto FROM evento WHERE nivel IN ('erro','aviso') AND em >= ? ORDER BY em DESC LIMIT 25",
            ((datetime.now() - timedelta(days=3)).isoformat(timespec="seconds"),)).fetchall())
    conferencias = []
    for ep in eps[:8]:
        for pasta in sorted(config.EPISODIOS.glob(f"ep{ep['id']:03d}-*")):
            laudo = conferencia_video.ler(pasta / "saida")
            if laudo:
                conferencias.append({"episodio": ep["titulo"], "ritmo": laudo.get("ritmo"),
                                     "avisos": [i["nome"] + ": " + str(i["valor"]) for i in laudo.get("itens", [])
                                                if i.get("status") == "aviso"]})
                break
    tiktok = None
    try:
        from . import tiktok as tt
        if tt.estado().get("conectado"):
            d = tt.estatisticas()
            tiktok = {"perfil": d["perfil"], "normal_views": d["normal_views"],
                      "videos": [{k: v.get(k) for k in ("title", "view_count", "like_count", "comment_count",
                                                        "share_count", "multiplicador")} for v in d["videos"][:15]]}
    except Exception as erro:
        tiktok = {"indisponivel": str(erro)[:120]}
    from . import gastos
    gasto = _seguro(gastos.resumo)
    pedidos = _seguro(pedidos_publico.grupos)
    if isinstance(pedidos, dict) and "ideias" in pedidos:
        pedidos = {"ideias": [{k: g[k] for k in ("ideia", "pedidos", "curtidas")} for g in pedidos["ideias"][:8]],
                   "votos": pedidos.get("votos", [])[:5]}
    return {"gerado_em": datetime.now().isoformat(timespec="minutes"),
            "youtube": painel, "tiktok": tiktok, "episodios_recentes": eps, "conferencias": conferencias,
            "falhas_3_dias": falhas, "gastos_7_dias": gasto, "pedidos_do_publico": pedidos,
            "pilares": list(pilares.todos()),
            "propostas_recentes": [{k: p[k] for k in ("papel", "tipo", "titulo", "status")} for p in propostas(limite=20)]}


def _referencias() -> str:
    """Regras do canal e metas do estúdio que os gerentes devem respeitar (documentos do próprio projeto)."""
    raiz = Path(__file__).resolve().parents[2]
    partes = []
    analises_md = raiz / "docs" / "ANALISES.md"
    if analises_md.exists():
        partes.append(analises_md.read_text("utf-8")[:9000])
    regras = raiz / "docs" / "PROMPT-AGENTES.md"
    if regras.exists():
        txt = regras.read_text("utf-8")
        ini = txt.find("## 2.")
        if ini >= 0:
            fim = txt.find("\n## 3.", ini)
            partes.append(txt[ini:fim if fim > 0 else ini + 5000])
    return "\n\n".join(partes)


def montar_prompt(papel: str, ctx: dict[str, Any], busca_web: bool) -> str:
    p = PAPEIS[papel]
    web = ("Use a busca do Google para trazer 1 ou 2 práticas ATUAIS de Shorts/Reels/TikTok de animação que se "
           "apliquem aos números abaixo, e cite a fonte no campo \"fonte\" da proposta.\n" if busca_web else "")
    return (
        f"Você é o {p['nome']} do canal de desenho animado \"Tá, E Se Fosse!\" (Shorts de 40–55 s, público 10–16 "
        f"anos, YouTube, TikTok e Instagram). Seu foco: {p['foco']}.\n\n"
        "Regras que você NÃO pode propor mudar (são do canal): nada de 'feito para crianças', marca registrada, "
        "incentivo a compra, inscreva-se no meio; nada é publicado sem aprovação do Julio. Proponha só o que os "
        "números ou as regras abaixo justificam; se faltam dados (canal novo, sem vídeo público), diga isso e "
        "proponha o que destrava os dados.\n"
        f"{web}\n"
        "REGRAS E METAS DO ESTÚDIO:\n" + _referencias() + "\n\n"
        "RETRATO ATUAL DO PAINEL (JSON):\n" + json.dumps(ctx, ensure_ascii=False, default=str)[:30000] + "\n\n"
        "Responda SOMENTE com um JSON, sem texto fora dele:\n"
        '{"resumo": "3 a 6 frases em português sobre a situação, citando números",\n'
        ' "propostas": [{"tipo": "acao|ajuste|tema|novo_pilar", "titulo": "curto", "detalhe": "o que fazer, '
        'passo a passo", "motivo": "o número ou a regra que justifica", "prioridade": "alta|media|baixa", '
        '"fonte": "url (opcional)", "pilar": {"nome": "só para novo_pilar, ex.: Sátira > Novelas", '
        '"descricao": "orientação para o roteirista"}, "tema": "só para tema: E se …?"}]}\n'
        "No máximo 5 propostas, da mais importante para a menos.")


def _extrair_json(texto: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        raise ErroEstudio(502, "CONSULTORIA_RESPOSTA", "O Gemini não devolveu JSON.", "Tente de novo.")
    return json.loads(m.group(0))


def _modelo() -> str:
    from . import roteirista
    return ajustes()["modelo"] or roteirista.MODELO_PADRAO["gemini"]


async def _gemini(prompt: str, busca_web: bool) -> tuple[dict[str, Any], list[dict[str, str]]]:
    chave = config.segredo("gemini")
    if not chave:
        raise ErroEstudio(409, "CONSULTORIA_SEM_CHAVE", "Falta a chave do Gemini.", "Ajustes › Chaves.")
    from google import genai
    from google.genai import types
    cliente = genai.Client(api_key=chave)
    cfg = types.GenerateContentConfig(temperature=0.6, max_output_tokens=4096,
                                      tools=[types.Tool(google_search=types.GoogleSearch())] if busca_web else None)
    r = await asyncio.to_thread(cliente.models.generate_content, model=_modelo(), contents=prompt, config=cfg)
    fontes: list[dict[str, str]] = []
    try:
        meta = r.candidates[0].grounding_metadata
        for ch in (meta.grounding_chunks or []) if meta else []:
            if ch.web and ch.web.uri:
                fontes.append({"titulo": ch.web.title or ch.web.uri, "url": ch.web.uri})
    except Exception:
        pass
    try:
        from . import gastos
        uso = r.usage_metadata
        custo = ((uso.prompt_token_count or 0) * 0.30 + (uso.candidates_token_count or 0) * 2.50) / 1_000_000
        gastos.registrar_gasto("gemini-texto", _modelo(), custo, detalhe="consultoria")
    except Exception:
        pass
    return _extrair_json(r.text or ""), fontes[:8]


def _gravar(papel: str, autor: str, resumo: str, props: list[dict[str, Any]],
            fontes: list[dict[str, str]] | None = None) -> dict[str, Any]:
    garantir()
    agora = datetime.now().isoformat(timespec="seconds")
    with banco.conectar() as con:
        rid = con.execute("INSERT INTO consultoria_relatorio (papel, autor, resumo, fontes, criado_em) VALUES (?,?,?,?,?)",
                          (papel, autor, str(resumo)[:3000], json.dumps(fontes or [], ensure_ascii=False), agora)).lastrowid
    ids = [criar_proposta(papel, autor, p, relatorio_id=rid) ["id"] for p in props[:5]]
    return {"relatorio_id": rid, "propostas": ids}


def criar_proposta(papel: str, autor: str, p: dict[str, Any], relatorio_id: int | None = None) -> dict[str, Any]:
    garantir()
    if papel not in PAPEIS:
        raise ErroEstudio(400, "PAPEL_INVALIDO", f"Papel '{papel}' não existe.", "Use qualidade ou estudio.")
    tipo = p.get("tipo") if p.get("tipo") in TIPOS else "acao"
    titulo = " ".join(str(p.get("titulo") or "").split())[:140]
    if not titulo:
        raise ErroEstudio(400, "PROPOSTA_SEM_TITULO", "A proposta não tem título.", "Mande um título curto.")
    dados = {k: p[k] for k in ("pilar", "tema", "fonte") if p.get(k)}
    if tipo == "novo_pilar" and not (dados.get("pilar") or {}).get("nome"):
        raise ErroEstudio(400, "PILAR_SEM_NOME", "Proposta de pilar novo sem o nome do pilar.",
                          "Mande pilar.nome e pilar.descricao.")
    with banco.conectar() as con:
        pid = con.execute(
            "INSERT INTO consultoria_proposta (relatorio_id, papel, autor, tipo, titulo, detalhe, motivo, prioridade, "
            "dados, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (relatorio_id, papel, autor, tipo, titulo, str(p.get("detalhe") or "")[:2000],
             str(p.get("motivo") or "")[:600], p.get("prioridade") if p.get("prioridade") in PRIORIDADES else "media",
             json.dumps(dados, ensure_ascii=False), datetime.now().isoformat(timespec="seconds"))).lastrowid
    eventos.publicar("consultoria.proposta", f"{PAPEIS[papel]['nome']} ({autor}): {titulo}", dados={"id": pid})
    return {"id": pid, "tipo": tipo, "titulo": titulo}


async def rodar(papeis: tuple[str, ...] = ("qualidade", "estudio"), autor: str = "gemini") -> dict[str, Any]:
    """Uma rodada dos gerentes (Gemini). Devolve os relatórios gravados."""
    aj = ajustes()
    ctx = contexto()
    saida = {}
    for papel in papeis:
        resposta, fontes = await _gemini(montar_prompt(papel, ctx, aj["busca_web"]), aj["busca_web"])
        saida[papel] = _gravar(papel, autor, resposta.get("resumo", ""), resposta.get("propostas") or [], fontes)
    eventos.publicar("consultoria.rodou", "Gerentes analisaram o painel: propostas novas para você decidir.", "info")
    return saida


# --------------------------------------------------------------------------- #
# Leitura e decisão
# --------------------------------------------------------------------------- #

def propostas(status: str = "", limite: int = 100) -> list[dict[str, Any]]:
    garantir()
    sql = "SELECT * FROM consultoria_proposta"
    args: list[Any] = []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    with banco.conectar() as con:
        linhas = banco.dics(con.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limite)).fetchall())
    for l in linhas:
        l["dados"] = json.loads(l["dados"] or "{}")
    return linhas


def relatorios(limite: int = 6) -> list[dict[str, Any]]:
    garantir()
    with banco.conectar() as con:
        linhas = banco.dics(con.execute("SELECT * FROM consultoria_relatorio ORDER BY id DESC LIMIT ?", (limite,)).fetchall())
    for l in linhas:
        l["fontes"] = json.loads(l["fontes"] or "[]")
    return linhas


def ultima_rodada() -> str | None:
    garantir()
    with banco.conectar() as con:
        r = con.execute("SELECT MAX(criado_em) FROM consultoria_relatorio WHERE autor='gemini'").fetchone()
    return r[0] if r and r[0] else None


def proxima_rodada() -> str | None:
    aj = ajustes()
    if not aj["ligada"]:
        return None
    ult = ultima_rodada()
    if not ult:
        return datetime.now().isoformat(timespec="minutes")
    return (datetime.fromisoformat(ult) + timedelta(hours=aj["intervalo_horas"])).isoformat(timespec="minutes")


def painel() -> dict[str, Any]:
    return {"ajustes": ajustes(), "ultima_rodada": ultima_rodada(), "proxima_rodada": proxima_rodada(),
            "relatorios": relatorios(), "pendentes": propostas("pendente"), "a_fazer": propostas("aprovada"),
            "papeis": {k: v["nome"] for k, v in PAPEIS.items()}}


def decidir(pid: int, decisao: str, nota: str = "") -> dict[str, Any]:
    """Só o painel (Julio) chama isto. aprovar | recusar | feita."""
    garantir()
    with banco.conectar() as con:
        p = con.execute("SELECT * FROM consultoria_proposta WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ErroEstudio(404, "PROPOSTA_NAO_EXISTE", f"Proposta {pid} não existe.", "Atualize a lista.")
    p = dict(p)
    dados = json.loads(p["dados"] or "{}")
    resultado: dict[str, Any] = {}
    if decisao == "aprovar":
        if p["status"] != "pendente":
            raise ErroEstudio(409, "PROPOSTA_JA_DECIDIDA", "Essa proposta já foi decidida.", "Atualize a lista.")
        novo = "aprovada"
        if p["tipo"] == "novo_pilar":
            from . import pilares
            resultado["pilar"] = pilares.adicionar(dados["pilar"]["nome"], dados["pilar"].get("descricao", ""), pid)
            novo = "feita"
        elif p["tipo"] == "tema" and dados.get("tema"):
            from . import episodios
            ep, _ = episodios.criar(dados["tema"], "Escola", origem=f"gerente:{p['papel']}")
            resultado["episodio"] = ep
            novo = "feita"
    elif decisao == "recusar":
        novo = "recusada"
    elif decisao == "feita":
        novo = "feita"
    else:
        raise ErroEstudio(400, "DECISAO_INVALIDA", f"Decisão '{decisao}' não existe.", "Use aprovar, recusar ou feita.")
    with banco.conectar() as con:
        con.execute("UPDATE consultoria_proposta SET status=?, nota=?, decidido_em=? WHERE id=?",
                    (novo, str(nota)[:500], datetime.now().isoformat(timespec="seconds"), pid))
    return {"id": pid, "status": novo, **resultado}


# --------------------------------------------------------------------------- #
# Rodada automática (a cada intervalo_horas)
# --------------------------------------------------------------------------- #

async def laco(espera_inicial: float = 600, verificar_a_cada: float = 3600) -> None:
    """Roda os gerentes quando passar do intervalo. Começa 10 min depois de ligar o painel."""
    await asyncio.sleep(espera_inicial)
    while True:
        try:
            aj = ajustes()
            prox = proxima_rodada()
            if aj["ligada"] and config.segredo("gemini") and prox and datetime.fromisoformat(prox) <= datetime.now():
                await rodar()
        except Exception as erro:
            eventos.publicar("consultoria.falhou", f"Gerentes não rodaram: {str(erro)[:200]}", "aviso")
        await asyncio.sleep(verificar_a_cada)
