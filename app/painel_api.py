"""Rotas do portal novo: visão geral, monitor, ideias, radar, agenda,
detalhe do episódio, publicação, cenários e edição de personagem.

As rotas antigas continuam em main.py; estas completam o que o portal
precisa para mostrar o projeto inteiro e acompanhar o que está rodando.
"""
from __future__ import annotations

import asyncio
import json
import platform
import re
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from . import banco, config
from .erros import ErroEstudio
from .servicos import direcao, galeria, registro, tarefas

rota = APIRouter(prefix="/api")

ROTEIROS = config.RAIZ / "roteiros"


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #

def _ler_json(arquivo: Path, padrao: Any = None) -> Any:
    try:
        return json.loads(arquivo.read_text("utf-8"))
    except Exception:
        return padrao


def _episodio(eid: int) -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Episódio não encontrado.")
    ep = banco.dic(linha) or {}
    ep["elenco"] = _ler_json_txt(ep.get("elenco"), [])
    return ep


def _ler_json_txt(texto: str | None, padrao: Any) -> Any:
    try:
        return json.loads(texto) if texto else padrao
    except json.JSONDecodeError:
        return padrao


def _pasta_do_episodio(eid: int) -> Path | None:
    """A pasta que a produção criou: dados/episodios/ep<id>-<titulo>."""
    if not config.EPISODIOS.exists():
        return None
    prefixo = f"ep{eid:03d}-"
    achadas = [p for p in config.EPISODIOS.iterdir() if p.is_dir() and p.name.startswith(prefixo)]
    return max(achadas, key=lambda p: p.stat().st_mtime) if achadas else None


def _gasto() -> dict[str, Any]:
    try:
        from .servicos.imagem_ia import gasto_total
        return gasto_total()
    except Exception:
        return {"imagens": 0, "hoje": 0, "usd": 0.0, "detalhe": "sem registro"}


_cache_disco: dict[str, Any] = {"em": 0.0, "dados": None}


def _disco() -> dict[str, Any]:
    """Quanto cada pasta de dados/ ocupa. Calcula no máximo a cada 60 s."""
    if _cache_disco["dados"] and time.time() - _cache_disco["em"] < 60:
        return _cache_disco["dados"]
    pastas = []
    total = 0
    if config.DADOS.exists():
        for p in sorted(config.DADOS.iterdir()):
            if not p.is_dir():
                continue
            tam = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
            total += tam
            pastas.append({"nome": p.name, "mb": round(tam / 2**20, 1)})
    livre = shutil.disk_usage(config.DADOS if config.DADOS.exists() else config.RAIZ)
    dados = {"pastas": sorted(pastas, key=lambda x: -x["mb"]),
             "total_mb": round(total / 2**20, 1),
             "livre_gb": round(livre.free / 2**30, 1),
             "disco_gb": round(livre.total / 2**30, 1)}
    _cache_disco.update(em=time.time(), dados=dados)
    return dados


def _ffmpeg() -> str:
    try:
        from .servicos import montagem
        return montagem.ffmpeg()
    except Exception:
        return ""


_cache_duracao: dict[tuple[str, float], float | None] = {}


def _versoes(pasta: Path | None) -> dict[str, Any] | None:
    from .servicos.produtor import versoes
    return versoes(pasta / "saida") if pasta else None


class EscolhaVersao(BaseModel):
    estilo: str                        # 2d | 2-5d: qual vai para o short.mp4 (o que é publicado)


def _arquivos_saida(pasta: Path | None) -> list[dict[str, Any]]:
    """Os arquivos prontos de UMA pasta. Não usa galeria.listar(), que mede
    a duração de todos os vídeos de todas as pastas (lento a cada 3 s)."""
    if not pasta:
        return []
    saida = []
    for nome, (rotulo, tipo, proporcao) in galeria.TIPOS.items():
        alvo = pasta / "saida" / nome
        if not alvo.exists():
            continue
        est = alvo.stat()
        item = {"nome": nome, "rotulo": rotulo, "tipo": tipo, "proporcao": proporcao,
                "url": f"/api/arquivo/episodios/{pasta.name}/saida/{nome}",
                "mb": round(est.st_size / 2**20, 2), "alterado": est.st_mtime}
        if tipo == "video":
            chave = (str(alvo), est.st_mtime)
            if chave not in _cache_duracao:
                _cache_duracao[chave] = galeria._duracao(alvo)
            item["duracao"] = _cache_duracao[chave]
        saida.append(item)
    return saida


@rota.get("/capas")
def capas_dos_episodios() -> dict[str, str]:
    """id do episódio -> imagem de capa, para a lista de episódios."""
    mapa: dict[str, str] = {}
    if not config.EPISODIOS.exists():
        return mapa
    for p in sorted(config.EPISODIOS.iterdir(), key=lambda x: x.stat().st_mtime):
        if not p.is_dir() or not p.name.startswith("ep") or "-" not in p.name:
            continue
        num = p.name[2:].split("-", 1)[0]
        if not num.isdigit():
            continue
        for nome in ("capa_a.png", "quadro0.png"):
            if (p / "saida" / nome).exists():
                mapa[str(int(num))] = f"/api/arquivo/episodios/{p.name}/saida/{nome}"
                break
    return mapa


# --------------------------------------------------------------------------- #
# Registro ao vivo e monitor
# --------------------------------------------------------------------------- #

@rota.get("/registro")
def ver_registro(desde: int = 0) -> dict:
    return registro.desde(desde)


@rota.get("/monitor")
def monitor() -> dict:
    from .servicos.fila import fila
    no_ar = datetime.now() - registro.INICIO
    return {
        "trabalhos": fila.listar(15),
        "ativos": len(fila.ativos()),
        "tarefas": tarefas.todas()[:12],
        "gasto": _gasto(),
        "disco": _disco(),
        "sistema": {
            "no_ar_segundos": int(no_ar.total_seconds()),
            "ligado_em": registro.INICIO.isoformat(timespec="seconds"),
            "python": platform.python_version(),
            "ffmpeg": bool(_ffmpeg()),
            "pasta": str(config.RAIZ),
        },
        "registro_ultimo": registro.ultimo(),
    }


@rota.get("/painel")
def visao_geral() -> dict:
    """Tudo o que a tela inicial mostra, numa chamada só."""
    from .servicos import biblioteca_som
    from .servicos.fila import fila

    cfg = config.carregar()
    with banco.conectar() as con:
        eps = banco.dics(con.execute(
            "SELECT id, titulo, tema, pilar, passo, status, publicar_em, youtube_id, alterado_em"
            " FROM episodio ORDER BY alterado_em DESC").fetchall())
        pers = con.execute("SELECT COUNT(*) n FROM personagem").fetchone()["n"]
    agora_txt = datetime.now().isoformat(timespec="minutes")
    agendados = sorted((e for e in eps if e["publicar_em"] and e["publicar_em"] >= agora_txt),
                       key=lambda e: e["publicar_em"])
    som = biblioteca_som.situacao()
    gal = galeria.resumo()
    return {
        "canal": cfg["canal"],
        "contagem": {
            "episodios": len(eps),
            "rascunhos": sum(1 for e in eps if e["status"] == "rascunho"),
            "prontos": sum(1 for e in eps if e["status"] == "pronto"),
            "publicados": sum(1 for e in eps if e["youtube_id"]),
            "personagens": pers,
        },
        "fila": {"agendados": len(agendados), "minimo": cfg["canal"]["fila_minima_dias"]},
        "proximos": agendados[:5],
        "recentes": eps[:6],
        "galeria": gal,
        "som": {"percentual": som["percentual"], "faltando": len(som["faltando"])},
        "provedores": {"voz": cfg["voz"]["provedor"], "imagem": cfg["imagem"]["provedor"],
                       "roteiro": cfg["roteiro"]["provedor"]},
        "gasto": _gasto(),
        "trabalhos": fila.listar(3),
        "ativos": len(fila.ativos()),
    }


# --------------------------------------------------------------------------- #
# Episódio: detalhe, edição, remoção, publicação
# --------------------------------------------------------------------------- #

class EdicaoEpisodio(BaseModel):
    tema: str | None = None
    pilar: str | None = None
    estilo: str | None = None          # 2d | 2-5d | ambos
    publicar_em: str | None = None
    limpar_agenda: bool = False


class PedidoPublicar(BaseModel):
    formato: str = "short"
    privacidade: str = "private"


def _debate(eid: int) -> dict | None:
    from .servicos import debate_roteiro
    return debate_roteiro.ler(eid)


@rota.get("/episodios/{eid}")
def detalhe_episodio(eid: int) -> dict:
    from .servicos.fila import fila

    ep = _episodio(eid)
    from .servicos import episodios
    revisado = direcao.ler_roteiro(eid)
    produzido = _ler_json_txt(ep.get("roteiro"), {}) or {}
    pasta = _pasta_do_episodio(eid)
    publicacao = _ler_json(pasta / "saida" / "publicacao.json") if pasta else None
    publicados = []
    if pasta:
        for formato in ("short", "longo"):
            p = _ler_json(pasta / "saida" / f"publicado-{formato}.json")
            if p:
                publicados.append(p)
    roteiro = revisado or produzido
    trabalho = next((t for t in fila.listar(30) if t["episodio_id"] == eid), None)
    return {
        **{k: v for k, v in ep.items() if k != "roteiro"},
        "roteiro": roteiro or None,
        "memoria_anterior": episodios.memoria_anterior(ep),
        "roteiro_origem": "revisado" if revisado else ("produzido" if produzido else ""),
        # roteiro copiado de roteiros/ (feito à mão, antes do roteirista atual): o painel avisa
        "roteiro_modelo_antigo": bool(roteiro) and str(ep.get("origem") or "").startswith("roteiro:")
                                 and not (roteiro or {}).get("_autor"),
        "debate_roteiro": _debate(eid),
        "roteiro_tarefa": {k: v for k, v in tarefas.estado(f"roteiro-{eid}").items() if k != "resultado"},
        "pasta": pasta.name if pasta else None,
        "arquivos": _arquivos_saida(pasta),
        "versoes": _versoes(pasta),
        "publicacao": publicacao,
        "publicados": publicados,
        "trabalho": trabalho,
        "publicando": [tarefas.estado(f"publicar-{eid}-{f}") for f in ("short", "longo")],
    }


@rota.post("/episodios/{eid}/versao")
def escolher_versao(eid: int, e: EscolhaVersao) -> dict:
    """Ambos: escolhe qual versão (2D ou 2,5D) fica no short.mp4, que é o que vai ao ar."""
    from .servicos.produtor import trocar_versao
    d = detalhe_episodio(eid)
    if not d.get("pasta"):
        raise HTTPException(404, "Episódio ainda sem vídeo.")
    try:
        trocar_versao(config.EPISODIOS / d["pasta"] / "saida", e.estilo)
    except ValueError as erro:
        raise HTTPException(409, str(erro))
    return detalhe_episodio(eid)


@rota.patch("/episodios/{eid}")
def editar_episodio(eid: int, e: EdicaoEpisodio) -> dict:
    _episodio(eid)
    campos, valores = [], []
    if e.tema is not None and e.tema.strip():
        campos += ["tema = ?", "titulo = CASE WHEN status = 'rascunho' THEN ? ELSE titulo END"]
        valores += [e.tema.strip(), e.tema.strip()]
    if e.pilar is not None:
        campos.append("pilar = ?")
        valores.append(e.pilar)
    if e.estilo is not None:
        from .servicos.episodios import normalizar_estilo
        campos.append("estilo = ?")
        valores.append(normalizar_estilo(e.estilo))
    if e.limpar_agenda:
        campos.append("publicar_em = NULL")
    elif e.publicar_em:
        campos.append("publicar_em = ?")
        valores.append(e.publicar_em[:16])
    if campos:
        campos.append("alterado_em = ?")
        valores += [banco.agora(), eid]
        with banco.conectar() as con:
            con.execute(f"UPDATE episodio SET {', '.join(campos)} WHERE id = ?", valores)
    return detalhe_episodio(eid)


@rota.get("/zerar-roteiros")
def ver_zerar_roteiros() -> dict:
    """Andamento do lote que refaz os roteiros (total, feitos, ok, falhas, atual, backup)."""
    from .servicos import zerar_roteiros
    return {**zerar_roteiros.estado(), "candidatos": len(zerar_roteiros.candidatos())}


@rota.post("/zerar-roteiros")
async def zerar_roteiros_agora(confirmar: str = "") -> dict:
    """Zera os roteiros dos episódios NÃO publicados (backup antes) e refaz um por vez."""
    if confirmar != "sim":
        raise HTTPException(400, "Zerar troca o roteiro de todos os episódios não publicados: envie confirmar=sim.")
    from .servicos import zerar_roteiros
    try:
        return zerar_roteiros.comecar()
    except zerar_roteiros.TrabalhoAtivo as erro:
        raise HTTPException(409, str(erro)) from None


@rota.post("/zerar-roteiros/parar")
async def parar_zerar_roteiros() -> dict:
    from .servicos import zerar_roteiros
    await tarefas.cancelar(zerar_roteiros.CHAVE)
    return zerar_roteiros.estado()


@rota.delete("/episodios/{eid}")
def remover_episodio(eid: int, confirmar: str = "") -> dict:
    """Tira o episódio da lista. Os vídeos no disco continuam (use a Galeria)."""
    if confirmar != "sim":
        raise HTTPException(400, "Envie confirmar=sim para remover.")
    _episodio(eid)
    with banco.conectar() as con:
        con.execute("DELETE FROM direcao_fala WHERE episodio_id = ?", (eid,))
        con.execute("DELETE FROM episodio_roteiro WHERE episodio_id = ?", (eid,))
        con.execute("DELETE FROM episodio WHERE id = ?", (eid,))
    registro.anotar(f"Episódio {eid} removido da lista (arquivos mantidos).", "aviso")
    return {"ok": True}


@rota.post("/episodios/{eid}/publicar")
async def publicar_episodio(eid: int, p: PedidoPublicar, request: Request) -> dict:
    """Envio direto pela tela. Privado é livre (o Julio publica pelo Studio);
    público ou não listado exige a aprovação gravada pelo pedido de publicação
    (o publicar.py confere o hash). O agente não usa esta rota: só pedidos."""
    if p.formato not in ("short", "longo"):
        raise HTTPException(400, "Formato precisa ser short ou longo.")
    if p.privacidade not in ("private", "unlisted", "public"):
        raise HTTPException(400, "Privacidade inválida.")
    papel = getattr(request.state, "papel", "painel")
    if papel == "agente" and not (p.privacidade == "private" and
                                  config.carregar()["publicacao"].get("agente_pode_subir_privado")):
        raise ErroEstudio(403, "PUBLICAR_POR_PEDIDO",
                          "O agente só publica por pedido aprovado pelo Julio.",
                          "Use POST /api/agente/episodios/{id}/publicacao/pedidos.")
    from .servicos import destinos
    ep = _episodio(eid)
    pasta = _pasta_do_episodio(eid)
    if pasta:
        destinos.conferir("youtube", p.formato, pasta, ep)
    if not pasta or not (pasta / "saida" / f"{p.formato}.mp4").exists():
        raise HTTPException(400, f"Este episódio ainda não tem o vídeo {p.formato}.")
    from .servicos.publicacao import conferir_resolucao
    conferir_resolucao(pasta / "saida" / f"{p.formato}.mp4")    # nada abaixo de 1080p

    async def enviar() -> dict:
        import publicar as modulo   # publicar.py, na raiz do projeto
        r = await asyncio.to_thread(modulo.publicar, pasta, p.formato, p.privacidade)
        with banco.conectar() as con:
            con.execute("UPDATE episodio SET youtube_id = ?, status = 'publicado', alterado_em = ?"
                        " WHERE id = ?", (r["video_id"], banco.agora(), eid))
        return r

    return tarefas.rodar(f"publicar-{eid}-{p.formato}",
                         f"Publicar {p.formato} do episódio {eid}", enviar, episodio_id=eid)


# --------------------------------------------------------------------------- #
# Pedidos de publicação pela tela (o Julio aprova aqui)
# --------------------------------------------------------------------------- #

class PedidoPublicacao(BaseModel):
    formato: str = "short"
    privacidade: str = "private"
    publicar_em: str | None = None


class AprovacaoPublicacao(BaseModel):
    video_sha256: str = ""
    nota: str = ""


@rota.get("/episodios/{eid}/publicacao")
def ver_publicacao(eid: int) -> dict:
    from .servicos import publicacao
    _episodio(eid)
    return publicacao.listar(eid)


@rota.post("/episodios/{eid}/publicacao/pedidos")
def pedir_publicacao(eid: int, p: PedidoPublicacao, request: Request) -> dict:
    from .servicos import publicacao
    _episodio(eid)
    return publicacao.pedir(eid, p.formato, p.privacidade, p.publicar_em,
                            getattr(request.state, "papel", "painel"))


@rota.post("/episodios/{eid}/publicacao/pedidos/{pid}/{acao}")
async def decidir_publicacao(eid: int, pid: int, acao: str, a: AprovacaoPublicacao,
                             request: Request) -> dict:
    from .servicos import publicacao
    papel = getattr(request.state, "papel", "painel")
    if acao == "aprovar":
        return publicacao.aprovar(eid, pid, a.video_sha256, papel)
    if acao == "reprovar":
        return publicacao.reprovar(eid, pid, a.nota, papel)
    if acao == "enviar":
        return publicacao.enviar(eid, pid)
    if acao == "cancelar":
        return publicacao.cancelar(eid, pid)
    raise HTTPException(400, "Ação: aprovar, reprovar, enviar ou cancelar.")


# --------------------------------------------------------------------------- #
# Agenda
# --------------------------------------------------------------------------- #

@rota.get("/agenda")
def agenda() -> dict:
    cfg = config.carregar()["canal"]
    with banco.conectar() as con:
        eps = banco.dics(con.execute(
            "SELECT id, titulo, pilar, status, publicar_em, youtube_id, modelo FROM episodio"
            " WHERE publicar_em IS NOT NULL ORDER BY publicar_em").fetchall())
        sem_data = banco.dics(con.execute(
            "SELECT id, titulo, pilar, status, modelo FROM episodio"
            " WHERE publicar_em IS NULL AND status = 'pronto' ORDER BY alterado_em DESC").fetchall())
    return {"agendados": eps, "prontos_sem_data": sem_data, "canal": cfg}


# --------------------------------------------------------------------------- #
# Ideias, radar e roteiros prontos
# --------------------------------------------------------------------------- #

class PedidoIdeias(BaseModel):
    pilar: str = "Escola"
    quantos: int = 6


class CanalVigiado(BaseModel):
    channel_id: str
    nome: str = ""


@rota.post("/ideias/sugerir")
async def sugerir_ideias(p: PedidoIdeias) -> dict:
    from .servicos import producao, roteirista
    try:
        temas = await roteirista.sugerir_temas(
            producao._elenco(), pilar=p.pilar, quantos=max(1, min(p.quantos, 12)),
            anteriores=producao._anteriores())
    except Exception as erro:
        raise HTTPException(502, f"A IA não respondeu: {str(erro)[:200]}")
    registro.anotar(f"IA sugeriu {len(temas)} tema(s) para o pilar {p.pilar}.", "info", "ideias")
    return {"temas": temas, "pilar": p.pilar}


def _trecho_da_virada(eid: int, estilo: str | None) -> tuple[dict, dict, str]:
    """A cena da virada (a da piada, ou a última) como roteiro de uma cena só, e o estilo pedido."""
    ep = _episodio(eid)
    roteiro = direcao.ler_roteiro(eid) or _ler_json_txt(ep.get("roteiro"), {})
    cenas = (roteiro or {}).get("cenas") or []
    if not cenas:
        raise HTTPException(422, "Escreva o roteiro primeiro.")
    cena = next((c for c in reversed(cenas) if c.get("piada")), cenas[-1])
    escolhido = ep.get("estilo") or "2d"
    permitidos = ("2d", "2-5d") if escolhido == "ambos" else (escolhido,)
    estilo = estilo or permitidos[0]
    if estilo not in permitidos:
        raise HTTPException(422, "Escolha um estilo disponível neste episódio.")
    return {**roteiro, "cenas": [cena], "comentario": "", "pergunta": "", "gancho": ""}, cena, estilo


@rota.post("/episodios/{eid}/comparar", status_code=202)
async def comparar_melhorias(eid: int, estilo: str | None = None):
    """A cena da virada feita do jeito de hoje e com as melhorias do motor, lado a lado. Não publica nada."""
    from .servicos.fila import fila
    from .servicos import comparar, producao

    trecho, cena, estilo = _trecho_da_virada(eid, estilo)
    for ativo in fila.ativos():
        if (ativo["tipo"] == "comparar" and ativo["episodio_id"] == eid
                and ativo["parametros"].get("estilo") == estilo):
            return ativo

    async def fazer(trabalho):
        fila.comecar(trabalho, "comparar")
        atores = {p["nome"]: p for p in producao._elenco()}
        await comparar.rodar(trecho, atores, eid, estilo, config.DADOS / "previas" / str(eid))
        fila.terminar(trabalho, "comparar")
        return {"url": f"/api/arquivo/previas/{eid}/comparar-{estilo}.mp4", "cena": cena["id"]}

    trabalho = fila.novo("Comparar: hoje × melhorias", etapas=[("comparar", "Renderizar a cena dos dois jeitos")],
                         episodio_id=eid, tipo="comparar", parametros={"estilo": estilo})
    fila.enfileirar(trabalho, fazer)
    return trabalho.como_dict()


@rota.post("/episodios/{eid}/previa-virada", status_code=202)
async def previa_virada(eid: int, estilo: str | None = None):
    from tempfile import TemporaryDirectory
    from .servicos.fila import fila
    from .servicos import produtor, producao

    trecho, cena, estilo = _trecho_da_virada(eid, estilo)

    for ativo in fila.ativos():
        if (ativo["tipo"] == "previa-virada" and ativo["episodio_id"] == eid
                and ativo["parametros"].get("estilo") == estilo):
            return ativo

    async def fazer(trabalho):
        fila.comecar(trabalho, "virada")
        alvo = config.DADOS / "previas" / str(eid)
        alvo.mkdir(parents=True, exist_ok=True)
        atores = {p["nome"]: p for p in producao._elenco()}
        with TemporaryDirectory(dir=alvo) as tmp:
            resultado = await produtor.produzir(trecho, Path(tmp), atores, rascunho=True,
                                                formatos=("short",), momentos=False, desenhar=False,
                                                episodio_id=eid, estilo=estilo, apenas_video=True)
            Path(resultado["short"]).replace(alvo / f"virada-{estilo}.mp4")
        fila.terminar(trabalho, "virada")
        return {"url": f"/api/arquivo/previas/{eid}/virada-{estilo}.mp4", "cena": cena["id"]}

    trabalho = fila.novo("Prévia da virada", etapas=[("virada", "Renderizar cena")],
                         episodio_id=eid, tipo="previa-virada", parametros={"estilo": estilo})
    fila.enfileirar(trabalho, fazer)
    return trabalho.como_dict()


class PedidoSala(BaseModel):
    pilar: str = "Escola"
    quantas: int = 6


@rota.post("/sala", status_code=202)
async def chamar_sala(p: PedidoSala) -> dict:
    """Abre a Sala de roteiristas (as IAs fazem brainstorm e votam). Em segundo plano; acompanhe em GET /sala."""
    from .servicos import producao, sala_roteiristas, tarefas

    async def fazer():
        return await sala_roteiristas.rodar(p.pilar, max(2, min(p.quantas, 12)), producao._elenco(),
                                           producao._anteriores())
    return {"ok": True, "tarefa": tarefas.rodar("sala-roteiristas", "Sala de roteiristas", fazer)}


@rota.post("/tarefas/{chave}/cancelar")
async def cancelar_tarefa(chave: str) -> dict:
    """Para a Sala de roteiristas ou a escrita de um roteiro que já começou."""
    from .servicos import debate_roteiro, sala_roteiristas, tarefas
    m = re.fullmatch(r"sala-roteiristas|roteiro-(\d+)", chave)
    if not m:
        raise HTTPException(400, "Esta tarefa não pode ser parada por aqui.")
    parou = await tarefas.cancelar(chave)
    if chave == "sala-roteiristas":
        sala_roteiristas.encerrar_se_parada(sala_roteiristas.ler_atual(), rodando=False)
    else:
        debate = debate_roteiro.ler(int(m.group(1)))
        if debate and debate.get("ao_vivo"):
            debate_roteiro.falar(debate, "Estúdio", "fim", "Você parou a escrita do roteiro.")
            debate_roteiro.fechar(debate)
    return {"ok": True, "parou": parou}


@rota.get("/sala")
def ver_sala() -> dict:
    from .servicos import sala_roteiristas, tarefas
    tarefa = tarefas.estado("sala-roteiristas")
    atual = sala_roteiristas.encerrar_se_parada(sala_roteiristas.ler_atual(), tarefa.get("estado") == "rodando")
    return {"atual": atual, "tarefa": tarefa, "agora": datetime.now().astimezone().isoformat(timespec="seconds"),
            "anteriores": [{"id": s["id"], "pilar": s.get("pilar"), "ideias": s.get("ideias", [])}
                           for s in sala_roteiristas.historico(6)]}


class CriarDaSala(BaseModel):
    titulo: str | None = None          # um dos títulos alternativos, se você preferiu
    estilo: str = "2d"
    outra_virada: bool = False


@rota.post("/sala/ideias/{iid}/criar", status_code=201)
def criar_da_sala(iid: str, c: CriarDaSala) -> dict:
    """Vira episódio com o briefing da ideia (o roteirista escreve a partir dele)."""
    from .servicos import episodios, sala_roteiristas
    ideia = sala_roteiristas.achar_ideia(iid)
    if not ideia:
        raise HTTPException(404, "Ideia não encontrada.")
    titulo = (c.titulo or ideia["titulo"]).strip()
    ep, avisos = episodios.criar(titulo, ideia.get("pilar", "Escola"), ideia.get("elenco") or [],
                                 "sala-roteiristas", estilo=c.estilo)
    if c.outra_virada:
        ideia = {**ideia, "virada": "Invente uma virada diferente de: " + ideia.get("virada", ""),
                 "final": "Crie um desfecho novo, diferente de: " + ideia.get("final", "")}
    sala_roteiristas.guardar_briefing(ep["id"], {**ideia, "titulo": titulo})
    return {**ep, "avisos": avisos}


@rota.get("/radar")
def ver_radar() -> dict:
    from .servicos import radar
    pasta_rank = config.RADAR / "ranking"
    pasta_ideias = config.RADAR / "ideias"
    ultimo_rank = sorted(pasta_rank.glob("*.json"))[-1].stem if pasta_rank.exists() and \
        list(pasta_rank.glob("*.json")) else ""
    ideias_arq = sorted(pasta_ideias.glob("*.json")) if pasta_ideias.exists() else []
    return {
        "ranking": radar.ultimo_ranking()[:30],
        "data": ultimo_rank,
        "canais": radar.canais(),
        "ideias": _ler_json(ideias_arq[-1], []) if ideias_arq else [],
        "coleta": tarefas.estado("radar"),
        "ytdlp": bool(shutil.which("yt-dlp")),
        "moldes": _moldes_do_radar(),
        "quebra": tarefas.estado("moldes"),
    }


def _moldes_do_radar() -> list:
    from .servicos import moldes
    try:
        return moldes.listar(8)
    except Exception:
        return []


@rota.post("/radar/moldes")
async def quebrar_moldes() -> dict:
    """Quebra o roteiro de até 3 outliers curtos do radar (legenda + Gemini; centavos)."""
    from .servicos import moldes
    if not moldes.candidatos():
        raise HTTPException(400, "Nenhum outlier novo para quebrar: rode o radar primeiro.")
    return tarefas.rodar("moldes", "Moldes dos virais", lambda: moldes.quebrar_varios())


class PerfisX(BaseModel):
    perfis: list[str] | None = None
    termos: list[str] | None = None


class EstadoLicao(BaseModel):
    estado: str


@rota.get("/radar/licoes-x")
def ver_licoes_x() -> dict:
    from .servicos import licoes_x
    return {"licoes": licoes_x.listar(), "perfis": licoes_x.perfis(), "termos": licoes_x.termos(),
            "tem_chave": bool(config.segredo("xai")), "coleta": tarefas.estado("licoes-x"),
            "max_teste": licoes_x.MAX_EM_TESTE}


@rota.put("/radar/licoes-x/perfis")
def salvar_perfis_x(p: PerfisX) -> dict:
    from .servicos import licoes_x
    saida = {}
    if p.perfis is not None:
        saida["perfis"] = licoes_x.salvar_perfis(p.perfis)
    if p.termos is not None:
        saida["termos"] = licoes_x.salvar_termos(p.termos)
    return saida


@rota.post("/radar/licoes-x/coletar")
async def coletar_licoes_x(modo: str = "perfis") -> dict:
    from .servicos import licoes_x
    if modo == "ampla" and not config.segredo("xai"):
        raise HTTPException(400, "A pesquisa ampla precisa da chave da xAI. Guarde em Ajustes › Chaves (xAI / Grok).")
    if modo not in licoes_x.MODOS:
        raise HTTPException(400, "Use modo=perfis ou modo=ampla.")
    nome = "Lições do X (pesquisa ampla)" if modo == "ampla" else "Lições do X"
    return tarefas.rodar("licoes-x", nome, lambda: licoes_x.coletar(modo=modo))


@rota.post("/radar/licoes-x/{lid}")
def mudar_licao_x(lid: str, e: EstadoLicao) -> dict:
    from .servicos import licoes_x
    try:
        return licoes_x.mudar_estado(lid, e.estado)
    except licoes_x.ErroX as erro:
        raise HTTPException(400, str(erro)) from None


@rota.post("/radar/coletar")
async def coletar_radar() -> dict:
    from .servicos import radar
    return tarefas.rodar("radar", "Radar de virais", lambda: radar.coletar())


@rota.post("/radar/temas")
async def temas_radar() -> dict:
    from .servicos import producao, radar
    try:
        temas = await radar.temas_do_radar(producao._elenco(), 6)
    except Exception as erro:
        raise HTTPException(502, f"A IA não respondeu: {str(erro)[:200]}")
    if not temas:
        raise HTTPException(400, "Rode o radar primeiro: ainda não há ranking.")
    return {"temas": temas}


@rota.post("/radar/canais")
def vigiar_canal(c: CanalVigiado) -> dict:
    from .servicos import radar
    lista = radar.canais()
    if not any(x.get("channel_id") == c.channel_id for x in lista):
        lista.append({"channel_id": c.channel_id.strip(), "nome": c.nome.strip(),
                      "achado_em": datetime.now().isoformat(timespec="seconds")})
        radar.salvar_canais(lista)
    return {"canais": lista}


@rota.delete("/radar/canais/{cid}")
def esquecer_canal(cid: str) -> dict:
    from .servicos import radar
    lista = [x for x in radar.canais() if x.get("channel_id") != cid]
    radar.salvar_canais(lista)
    return {"canais": lista}


@rota.get("/roteiros")
def roteiros_prontos() -> list[dict]:
    saida = []
    for arq in sorted(ROTEIROS.glob("*.json")) if ROTEIROS.exists() else []:
        r = _ler_json(arq, {}) or {}
        saida.append({"nome": arq.stem, "titulo": r.get("titulo", arq.stem),
                      "pilar": r.get("pilar", ""), "cenas": len(r.get("cenas", [])),
                      "longo": len(r.get("cenas", [])) >= 10})
    return saida


@rota.post("/roteiros/{nome}/usar")
def usar_roteiro(nome: str) -> dict:
    """Cria um episódio com este roteiro já escrito, pronto para a Direção."""
    arq = (ROTEIROS / f"{nome}.json").resolve()
    if not arq.is_relative_to(ROTEIROS.resolve()) or not arq.exists():
        raise HTTPException(404, "Roteiro não encontrado.")
    r = _ler_json(arq, {}) or {}
    if not r.get("cenas"):
        raise HTTPException(400, "Este arquivo não tem cenas.")
    elenco = sorted({p["nome"] if isinstance(p, dict) else p
                     for c in r["cenas"] for p in c.get("personagens", [])})
    ts = banco.agora()
    with banco.conectar() as con:
        cur = con.execute(
            "INSERT INTO episodio (titulo, tema, pilar, passo, status, elenco, origem, criado_em, alterado_em)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (r.get("titulo", nome), r.get("titulo", nome), r.get("pilar", "Escola"), 2,
             "rascunho", json.dumps(elenco, ensure_ascii=False), f"roteiro:{nome}", ts, ts))
        eid = cur.lastrowid
    direcao.gravar_roteiro(eid, r)
    registro.anotar(f"Episódio {eid} criado a partir do roteiro {nome}.", "info")
    return {"id": eid}


# --------------------------------------------------------------------------- #
# Cenários
# --------------------------------------------------------------------------- #

class PedidoCenario(BaseModel):
    tipo: str
    hora: str = "dia"


@rota.get("/cenarios")
def listar_cenarios() -> dict:
    from .servicos import cenarios, imagem_ia
    itens = []
    if config.CENARIOS.exists():
        for p in sorted(config.CENARIOS.glob("*.png")):
            itens.append({"nome": p.stem, "url": f"/api/arquivo/cenarios/{p.name}",
                          "vertical": p.stem.endswith("-v")})
    # biblioteca: os de fábrica + os que as histórias criaram (nome, descrição, episódio)
    return {"cenarios": itens, "tipos": cenarios.ids(), "biblioteca": cenarios.listar(),
            "horas": list(imagem_ia.HORAS)}


@rota.delete("/cenarios/{nome}")
def apagar_cenario(nome: str) -> dict:
    """Tira o cenário (as versões 16:9 e 9:16) da biblioteca: vai para dados/.lixeira-cenarios.
    A próxima história que pedir esse lugar desenha de novo."""
    import re as _re
    if not _re.fullmatch(r"[a-z0-9-]{2,80}", nome):
        raise HTTPException(400, "Nome de cenário inválido.")
    lixeira = config.DADOS / ".lixeira-cenarios"
    lixeira.mkdir(parents=True, exist_ok=True)
    movidos = []
    for suf in ("h", "v"):
        arq = config.CENARIOS / f"{nome}-{suf}.png"
        if arq.exists():
            arq.replace(lixeira / f"{datetime.now():%Y%m%d-%H%M%S}-{arq.name}")
            movidos.append(arq.name)
    if not movidos:
        raise HTTPException(404, "Cenário não encontrado.")
    registro.anotar(f"Cenário {nome} foi para a lixeira ({', '.join(movidos)}).", "aviso", "cenarios")
    return {"ok": True, "movidos": movidos}


@rota.post("/cenarios")
async def gerar_cenario(p: PedidoCenario) -> dict:
    from .servicos import cenarios, imagem_ia
    if p.tipo not in cenarios.ids() or p.hora not in imagem_ia.HORAS:
        raise HTTPException(400, "Cenário ou hora desconhecidos.")

    async def desenhar() -> dict:
        feitos = []
        for proporcao, sufixo in (("16:9", "h"), ("9:16", "v")):
            destino = config.CENARIOS / f"{p.tipo}-{p.hora}-{sufixo}.png"
            await asyncio.to_thread(imagem_ia.cenario, p.tipo, p.hora, destino, proporcao, True)
            feitos.append(destino.name)
        return {"feitos": feitos}

    return tarefas.rodar(f"cenario-{p.tipo}-{p.hora}", f"Cenário {p.tipo} ({p.hora})", desenhar)


@rota.get("/tarefas/{chave}")
def ver_tarefa(chave: str) -> dict:
    return tarefas.estado(chave)


# --------------------------------------------------------------------------- #
# Personagem: edição
# --------------------------------------------------------------------------- #

class EdicaoPersonagem(BaseModel):
    papel: str | None = None
    descricao: str | None = None
    nunca_faz: str | None = None
    bordoes: str | None = None
    prompt_arte: str | None = None
    cor: str | None = None
    voz_sexo: str | None = None
    voz_idade: str | None = None
    voz_edge: str | None = None
    mascote: bool | None = None
    arte_tipo: str | None = None          # "imagem" (IA) | "vetor" (esqueleto animado)


@rota.patch("/personagens/{pid}")
def editar_personagem(pid: int, e: EdicaoPersonagem, request: Request) -> dict:
    dados = {k: v for k, v in e.model_dump().items() if v is not None}
    from .servicos import voz
    if dados.get("voz_edge") and dados["voz_edge"] not in voz.VOZES_EDGE:
        raise HTTPException(422, "Escolha uma voz Edge da lista.")
    if "mascote" in dados:
        dados["mascote"] = int(dados["mascote"])
    with banco.conectar() as con:
        linha = con.execute("SELECT nome FROM personagem WHERE id = ?", (pid,)).fetchone()
        if linha is None:
            raise HTTPException(404, "Personagem não encontrado.")
    if "arte_tipo" in dados:
        from .servicos.vetor import escolha
        if getattr(request.state, "papel", "painel") == "agente":
            raise ErroEstudio(403, "AJUSTE_SO_JULIO", "Trocar o tipo de arte de um personagem é só com o Julio.",
                              "Peça ao Julio: muda o visual do canal.")
        if dados["arte_tipo"] not in escolha.TIPOS:
            raise ErroEstudio(400, "ARTE_TIPO_INVALIDO", f"Tipo '{dados['arte_tipo']}' não existe.",
                              "Use imagem ou vetor.")
        if dados["arte_tipo"] == "vetor" and linha["nome"] not in escolha.disponiveis():
            raise ErroEstudio(409, "SEM_VETOR", f"{linha['nome']} ainda não tem versão vetorial.",
                              "Vetorize o personagem primeiro (etapa 2) ou mantenha imagem.")
    with banco.conectar() as con:
        if dados:
            sets = ", ".join(f"{k} = ?" for k in dados)
            con.execute(f"UPDATE personagem SET {sets} WHERE id = ?", [*dados.values(), pid])
        linha = con.execute("SELECT * FROM personagem WHERE id = ?", (pid,)).fetchone()
    return banco.dic(linha) or {}


# --------------------------------------------------------------------------- #
# Desenho vetorial e banco de imagens
# --------------------------------------------------------------------------- #

@rota.get("/vetor/movimentos")
def vetor_movimentos() -> dict:
    """Quadros-chave de todos os movimentos (a prévia animada do painel usa)."""
    from .servicos.vetor import movimentos
    return movimentos.catalogo(persistido=True)


@rota.get("/vetor/personagens")
def vetor_personagens() -> dict:
    from .servicos.vetor import escolha, personagens as vp, render
    tipos = escolha.tipos()
    return {"personagens": [{"nome": n, "origem": (vp.spec(n) or {}).get("origem"),
                             "em_uso": tipos.get(n) == "vetor",
                             "desenho": "arte original" if render.boneco_da_arte(n) else "simplificado"}
                            for n in escolha.disponiveis()]}


@rota.get("/vetor/personagens/{nome}")
def vetor_personagem(nome: str) -> dict:
    """Esqueleto, partes e rostos em SVG: o painel anima no navegador."""
    from .servicos.vetor import render
    try:
        return render.info(nome)
    except KeyError:
        raise HTTPException(404, f"{nome} não tem versão vetorial.")


@rota.get("/vetor/svg/{nome}")
def vetor_svg(nome: str, movimento: str = "parado", t: float = 0.0, expressao: str = "neutro",
              justo: bool = False):
    """Uma pose em SVG (miniatura do banco de imagens). `justo`: recorte na figura (retrato do Elenco)."""
    from fastapi.responses import Response

    from .servicos.vetor import render
    try:
        texto = render.svg(nome, movimento, t, expressao)
    except KeyError:
        raise HTTPException(404, f"{nome} não tem versão vetorial.")
    boneco = render.boneco_da_arte(nome) if justo else None
    if boneco is not None:          # a figura ocupa 70% da área, pés a 98%: recorta com folga pequena
        x, y, lado, _ = boneco["viewbox"]
        novo = f'viewBox="{x + 0.12 * lado:.1f} {y + 0.23 * lado:.1f} {0.76 * lado:.1f} {0.76 * lado:.1f}"'
        texto = re.sub(r'viewBox="[^"]*"', novo, texto, count=1)
    return Response(texto, media_type="image/svg+xml", headers={"cache-control": "no-cache"})


@rota.get("/vetor/efeito/{nome}")
def vetor_efeito(nome: str, p: float = 0.4):
    """Miniatura de um efeito animado (Banco de imagens)."""
    from fastapi.responses import Response

    from .servicos.vetor import efeitos
    if nome not in efeitos.EFEITOS:
        raise HTTPException(404, "Efeito não existe.")
    return Response(efeitos.previa_svg(nome, max(0.0, min(1.0, p))), media_type="image/svg+xml",
                    headers={"cache-control": "no-cache"})


@rota.get("/vetor/objetos")
def vetor_objetos() -> dict:
    """Biblioteca de objetos (na mão) e de efeitos animados."""
    from .servicos.vetor import efeitos, objetos
    return {"objetos": objetos.catalogo(), "prontos": objetos.prontos(),
            "efeitos": {k: {c: v for c, v in e.items() if c != "desenho"} for k, e in efeitos.EFEITOS.items()}}


_vetorizando: set[str] = set()


@rota.get("/vetor/arte")
def vetor_arte() -> dict:
    """Personagens com arte do canal e quantas cabeças vetoriais cada um já tem."""
    from .servicos.vetor import arte
    return {"personagens": arte.personagens(), "vetorizando": sorted(_vetorizando)}


@rota.get("/vetor/arte/{slug}/cabecas")
def vetor_arte_cabecas(slug: str) -> dict:
    from .servicos.vetor import arte
    man = arte.carregar(slug) if arte.SLUG_OK.match(slug) else None
    if not man:
        raise HTTPException(404, f"{slug}: cabeças ainda não vetorizadas.")
    return man


@rota.post("/vetor/arte/{slug}/cabecas")
async def vetor_arte_vetorizar(slug: str) -> dict:
    """Vetoriza a cabeça de cada desenho do personagem (leva de 10 s a 1 min)."""
    import asyncio

    from .servicos.vetor import arte
    if slug in _vetorizando:
        raise HTTPException(409, f"{slug}: já está vetorizando.")
    _vetorizando.add(slug)
    try:
        man = await asyncio.to_thread(arte.vetorizar_cabecas, slug)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(422, str(erro))
    finally:
        _vetorizando.discard(slug)
    return {"slug": slug, "cabecas": len(man["itens"]), "descartadas": man["descartados"],
            "expressoes": man["expressoes"]}


@rota.post("/vetor/arte/{slug}/bracos")
async def vetor_arte_bracos(slug: str) -> dict:
    """Braço + manga de cada lado, a partir do desenho neutro (uns 10 s)."""
    import asyncio

    from .servicos.vetor import arte
    chave = f"{slug}:bracos"
    if chave in _vetorizando:
        raise HTTPException(409, f"{slug}: já está vetorizando os braços.")
    _vetorizando.add(chave)
    try:
        man = await asyncio.to_thread(arte.vetorizar_bracos, slug)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(422, str(erro))
    finally:
        _vetorizando.discard(chave)
    return {"slug": slug, "lados": {l: {k: v for k, v in d.items() if k in ("junta", "sem_manga")}
                                   for l, d in man["lados"].items()}}


@rota.post("/vetor/arte/{slug}/roupa")
async def vetor_arte_roupa(slug: str) -> dict:
    """A roupa completa sem as mangas (fechada com linha reta; a manga por cima esconde)."""
    import asyncio

    from .servicos.vetor import arte
    chave = f"{slug}:roupa"
    if chave in _vetorizando:
        raise HTTPException(409, f"{slug}: já está vetorizando a roupa.")
    _vetorizando.add(chave)
    try:
        man = await asyncio.to_thread(arte.vetorizar_roupa, slug)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(422, str(erro))
    finally:
        _vetorizando.discard(chave)
    return {"slug": slug, "linhas_manga": man["linhas_manga"], "pernas": man.get("pernas", False)}


class AxilasMarcadas(BaseModel):
    e: list[float]
    d: list[float]


@rota.post("/vetor/arte/{slug}/axilas")
async def vetor_arte_axilas(slug: str, pedido: AxilasMarcadas) -> dict:
    """Axilas marcadas à mão (manga sem vão): grava e refaz braço + manga, roupa e pernas."""
    import asyncio

    from .servicos.vetor import arte
    chave = f"{slug}:roupa"
    if chave in _vetorizando:
        raise HTTPException(409, f"{slug}: já está vetorizando.")
    _vetorizando.add(chave)
    try:
        r = await asyncio.to_thread(arte.marcar_axilas, slug, {"e": pedido.e, "d": pedido.d})
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(422, str(erro))
    finally:
        _vetorizando.discard(chave)
    return {"slug": slug, "axilas": r["axilas"], "pernas": r["roupa"].get("pernas", False)}


@rota.post("/vetor/arte/{slug}/cabecas/{arquivo}/{acao}")
def vetor_arte_usar(slug: str, arquivo: str, acao: str) -> dict:
    """acao = nao-usar (tira da biblioteca, sem apagar) | usar (traz de volta)."""
    from .servicos.vetor import arte
    if acao not in ("usar", "nao-usar"):
        raise HTTPException(404, "Ação desconhecida.")
    try:
        man = (arte.usar if acao == "usar" else arte.nao_usar)(slug, arquivo)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(422, str(erro))
    return {"slug": slug, "cabecas": len(man["itens"]), "expressoes": man["expressoes"]}


@rota.get("/banco-imagens")
def banco_imagens(tipo: str = "", categoria: str = "", personagem: str = "", episodio: str = "",
                  busca: str = "") -> dict:
    from .servicos import banco_imagens as bi
    return bi.consultar(tipo, categoria, personagem, episodio, busca)


# --------------------------------------------------------------------------- #
# Portal de análises (aulas Criadores IA: continuaram assistindo, degrau da
# curva, normal do canal, prisão de views, ficha do experimento, cadência)
# --------------------------------------------------------------------------- #

class MetricaDoVideo(BaseModel):
    episodio_id: int
    data: str = ""
    views: int | None = None
    likes: int | None = None
    comentarios: int | None = None
    inscritos: int | None = None
    continuaram_pct: float | None = None
    duracao_media_s: float | None = None
    duracao_media_pct: float | None = None
    impressoes: int | None = None
    ctr: float | None = None
    compartilhamentos: int | None = None
    views_engajadas: int | None = None
    trafego_feed_pct: float | None = None


class CurvaDoVideo(BaseModel):
    episodio_id: int
    pontos: list[Any]


class FichaExperimento(BaseModel):
    variavel: str = ""
    hipotese: str = ""
    metrica_alvo: str = ""
    resultado_d2: str | None = None
    resultado_d7: str | None = None
    proximo_teste: str | None = None


def _youtube_id(eid: int) -> str:
    with banco.conectar() as con:
        r = con.execute("SELECT youtube_id FROM episodio WHERE id=?", (eid,)).fetchone()
    if not r:
        raise HTTPException(404, "Episódio não encontrado.")
    if not r["youtube_id"]:
        raise HTTPException(422, "Esse episódio ainda não tem vídeo no YouTube (youtube_id vazio).")
    return r["youtube_id"]


@rota.get("/analises")
def analises_painel() -> dict:
    from .servicos import analises
    return analises.painel()


@rota.post("/analises/metricas")
def analises_metricas(m: MetricaDoVideo) -> dict:
    """O que o Julio lê no Studio 48 h depois, digitado no portal (um vídeo por vez)."""
    from .servicos import analises, metricas
    vid = _youtube_id(m.episodio_id)
    data = (m.data or datetime.now().date().isoformat())[:10]
    base = {"video_id": vid, "episodio_id": m.episodio_id, "data": data, "views": m.views,
            "likes": m.likes, "comentarios": m.comentarios, "inscritos_ganhos": m.inscritos,
            "ctr": (m.ctr / 100 if m.ctr is not None and m.ctr > 1 else m.ctr)}
    if any(base[c] is not None for c in ("views", "likes", "comentarios", "inscritos_ganhos", "ctr")):
        metricas.registrar([base])
    analises.registrar_extra([{"video_id": vid, "data": data,
                               **m.model_dump(exclude={"episodio_id", "data", "views", "likes",
                                                       "comentarios", "inscritos", "ctr"})}])
    return {"ok": True}


@rota.post("/analises/curva")
def analises_curva(c: CurvaDoVideo) -> dict:
    from .servicos import analises
    return {"ok": True, "pontos": analises.registrar_curva(_youtube_id(c.episodio_id), c.pontos)}


@rota.get("/analises/experimento/{eid}")
def analises_experimento(eid: int) -> dict:
    from .servicos import analises
    return {"experimento": analises.experimento(eid), "variaveis": list(analises.VARIAVEIS)}


@rota.post("/analises/experimento/{eid}")
def analises_gravar_experimento(eid: int, ficha: FichaExperimento) -> dict:
    from .servicos import analises
    dados = {k: v for k, v in ficha.model_dump().items() if v is not None}
    return {"ok": True, "experimento": analises.gravar_experimento(eid, dados)}


@rota.get("/analises/vizinhos")
def analises_vizinhos(a: int, b: int) -> dict:
    from .servicos import analises
    return analises.vizinhos(a, b)


@rota.post("/analises/sincronizar")
async def analises_sincronizar(dias: int = 28) -> dict:
    """Coleta pela YouTube Analytics API (precisa da autorização de leitura uma vez)."""
    from .servicos import metricas_youtube
    try:
        return {"ok": True, **await asyncio.to_thread(metricas_youtube.sincronizar, dias)}
    except metricas_youtube.SemAutorizacao as erro:
        raise HTTPException(409, str(erro))


@rota.get("/episodios/{eid}/conferencia")
def episodio_conferencia(eid: int) -> dict:
    """Laudo automático do último render (ritmo, close, tela parada, buraco de som, volume)."""
    from .servicos import conferencia_video
    for pasta in sorted(config.EPISODIOS.glob(f"ep{eid:03d}-*")):
        laudo = conferencia_video.ler(pasta / "saida")
        if laudo:
            return {"conferencia": laudo}
    return {"conferencia": None}


# --------------------------------------------------------------------------- #
# Pedidos do público (os comentários sugerem, o Julio decide)
# --------------------------------------------------------------------------- #

class DecisaoPedidos(BaseModel):
    ids: list[str]
    tema: str = ""
    pilar: str = "Escola"


@rota.get("/publico/pedidos")
def publico_pedidos(bloqueados: bool = False) -> dict:
    from .servicos import metricas_youtube, pedidos_publico
    return {**pedidos_publico.grupos(bloqueados), "leitura_autorizada": metricas_youtube.tem_leitura_do_canal()}


@rota.post("/publico/coletar")
async def publico_coletar() -> dict:
    """Lê os comentários e liga sozinho os vídeos subidos pelo Studio aos episódios."""
    from .servicos import metricas_youtube, pedidos_publico
    try:
        ligados = await asyncio.to_thread(pedidos_publico.vincular_videos)
        r = await asyncio.to_thread(pedidos_publico.coletar)
    except metricas_youtube.SemAutorizacao as erro:
        raise HTTPException(409, str(erro))
    return {"ok": True, **r, "videos_ligados": ligados}


@rota.post("/publico/aprovar")
def publico_aprovar(d: DecisaoPedidos) -> dict:
    from .servicos import pedidos_publico
    return {"ok": True, **pedidos_publico.aprovar(d.ids, d.tema, d.pilar)}


@rota.post("/publico/descartar")
def publico_descartar(d: DecisaoPedidos) -> dict:
    from .servicos import pedidos_publico
    return {"ok": True, "descartados": pedidos_publico.descartar(d.ids)}


# --------------------------------------------------------------------------- #
# TikTok: rascunho na caixa de entrada (o Julio publica no app)
# --------------------------------------------------------------------------- #

@rota.get("/tiktok/estado")
def tiktok_estado() -> dict:
    from .servicos import tiktok
    return tiktok.estado()


@rota.get("/tiktok/conectar")
def tiktok_conectar() -> dict:
    from .servicos import tiktok
    return {"url": tiktok.link_de_login()}


@rota.get("/tiktok/retorno")
def tiktok_retorno(code: str = "", state: str = "", error: str = "", error_description: str = ""):
    """O site público (retorno.html) repassa para cá o código que o TikTok devolveu."""
    from fastapi.responses import HTMLResponse
    from .servicos import tiktok

    def pagina(titulo: str, texto: str) -> HTMLResponse:
        import html
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>TikTok</title>"
            "<body style='font-family:system-ui;max-width:560px;margin:60px auto;padding:0 20px'>"
            f"<h1>{html.escape(titulo)}</h1><p>{html.escape(texto)}</p>"
            "<p><a href='/#/analises'>Voltar ao estúdio</a></p></body>")

    if error:
        return pagina("TikTok não conectado", error_description or error)
    try:
        e = tiktok.receber_codigo(code, state)
    except ErroEstudio as erro:
        return pagina("TikTok não conectado", erro.mensagem if hasattr(erro, "mensagem") else str(erro))
    return pagina("TikTok conectado!", f"Conta: {e.get('conta') or 'ok'}. Pode fechar esta aba.")


@rota.post("/tiktok/enviar/{eid}")
async def tiktok_enviar(eid: int) -> dict:
    from .servicos import tiktok
    return {"ok": True, **await asyncio.to_thread(tiktok.enviar_rascunho, eid)}


@rota.get("/tiktok/legenda/{eid}")
def tiktok_legenda(eid: int) -> dict:
    from .servicos import tiktok
    return {"legenda": tiktok.legenda(eid)}


@rota.get("/tiktok/estatisticas")
async def tiktok_estatisticas() -> dict:
    from .servicos import tiktok
    return await asyncio.to_thread(tiktok.estatisticas)


# --------------------------------------------------------------------------- #
# Gerentes do estúdio (consultoria): o Gemini propõe, o Julio decide
# --------------------------------------------------------------------------- #

class AjustesConsultoria(BaseModel):
    ligada: bool = True
    intervalo_horas: int = 48
    busca_web: bool = True


class DecisaoProposta(BaseModel):
    nota: str = ""


@rota.get("/consultoria")
def consultoria_painel() -> dict:
    from .servicos import consultoria
    return consultoria.painel()


@rota.post("/consultoria/rodar")
async def consultoria_rodar() -> dict:
    from .servicos import consultoria
    return {"ok": True, **await consultoria.rodar()}


@rota.post("/consultoria/validar/{pid}")
async def consultoria_validar(pid: int) -> dict:
    from .servicos import consultoria
    return {"ok": True, **await asyncio.to_thread(consultoria.validar_proposta, pid)}


@rota.post("/consultoria/propostas/{pid}/{decisao}")
def consultoria_decidir(pid: int, decisao: str, d: DecisaoProposta | None = None) -> dict:
    from .servicos import consultoria
    return {"ok": True, **consultoria.decidir(pid, decisao, (d.nota if d else ""))}


@rota.post("/consultoria/ajustes")
def consultoria_ajustes(a: AjustesConsultoria) -> dict:
    from .servicos import consultoria
    config.salvar({"consultoria": {"ligada": a.ligada, "intervalo_horas": max(12, min(168, a.intervalo_horas)),
                                   "busca_web": a.busca_web}})
    return {"ok": True, "ajustes": consultoria.ajustes()}


@rota.get("/pilares")
def pilares_lista() -> dict:
    from .servicos import pilares
    return {"todos": list(pilares.todos()), "extras": pilares.extras()}


# --------------------------------------------------------------------------- #
# Docker do PC (ComfyUI): está na rede agora?
# --------------------------------------------------------------------------- #

class ControleDocker(BaseModel):
    modo: str | None = None                 # automatico | ligado | desligado
    horas: float | None = None              # com modo=ligado: por quanto tempo
    ocioso_min: int | None = None
    atelie_pode_ligar: bool | None = None


@rota.patch("/pc/controle")
def ajustar_docker_pc(c: ControleDocker) -> dict:
    """Ajustes › Docker do PC: o porteiro lê em até 1 minuto."""
    from datetime import datetime, timedelta
    from .servicos import pc_noturno
    atual = pc_noturno.controle()
    if c.modo is not None:
        if c.modo not in ("automatico", "ligado", "desligado"):
            raise HTTPException(400, "modo: automatico, ligado ou desligado")
        atual["modo"] = c.modo
        atual["ligado_ate"] = ((datetime.now().astimezone() + timedelta(hours=max(0.25, min(c.horas or 1, 12))))
                               .isoformat(timespec="minutes") if c.modo == "ligado" else None)
    if c.ocioso_min is not None:
        atual["ocioso_min"] = max(2, min(int(c.ocioso_min), 240))
    if c.atelie_pode_ligar is not None:
        atual["atelie_pode_ligar"] = bool(c.atelie_pode_ligar)
    return pc_noturno.salvar_controle(atual)


async def _servicos_do_pc() -> dict:
    """Cada serviço do Docker do PC responde? (consulta rápida, em paralelo)"""
    import os
    import httpx
    from .servicos import comfyui
    base = comfyui._url().rsplit(":", 1)[0]
    urls = {"comfyui": f"{comfyui._url()}/system_stats",
            "ouvido": (os.environ.get("ESTUDIO_OUVIDO_URL") or f"{base}:8190").rstrip("/") + "/saude",
            "voz": (os.environ.get("ESTUDIO_CHATTERBOX_URL") or f"{base}:8192").rstrip("/") + "/saude",
            "motor25d": (os.environ.get("ESTUDIO_MOTOR25D_URL") or f"{base}:8191").rstrip("/") + "/saude"}

    async def um(url):
        try:
            async with httpx.AsyncClient(timeout=3) as cli:
                return (await cli.get(url)).status_code == 200
        except Exception:
            return False
    r = await asyncio.gather(*(um(u) for u in urls.values()))
    return dict(zip(urls, r))


@rota.get("/pc")
async def estado_do_pc() -> dict:
    """No servidor 24 h vem do laço do pc_noturno (a cada minuto); no PC, testa o ComfyUI na hora."""
    from .servicos import comfyui, pc_noturno
    e = pc_noturno.estado()
    if not e["ativo"] or e["online"] is None:
        no_ar = await asyncio.to_thread(comfyui.no_ar)
        pc_noturno.marcar(no_ar)
        e = {**pc_noturno.estado(), "online": no_ar}
    return {**e, "controle": pc_noturno.controle(), "servicos": await _servicos_do_pc(),
            "demanda": pc_noturno.demanda()}
