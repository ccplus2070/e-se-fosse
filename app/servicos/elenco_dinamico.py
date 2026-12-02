"""Elenco e cenários que nascem do enredo.

Quando a história pede alguém ou algum lugar que o estúdio ainda não tem:
- CENÁRIO novo: entra na biblioteca (cenarios.py), é desenhado UMA vez (horizontal e vertical)
  e fica para os próximos episódios. Cenário da biblioteca sem imagem também é desenhado aqui.
- PERSONAGEM novo: depois do kit desenhado (folha + expressões, todas com o mesmo corpo), é
  vetorizado por partes (cabeças, braço + manga, roupa, pernas). Com o boneco completo, passa
  a ser vetor sozinho: anima no traço do canal, sem gastar imagem por cena. Se não der (manga
  colada sem vão, bicho), fica como imagem e o Julio é avisado (marcar a axila no painel).

Nada aqui apaga: só cria o que falta.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .. import banco, config
from . import cenarios, eventos, imagem_ia

POSES_KIT_VETOR = ("neutro", "falando", "feliz", "panico", "surpresa")
BOCAS_KIT_VETOR = ("A", "D")


def preparar_cenarios(roteiro: dict[str, Any], episodio_id: int | None = None,
                      desenhar: Callable[..., Any] | None = None,
                      progresso: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """Registra os cenários novos do roteiro e desenha os que o episódio usa e faltam na biblioteca."""
    desenhar = desenhar or imagem_ia.cenario
    criados = []
    for novo in cenarios.novos_do_roteiro(roteiro):
        if cenarios.registrar(novo, episodio_id):
            criados.append(novo["id"])
            eventos.publicar("cenario.criado", f"Cenário novo na biblioteca: {novo['nome']}.", "bom",
                             episodio_id=episodio_id, dados=novo)
    faltam = cenarios.faltando(roteiro)
    feitos, erros = [], []
    for i, (id_, hora) in enumerate(faltam):
        try:
            for proporcao, sufixo in (("16:9", "h"), ("9:16", "v")):
                destino = cenarios.imagem(id_, hora, sufixo)
                if not destino.exists():
                    desenhar(id_, hora, destino, proporcao)
            feitos.append(f"{id_}-{hora}")
        except Exception as erro:            # ComfyUI fora, teto do Gemini: segue com o reserva
            erros.append(f"{id_}-{hora}: {str(erro)[:80]}")
        if progresso:
            progresso((i + 1) / max(1, len(faltam)), f"{id_} ({hora})")
    return {"novos": criados, "desenhados": feitos, "erros": erros}


def caminho_multidao(cenario: str, hora: str, densidade: str) -> Path:
    """Camada de multidão de um lugar e hora, ao lado dos cenários da biblioteca."""
    return config.CENARIOS / f"{cenario}-{hora}-multidao-{densidade}.png"


def multidoes_do_roteiro(roteiro: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(cenário, hora, densidade) que as cenas pedem com figurantes em multidão."""
    usados = []
    for cena in roteiro.get("cenas", []):
        for item in cena.get("figurantes") or []:
            if isinstance(item, dict) and item.get("modo") == "multidao":
                chave = (cena.get("cenario") or "rua", cena.get("hora") or "dia",
                         item.get("densidade") or "cheia")
                if chave not in usados:
                    usados.append(chave)
    return usados


def preparar_multidoes(roteiro: dict[str, Any], episodio_id: int | None = None,
                       desenhar: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Desenha uma vez a camada de multidão de cada lugar que o episódio pede.
    Se falhar, a cena segue sem a camada (o erro vai no resumo)."""
    desenhar = desenhar or imagem_ia.desenhar_multidao
    feitos, erros = [], []
    for cenario, hora, densidade in multidoes_do_roteiro(roteiro):
        destino = caminho_multidao(cenario, hora, densidade)
        if destino.exists():
            continue
        try:
            desenhar(cenario, hora, densidade, destino)
            feitos.append(f"{cenario}-{hora}-{densidade}")
        except Exception as erro:            # ComfyUI fora, teto do Gemini: sem a camada
            erros.append(f"multidão {cenario}-{hora}: {str(erro)[:80]}")
    return {"desenhados": feitos, "erros": erros}


def preparar_objetos(roteiro: dict[str, Any], episodio_id: int | None = None,
                     criar: Callable[[str], Any] | None = None) -> dict[str, Any]:
    """Registra os objetos novos do roteiro e desenha + vetoriza os que o episódio usa e faltam."""
    from .vetor import objetos
    criar = criar or objetos.criar
    novos = []
    for o in objetos.novos_do_roteiro(roteiro):
        if objetos.registrar(o, episodio_id):
            novos.append(o["id"])
    feitos, erros = [], []
    for id_ in objetos.faltando(roteiro):
        try:
            criar(id_)
            feitos.append(id_)
            eventos.publicar("objeto.criado", f"Objeto novo na biblioteca: {id_}.", "bom",
                             episodio_id=episodio_id, dados={"objeto": id_})
        except Exception as erro:            # sem desenho: a cena segue sem o objeto na mão
            erros.append(f"{id_}: {str(erro)[:80]}")
    return {"novos": novos, "desenhados": feitos, "erros": erros}


MAX_EXPRESSOES_POR_EPISODIO = 4


def expressoes_faltando(roteiro: dict[str, Any], vetoriais: set[str]) -> dict[str, list[str]]:
    """Emoções que o roteiro pede a um personagem vetor e que ele ainda não tem desenhadas."""
    from .produtor import apelido
    from .vetor import arte
    pedidas: dict[str, set[str]] = {}
    q0 = roteiro.get("quadro0") or {}
    if q0.get("personagem"):
        pedidas.setdefault(q0["personagem"], set()).add(q0.get("emocao") or "panico")
    for c in roteiro.get("cenas", []):
        for p in c.get("personagens", []):
            if isinstance(p, dict) and p.get("nome"):
                pedidas.setdefault(p["nome"], set()).add(p.get("emocao") or "neutro")
        for f in c.get("falas", []):
            if f.get("personagem"):
                pedidas.setdefault(f["personagem"], set()).add(f.get("emocao") or "neutro")
    saida: dict[str, list[str]] = {}
    total = 0
    for nome in sorted(pedidas):
        if nome not in vetoriais:
            continue
        tem = set((arte.carregar(apelido(nome)) or {}).get("expressoes", {}))
        if not tem:
            continue
        faltam = sorted(e for e in pedidas[nome] if e in arte.EXPRESSOES and e not in tem)
        faltam = faltam[:max(0, MAX_EXPRESSOES_POR_EPISODIO - total)]
        if faltam:
            saida[nome] = faltam
            total += len(faltam)
    return saida


def gerar_expressoes(nome: str, expressoes: list[str], desenhar_kit: Callable[..., Any] | None = None
                     ) -> dict[str, Any]:
    """Desenha só o rosto que falta (mesmo corpo, a partir da folha) e junta à biblioteca de cabeças."""
    from .produtor import apelido
    from .vetor import arte
    slug = apelido(nome)
    pasta = config.PERSONAGENS / slug
    if not (pasta / "referencia.png").exists():
        return {"nome": nome, "novas": [], "motivo": "sem folha de referência para desenhar igual"}
    desenhar_kit = desenhar_kit or imagem_ia.kit_personagem
    ficha = {"nome": nome}
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE nome = ?", (nome,)).fetchone()
        if linha:
            ficha = dict(linha)
    desenhar_kit(ficha, pasta, tuple(expressoes), ("A",), False, imagem_ia.KIT_VETOR)
    arquivos = [f"{e}-A" for e in expressoes if (pasta / f"{e}-A.png").exists()]
    if not arquivos:
        return {"nome": nome, "novas": [], "motivo": "o desenho não saiu"}
    man = arte.vetorizar_cabecas(slug, so=arquivos)
    novas = [e for e in expressoes if e in man.get("expressoes", {})]
    from .vetor import boneco_arte
    boneco_arte._cache.pop(slug, None)
    if novas:
        eventos.publicar("expressao.criada", f"{nome}: expressão nova ({', '.join(novas)}).", "bom",
                         dados={"personagem": nome, "expressoes": novas})
    return {"nome": nome, "novas": novas,
            "motivo": "" if novas else "o rosto novo não encaixou no corpo (fica a expressão mais parecida)"}


def vetorizar_personagem(nome: str) -> dict[str, Any]:
    """Vetoriza o kit do personagem e, com o boneco completo, passa ele para vetor."""
    from .produtor import apelido
    from .vetor import arte, boneco_arte
    slug = apelido(nome)
    try:
        if not (arte.carregar(slug) or {}).get("itens"):
            arte.vetorizar_cabecas(slug)
        if len((arte.carregar_bracos(slug) or {}).get("lados", {})) < 2:
            arte.vetorizar_bracos(slug)
        if arte.carregar_roupa(slug) is None:
            arte.vetorizar_roupa(slug)
    except FileNotFoundError as erro:
        return {"nome": nome, "vetor": False, "motivo": str(erro)}
    except ValueError as erro:
        motivo = str(erro)
        if "axila" in motivo:
            eventos.publicar("personagem.precisa_axila",
                             f"{nome}: a manga encosta no corpo. Marque a axila no painel "
                             "(Banco de imagens › Vetorizar a arte › Marcar axilas).", "aviso",
                             dados={"personagem": nome, "slug": slug})
        return {"nome": nome, "vetor": False, "motivo": motivo}
    boneco_arte._cache.pop(slug, None)
    if boneco_arte.carregar(slug) is None:
        return {"nome": nome, "vetor": False, "motivo": "boneco incompleto (falta cabeça neutra?)"}
    with banco.conectar() as con:
        con.execute("UPDATE personagem SET arte_tipo = 'vetor' WHERE nome = ?", (nome,))
    eventos.publicar("personagem.vetorizado", f"{nome} ganhou o boneco no traço do canal (vetor).", "bom",
                     dados={"personagem": nome, "slug": slug})
    return {"nome": nome, "vetor": True, "motivo": ""}
