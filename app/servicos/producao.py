"""Produção de um episódio, etapa por etapa, reportando na linha do tempo."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from .. import banco, config
from . import direcao, diretor, imagem_ia, marcas, produtor, roteirista, trava, voz
from .fila import ETAPAS_EPISODIO, Trabalho, fila

# Obras registradas: a lista mora em marcas.py, a mesma da conferência do
# roteiro e do prompt de imagem. Fica o nome aqui para quem já importava.
MARCAS = marcas.MARCAS
_sem_acento = marcas.sem_acento


def limpar_tema(tema: str) -> tuple[str, str]:
    """Troca marca registrada pelo clichê, a não ser que você tenha liberado.

    Paródia é legítima, mas o YouTube age por robô: o Content ID e as denúncias
    de marca derrubam o vídeo antes de alguém julgar se é paródia. Por isso o
    padrão é trocar pelo clichê. Em Ajustes dá para liberar e assumir o risco.
    """
    # Palavra inteira e com ou sem acento: antes "pokémon" não casava (a busca
    # era sem acento, a troca com acento) e o nome ficava no tema.
    achadas = marcas.achar(tema)
    limpo = marcas.trocar(tema)
    if not achadas:
        return tema, ""

    nomes = ", ".join(sorted(set(achadas)))
    if config.carregar()["roteiro"].get("permitir_marcas", False):
        return tema, (
            f"Mantive “{nomes}” porque você liberou marcas em Ajustes. "
            f"Risco assumido: o YouTube pode derrubar por direitos autorais ou marca, "
            f"mesmo sendo sátira. A arte e os personagens continuam sendo nossos.")
    return limpo, (
        f"Troquei “{nomes}” pelo clichê, que é o padrão. Paródia é legítima, mas o "
        f"YouTube bloqueia por robô antes de julgar. Para usar o nome mesmo assim, "
        f"ligue “permitir marcas” em Ajustes. Tema: “{limpo}”")


def _elenco() -> list[dict]:
    with banco.conectar() as con:
        return [dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()]


async def cadastrar_novos(novos: list[dict], personagens: list[dict],
                          andar=None, avisar=None) -> list[dict]:
    """Cadastra quem a história criou, com categoria e lugar. Figurante não
    fala: fica sem voz. Acrescenta os registros em `personagens` e os devolve."""
    existentes = {p["nome"] for p in personagens}
    criados = []
    for i, novo in enumerate(novos):
        if novo["nome"] in existentes:
            continue
        with banco.conectar() as con:
            cur = con.execute(
                "INSERT INTO personagem (nome, papel, descricao, nunca_faz, bordoes, "
                "prompt_arte, cor, criado_em, categoria, lugar) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (novo["nome"], novo.get("papel", ""), novo.get("descricao", ""),
                 novo.get("nunca_faz", ""), novo.get("bordoes", ""), novo.get("prompt_arte", ""),
                 "#8CC8FF", banco.agora(), novo.get("categoria") or "coadjuvante",
                 novo.get("lugar") or ""))
            reg = dict(con.execute("SELECT * FROM personagem WHERE id = ?",
                                   (cur.lastrowid,)).fetchone())
        personagens.append(reg)
        existentes.add(reg["nome"])
        criados.append(reg)
        if reg["categoria"] != "figurante":
            try:
                await voz.escalar_personagem(reg)
            except Exception as erro:      # segue (a voz nasce na etapa de vozes), mas avisa
                if avisar:
                    avisar(f"Voz de {reg['nome']} não ficou pronta agora ({str(erro)[:80]}); "
                           "será criada na etapa de vozes.")
        if andar:
            andar((i + 1) / len(novos), reg["nome"])
    return criados


def _resumo_historia(titulo: str, dados: dict, tema: str = "") -> str:
    partes = [titulo]
    if tema and tema != titulo:
        partes.append(tema[:180])
    cenas = [c for c in (dados.get("cenas") or []) if isinstance(c, dict)]
    if cenas:
        for rotulo, cena in (("Gancho", cenas[0]), ("Última cena", cenas[-1])):
            descricao = cena.get("descricao_visual") or cena.get("descricao")
            if isinstance(descricao, str) and descricao.strip():
                partes.append(f"{rotulo}: {descricao[:180]}")
        falas = [f.get("texto") for f in (cenas[-1].get("falas") or [])
                 if isinstance(f, dict) and isinstance(f.get("texto"), str)]
        if falas:
            partes.append("Diálogo final: " + " / ".join(falas[-2:])[:240])
    return " — ".join(partes)


def _anteriores(excluir: int = 0, tema: str = "") -> list[str]:
    with banco.conectar() as con:
        linhas = con.execute(
            "SELECT e.id,e.titulo,e.tema,COALESCE(r.roteiro,e.roteiro) FROM episodio e "
            "LEFT JOIN episodio_roteiro r ON r.episodio_id=e.id ORDER BY e.id DESC").fetchall()
    historias = {}
    ignorados = set()

    def registrar(titulo, dados, assunto="", ignorar=False):
        if not isinstance(dados, dict):
            return
        nome = str(dados.get("titulo") or titulo).strip()
        chave = _resumo_historia(nome, dados).casefold()
        if ignorar:
            ignorados.add(chave)
        elif nome:
            historias.setdefault(chave, _resumo_historia(nome, dados, assunto))

    for eid, titulo, assunto, roteiro in linhas:
        try:
            dados = json.loads(roteiro or "{}")
        except ValueError:
            dados = {}
        registrar(titulo, dados, assunto, eid == excluir)
    for arquivo in sorted(config.EPISODIOS.glob("*/roteiro.json")):
        try:
            dados = json.loads(arquivo.read_text("utf-8-sig"))
        except (OSError, ValueError):
            continue
        registrar("", dados)
    termos = {t for t in produtor.apelido(tema).split("-") if len(t) > 3}
    resumos = [texto for chave, texto in historias.items() if chave not in ignorados]
    return sorted(resumos, key=lambda texto: len(
        termos.intersection(produtor.apelido(texto).split("-"))), reverse=True)


def formato_efetivo(ep: dict[str, Any], roteiro: dict[str, Any] | None = None) -> str:
    """O formato que vale para este episódio: o do roteiro revisado, senão o banco.

    O roteiro é o que vai ao ar (formato, série, número), então ele manda. O
    banco pode ter ficado para trás — episódio criado como sketch e roteiro
    escrito como novelinha —, e é por isso que a produção sincroniza os dois.
    """
    from . import serie

    do_banco = str(ep.get("formato") or "sketch")
    do_roteiro = str((roteiro or {}).get("formato") or "")
    # "completo" é vídeo montado, não episódio: nunca vem de roteiro
    if do_roteiro in serie.FORMATOS and do_roteiro != "completo":
        return do_roteiro
    return do_banco if do_banco in serie.FORMATOS else "sketch"


def _proximo_horario(longo: bool, modelo: str | None = None) -> datetime:
    """Próxima vaga livre na agenda (a lógica única fica em agenda.py)."""
    from . import agenda
    return agenda.proximo_horario(longo, modelo=modelo)


def _series_fechadas() -> list[list[dict[str, Any]]]:
    """As novelinhas com todos os episódios prontos, em ordem de número."""
    from .serie import chave_da_serie

    with banco.conectar() as con:
        linhas = banco.dics(con.execute(
            "SELECT * FROM episodio WHERE formato = 'novelinha' AND serie <> ''"
            " ORDER BY serie, serie_numero, id").fetchall())
    grupos: dict[str, list[dict[str, Any]]] = {}
    for linha in linhas:
        grupos.setdefault(chave_da_serie(linha), []).append(linha)
    return [eps for eps in grupos.values()
            if eps and all(e["status"] == "pronto" for e in eps)]


def _completo_vencido(irmaos: list[dict[str, Any]]) -> bool:
    """Falta o completo, ou algum Short é mais novo que ele (episódio refeito)."""
    from . import episodios

    ultima = episodios.pasta_do_episodio(irmaos[-1]["id"])
    if ultima is None:
        return True
    destino = ultima / "saida" / "completo.mp4"
    if not destino.exists():
        return True
    quando = destino.stat().st_mtime
    for linha in irmaos:
        pasta = episodios.pasta_do_episodio(linha["id"])
        alvo = (pasta / "saida" / "short.mp4") if pasta else None
        if alvo and alvo.exists() and alvo.stat().st_mtime > quando:
            return True
    return False


async def atualizar_completos() -> list[str]:
    """Refaz todo completo que esteja faltando ou velho, por qualquer caminho.

    A produção já chama o completo na hora em que a série fecha; isso aqui é a
    rede de segurança para quem produziu por fora (produzir.py, um script) e
    deixou o completo guardando um Short antigo.
    """
    refeitas = []
    for irmaos in _series_fechadas():
        if not _completo_vencido(irmaos):
            continue
        nome = await _montar_completo_da_serie(irmaos, int(irmaos[-1]["id"]))
        if nome:
            refeitas.append(nome)
    return refeitas


async def _completar_serie(episodio_id: int) -> None:
    """Quando a série fecha, junta os Shorts num completo na pasta do último.

    Roda depois de o episódio virar "pronto" — a série só está completa quando
    todos estão. Reprocessar qualquer episódio da série refaz o completo, senão
    ele guardaria o vídeo velho de um episódio refeito. Falhar aqui nunca
    derruba a produção do episódio: vira aviso no registro.
    """
    from . import serie

    with banco.conectar() as con:
        atual = con.execute("SELECT * FROM episodio WHERE id = ?", (episodio_id,)).fetchone()
        if atual is None or atual["formato"] != "novelinha" or not atual["serie"]:
            return
        # agrupa pela id da série; o nome pode ter sido corrigido só neste episódio
        if atual["serie_id"]:
            irmaos = [dict(r) for r in con.execute(
                "SELECT * FROM episodio WHERE formato = 'novelinha' AND serie_id = ?"
                " ORDER BY serie_numero", (atual["serie_id"],)).fetchall()]
        else:
            irmaos = [dict(r) for r in con.execute(
                "SELECT * FROM episodio WHERE formato = 'novelinha' AND serie = ?"
                " ORDER BY serie_numero", (atual["serie"],)).fetchall()]
    if any(linha["status"] != "pronto" for linha in irmaos):
        return
    ok, motivo = serie.pode_juntar(irmaos)
    if not ok:
        print(f"    completo: {motivo}")
        return
    await _montar_completo_da_serie(irmaos, episodio_id)


async def _montar_completo_da_serie(irmaos: list[dict[str, Any]],
                                    episodio_id: int) -> str | None:
    """Concatena os Shorts da série e grava completo.mp4/json na pasta do último.

    Devolve o nome da série quando montou, None quando não deu (e avisa).
    """
    from . import episodios, eventos, montagem

    pastas = [(linha, episodios.pasta_do_episodio(linha["id"])) for linha in irmaos]
    videos = []
    for linha, pasta in pastas:
        alvo = (pasta / "saida" / "short.mp4") if pasta else None
        if not alvo or not alvo.exists():
            print(f"    completo: falta o short.mp4 do episódio {linha['serie_numero']}")
            return None
        videos.append(alvo)

    ultima = pastas[-1][1]
    destino = ultima / "saida" / "completo.mp4"
    try:
        await trava.em_thread(montagem.montar_completo, videos, destino)
    except Exception as erro:
        eventos.publicar("serie.completa_falhou",
                         f"Novelinha “{irmaos[0]['serie']}”: o completo falhou "
                         f"({str(erro)[:120]}).", "aviso", episodio_id=episodio_id,
                         dados={"serie": irmaos[0]["serie"], "erro": str(erro)[:300]})
        print(f"    completo: falhou ({str(erro)[:120]})")
        return None

    resumo = {
        "serie": irmaos[0]["serie"],
        "episodios": [{"id": linha["id"], "numero": linha["serie_numero"],
                       "titulo": linha["titulo"]} for linha in irmaos],
        "videos": [v.name for v in videos],
        "duracao_s": round(sum((montagem.descricao_video(v) or {}).get("duracao") or 0
                               for v in videos), 1),
        "bytes": destino.stat().st_size if destino.exists() else 0,
        "gerado_em": banco.agora(),
    }
    (destino.parent / "completo.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), "utf-8")
    # O completo também vai para o YouTube: o texto fica ao lado do vídeo, no
    # mesmo lugar em que o publicar.py procura o do Short.
    (destino.parent / "publicacao-completo.json").write_text(
        json.dumps(montagem.metadados_do_completo(resumo), ensure_ascii=False, indent=2),
        "utf-8")
    eventos.publicar("serie.completa",
                     f"Novelinha “{resumo['serie']}”: completo com {len(irmaos)} "
                     f"episódios ({resumo['duracao_s']}s).", "bom", episodio_id=episodio_id,
                     dados={"serie": resumo["serie"], "duracao": resumo["duracao_s"],
                            "pasta": ultima.name})
    print(f"    completo: {resumo['duracao_s']}s em {ultima.name}")
    return str(resumo["serie"])


# 2,5D: no lugar de "desenhos de cada cena / cenas / montagem" entram a câmera 3D e o render no PC
ETAPAS_25D = [
    ("tema", "Tema"),
    ("roteiro", "Roteiro"),
    ("personagens", "Personagens novos"),
    ("arte", "Desenhos do elenco"),
    ("angulos", "Ângulos do elenco (3D)"),
    ("cenarios", "Cenários, objetos e expressões"),
    ("vozes", "Vozes"),
    ("som", "Som e trilha"),
    ("cenas", "Câmera 3D"),
    ("montagem", "Render 2,5D (PC)"),
    ("capas", "Capas"),
    ("agenda", "Agendamento"),
]


# Ambos: o 2D de sempre + o render 2,5D do mesmo áudio (a outra versão fica ao lado para escolher)
ETAPAS_AMBOS = [e for e in ETAPAS_EPISODIO if e[0] not in ("capas", "agenda")] + [
    ("angulos", "Ângulos do elenco (3D)"), ("render25d", "Versão 2,5D (PC)"), ("capas", "Capas"), ("agenda", "Agendamento")]


async def produzir_episodio(t: Trabalho, episodio_id: int, *,
                            rascunho: bool = True, longo: bool = False,
                            estilo: str = "2d") -> dict[str, Any]:
    """Leva o episódio do tema até o vídeo pronto e agendado.

    Segura a trava de trabalho pesado: se o `produzir.py` estiver rodando no
    terminal, o trabalho falha na hora com o motivo, em vez de os dois
    renders disputarem a placa.
    """
    marca = imagem_ia.RENDER_FINAL.set(not rascunho)
    try:
        with trava.trabalho_pesado(f"episódio {episodio_id} (painel)"):
            return await _produzir_episodio(t, episodio_id, rascunho=rascunho, longo=longo, estilo=estilo)
    finally:
        imagem_ia.RENDER_FINAL.reset(marca)


async def _produzir_episodio(t: Trabalho, episodio_id: int, *,
                             rascunho: bool = True, longo: bool = False,
                             estilo: str = "2d") -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (episodio_id,)).fetchone()
    if linha is None:
        raise RuntimeError("Episódio não encontrado.")
    ep = dict(linha)

    # ---------------------------------------------------------------- tema
    fila.comecar(t, "tema", ep["tema"] or ep["titulo"])
    tema, aviso = limpar_tema(ep["tema"] or ep["titulo"])
    if aviso:
        fila.terminar(t, "tema", aviso)
    else:
        fila.terminar(t, "tema", f"“{tema}”")

    # Render final: confere a voz ANTES de gastar com imagem. Se o motor do
    # VoiceStudio for não comercial, falha aqui, sem ter pago nenhum desenho.
    if not rascunho:
        escolha = await voz.provedor_do_episodio(rascunho=False)
        if escolha.get("aviso"):
            fila.andar(t, "tema", 1.0, f"{aviso or tema} · voz: {escolha['aviso']}")

    personagens = _elenco()

    # ------------------------------------------------------------- roteiro
    # Se você já escreveu e revisou o roteiro no painel, é este que vale:
    # assim a ação que você corrigiu em cada fala chega igual no vídeo.
    roteiro = direcao.ler_roteiro(episodio_id)
    if roteiro:
        fila.comecar(t, "roteiro", "usando o roteiro revisado no painel")
        fila.terminar(t, "roteiro",
                      f"“{roteiro.get('titulo', '')}” · {len(roteiro['cenas'])} cenas "
                      f"(revisado à mão)")
    else:
        fila.comecar(t, "roteiro", "a IA está escrevendo…")
        # Novelinha produzida do zero também precisa da bíblia: sem ela o
        # episódio sairia como sketch e fecharia no pedido de comentário, em vez
        # de terminar na pergunta do próximo. No longo o plano não entra: o
        # longo é uma história guarda-chuva, não um degrau da novelinha.
        from . import episodios
        novelinha = None if longo else episodios.novelinha_do_episodio(episodio_id, ep)
        from . import debate_roteiro as _dr
        _dr.EPISODIO.set(episodio_id)           # a conversa das IAs aparece ao vivo no painel
        roteiro = await roteirista.escrever(
            tema, personagens, pilar=ep["pilar"] or "Escola",
            cenas=14 if longo else 5, tipo="longo" if longo else "short",
            anteriores=_anteriores(episodio_id, tema), novelinha=novelinha,
            briefing=episodios._briefing(episodio_id))
        rel = roteiro.pop("_revisao", {})
        from . import debate_roteiro
        debate_roteiro.salvar(episodio_id, roteiro.pop("_debate", None))
        fila.terminar(t, "roteiro",
                      f"“{roteiro['titulo']}” · {len(roteiro['cenas'])} cenas · "
                      f"{rel.get('falas_personagem', 0)} falas de personagem")

    # O roteiro revisado manda no formato; se o banco discorda, o banco é que
    # se corrige aqui (antes ele mandava e o episódio saía como sketch).
    formato = formato_efetivo(ep, roteiro)
    if formato != ep["formato"]:
        anterior = ep["formato"]
        ep["formato"] = formato
        with banco.conectar() as con:
            con.execute("UPDATE episodio SET formato = ?, alterado_em = ? WHERE id = ?",
                        (formato, banco.agora(), episodio_id))
        print(f"    formato: o roteiro diz {formato}; o banco dizia {anterior} (corrigido)")

    # -------------------------------------------------- personagens novos
    novos = roteiro.get("novos_personagens") or []
    por_nome = {p["nome"]: p for p in personagens}
    if not novos:
        fila.pular(t, "personagens", "nenhum personagem novo")
    else:
        fila.comecar(t, "personagens", f"{len(novos)} novo(s)")
        from . import registro
        await cadastrar_novos(novos, personagens,
                              lambda fr, nome: fila.andar(t, "personagens", fr, f"criado {nome}"),
                              lambda texto: registro.anotar(texto, "aviso", f"#{t.id}"))
        por_nome = {p["nome"]: p for p in personagens}
        fila.terminar(t, "personagens", ", ".join(p["nome"] for p in novos))

    # ---------------------------------------------------------------- arte
    usados = sorted({p["nome"] for c in roteiro["cenas"] for p in c.get("personagens", [])})
    faltando = []
    from . import elenco_dinamico
    from .vetor import escolha, movimento_arte
    vetoriais = {n for n, tipo in escolha.tipos().items() if tipo == "vetor"}
    for nome in usados:
        if nome in vetoriais:          # vetor: o esqueleto anima, não há kit de imagens
            continue
        pasta = config.PERSONAGENS / produtor.apelido(nome)
        if not (pasta / "referencia.png").exists() and not list(pasta.glob("*-*.png")):
            faltando.append(nome)
    novos_nomes = {n["nome"] for n in novos}
    if not faltando and not (novos_nomes - vetoriais):
        fila.pular(t, "arte", f"{len(usados)} personagens já desenhados")
    else:
        fila.comecar(t, "arte", f"desenhando {len(faltando)}")
        for i, nome in enumerate(faltando):
            p = por_nome.get(nome)
            if not p:
                continue
            try:
                # o mesmo corpo em todas as expressões: o estúdio recorta a cabeça de cada uma
                await trava.em_thread(
                    imagem_ia.kit_personagem, p,
                    config.PERSONAGENS / produtor.apelido(nome),
                    elenco_dinamico.POSES_KIT_VETOR, elenco_dinamico.BOCAS_KIT_VETOR,
                    False, imagem_ia.KIT_VETOR)
            except imagem_ia.ErroImagem as erro:
                fila.andar(t, "arte", (i + 1) / len(faltando), f"{nome}: {str(erro)[:60]}")
                continue
            fila.andar(t, "arte", (i + 1) / len(faltando), f"desenhei {nome}")
        # personagem que a história criou: vira boneco no traço do canal (vetor), se der
        resumo = list(faltando)
        for nome in sorted(novos_nomes - vetoriais):
            r = await trava.em_thread(elenco_dinamico.vetorizar_personagem, nome)
            resumo.append(f"{nome}: {'vetor' if r['vetor'] else 'imagem (' + r['motivo'][:60] + ')'}")
        fila.terminar(t, "arte", ", ".join(resumo))

    # ------------------------------------------- ângulos do elenco (2,5D e ambos)
    if estilo in ("2-5d", "ambos"):
        from . import angulos
        sem_kit = [n for n in usados if n in por_nome and not angulos.tem_kit(n)]
        if not sem_kit:
            fila.pular(t, "angulos", "todo o elenco da história já tem os ângulos")
        else:
            fila.comecar(t, "angulos", f"desenhando os ângulos de {', '.join(sem_kit)}")
            feitos_ang = []
            for i, nome in enumerate(sem_kit):
                fila.andar(t, "angulos", i / len(sem_kit), f"{nome} ({i + 1}/{len(sem_kit)})")
                try:
                    r = await trava.em_thread(angulos.gerar, por_nome[nome], None, False, 1)
                    feitos_ang.append(f"{nome}: {len(r['feitas'])} vista(s)")
                except Exception as erro:          # sem ComfyUI: o 2,5D segue com a arte de frente
                    feitos_ang.append(f"{nome}: sem ângulos ({str(erro)[:50]})")
            fila.terminar(t, "angulos", " · ".join(feitos_ang))

    # ------------------------------------------------- cenários da biblioteca
    fila.comecar(t, "cenarios", "conferindo a biblioteca")
    marca = imagem_ia.RENDER_FINAL.set(not rascunho)
    try:
        cen = await trava.em_thread(
            elenco_dinamico.preparar_cenarios, roteiro, episodio_id, None,
            lambda fr, txt: fila.andar(t, "cenarios", fr * 0.5, txt))
        # gente ao fundo (figurantes em multidão): uma camada por lugar, desenhada uma vez
        mult = await trava.em_thread(elenco_dinamico.preparar_multidoes, roteiro, episodio_id)
        cen["erros"] += mult["erros"]
        # objetos na mão: desenha e vetoriza só o que a biblioteca ainda não tem
        fila.andar(t, "cenarios", 0.6, "objetos")
        obj = await trava.em_thread(elenco_dinamico.preparar_objetos, roteiro, episodio_id)
        # rosto que o roteiro pede e o personagem vetor ainda não tem (bravo, triste…)
        fila.andar(t, "cenarios", 0.8, "expressões")
        vetoriais_agora = {n for n, tipo in escolha.tipos().items() if tipo == "vetor"}
        exps = []
        for nome, faltam in elenco_dinamico.expressoes_faltando(roteiro, vetoriais_agora).items():
            try:
                r = await trava.em_thread(elenco_dinamico.gerar_expressoes, nome, faltam)
                exps += [f"{nome} {e}" for e in r["novas"]]
            except Exception as erro:          # sem a expressão, usa a mais parecida
                fila.andar(t, "cenarios", 0.9, f"{nome}: {str(erro)[:60]}")
        fila.andar(t, "cenarios", 0.95, "movimentos")
        gestos = await trava.em_thread(movimento_arte.preparar, roteiro, vetoriais_agora, episodio_id)
    finally:
        imagem_ia.RENDER_FINAL.reset(marca)
    partes = []
    if cen["novos"]:
        partes.append(f"cenários novos: {', '.join(cen['novos'])}")
    partes.append(f"{len(cen['desenhados'])} cenário(s) desenhado(s)" if cen["desenhados"]
                  else "cenários já na biblioteca")
    if cen["erros"]:
        partes.append(f"{len(cen['erros'])} cenário(s) sem imagem (usa o reserva)")
    if obj["desenhados"]:
        partes.append(f"objetos novos: {', '.join(obj['desenhados'])}")
    if obj["erros"]:
        partes.append(f"{len(obj['erros'])} objeto(s) sem desenho")
    if exps:
        partes.append(f"expressões novas: {', '.join(exps)}")
    if gestos["novos"]:
        partes.append(f"movimentos com arte nova: {', '.join(gestos['novos'])}")
    if gestos["erros"]:
        partes.append(f"{len(gestos['erros'])} movimento(s) com arte original")
    fila.terminar(t, "cenarios", " · ".join(partes))

    # ------------------------------------- Desenhos de cada cena (Desenhista)
    pasta = config.EPISODIOS / f"ep{episodio_id:03d}-{produtor.apelido(roteiro['titulo'])[:40]}"

    # As correções do painel entram aqui: outra ação, outro prompt ou
    # "não desenhe esta imagem". O diretor marca a ação; o Desenhista usa.
    ajustes = direcao.ler_ajustes(episodio_id)
    diretor.planejar(roteiro, ajustes)
    por_fala = produtor.desenho_por_fala_ligado()

    def _andou(feitos: int, total: int, nome: str) -> None:
        fila.andar(t, "momentos", feitos / max(1, total), f"{nome} ({feitos}/{total})")

    if estilo == "2-5d":
        pass                           # 2,5D: os personagens viram recortes no 3D, sem desenho por cena
    elif por_fala:
        # Jeito antigo da v2, só com imagem.voltar_desenho_por_fala ligado.
        fila.comecar(t, "momentos", "modo antigo: um desenho por fala (quebra a regra 18)")
        sem_imagem = sum(1 for c in roteiro["cenas"] for f in c.get("falas", [])
                         if f.get("_sem_momento"))
        try:
            feito_mom = await trava.em_thread(
                produtor.gerar_momentos, roteiro, por_nome, pasta, _andou,
                episodio_id=episodio_id)
            detalhe = f"{feito_mom['gerados']} ações desenhadas"
            if feito_mom.get("pulados"):
                detalhe += f" · {feito_mom['pulados']} sem imagem (você desligou)"
            fila.terminar(t, "momentos", detalhe)
        except Exception as erro:
            fila.terminar(t, "momentos", f"sem desenhos de ação: {str(erro)[:60]}")
        if sem_imagem:
            fila.andar(t, "momentos", 1.0, f"{sem_imagem} fala(s) usando a pose")
    else:
        # Regra 18: o Desenhista faz 1 imagem por personagem por cena e o
        # fundo de cada cena, confere e redesenha. A montagem usa só essas.
        fila.comecar(t, "momentos", "o Desenhista está desenhando cada cena")
        from . import desenhista
        try:
            laudo = await trava.em_thread(desenhista.desenhar_episodio, roteiro, por_nome,
                                            pasta, episodio_id, rascunho, _andou)
        except imagem_ia.ErroLicencaImagem:
            raise                      # a mensagem já diz qual modelo instalar
        except Exception as erro:
            # Teto do Gemini, ComfyUI fora: segue com as poses do elenco e avisa.
            fila.terminar(t, "momentos", f"sem desenhos de cena (usando as poses): {str(erro)[:80]}")
        else:
            detalhe = f"{laudo['aprovadas']} de {laudo['total']} aprovadas"
            if laudo["reprovadas"]:
                detalhe += f" · {len(laudo['reprovadas'])} para o Diretor de arte revisar"
            if laudo["gasto_gemini_usd"]:
                detalhe += f" · Gemini US$ {laudo['gasto_gemini_usd']:.2f}"
            fila.terminar(t, "momentos", detalhe)

    # ------------------------------------------- vozes, som, cenas, montagem
    n_falas = sum(len(c.get("falas", [])) for c in roteiro["cenas"])

    fila.comecar(t, "vozes", f"{n_falas} falas")
    fila.comecar(t, "som", "")
    fila.comecar(t, "cenas", "")
    fila.comecar(t, "montagem", "")

    passo_25d = {"camera": False}

    async def _render(fracao: float, texto: str) -> None:
        """Progresso do 2,5D no banner: câmera 3D pronta, depois o render quadro a quadro no PC."""
        if estilo == "ambos":                       # a versão 2,5D vem depois do 2D, numa etapa própria
            if not passo_25d["camera"]:
                passo_25d["camera"] = True
                fila.comecar(t, "render25d", texto)
            else:
                fila.andar(t, "render25d", fracao, texto)
            return
        if not passo_25d["camera"]:
            passo_25d["camera"] = True
            fila.terminar(t, "vozes", "falas geradas")
            fila.terminar(t, "som", "ambiente, trilha e efeitos")
            fila.terminar(t, "cenas", texto)
            return
        fila.andar(t, "montagem", fracao, texto)

    feito = await produtor.produzir(roteiro, pasta, por_nome,
                                   rascunho=rascunho, momentos=False,
                                   episodio_id=episodio_id, desenhar=False,
                                   estilo=estilo, ao_andar=_render if estilo in ("2-5d", "ambos") else None)

    fila.terminar(t, "vozes", f"{feito['falas']} falas geradas")
    fila.terminar(t, "som", "ambiente, trilha e efeitos")
    if estilo == "2-5d":
        fila.terminar(t, "cenas", f"{feito.get('tomadas', 0)} tomadas de câmera")
        fila.terminar(t, "montagem", f"{feito['duracao']}s · render 2,5D no PC"
                      + (f" em {feito['render_s']}s" if feito.get("render_s") else ""))
    else:
        fila.terminar(t, "cenas", f"{len(roteiro['cenas'])} cenas")
        fila.terminar(t, "montagem", f"{feito['duracao']}s · Short e longo")
        if estilo == "ambos":
            fila.terminar(t, "render25d", "versão 2,5D pronta: escolha qual publicar na aba Publicar"
                          if feito.get("outra_versao") else f"sem a versão 2,5D ({feito.get('erro_25d', 'PC fora')})")
    fila.terminar(t, "capas", f"{len(feito.get('capas', []))} capas")

    # -------------------------------------------------------------- agenda
    fila.comecar(t, "agenda", "")
    quando = _proximo_horario(longo, ep.get("modelo") or "e-se-fosse")
    ts = banco.agora()
    # o roteiro revisado já cumpriu o papel: a próxima produção escreve outro
    direcao.esquecer_roteiro(episodio_id)

    with banco.conectar() as con:
        con.execute(
            "UPDATE episodio SET titulo=?, roteiro=?, elenco=?, passo=7, status='pronto', "
            "publicar_em=?, alterado_em=? WHERE id=?",
            (roteiro["titulo"], json.dumps(roteiro, ensure_ascii=False),
             json.dumps(usados, ensure_ascii=False),
             quando.isoformat(timespec="minutes"), ts, episodio_id))
    fila.terminar(t, "agenda", f"{quando:%d/%m às %H:%M}")

    # ------------------------------------------------ completo da novelinha
    # O completo é extra: um erro aqui (disco, json, ffmpeg) não pode invalidar
    # um episódio que já ficou pronto.
    try:
        await _completar_serie(episodio_id)
    except Exception as erro:
        print(f"    completo: falhou ({str(erro)[:120]})")

    return {"pasta": pasta.name, "titulo": roteiro["titulo"],
            "duracao": feito["duracao"], "aviso": aviso,
            "publicar_em": quando.isoformat(timespec="minutes")}
