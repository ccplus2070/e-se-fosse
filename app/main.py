"""Estúdio E Se Fosse — servidor do painel."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi import Header
from fastapi.responses import (FileResponse, HTMLResponse, JSONResponse,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import banco, config, seguranca
from .erros import ErroEstudio
from .servicos import biblioteca_som, direcao, elenco_audio, galeria, serie, voz

ESTATICO = Path(__file__).parent / "estatico"

app = FastAPI(title="Estúdio E Se Fosse", docs_url="/api/docs")

# Rede e tokens: ver app/seguranca.py (só nome local; token quando definido;
# o agente nunca apaga nem mexe em chave).
app.middleware("http")(seguranca.middleware)


# Atividade do agente (registrado depois = roda por fora): toda chamada do Grok
# à API, inclusive as negadas pela segurança, vai para o menu Integração.
@app.middleware("http")
async def _atividade_do_agente(pedido, seguir):
    import time as _t
    inicio = _t.perf_counter()
    resposta = await seguir(pedido)
    caminho = pedido.url.path
    from .servicos import atividade_agente
    # No servidor o painel do Julio também usa o token (rede): tela aberta no navegador fora de
    # /api/agente é o Julio, não o Grok, e não entra no console.
    do_navegador = atividade_agente.origem_do(pedido.headers.get("user-agent", "")) == "navegador"
    if caminho.startswith("/api/agente") or (caminho.startswith("/api/") and not do_navegador
                                             and getattr(pedido.state, "papel", "") == "agente"):
        try:
            rota = getattr(pedido.scope.get("route"), "path", "") or ""
            atividade_agente.registrar(
                pedido.method, caminho, resposta.status_code, int((_t.perf_counter() - inicio) * 1000),
                rota=rota, user_agent=pedido.headers.get("user-agent", ""),
                agente=pedido.headers.get("x-estudio-agente", ""), tarefa=pedido.headers.get("x-estudio-tarefa", ""))
        except Exception:
            pass                                   # registrar nunca derruba a chamada
    return resposta


@app.exception_handler(ErroEstudio)
def _erro_estudio(_pedido, exc: ErroEstudio) -> JSONResponse:
    return JSONResponse(exc.corpo(), status_code=exc.status)


async def _gerentes() -> None:
    """Gerentes do estúdio: rodam sozinhos a cada intervalo (padrão 48 h), sempre só propondo."""
    import asyncio
    import os
    if os.environ.get("ESTUDIO_SEM_ROTINAS") == "1" or "PYTEST_CURRENT_TEST" in os.environ:
        return
    from .servicos import consultoria
    asyncio.get_running_loop().create_task(consultoria.laco())


async def _atelie_do_elenco() -> None:
    """Ateliê: com o estúdio ocioso, melhora os personagens (desenho no PC) e deixa como proposta."""
    import asyncio
    import os
    if os.environ.get("ESTUDIO_SEM_ROTINAS") == "1" or "PYTEST_CURRENT_TEST" in os.environ:
        return
    from .servicos import atelie
    asyncio.get_running_loop().create_task(atelie.laco())


async def _pc_da_noite() -> None:
    """Servidor 24 h: confere a cada minuto se o PC (ComfyUI) está na rede para desenho e vídeo."""
    import asyncio
    import os
    from .servicos import pc_noturno
    if not pc_noturno.ativo() or "PYTEST_CURRENT_TEST" in os.environ:
        return
    asyncio.get_running_loop().create_task(pc_noturno.laco())


def _iniciar() -> None:
    from .servicos import registro
    seguranca.conferir_inicio()      # ESTUDIO_LAN sem token: não sobe
    registro.ligar()
    config.garantir_pastas()
    banco.iniciar()
    from .servicos import eventos
    from .servicos.fila import fila
    eventos.limpar()
    eventos.publicar("servidor.ligou", "Estúdio ligado.", "bom", dados={"boot_id": eventos.BOOT_ID})
    fila.recuperar()      # o que estava rodando quando o servidor caiu vira "interrompido"
    migrado = config.migrar()
    if migrado:
        texto = (f"Ajustes migrados para a versão {migrado['para']} "
                 f"(backup: {migrado['backup']}): {', '.join(migrado['mudou']) or 'nada mudou'}")
        registro.anotar(texto, "aviso", "ajustes")
        eventos.publicar("ajustes.migrados", texto, "aviso", dados=migrado)


# --------------------------------------------------------------------------- #
# Modelos de entrada
# --------------------------------------------------------------------------- #

from contextlib import asynccontextmanager


@asynccontextmanager
async def _vida(_app):
    """Ao ligar (substitui o on_event, que sai do FastAPI): prepara o estúdio e solta as rotinas."""
    _iniciar()
    await _gerentes()
    await _atelie_do_elenco()
    await _pc_da_noite()
    yield


app.router.lifespan_context = _vida


class NovoPersonagem(BaseModel):
    nome: str
    papel: str = ""
    descricao: str = ""
    nunca_faz: str = ""
    bordoes: str = ""
    prompt_arte: str = ""
    cor: str = "#FFC83D"
    mascote: bool = False


class NovoEpisodio(BaseModel):
    tema: str
    pilar: str = "Escola"
    elenco: list[str] = []
    origem: str = ""
    estilo: str = "2d"          # 2d (clássico) ou 2-5d (câmera 3D)
    modelo: str = "e-se-fosse"  # modelo de vídeo (app/servicos/modelos.py)


class Ajustes(BaseModel):
    dados: dict[str, Any]


class Segredo(BaseModel):
    nome: str
    valor: str


class Fala(BaseModel):
    personagem: str
    texto: str
    emocao: str = "neutro"


class ItemDirecao(BaseModel):
    cena: int
    linha: int
    acao: str = ""
    prompt: str = ""
    desligado: bool = False


class CorrecaoDirecao(BaseModel):
    linhas: list[ItemDirecao] = []


# --------------------------------------------------------------------------- #
# Personagens
# --------------------------------------------------------------------------- #

def _galeria_personagem(nome: str) -> dict:
    """Retratos que o personagem já tem, para a galeria da tela."""
    from .servicos.produtor import apelido

    pasta = config.PERSONAGENS / apelido(nome)
    if not pasta.exists():
        return {"retrato": None, "poses": [], "total": 0}

    def url(p) -> str:
        return f"/api/arquivo/personagens/{pasta.name}/{p.name}"

    imagens = sorted(p for p in pasta.glob("*.png") if not p.name.startswith("desenho-"))
    if not imagens:
        return {"retrato": None, "poses": [], "total": 0}

    # o retrato preferido é a folha de referência; senão, a primeira pose
    ref = pasta / "referencia.png"
    retrato = url(ref) if ref.exists() else url(imagens[0])
    poses = [{"nome": p.stem, "url": url(p)} for p in imagens
             if p.name not in ("referencia.png", "referencia-limpa.png")]
    return {"retrato": retrato, "poses": poses[:12], "total": len(poses)}


@app.get("/api/personagens")
def listar_personagens() -> list[dict]:
    with banco.conectar() as con:
        linhas = con.execute("SELECT * FROM personagem ORDER BY mascote DESC, nome").fetchall()
        aparicoes: dict[str, int] = {}
        for r in con.execute("SELECT elenco FROM episodio").fetchall():
            try:
                for nome in json.loads(r["elenco"] or "[]"):
                    aparicoes[nome] = aparicoes.get(nome, 0) + 1
            except json.JSONDecodeError:
                pass
    from .servicos.banco_imagens import sequencias_personagem

    provedor_voz = config.carregar()["voz"]["provedor"]
    saida = []
    for linha in banco.dics(linhas):
        perfil = elenco_audio.escolher_perfil(linha)
        linha["perfil_voz"] = perfil.como_dict()
        linha["tem_referencia_voz"] = (config.VOZES / f"{voz._apelido(linha['nome'])}.wav").is_file()
        if provedor_voz == "chatterbox":           # timbre da referência; sem ela, nasce do Edge na 1ª fala
            linha["voz_disponivel"] = ("Chatterbox · referência própria" if linha["tem_referencia_voz"]
                                       else "Chatterbox · timbre do Edge (crie a referência)")
        else:
            linha["voz_disponivel"] = (voz.VOZES_EDGE[voz.voz_edge_do_perfil(perfil)] if provedor_voz == "edge"
                                       else "Voz de referência" if linha["tem_referencia_voz"] else None)
        linha["tem_voz"] = bool(linha["voz_disponivel"])
        linha["episodios"] = aparicoes.get(linha["nome"], 0)
        linha.update(_galeria_personagem(linha["nome"]))
        linha["sequencias"] = sequencias_personagem(linha["nome"])
        if linha.get("arte_tipo") == "vetor":       # quem é vetor aparece como vai para o vídeo
            from urllib.parse import quote

            from .servicos.vetor.render import boneco_da_arte
            if boneco_da_arte(linha["nome"]) is not None:
                linha["retrato_imagem"] = linha.get("retrato")
                linha["retrato"] = f"/api/vetor/svg/{quote(linha['nome'])}?expressao=feliz&justo=true"
        saida.append(linha)
    return saida


@app.post("/api/personagens")
def criar_personagem(p: NovoPersonagem) -> dict:
    ts = banco.agora()
    with banco.conectar() as con:
        existe = con.execute("SELECT id FROM personagem WHERE nome = ?", (p.nome,)).fetchone()
        if existe:
            raise HTTPException(409, f"Já existe um personagem chamado {p.nome}.")
        cur = con.execute(
            "INSERT INTO personagem (nome, papel, descricao, nunca_faz, bordoes, prompt_arte, cor, mascote, criado_em)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (p.nome, p.papel, p.descricao, p.nunca_faz, p.bordoes, p.prompt_arte, p.cor, int(p.mascote), ts))
        novo = con.execute("SELECT * FROM personagem WHERE id = ?", (cur.lastrowid,)).fetchone()
    dados = banco.dic(novo) or {}
    dados["perfil_voz"] = elenco_audio.escolher_perfil(dados).como_dict()
    return dados


@app.post("/api/personagens/{pid}/voz")
async def escalar_voz(pid: int) -> dict:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE id = ?", (pid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Personagem não encontrado.")
    return await voz.escalar_personagem(banco.dic(linha) or {})


@app.post("/api/personagens/{pid}/arte")
def desenhar_personagem(pid: int) -> dict:
    """Gera (ou completa) o kit de desenhos do personagem."""
    from .servicos import imagem_ia
    from .servicos.produtor import apelido

    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE id = ?", (pid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Personagem não encontrado.")
    dados = banco.dic(linha) or {}
    pasta = config.PERSONAGENS / apelido(dados["nome"])
    try:
        return imagem_ia.kit_personagem(dados, pasta,
                                        poses=("neutro", "feliz", "panico", "surpresa"),
                                        bocas=("A", "D"))
    except imagem_ia.ErroImagem as erro:
        raise HTTPException(503, str(erro))


@app.post("/api/personagens/{pid}/angulos", status_code=202)
def angulos_personagem(pid: int, refazer: bool = False) -> dict:
    """Kit de ângulos para o 2,5D (3/4, perfil, costas), no ComfyUI do PC, em segundo plano."""
    import asyncio as _a
    from .servicos import angulos, tarefas
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE id = ?", (pid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Personagem não encontrado.")
    dados = banco.dic(linha) or {}

    async def fazer():
        return await _a.to_thread(angulos.gerar, dados, None, refazer)
    return {"ok": True, "tarefa": tarefas.rodar(f"angulos-{pid}", f"Ângulos de {dados['nome']}", fazer)}


# --------------------------------------------------------------------------- #
# Ateliê do elenco
# --------------------------------------------------------------------------- #

class PedidoAtelie(BaseModel):
    personagem: str
    tipo: str                    # angulo | boca | sequencia | refazer
    alvo: str
    nota: str = ""


def _url_atelie(p: dict) -> dict:
    from .servicos import atelie
    from .servicos.produtor import apelido
    atual = atelie.pasta_personagem(p["personagem"]) / p["destino"]
    return {**p, "url": f"/api/arquivo/atelie/propostas/{p['arquivo']}",
            "atual": f"/api/arquivo/personagens/{apelido(p['personagem'])}/{p['destino']}" if atual.exists() else None,
            "frente": f"/api/arquivo/personagens/{apelido(p['personagem'])}/neutro-A.png"}


@app.get("/api/atelie")
def ver_atelie() -> dict:
    """Tudo da aba Ateliê: o que cada personagem tem e falta, a fila, as propostas e o estado."""
    from .servicos import atelie
    from .servicos.produtor import apelido
    r = atelie.resumo()
    elenco = atelie.elenco_do_banco()
    inv = []
    for p in elenco.values():
        i = atelie.inventario(p)
        if i["tem_frente"] and p["nome"].lower() != "narrador":
            i["retrato"] = f"/api/arquivo/personagens/{apelido(p['nome'])}/neutro-A.png"
            inv.append(i)
    r["propostas"] = [_url_atelie(p) for p in r["propostas"]]
    r["decididas"] = [_url_atelie(p) for p in r["decididas"]]
    r["personagens"] = sorted(inv, key=lambda i: i["completo"])
    return r


@app.post("/api/atelie/pedidos", status_code=201)
def pedir_atelie(p: PedidoAtelie) -> dict:
    from .servicos import atelie
    if p.personagem not in atelie.elenco_do_banco():
        raise HTTPException(404, "Personagem não encontrado.")
    try:
        return atelie.pedir(p.personagem, p.tipo, p.alvo, origem="painel", nota=p.nota)
    except ValueError as erro:
        raise HTTPException(400, str(erro))


@app.post("/api/atelie/planejar")
def planejar_atelie() -> dict:
    from .servicos import atelie
    return {"novos": atelie.planejar(list(atelie.elenco_do_banco().values()))}


@app.post("/api/atelie/agora", status_code=202)
def atelie_agora() -> dict:
    """Desenha o próximo item da fila já (sem esperar o estúdio ficar ocioso)."""
    import asyncio as _a
    from .servicos import atelie, pc_noturno, tarefas
    pc_noturno.pedir_pc("ateliê do elenco", ("comfyui",))

    async def fazer():
        return await _a.to_thread(atelie.trabalhar_um, atelie.elenco_do_banco())
    return {"ok": True, "tarefa": tarefas.rodar("atelie-agora", "Ateliê: próximo item", fazer)}


@app.post("/api/atelie/propostas/{pid}/{acao}")
def decidir_atelie(pid: str, acao: str, request: Request) -> dict:
    from .servicos import atelie
    if getattr(request.state, "papel", "") == "agente":
        raise ErroEstudio(403, "ATELIE_SO_JULIO", "Só o Julio aprova as artes do elenco.",
                          "Peça ao Julio, no painel (Elenco › Ateliê).")
    try:
        return _url_atelie(atelie.decidir(pid, acao, "painel"))
    except KeyError:
        raise HTTPException(404, "Proposta não encontrada.")
    except ValueError as erro:
        raise HTTPException(400, str(erro))


@app.delete("/api/atelie/fila/{tid}")
def tirar_da_fila_atelie(tid: str) -> dict:
    from .servicos import atelie
    d = atelie.ler()
    d["fila"] = [t for t in d["fila"] if t["id"] != tid]
    atelie.gravar(d)
    return {"ok": True}


class AjustesAtelie(BaseModel):
    ligado: bool | None = None
    ocioso_min: int | None = Field(None, ge=1, le=600)
    horario: str | None = Field(None, pattern=r"^\d\d:\d\d-\d\d:\d\d$")
    limite_dia: int | None = Field(None, ge=0, le=500)
    auto_aprovar: bool | None = None
    nota_auto: float | None = Field(None, ge=0, le=10)


@app.patch("/api/atelie/ajustes")
def ajustar_atelie(a: AjustesAtelie) -> dict:
    from .servicos import atelie
    cfg = config.carregar()
    cfg["atelie"] = {**atelie.ajustes(), **{k: v for k, v in a.model_dump().items() if v is not None}}
    config.salvar(cfg)
    return atelie.ajustes()


class AmostraPersonagem(BaseModel):
    texto: str = Field(min_length=1, max_length=400)
    voz_edge: str | None = None
    voz_sexo: str | None = None
    voz_idade: str | None = None


@app.get("/api/personagens/vozes")
def opcoes_voz_personagem() -> dict:
    return {"edge": voz.VOZES_EDGE, "provedor": config.carregar()["voz"]["provedor"]}


@app.post("/api/personagens/{pid}/ouvir")
async def ouvir_personagem(pid: int, fala: AmostraPersonagem) -> dict:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE id = ?", (pid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Personagem não encontrado.")
    dados = banco.dic(linha) or {}
    if fala.voz_edge and fala.voz_edge not in voz.VOZES_EDGE:
        raise HTTPException(422, "Escolha uma voz Edge da lista.")
    dados.update(fala.model_dump(exclude={"texto"}, exclude_none=True))
    perfil = elenco_audio.escolher_perfil(dados)
    texto = fala.texto
    if perfil.especie != "humano":
        texto = elenco_audio.fala_de_animal(texto, perfil.especie)["texto"]
    destino = config.VOZES / "testes" / f"{voz._apelido(dados['nome'])}.mp3"
    try:
        resultado = await voz.falar(texto, perfil, destino,
                                    voice_id=voz._apelido(dados["nome"]),
                                    provedor="edge" if perfil.voz_edge else None,
                                    entonacao=voz.entonacao_da_fala({"intensidade": 4}))
    except voz.ErroVoz as erro:
        raise HTTPException(503, str(erro))
    return {"url": f"/api/audio/vozes/testes/{destino.name}",
            "provedor": resultado["provedor"], "voz": resultado.get("voz"),
            "aviso": resultado.get("aviso")}


# --------------------------------------------------------------------------- #
# Episódios
# --------------------------------------------------------------------------- #

PASSOS = ["Tema", "Roteiro", "Vozes", "Cenas", "Montagem", "Prévia", "Publicar"]


@app.get("/api/modelos")
def listar_modelos() -> list[dict]:
    from .servicos import modelos
    return modelos.lista_publica()


@app.get("/api/episodios")
def listar_episodios(modelo: str | None = None) -> list[dict]:
    from .servicos import debate_roteiro, modelos
    with banco.conectar() as con:
        if modelo:
            linhas = con.execute("SELECT * FROM episodio WHERE modelo = ? ORDER BY alterado_em DESC",
                                 (modelos.validar_ou_400(modelo),)).fetchall()
        else:
            linhas = con.execute("SELECT * FROM episodio ORDER BY alterado_em DESC").fetchall()
    saida = []
    for ep in banco.dics(linhas):
        ep["elenco"] = json.loads(ep["elenco"] or "[]")
        ep["passo_nome"] = PASSOS[min(ep["passo"], len(PASSOS)) - 1]
        ep["total_passos"] = len(PASSOS)
        debate = debate_roteiro.ler(ep["id"]) or {}
        ep["nota_ia"] = debate.get("nota_final")          # nota da discussão Gemini x Claude
        ep["debate_ia"] = f"{debate['autor']} × {debate['revisor']}" if debate.get("autor") else ""
        ep["alteracao_ia"] = debate.get("alteracao_pct") if debate.get("reescrita_usada") else (0 if debate else None)
        ep["decisao_ia"] = debate.get("decisao") or ""
        ep["mesa_ao_vivo"] = bool(debate.get("ao_vivo"))
        saida.append(ep)
    return saida


@app.post("/api/episodios")
def criar_episodio(e: NovoEpisodio) -> dict:
    from .servicos import episodios
    ep, _avisos = episodios.criar(e.tema, e.pilar, e.elenco, e.origem, estilo=e.estilo, modelo=e.modelo)
    return ep


class NovaNovelinha(NovoEpisodio):
    # o plano e a trava do completo vivem em serie.py: a faixa é a mesma lá
    episodios: int = Field(serie.MAX_EPISODIOS, ge=serie.MIN_EPISODIOS, le=serie.MAX_EPISODIOS)


@app.post("/api/novelinhas")
async def criar_novelinha(n: NovaNovelinha) -> dict:
    """Planeja a série e cria um episódio por degrau (até cinco).

    Cada episódio fecha a própria piada e termina na pergunta do seguinte; o
    último fecha a história. Depois de produzidos, o completo só junta a série
    inteira, na ordem (a trava fica em serie.pode_juntar).
    """
    from .servicos import episodios, roteirista
    try:
        criados, plano = await episodios.criar_novelinha(
            n.tema, episodios=n.episodios, pilar=n.pilar, elenco=n.elenco, origem=n.origem, estilo=n.estilo)
    except (roteirista.ErroRoteiro, serie.ErroSerie) as erro:
        # aqui o plano é pedido na hora: sem provedor de roteiro (ou com plano
        # torto) a tela precisa do motivo, não de um 500 sem texto
        raise ErroEstudio(502, "SERIE_NAO_PLANEJADA", str(erro),
                          "Confira o provedor de roteiro em Ajustes e tente de novo.") from erro
    return {"plano": plano,
            "episodios": [{"id": e["id"], "tema": e["tema"],
                           "serie_numero": e["serie_numero"]} for e in criados]}


class PedidoProducao(BaseModel):
    rascunho: bool = True
    longo: bool = False
    estilo: str | None = None   # sem estilo: o do episódio


@app.post("/api/episodios/{eid}/produzir")
async def produzir_episodio(eid: int, p: PedidoProducao) -> dict:
    """Põe o episódio na fila e devolve o trabalho para acompanhar."""
    from .servicos import modelos, trabalhos
    ep = _episodio_ou_404(eid)
    modelos.exigir_pronto(ep.get("modelo"))   # modelo em construção: 409 antes de tudo
    await trabalhos.conferir_licencas(eid)          # sem rascunho: toda produção é a final (1080p)
    t, ja = trabalhos.pedir_producao(eid, False, p.longo, p.estilo)
    return {"ja_na_fila": True, **t.como_dict()} if ja else t.como_dict()


class Decisao(BaseModel):
    nota: str = ""


@app.get("/api/episodios/{eid}/checkpoints")
def ver_checkpoints(eid: int) -> dict:
    from .servicos import checkpoints
    _episodio_ou_404(eid)
    return {"checkpoints": checkpoints.listar(eid)}


@app.post("/api/episodios/{eid}/checkpoints/{etapa}/{acao}")
def decidir_checkpoint(eid: int, etapa: str, acao: str, d: Decisao, request: Request) -> dict:
    """Aprovar/reprovar pela tela. Etapas "só Julio" pedem o token humano
    quando o estúdio tem tokens; sem tokens (uso local), o painel é o Julio."""
    from .servicos import checkpoints
    _episodio_ou_404(eid)
    if acao not in ("aprovar", "reprovar"):
        raise HTTPException(400, "Use aprovar ou reprovar.")
    return checkpoints.decidir(eid, etapa, acao == "aprovar",
                               getattr(request.state, "papel", "painel"), d.nota)


@app.get("/api/trabalhos")
def listar_trabalhos() -> dict:
    from .servicos.fila import fila
    return {"trabalhos": fila.listar(), "ativos": len(fila.ativos())}


@app.get("/api/trabalhos/{tid}")
def ver_trabalho(tid: int) -> dict:
    from .servicos.fila import fila
    t = fila.ver(tid)
    if t is None:
        raise HTTPException(404, "Trabalho não encontrado.")
    return t.como_dict()


@app.delete("/api/trabalhos/{tid}")
def cancelar_trabalho(tid: int) -> dict:
    from .servicos.fila import fila
    return {"cancelado": fila.cancelar(tid)}


@app.get("/api/episodios/{eid}/direcao")
def ver_direcao(eid: int) -> dict:
    """A ação que o diretor escolheu para cada fala, com as correções salvas."""
    _episodio_ou_404(eid)
    mapa = direcao.retrato(eid)
    if not mapa["tem_roteiro"]:
        mapa["aviso"] = ("Este episódio ainda não tem roteiro. Escreva o roteiro aqui "
                         "para revisar a direção antes de produzir.")
    return mapa


@app.put("/api/episodios/{eid}/direcao")
def corrigir_direcao(eid: int, corpo: CorrecaoDirecao) -> dict:
    """Guarda a correção de cada fala (outra ação, outro prompt, ou sem imagem)."""
    _episodio_ou_404(eid)
    if not direcao.ler_roteiro(eid):
        raise HTTPException(400, "Escreva o roteiro antes de corrigir a direção.")
    salvas = direcao.gravar_ajustes(eid, [l.model_dump() for l in corpo.linhas])
    mapa = direcao.retrato(eid)
    mapa["salvas"] = salvas
    return mapa


class PedidoRoteiro(BaseModel):
    pedido: str = ""


@app.get("/api/episodios/{eid}/mesa")
def mesa_das_ias(eid: int) -> dict:
    """A conversa das IAs sobre o roteiro e a direção (gravada a cada fala: serve ao vivo)."""
    from .servicos import debate_roteiro
    return debate_roteiro.ler(eid) or {"mensagens": [], "ao_vivo": False}


@app.post("/api/episodios/{eid}/roteiro", status_code=202)
async def escrever_roteiro(eid: int, corpo: PedidoRoteiro | None = None) -> dict:
    """Escreve (ou refaz) o roteiro EM SEGUNDO PLANO: pode sair da tela que continua.

    Sem pedido, usa o motivo da última reprovação. O painel acompanha por
    `roteiro_tarefa` no detalhe do episódio."""
    from .servicos import episodios, tarefas
    _episodio_ou_404(eid)
    pedido = corpo.pedido if corpo else ""
    return {"ok": True, "tarefa": tarefas.rodar(f"roteiro-{eid}", f"Roteiro do episódio {eid}",
                                                lambda: episodios.escrever_roteiro(eid, pedido=pedido),
                                                episodio_id=eid)}


class Consideracoes(BaseModel):
    texto: str = ""


class MarcaChecagem(BaseModel):
    marcado: bool


@app.get("/api/episodios/{eid}/antes-de-publicar")
def ver_antes_de_publicar(eid: int) -> dict:
    """A lista anti-desmonetização deste vídeo: o que já está conferido e o que precisa de você."""
    from .servicos import antes_de_publicar
    try:
        return antes_de_publicar.conferir(eid)
    except ValueError as erro:
        raise HTTPException(404, str(erro))


@app.put("/api/episodios/{eid}/antes-de-publicar/{item}")
def marcar_antes_de_publicar(eid: int, item: str, m: MarcaChecagem) -> dict:
    from .servicos import antes_de_publicar
    try:
        return antes_de_publicar.marcar(eid, item, m.marcado)
    except ValueError as erro:
        raise HTTPException(400, str(erro))


class MudancaMelhoria(BaseModel):
    texto: str | None = None
    estado: str | None = None


@app.get("/api/episodios/{eid}/revisao")
def ver_revisao(eid: int) -> dict:
    """A aba Revisão: as considerações do Julio e as instruções que os vídeos novos seguem."""
    from .servicos import revisoes
    _episodio_ou_404(eid)
    return revisoes.da_vez(eid)


@app.put("/api/episodios/{eid}/consideracoes")
def salvar_consideracoes(eid: int, c: Consideracoes) -> dict:
    from .servicos import revisoes
    _episodio_ou_404(eid)
    revisoes.salvar_consideracoes(eid, c.texto)
    return revisoes.da_vez(eid)


@app.post("/api/episodios/{eid}/consideracoes/transformar")
async def transformar_consideracoes(eid: int) -> dict:
    """A IA tira melhorias gerais das considerações (leva uns segundos)."""
    from .servicos import revisoes
    _episodio_ou_404(eid)
    try:
        novas = await revisoes.transformar(eid)
    except revisoes.ErroRevisao as erro:
        raise HTTPException(400, str(erro)) from None
    return {**revisoes.da_vez(eid), "novas": novas}


@app.post("/api/episodios/{eid}/refazer-com-melhorias", status_code=202)
async def refazer_com_melhorias(eid: int) -> dict:
    """Mesma história, roteiro reescrito com as melhorias; o vídeo e os desenhos antigos ficam em
    versao-anterior/. O roteiro novo fica PENDENTE: quem manda produzir é o Julio."""
    from .servicos import episodios, tarefas
    base, consideracoes = episodios.preparar_refazer(eid)
    return {"ok": True, "tarefa": tarefas.rodar(
        f"roteiro-{eid}", f"Refazer o episódio {eid} com as melhorias",
        lambda: episodios.escrever_roteiro(eid, pedido=consideracoes, base=base), episodio_id=eid)}


@app.get("/api/melhorias")
def ver_melhorias(modelo: str | None = None) -> dict:
    """As instruções valendo de um modelo (sem parâmetro: E se fosse?)."""
    from .servicos import modelos, revisoes
    mid = modelos.validar_ou_400(modelo)
    lista = revisoes.valendo(mid)
    conta = {e: sum(1 for r in lista if r.get("estado") == e) for e in ("ativa", "desligada", "programacao", "programada")}
    return {"instrucoes": lista, "contagem": conta, "modelo": mid,
            "no_prompt": {p: revisoes.ids_ativos(p, mid) for p in revisoes.AGENTES}}


@app.get("/api/melhorias/historico")
def historico_melhorias(limite: int = 300) -> dict:
    from .servicos import revisoes
    return {"historico": revisoes.historico(max(1, min(limite, 2000))),
            "excluidas": [r for r in revisoes.regras() if r.get("estado") == "excluida"]}


@app.patch("/api/melhorias/{rid}")
def mudar_melhoria(rid: str, m: MudancaMelhoria) -> dict:
    """Editar o texto, ligar/desligar, excluir ou restaurar (estado "ativa") uma instrução."""
    from .servicos import revisoes
    try:
        r = None
        if m.texto is not None:
            r = revisoes.editar(rid, m.texto)
        if m.estado is not None:
            r = revisoes.mudar_estado(rid, m.estado)
    except ValueError as erro:
        raise HTTPException(400, str(erro)) from None
    if r is None:
        raise HTTPException(400, "Mande texto ou estado.")
    return r


class PedidoDesenho(BaseModel):
    rascunho: bool = True
    refazer: bool = False


def _roteiro_e_pasta(eid: int) -> tuple[dict, Path]:
    from .servicos import produtor

    ep = _episodio_ou_404(eid)
    roteiro = direcao.ler_roteiro(eid)
    if not roteiro:
        try:
            roteiro = json.loads(ep.get("roteiro") or "{}")
        except json.JSONDecodeError:
            roteiro = {}
    if not roteiro.get("cenas"):
        raise HTTPException(400, "Este episódio ainda não tem roteiro. Escreva o roteiro "
                                 "(Episódios › Direção) antes de chamar o Desenhista.")
    pasta = config.EPISODIOS / f"ep{eid:03d}-{produtor.apelido(roteiro.get('titulo', ''))[:40]}"
    return roteiro, pasta


@app.post("/api/episodios/{eid}/desenhar")
async def chamar_desenhista(eid: int, p: PedidoDesenho) -> dict:
    """Põe o Desenhista na fila: folhas do elenco e 1 desenho por
    personagem por cena, no ComfyUI, com autoconferência e redesenho."""
    from .servicos import trabalhos
    return trabalhos.pedir_desenhista(eid, p.rascunho, p.refazer).como_dict()


class PedidoLaboratorio(BaseModel):
    cena: dict | None = None
    exemplo: str | None = None
    etapa: str = "folha"


@app.get("/api/laboratorio/exemplos")
def laboratorio_exemplos() -> dict:
    """NOVO. Cenas de exemplo do motor de desenho (pena) para rodar no Laboratório."""
    from .servicos.pena import laboratorio
    return {"exemplos": laboratorio.exemplos()}


@app.post("/api/laboratorio/render")
async def laboratorio_render(p: PedidoLaboratorio) -> dict:
    """NOVO. Põe na fila uma cena (colada ou de exemplo) até ficha, folha, teste de 10 s ou prévia.
    Valida antes: cena com erro volta 400 com a lista em detalhes.erros. Não faz o vídeo final.
    async: a fila precisa do loop do servidor para começar o trabalho."""
    from .servicos.pena import laboratorio
    t = laboratorio.pedir(p.cena, p.exemplo, p.etapa)
    return {"lid": t.parametros["lid"], "trabalho": t.como_dict()}


@app.get("/api/laboratorio/{lid}")
def laboratorio_resultado(lid: str) -> dict:
    """NOVO. Arquivos prontos e avisos de uma cena do Laboratório."""
    from .servicos.pena import laboratorio
    return laboratorio.resultado(lid)


@app.get("/api/laboratorio/{lid}/arquivo/{nome}")
def laboratorio_arquivo(lid: str, nome: str):
    """NOVO. Ficha, folha (png), teste ou prévia (mp4) de uma cena do Laboratório."""
    from .servicos.pena import laboratorio
    alvo = laboratorio.arquivo(lid, nome)
    tipo = "video/mp4" if alvo.suffix == ".mp4" else "image/png"
    return FileResponse(alvo, media_type=tipo, headers={"Cache-Control": "no-store"})


@app.get("/api/episodios/{eid}/desenhos")
def ver_desenhos(eid: int) -> dict:
    """NOVO. O laudo do Desenhista: o que passou, o que reprovou e o que
    ficou pendente para o Diretor de arte olhar."""
    _roteiro, pasta = _roteiro_e_pasta(eid)
    alvo = pasta / "desenhos" / "laudo-desenhista.json"
    if not alvo.exists():
        raise HTTPException(404, "O Desenhista ainda não rodou neste episódio. "
                                 "Use POST /api/episodios/{id}/desenhar.")
    return json.loads(alvo.read_text("utf-8"))


def _episodio_ou_404(eid: int) -> dict:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
    if linha is None:
        raise HTTPException(404, "Episódio não encontrado.")
    return banco.dic(linha) or {}


@app.get("/api/episodios/{eid}/audio")
def mapa_audio(eid: int) -> dict:
    """Direção de áudio do episódio, decidida pelo app."""
    with banco.conectar() as con:
        ep = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
        elenco = banco.dics(con.execute("SELECT * FROM personagem").fetchall())
    if ep is None:
        raise HTTPException(404, "Episódio não encontrado.")
    # A produção grava as cenas direto no roteiro; o revisado no painel também.
    try:
        roteiro = json.loads(ep["roteiro"] or "{}")
    except json.JSONDecodeError:
        roteiro = {}
    roteiro = direcao.ler_roteiro(eid) or roteiro
    cenas = roteiro.get("cenas") or (roteiro.get("short") or {}).get("cenas") or []
    if not cenas:
        return {"vazio": True, "aviso": "Escreva o roteiro primeiro."}
    mapa = elenco_audio.dirigir_episodio(cenas, {p["nome"]: p for p in elenco})
    mapa["som"] = biblioteca_som.plano_de_som(mapa)
    return mapa


# --------------------------------------------------------------------------- #
# Som
# --------------------------------------------------------------------------- #

@app.get("/api/som/situacao")
def situacao_som() -> dict:
    return biblioteca_som.situacao()


@app.get("/api/audio/{caminho:path}")
def servir_audio(caminho: str, range: str | None = Header(default=None)):
    return _servir(caminho, range)


# --------------------------------------------------------------------------- #
# Galeria
# --------------------------------------------------------------------------- #

@app.get("/api/galeria")
def ver_galeria() -> dict:
    return {"resumo": galeria.resumo(), "episodios": galeria.listar(),
            "arquivados": galeria.listar_arquivados()}


@app.post("/api/galeria/{pasta}/arquivar")
def arquivar_episodio(pasta: str) -> dict:
    """Tira da galeria sem apagar. Dá para restaurar depois."""
    try:
        return galeria.arquivar(pasta)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(400, str(erro))


@app.post("/api/galeria/{pasta}/restaurar")
def restaurar_episodio(pasta: str) -> dict:
    try:
        return galeria.restaurar(pasta)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except FileExistsError as erro:
        raise HTTPException(409, str(erro))
    except ValueError as erro:
        raise HTTPException(400, str(erro))


@app.delete("/api/galeria/{pasta}")
def apagar_episodio(pasta: str, confirmar: str = "", arquivado: bool = False) -> dict:
    """Apaga de vez. Exige confirmar=sim, porque não dá para desfazer."""
    if confirmar != "sim":
        raise HTTPException(400, "Apagar é definitivo: envie confirmar=sim.")
    try:
        return galeria.apagar(pasta, do_arquivo=arquivado)
    except FileNotFoundError as erro:
        raise HTTPException(404, str(erro))
    except ValueError as erro:
        raise HTTPException(400, str(erro))


@app.get("/api/arquivo/{caminho:path}")
def servir_arquivo(caminho: str, range: str | None = Header(default=None)):
    """Serve vídeo, capa ou áudio de dentro de dados/, com suporte a seek."""
    return _servir(caminho, range)


# /api/arquivo entrega SÓ mídia. Lista do que pode sair (não do que não pode):
# antes, dados/youtube-token.json, o banco e os backups de Ajustes saíam para
# qualquer um que alcançasse o painel. .json só dos laudos e roteiros dentro
# destas pastas; arquivo começado por "." e "youtube-*" nunca.
_MIDIA = {".mp4": "video/mp4", ".webm": "video/webm", ".png": "image/png",
          ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".wav": "audio/wav", ".mp3": "audio/mpeg"}
_JSON_PERMITIDO_EM = {"episodios", "personagens", "radar"}


def _pode_servir(alvo: Path, base: Path) -> bool:
    if not alvo.is_relative_to(base) or not alvo.is_file():
        return False
    partes = alvo.relative_to(base).parts
    nome = alvo.name.lower()
    if any(p.startswith(".") for p in partes) or nome.startswith("youtube-"):
        return False
    if alvo.suffix.lower() in _MIDIA:
        return True
    if alvo.suffix.lower() == ".svg":                # só os vetores que o próprio estúdio gera
        return len(partes) > 1 and partes[0] == "vetores"
    return alvo.suffix.lower() == ".json" and len(partes) > 1 and partes[0] in _JSON_PERMITIDO_EM


def _servir(caminho: str, intervalo: str | None = None):
    """Serve o arquivo. Vídeo precisa de 'Range' para o navegador poder
    avançar, pausar e tocar o áudio sem engasgar."""
    base = config.DADOS.resolve()
    alvo = (config.DADOS / caminho).resolve()
    # is_relative_to e não startswith: "dados-velhos/" começa com "dados".
    if not _pode_servir(alvo, base):
        raise HTTPException(404, "Arquivo não encontrado.")

    tipos = {**_MIDIA, ".json": "application/json", ".svg": "image/svg+xml"}
    tipo = tipos.get(alvo.suffix.lower(), "application/octet-stream")
    tamanho = alvo.stat().st_size

    if not intervalo or not intervalo.startswith("bytes="):
        cabecalhos = {"accept-ranges": "bytes", "cache-control": "no-cache"}
        if tipo == "image/svg+xml":       # SVG aberto direto no navegador não roda script
            cabecalhos["content-security-policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return FileResponse(alvo, media_type=tipo, headers=cabecalhos)

    try:
        pedaco = intervalo.split("=", 1)[1].split(",")[0]
        ini_txt, _, fim_txt = pedaco.partition("-")
        inicio = int(ini_txt) if ini_txt else 0
        fim = int(fim_txt) if fim_txt else tamanho - 1
    except ValueError:
        raise HTTPException(416, "Range inválido.")
    inicio = max(0, min(inicio, tamanho - 1))
    fim = max(inicio, min(fim, tamanho - 1))

    def ler():
        restante = fim - inicio + 1
        with open(alvo, "rb") as f:
            f.seek(inicio)
            while restante > 0:
                bloco = f.read(min(1024 * 256, restante))
                if not bloco:
                    break
                restante -= len(bloco)
                yield bloco

    return StreamingResponse(
        ler(), status_code=206, media_type=tipo,
        headers={"content-range": f"bytes {inicio}-{fim}/{tamanho}",
                 "accept-ranges": "bytes",
                 "content-length": str(fim - inicio + 1),
                 "cache-control": "no-cache"})


# --------------------------------------------------------------------------- #
# Ajustes
# --------------------------------------------------------------------------- #

@app.get("/api/ajustes")
def ler_ajustes() -> dict:
    cfg = config.carregar()
    cfg["_segredos"] = {n: config.tem_segredo(n)
                        for n in ("gemini", "gemini_gratis", "deepseek", "elevenlabs", "anthropic", "voicestudio", "youtube", "xai")}
    return cfg


@app.put("/api/ajustes")
def gravar_ajustes(a: Ajustes) -> dict:
    return config.salvar(a.dados)


@app.put("/api/ajustes/segredo")
def gravar_segredo(s: Segredo) -> dict:
    if not config.guardar_segredo(s.nome, s.valor):
        raise HTTPException(500, "Não consegui gravar no cofre do Windows.")
    return {"ok": True, "nome": s.nome}


@app.get("/api/diagnostico")
async def ver_diagnostico() -> dict:
    """O que está funcionando de verdade, testado agora."""
    from .servicos import diagnostico
    return await diagnostico.tudo()


@app.get("/api/gastos")
def ver_gastos() -> dict:
    """O que o registrar_gasto contou: hoje, teto, total e por episódio."""
    from .servicos import gastos
    return gastos.resumo()


@app.get("/api/ajustes/testar-voz")
async def testar_voz() -> dict:
    return await voz.testar_provedor()


@app.get("/api/estado")
def estado() -> dict:
    cfg = config.carregar()
    with banco.conectar() as con:
        eps = con.execute("SELECT COUNT(*) n FROM episodio").fetchone()["n"]
        pers = con.execute("SELECT COUNT(*) n FROM personagem").fetchone()["n"]
        fila = con.execute(
            "SELECT COUNT(*) n FROM episodio WHERE publicar_em IS NOT NULL").fetchone()["n"]
    som = biblioteca_som.situacao()
    return {
        "canal": cfg["canal"],
        "episodios": eps,
        "personagens": pers,
        "fila_agendada": fila,
        "fila_minima": cfg["canal"]["fila_minima_dias"],
        "som_percentual": som["percentual"],
        "som_faltando": len(som["faltando"]),
        "voz_provedor": cfg["voz"]["provedor"],
        "imagem_provedor": cfg["imagem"]["provedor"],
    }


# --------------------------------------------------------------------------- #
# Interface
# --------------------------------------------------------------------------- #

def _versao_estatico() -> str:
    """Muda sempre que app.js ou estilo.css mudam, para o navegador não
    servir a versão velha do cache."""
    marcas = []
    for nome in ("app.js", "estilo.css", "index.html"):
        alvo = ESTATICO / nome
        if alvo.exists():
            marcas.append(int(alvo.stat().st_mtime))
    return str(max(marcas)) if marcas else "0"


@app.get("/")
@app.get("/v2")
def pagina_inicial():
    """Entrega o index com a versão dos arquivos grudada nos links."""
    alvo = ESTATICO / "index.html"
    if not alvo.exists():
        raise HTTPException(404, "Interface não encontrada.")
    v = _versao_estatico()
    html = alvo.read_text("utf-8")
    html = html.replace('href="/estilo.css"', f'href="/estilo.css?v={v}"')
    html = html.replace('src="/app.js"', f'src="/app.js?v={v}"')
    return HTMLResponse(html, headers={"cache-control": "no-store"})


def _base(request: Request) -> str:
    """Endereço por onde o pedido chegou: o público (https, pelo túnel), o da rede (Tailscale) ou o local."""
    from . import seguranca
    host = (request.headers.get("host") or "").strip()
    nome = seguranca.nome_do_host(host)
    if nome and nome in {seguranca.host_agente(), seguranca.host_painel()}:
        return f"https://{nome}"
    if nome and nome not in seguranca.HOSTS_LOCAIS and nome in seguranca.hosts_permitidos():
        return f"http://{host}"
    return "http://127.0.0.1:8810"


@app.get("/saude", include_in_schema=False)
def saude() -> dict:
    """Para o Docker e o estudio.ps1 saberem se o estúdio está no ar. Sem nenhum dado."""
    return {"ok": True}


@app.get("/grok", include_in_schema=False)
def manual_do_grok(request: Request):
    """Manual do Grok num link: instruções completas e a biblioteca da API do agente."""
    from .servicos import integracao
    return HTMLResponse(integracao.pagina_manual(app.openapi(), _base(request)), headers={"cache-control": "no-store"})


@app.get("/grok/versao", include_in_schema=False)
def versao_do_manual() -> dict:
    """Para o Grok conferir de vez em quando se algo mudou (prompt, novidades ou rotas)."""
    from .servicos import integracao
    return integracao.versao(app.openapi())


@app.get("/grok.md", include_in_schema=False)
def manual_em_texto(request: Request):
    from fastapi.responses import PlainTextResponse
    from .servicos import integracao
    return PlainTextResponse(integracao.manual_texto(app.openapi(), _base(request)), media_type="text/markdown; charset=utf-8",
                             headers={"cache-control": "no-store"})


@app.get("/grok/doc/{nome}", include_in_schema=False)
def documento_do_grok(nome: str):
    from .servicos import integracao
    try:
        titulo, texto = integracao.documento(nome)
    except KeyError:
        raise HTTPException(404, "Documento não existe.")
    return HTMLResponse(integracao.pagina(titulo, integracao.md_para_html(texto)))


@app.get("/api/agente/openapi.json", include_in_schema=False)
def openapi_do_agente() -> dict:
    """Só as rotas /api/agente, para o Grok ler por programa."""
    from .servicos import integracao
    return integracao.openapi_do_agente(app.openapi())


@app.get("/api/integracao", include_in_schema=False)
def integracao_estado() -> dict:
    from .servicos import integracao
    bib = integracao.biblioteca(app.openapi())
    return {"estado": integracao.estado(),
            "documentos": [{"nome": n, "titulo": t, "descricao": d, "url": f"/grok/doc/{n}"}
                           for n, (_, t, d) in integracao.DOCUMENTOS.items()],
            "api": {"rotas": sum(len(g["rotas"]) for g in bib), "grupos": len(bib),
                    "manual": "/grok", "openapi": "/api/agente/openapi.json"},
            "prompt": integracao.prompt_do_grok(), "novidades": integracao.novidades(),
            "versao": integracao.versao(app.openapi())}


def _so_painel(request: Request) -> None:
    """Credenciais do Grok: só o Julio (painel). O agente nunca vê nem troca."""
    if getattr(request.state, "papel", "") == "agente":
        raise ErroEstudio(403, "CREDENCIAL_SO_JULIO", "Só o Julio vê e troca as credenciais do Grok.",
                          "Peça ao Julio, no painel (Integração).")


@app.get("/api/integracao/credenciais", include_in_schema=False)
def ver_credenciais(request: Request, mostrar: bool = False) -> dict:
    _so_painel(request)
    from .servicos import credenciais_agente
    return credenciais_agente.estado(mostrar)


@app.post("/api/integracao/credenciais/{campo}/gerar", include_in_schema=False)
def gerar_credencial(campo: str, request: Request) -> dict:
    _so_painel(request)
    from .servicos import credenciais_agente, eventos
    if campo not in credenciais_agente.CAMPOS:
        raise HTTPException(404, "Use token ou leitura.")
    r = credenciais_agente.gerar(campo)
    eventos.publicar("grok.credencial", f"Credencial do Grok gerada de novo ({campo}); a antiga parou de valer.", "aviso")
    return {"ok": True, **r}


@app.get("/api/integracao/console", include_in_schema=False)
def integracao_console(desde: int = 0, antes: int = 0, limite: int = 200, so_problemas: bool = False,
                       busca: str = "") -> dict:
    """Console do Grok: linhas novas (desde) para o ao vivo, ou anteriores (antes) para o histórico."""
    from .servicos import atividade_agente
    return atividade_agente.linhas(desde, antes, limite, so_problemas, busca)


@app.get("/api/integracao/atividade", include_in_schema=False)
def integracao_atividade(horas: int = 24) -> dict:
    from .servicos import atividade_agente
    return atividade_agente.resumo(horas)


@app.get("/app.js")
def servir_js():
    return FileResponse(ESTATICO / "app.js", media_type="application/javascript",
                        headers={"cache-control": "no-store"})


@app.get("/estilo.css")
def servir_css():
    return FileResponse(ESTATICO / "estilo.css", media_type="text/css",
                        headers={"cache-control": "no-store"})


from .agente_api import rota as _rota_agente  # noqa: E402
from .painel_api import rota as _rota_painel  # noqa: E402

app.include_router(_rota_painel)
app.include_router(_rota_agente)


def _openapi_com_tokens():
    """OpenAPI com os headers do estúdio declarados (tokens e idempotência)."""
    if app.openapi_schema:
        return app.openapi_schema
    from fastapi.openapi.utils import get_openapi
    esquema = get_openapi(title=app.title, version="3.1.0", routes=app.routes)
    esquema.setdefault("components", {})["securitySchemes"] = {
        "EstudioToken": {"type": "apiKey", "in": "header", "name": "X-Estudio-Token",
                         "description": "Token do agente (ESTUDIO_TOKEN). Obrigatório em /api/agente/* "
                                        "quando o estúdio tem token."},
        "EstudioAprovacao": {"type": "apiKey", "in": "header", "name": "X-Estudio-Aprovacao",
                             "description": "Token humano (ESTUDIO_TOKEN_HUMANO): só o Julio. "
                                            "O Grok Bot nunca usa."},
    }
    for caminho, ops in esquema.get("paths", {}).items():
        if caminho.startswith("/api/agente"):
            for op in ops.values():
                op["security"] = [{"EstudioToken": []}, {"EstudioToken": [], "EstudioAprovacao": []}]
    app.openapi_schema = esquema
    return esquema


app.openapi = _openapi_com_tokens

if ESTATICO.exists():
    app.mount("/", StaticFiles(directory=ESTATICO, html=True), name="estatico")


# --------------------------------------------------------------------------- #
# Erros → envelope (app/erros.py). Na tela antiga, "detail" continua lá.
# --------------------------------------------------------------------------- #
from fastapi.exception_handlers import (http_exception_handler,  # noqa: E402
                                        request_validation_exception_handler)
from fastapi.exceptions import RequestValidationError  # noqa: E402
from starlette.exceptions import HTTPException as _HTTPBase  # noqa: E402

from . import erros as _erros  # noqa: E402
from .servicos import gastos as _gastos, imagem_ia as _imagem_ia, trava as _trava  # noqa: E402

_CODIGO_HTTP = {400: "ENTRADA_INVALIDA", 401: "TOKEN_AUSENTE", 403: "PROIBIDO",
                404: "NAO_ENCONTRADO", 409: "CONFLITO", 422: "REGRA_DO_CANAL",
                423: "OCUPADO", 429: "TETO_GASTO_ATINGIDO", 502: "PROVEDOR_FALHOU",
                503: "PROVEDOR_FORA"}


@app.exception_handler(_HTTPBase)
async def _erro_http(pedido, exc: _HTTPBase):
    if pedido.url.path.startswith("/api/agente"):
        return _erros.resposta(exc.status_code, _CODIGO_HTTP.get(exc.status_code, "ERRO"),
                               str(exc.detail), "")
    return await http_exception_handler(pedido, exc)


@app.exception_handler(RequestValidationError)
async def _erro_validacao(pedido, exc: RequestValidationError):
    if pedido.url.path.startswith("/api/agente"):
        problemas = [f"{'.'.join(str(p) for p in e.get('loc', [])[1:])}: {e.get('msg')}"
                     for e in exc.errors()]
        return _erros.resposta(400, "ENTRADA_INVALIDA", "Pedido inválido: " + "; ".join(problemas),
                               "Confira os campos no OpenAPI (docs/openapi-agente.json).",
                               detalhes={"problemas": problemas})
    return await request_validation_exception_handler(pedido, exc)


@app.exception_handler(voz.ErroVoz)
def _erro_voz(_req, exc: voz.ErroVoz) -> JSONResponse:
    return _erros.resposta(503, "VOZ_FORA", str(exc),
                           "Confira o provedor de voz em Ajustes; o Edge TTS é a reserva.")


@app.exception_handler(_imagem_ia.ErroLicencaImagem)
def _erro_licenca(_req, exc) -> JSONResponse:
    return _erros.resposta(422, "REGRA_19", str(exc), "Instale o modelo indicado na mensagem.",
                           regra=19)


@app.exception_handler(_imagem_ia.ErroImagem)
def _erro_imagem(_req, exc) -> JSONResponse:
    return _erros.resposta(503, "IMAGEM_FORA", str(exc),
                           "Ligue o ComfyUI (grátis) ou confira a chave do Gemini.")


@app.exception_handler(_gastos.TetoDeGastoAtingido)
def _erro_teto(_req, exc) -> JSONResponse:
    return _erros.resposta(429, "TETO_GASTO_ATINGIDO", str(exc),
                           "Ligue o ComfyUI (grátis). Só o Julio aumenta o teto.", regra=19)


@app.exception_handler(_trava.OcupadoErro)
def _erro_ocupado(_req, exc) -> JSONResponse:
    return _erros.resposta(423, "OCUPADO", str(exc),
                           "Espere o evento trabalho.pronto e tente de novo.")
