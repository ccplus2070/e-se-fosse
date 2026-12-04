"""Episódio: criar, escrever e gravar roteiro — um lugar só para a tela e o agente."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import banco, config
from ..erros import ErroEstudio
from . import checkpoints, conformidade, direcao, eventos, marcas, registro
from . import pilares as _pilares


def elenco_valido() -> list[str]:
    with banco.conectar() as con:
        return [r["nome"] for r in con.execute("SELECT nome FROM personagem ORDER BY nome").fetchall()]


def figurantes_cadastrados() -> set[str]:
    """Quem é figurante no banco: nunca ganha fala, nem em roteiro salvo pela API."""
    with banco.conectar() as con:
        return {r["nome"] for r in con.execute(
            "SELECT nome FROM personagem WHERE categoria = 'figurante'").fetchall()}


def ler(eid: int) -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
    if linha is None:
        raise ErroEstudio(404, "EPISODIO_NAO_EXISTE", f"Episódio {eid} não existe.",
                          "Liste os episódios com GET /api/agente/episodios.")
    return dict(linha)


ESTILOS = {"2d": "2D clássico", "2-5d": "2,5D (câmera 3D)", "ambos": "Ambos (2D e 2,5D, você escolhe qual publica)"}


def normalizar_estilo(valor: Any) -> str:
    v = str(valor or "2d").strip().lower().replace(",", "-").replace(".", "-").replace(" ", "")
    if v in ("2-5d", "25d", "2-5", "3d", "camera3d"):
        return "2-5d"
    if v in ESTILOS:
        return v
    raise ErroEstudio(400, "ESTILO_INVALIDO", f"Estilo '{valor}' não existe.", "Use 2d ou 2-5d.")


def criar(tema: str, pilar: str = "Escola", elenco: list[str] | None = None,
          origem: str = "", rigoroso: bool = False, *, formato: str = "sketch",
          serie_nome: str = "", serie_numero: int = 0,
          serie_id: str = "", estilo: str = "2d",
          modelo: str = "e-se-fosse") -> tuple[dict[str, Any], list[str]]:
    """Cria o episódio. rigoroso=True (agente) valida pilar, elenco e regra 3.

    Marca registrada no tema não recusa: vira o clichê (regra 2), com aviso.
    """
    from . import modelos, producao
    modelo = modelos.validar_ou_400(modelo)
    tema = " ".join(str(tema or "").split())
    if not tema:
        raise ErroEstudio(400, "TEMA_VAZIO", "O tema está vazio.", "Mande um tema 'E se…?'.")
    avisos: list[str] = []
    elenco = list(elenco or [])
    if rigoroso:
        if pilar not in _pilares.todos():
            raise ErroEstudio(400, "PILAR_INVALIDO", f"Pilar '{pilar}' não existe.",
                              f"Use um destes: {', '.join(_pilares.todos())}.")
        validos = elenco_valido()
        fora = [n for n in elenco if n not in validos]
        if fora:
            raise ErroEstudio(400, "ELENCO_DESCONHECIDO", f"Personagem(ns) fora do elenco: {fora}.",
                              f"Elenco válido: {', '.join(validos)}.", detalhes={"validos": validos})
        for padrao, motivo in conformidade.DINHEIRO:
            if re.search(padrao, tema, re.IGNORECASE):
                raise ErroEstudio(422, "REGRA_3", f"O tema {motivo}: '{tema}'.",
                                  "Nunca incentivar compra nem pedir dinheiro.", regra=3)
        limpo, aviso = producao.limpar_tema(tema)
        if aviso:
            avisos.append(aviso)
            if not config.carregar()["roteiro"].get("permitir_marcas"):
                tema = limpo
        elif marcas.achar(tema) and not config.carregar()["roteiro"].get("permitir_marcas"):
            tema = marcas.trocar(tema)
            avisos.append("Troquei a marca registrada pelo clichê (regra 2).")
    estilo = normalizar_estilo(estilo)
    ts = banco.agora()
    with banco.conectar() as con:
        cur = con.execute(
            "INSERT INTO episodio (titulo, tema, pilar, passo, status, elenco, origem, criado_em,"
            " alterado_em, formato, serie, serie_numero, serie_id, estilo, modelo)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tema, tema, pilar, 2, "rascunho", json.dumps(elenco, ensure_ascii=False), origem, ts, ts,
             formato, serie_nome, int(serie_numero), serie_id or "", estilo, modelo))
        novo = dict(con.execute("SELECT * FROM episodio WHERE id = ?", (cur.lastrowid,)).fetchone())
    novo["elenco"] = elenco
    (config.EPISODIOS / str(novo["id"])).mkdir(parents=True, exist_ok=True)
    eventos.publicar("episodio.criado", f"Episódio {novo['id']} criado: {tema}",
                     episodio_id=novo["id"], dados={"pilar": pilar, "origem": origem, "avisos": avisos})
    return novo, avisos


def _briefing(eid: int) -> str:
    try:
        from . import sala_roteiristas
        return sala_roteiristas.ler_briefing(eid)
    except Exception:
        return ""


def salvar_roteiro(eid: int, roteiro: dict[str, Any], por: str = "") -> None:
    """Grava o roteiro revisado e zera as correções de direção (cenas novas)."""
    direcao.gravar_roteiro(eid, roteiro)
    direcao.gravar_ajustes(eid, [])
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET passo = MAX(passo, 2), alterado_em = ? WHERE id = ?",
                    (banco.agora(), eid))
    checkpoints.reabrir(eid, "roteiro", "roteiro novo")
    eventos.publicar("episodio.roteiro_salvo", f"Episódio {eid}: roteiro salvo"
                     f"{' por ' + por if por else ''}.", episodio_id=eid,
                     dados={"cenas": len(roteiro.get("cenas") or [])})


def _arquivo_do_plano(eid: int) -> Path:
    return config.EPISODIOS / str(eid) / "novelinha.json"


def plano_da_serie(eid: int) -> dict[str, Any] | None:
    """A bíblia da novelinha que este episódio integra (o mesmo arquivo em todos)."""
    alvo = _arquivo_do_plano(eid)
    if not alvo.exists():
        return None
    try:
        return json.loads(alvo.read_text("utf-8"))
    except json.JSONDecodeError:
        return None


def memoria_anterior(ep: dict) -> list[dict]:
    """Lê a versão revisada de cada capítulo anterior, inclusive em séries antigas."""
    if not ep.get("serie") or not ep.get("serie_numero"):
        return []
    with banco.conectar() as con:
        linhas = con.execute(
            "SELECT e.serie_numero, COALESCE(r.roteiro, e.roteiro) AS texto FROM episodio e "
            "LEFT JOIN episodio_roteiro r ON r.episodio_id=e.id WHERE e.formato='novelinha' "
            "AND e.serie_numero < ? AND (e.serie_id=? AND (? <> '' OR e.serie=?)) "
            "ORDER BY e.serie_numero, e.id",
            (ep["serie_numero"], ep.get("serie_id") or "", ep.get("serie_id") or "", ep["serie"]))
        anteriores = linhas.fetchall()
    memoria = []
    for numero, texto in anteriores:
        try:
            roteiro = json.loads(texto or "{}")
        except ValueError:
            continue
        if not isinstance(roteiro, dict) or not roteiro.get("cenas"):
            continue
        memoria.append({"capitulo": numero, "continuidade": roteiro.get("continuidade"),
                        "gancho": roteiro.get("gancho", "")})
    return memoria


def novelinha_do_episodio(eid: int, ep: dict[str, Any]) -> dict[str, Any] | None:
    """O plano da série para o roteirista — None em sketch ou sem a bíblia no disco."""
    plano = plano_da_serie(eid) if ep.get("serie") else None
    return {"plano": plano, "numero": int(ep.get("serie_numero") or 1),
            "memoria": memoria_anterior(ep)} if plano else None


def pasta_do_episodio(eid: int) -> Path | None:
    """A pasta que a produção criou (dados/episodios/ep<id>-<titulo>).

    Procura pelo prefixo do id, não pelo título: o título pode ter sido
    corrigido depois e a pasta continua a mesma.
    """
    if not config.EPISODIOS.exists():
        return None
    prefixo = f"ep{int(eid):03d}-"
    achadas = [p for p in config.EPISODIOS.iterdir()
               if p.is_dir() and p.name.startswith(prefixo)]
    return max(achadas, key=lambda p: p.stat().st_mtime) if achadas else None


def guardar_versao_anterior(eid: int) -> Path | None:
    """Antes de refazer com as melhorias: o vídeo e os desenhos vão para versao-anterior/<quando>/.

    Sem os desenhos na pasta, a produção desenha tudo de novo (com as revisões do Julio)."""
    import shutil
    from datetime import datetime
    pasta = pasta_do_episodio(eid)
    if pasta is None:
        return None
    destino = pasta / "versao-anterior" / datetime.now().strftime("%Y%m%d-%H%M%S")
    movidos = 0
    for origem in [*sorted((pasta / "saida").glob("*.mp4")), pasta / "desenhos"]:
        if origem.exists():
            destino.mkdir(parents=True, exist_ok=True)
            shutil.move(str(origem), str(destino / origem.name))
            movidos += 1
    return destino if movidos else None


def preparar_refazer(eid: int) -> tuple[dict[str, Any], str]:
    """Confere que dá para refazer e guarda a versão anterior. Devolve (roteiro atual, considerações)."""
    from . import direcao, revisoes
    ler(eid)
    roteiro = direcao.ler_roteiro(eid)
    if not roteiro or not roteiro.get("cenas"):
        raise ErroEstudio(400, "SEM_ROTEIRO", "Este episódio ainda não tem roteiro para refazer.",
                          "Escreva o roteiro primeiro.")
    c = revisoes.ler_consideracoes(eid)
    if not c.get("transformado_em") or c.get("texto_transformado") != c["texto"]:
        raise ErroEstudio(400, "MELHORIAS_PENDENTES", "Transforme as considerações em melhorias antes de refazer.",
                          "Clique em \"Transformar em melhorias\" na aba Revisão.")
    guardar_versao_anterior(eid)
    eventos.publicar("episodio.refazer", "Refazendo com as melhorias (a versão anterior ficou guardada).",
                     "info", episodio_id=eid)
    return roteiro, c["texto"].strip()[:500]


def serie_em_andamento() -> dict[str, Any] | None:
    """O episódio que falta na novelinha mais antiga ainda aberta.

    Devolve {"episodio": linha do banco, "aviso": texto} ou None quando não há
    série pendente. O aviso só sai quando a série tem buraco — já foi ao ar um
    episódio depois do que falta —, porque aí o gancho do que falta promete um
    episódio que o público já viu.
    """
    from .serie import chave_da_serie

    with banco.conectar() as con:
        pendentes = [dict(r) for r in con.execute(
            "SELECT * FROM episodio WHERE formato = 'novelinha' AND serie <> ''"
            " AND status <> 'pronto' ORDER BY criado_em, id").fetchall()]
    if not pendentes:
        return None
    nome = chave_da_serie(pendentes[0])
    ep = min((e for e in pendentes if chave_da_serie(e) == nome),
             key=lambda e: int(e["serie_numero"] or 0))
    numero = int(ep["serie_numero"] or 0)
    if numero < 1:
        raise ErroEstudio(409, "SERIE_SEM_NUMERO",
                          f"O episódio {ep['id']} é da novelinha “{nome}”, mas está sem o "
                          "número dele na série.",
                          "Abra o episódio no painel e informe o número (1 a 5).")
    if plano_da_serie(ep["id"]) is None:
        # produzir assim sairia como sketch, sem o gancho: falha dizendo o arquivo
        raise ErroEstudio(409, "SERIE_SEM_PLANO",
                          f"A série “{nome}” está no banco, mas a bíblia do episódio {numero} "
                          f"não está em {_arquivo_do_plano(ep['id'])}.",
                          "Planeje a série de novo ou restaure o novelinha.json.")
    with banco.conectar() as con:
        # pela id quando existe: duas séries de mesmo nome não se misturam
        if ep["serie_id"]:
            feitos = sorted(int(r["serie_numero"] or 0) for r in con.execute(
                "SELECT serie_numero FROM episodio WHERE formato = 'novelinha'"
                " AND serie_id = ? AND status = 'pronto'", (ep["serie_id"],)).fetchall())
        else:
            feitos = sorted(int(r["serie_numero"] or 0) for r in con.execute(
                "SELECT serie_numero FROM episodio WHERE formato = 'novelinha'"
                " AND serie = ? AND status = 'pronto'", (ep["serie"],)).fetchall())
    if feitos and feitos != list(range(1, len(feitos) + 1)):
        # O gancho de um episódio é a abertura do seguinte: produzir o que falta
        # agora gravaria um vídeo que promete algo já publicado. Melhor parar e
        # dizer o que fazer do que gastar um episódio inteiro errado.
        lista = ", ".join(str(n) for n in feitos)
        raise ErroEstudio(409, "SERIE_COM_BURACO",
                          f"A série “{ep['serie']}” tem buraco: já saíram os episódios "
                          f"{lista} e o próximo é o {numero}.",
                          "Recoloque os números da série em ordem (1..N) no painel "
                          "antes de produzir: o gancho de um é a abertura do outro.")
    return {"episodio": ep, "aviso": ""}


async def criar_novelinha(tema: str, *, episodios: int = 5, pilar: str = "Escola",
                          elenco: list[str] | None = None,
                          origem: str = "novelinha",
                          estilo: str = "2d") -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Planeja a série inteira e cria um episódio por degrau (até cinco).

    A bíblia fica gravada na pasta de cada episódio: é o que permite o roteiro
    de cada um pagar o gancho do anterior e prometer o seguinte.
    """
    from uuid import uuid4

    from . import producao, roteirista
    tema, _aviso = producao.limpar_tema(tema)
    plano = await roteirista.planejar_serie(tema, producao._elenco(), pilar=pilar,
                                            episodios=episodios,
                                            anteriores=producao._anteriores(tema=tema))
    # A id nasce com a série: é ela que agrupa os episódios, mesmo se o nome mudar
    # depois (e duas histórias com o mesmo nome não se misturam).
    plano["serie_id"] = uuid4().hex
    criados = []
    for item in plano["episodios"]:
        ep, _avisos = criar(item["premissa"], pilar, elenco, origem, formato="novelinha", estilo=estilo,
                            serie_nome=plano["serie"], serie_numero=item["numero"],
                            serie_id=plano["serie_id"])
        criados.append(ep)
    for ep in criados:
        _arquivo_do_plano(ep["id"]).write_text(
            json.dumps(plano, ensure_ascii=False, indent=2), "utf-8")
    eventos.publicar("novelinha.criada",
                     f"Novelinha “{plano['serie']}”: {len(criados)} episódios criados.",
                     dados={"serie": plano["serie"], "episodios": [e["id"] for e in criados]})
    return criados, plano


def pedido_de_correcao(eid: int) -> str:
    """O motivo da reprovação do roteiro (o que o Julio ou o Grok pediram para refazer)."""
    cp = checkpoints.ler(eid).get("roteiro") or {}
    return str(cp.get("nota") or "").strip() if cp.get("estado") == "reprovado" else ""


async def escrever_roteiro(eid: int, pedido: str = "", base: dict[str, Any] | None = None) -> dict[str, Any]:
    """A IA escreve o roteiro do episódio (5 cenas), a mesa dá as notas e ele fica PENDENTE
    DE REVISÃO. Nunca começa a produção sozinho: quem aprova e manda produzir é o Julio
    (decisão de 03/12/2026, que desfaz a produção automática com nota >= 8 de 02/12).

    `pedido` (ou, sem ele, o motivo da reprovação do roteiro) vai para a IA como correção."""
    from . import producao, roteirista
    ep = ler(eid)
    pedido = (pedido or pedido_de_correcao(eid)).strip()[:500]
    tema, _aviso = producao.limpar_tema(ep["tema"] or ep["titulo"])
    personagens = producao._elenco()
    from . import debate_roteiro as _dr
    _dr.EPISODIO.set(eid)                       # a conversa das IAs aparece ao vivo no painel
    try:
        roteiro = await roteirista.escrever(tema, personagens, pilar=ep["pilar"] or "Escola", cenas=5,
                                            tipo="short", anteriores=producao._anteriores(eid, tema),
                                            novelinha=novelinha_do_episodio(eid, ep), correcao=pedido,
                                            briefing=_briefing(eid), base=base)
    except roteirista.ErroRoteiro as erro:
        reprovado = isinstance(erro, roteirista.RoteiroReprovado)
        if isinstance(erro, roteirista.IdeiaDescartada):
            codigo = "IDEIA_DESCARTADA"
            mensagem = str(erro)
            dica = "Veja a conversa na reunião e troque o tema, ou tente de novo com outro pedido."
        elif reprovado:
            codigo = "ROTEIRO_REPROVADO"
            mensagem = "As tentativas de roteiro foram reprovadas na conferência."
            dica = "Revise o tema e as regras do canal antes de tentar novamente."
        elif "créditos" in str(erro):
            codigo = "ROTEIRISTA_SEM_CREDITO"
            mensagem = "Os créditos da IA do roteiro acabaram."
            dica = "Recarregue o Gemini em ai.studio ou troque o roteirista para Claude em Ajustes › Roteiro."
        else:
            codigo = "ROTEIRISTA_INDISPONIVEL"
            mensagem = "O provedor de roteiro não retornou uma resposta utilizável."
            dica = "Confira o provedor e a conexão em Ajustes e tente novamente."
        eventos.publicar("episodio.roteiro_falhou", mensagem, "aviso", episodio_id=eid,
                         dados={"codigo": codigo})
        registro.anotar(f"Episódio {eid} · {mensagem} {dica}", "aviso", "roteiro")
        raise ErroEstudio(502, codigo, mensagem, dica) from None
    roteiro.pop("_revisao", None)
    from . import debate_roteiro
    debate = roteiro.pop("_debate", None)
    debate_roteiro.salvar(eid, debate)
    if not roteiro.get("cenas"):
        raise ErroEstudio(502, "ROTEIRO_VAZIO", "A IA não devolveu um roteiro válido.",
                          "Tente de novo; se repetir, confira o provedor de roteiro.")
    salvar_roteiro(eid, roteiro, "a IA")
    parecer = conformidade.conferir_roteiro(roteiro)
    eventos.publicar("episodio.roteiro_escrito",
                     f"Episódio {eid}: roteiro escrito ({'conforme' if parecer['ok'] else 'com erros'}).",
                     "bom" if parecer["ok"] else "aviso", episodio_id=eid,
                     dados={"ok": parecer["ok"], "reprovadas": parecer["reprovadas"],
                            "avisos": parecer["avisos"]})
    if not parecer["ok"]:
        eventos.publicar("conformidade.reprovada", f"Episódio {eid}: regras {parecer['reprovadas']}.",
                         "aviso", episodio_id=eid, dados={"reprovadas": parecer["reprovadas"]})
    mapa = direcao.retrato(eid)
    mapa["novos_personagens"] = [p.get("nome") for p in roteiro.get("novos_personagens") or []]
    mapa["conformidade"] = {k: parecer[k] for k in ("ok", "reprovadas", "manuais", "avisos")}
    mapa["nota_mesa"] = (debate or {}).get("nota_final")
    return mapa
