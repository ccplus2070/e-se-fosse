"""Desenhista: o agente que DESENHA as imagens no ComfyUI local.

Divisão de trabalho:
  Diretor de arte  escreve e revisa os prompts (campos `arte`, `acao_visual`,
                   correções da tela Direção).
  Desenhista       executa: desenha a folha do elenco e cada cena, confere a
                   própria imagem e redesenha quando reprova, com limite.

Regras que ele segue:
  - ComfyUI primeiro (grátis). O Gemini pago só entra se o ComfyUI falhar, e
    passa pelo registrar_gasto e pelo teto diário (imagem_ia._gerar).
  - No render final, só checkpoint de licença comercial (comfyui.LICENCAS_COMERCIAIS).
  - Prompt em inglês, sem nome de personagem e sem marca (limpar_prompt_arte).
  - Uma imagem por personagem por cena (regra 18): trocar de desenho a cada
    fala dentro da mesma cena é o que fazia o personagem "piscar".

Autoconferência: o que dá para MEDIR é medido (tamanho, proporção, áreas
brancas, fundo liso para recorte, corpo inteiro com os pés perto da base,
pele preenchida, cores chapadas). O que só um olho julga (obedece o enredo,
4 a 6 objetos, placas em português, traço do canal) vai para o
`verificador_visual` se você ligar um em Ajustes; senão fica PENDENTE para o
Diretor de arte, e o laudo diz isso. Nada aqui finge que viu o que não viu.
"""
from __future__ import annotations

import importlib
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from .. import config
from . import gastos, imagem_ia, trava

# O que a medição não alcança: sem verificador visual, vira pendência.
CONFERENCIA_HUMANA = {
    "cenario": ["obedece o enredo da cena", "4 a 6 objetos grandes e simples",
                "placas e palavras em português", "traço doodle do canal"],
    "personagem": ["obedece o enredo (a ação certa, o objeto certo)",
                   "mesmo personagem da folha", "traço doodle do canal"],
}

# Como cada reprovação vira instrução no próximo desenho.
CORRECOES = {
    "branco": "Fill every wall, floor, ceiling and sky with a flat color: no white areas at all.",
    "pes": "Full body visible, both feet firmly on the ground near the bottom of the image, "
           "nothing cut off, not floating.",
    "pele": "Fill skin, hair, clothes and shoes with solid colors; only the eyeballs are white.",
    "fundo": "Plain pure white background with nothing else on it.",
    "estilo": "Flat solid colors only, thick black outlines, no shading, no gradients, no texture.",
    "tamanho": "",
}


@dataclass
class Pedido:
    tipo: str                         # "personagem" | "cenario" | "inserto"
    prompt: str                       # em inglês, já sem nomes
    destino: Path
    proporcao: str = "1:1"
    referencia: Path | None = None    # folha do personagem (edição) ou nada
    contexto: dict[str, Any] = field(default_factory=dict)   # cena, quem, enredo em pt
    episodio_id: int | None = None


# --------------------------------------------------------------------------- #
# Autoconferência
# --------------------------------------------------------------------------- #

def _quase_branco(px: tuple, limite: int = 235) -> bool:
    return px[0] >= limite and px[1] >= limite and px[2] >= limite


def _amostra(img: Image.Image, lado: int = 160) -> Image.Image:
    copia = img.convert("RGBA")
    copia.thumbnail((lado, lado))
    return copia


def _fracao_branca(img: Image.Image) -> float:
    a = _amostra(img)
    px = [tuple(p) for p in np.asarray(a.convert("RGBA")).reshape(-1, 4) if p[3] > 0]   # getdata sai na Pillow 14
    return sum(_quase_branco(p) for p in px) / max(1, len(px))


def _fracao_borda_branca(img: Image.Image) -> float:
    a = _amostra(img).convert("RGB")
    w, h = a.size
    borda = [a.getpixel((x, y)) for x in range(w) for y in (0, h - 1)] + \
            [a.getpixel((x, y)) for y in range(h) for x in (0, w - 1)]
    return sum(_quase_branco(p) for p in borda) / max(1, len(borda))


def _cores_chapadas(img: Image.Image) -> float:
    """Quanto da imagem cabe em 24 cores (quantizadas). Desenho chapado: muito."""
    a = _amostra(img).convert("RGB").quantize(colors=64)
    contagem = sorted((c for c, _ in a.getcolors(64 * 64) or []), reverse=True)
    return sum(contagem[:24]) / max(1, sum(contagem))


def conferir(img: Image.Image, pedido: Pedido) -> dict[str, Any]:
    """Mede o que dá para medir. Devolve problemas (com chave de correção)."""
    problemas: list[dict[str, str]] = []
    medidas: dict[str, float] = {}
    larg, alt = imagem_ia.TAMANHOS.get(pedido.proporcao, imagem_ia.TAMANHOS["1:1"])
    razao_pedida, razao = larg / alt, img.width / max(1, img.height)
    medidas["proporcao"] = round(razao, 3)
    if abs(razao - razao_pedida) / razao_pedida > 0.04 or min(img.size) < 512:
        problemas.append({"chave": "tamanho",
                          "texto": f"tamanho {img.width}x{img.height} fora do pedido ({pedido.proporcao})"})

    medidas["chapado"] = round(_cores_chapadas(img), 3)
    if medidas["chapado"] < 0.55:
        problemas.append({"chave": "estilo", "texto": "muitas cores e degradês: não parece doodle chapado"})

    if pedido.tipo in ("cenario", "inserto"):
        # cena-surpresa (inserto) ocupa a tela inteira, como o cenário: branco é defeito.
        # Antes caía na regra do personagem e era MANDADA ter fundo branco (ep. 15, 03/12/2026).
        medidas["branco"] = round(_fracao_branca(img), 3)
        if medidas["branco"] > 0.06:
            problemas.append({"chave": "branco",
                              "texto": f"{int(medidas['branco'] * 100)}% de área branca no "
                                       f"{'cenário' if pedido.tipo == 'cenario' else 'quadro'}"})
    else:
        medidas["borda_branca"] = round(_fracao_borda_branca(img), 3)
        if medidas["borda_branca"] < 0.85:
            problemas.append({"chave": "fundo", "texto": "fundo não é branco liso: o recorte vai falhar"})
        recorte = imagem_ia.tirar_fundo(img)
        caixa = recorte.getchannel("A").getbbox()
        if not caixa:
            problemas.append({"chave": "pes", "texto": "nenhum personagem na imagem"})
        else:
            base = caixa[3] / recorte.height
            altura = (caixa[3] - caixa[1]) / recorte.height
            medidas["base"], medidas["altura"] = round(base, 3), round(altura, 3)
            if base < 0.80 or base > 0.995 or altura < 0.45:
                problemas.append({"chave": "pes",
                                  "texto": "corpo cortado, pequeno ou flutuando (pés longe da base)"})
            dentro = recorte.crop(caixa)
            medidas["pele_branca"] = round(_fracao_branca(dentro), 3)
            if medidas["pele_branca"] > 0.18:
                problemas.append({"chave": "pele", "texto": "partes do personagem sem cor (branco por dentro)"})

    pendentes = list(CONFERENCIA_HUMANA.get(pedido.tipo, []))
    visual = _verificador_visual()
    if visual is not None:
        try:
            for texto in visual(img, pedido) or []:
                problemas.append({"chave": "visual", "texto": str(texto)})
            pendentes = []
        except Exception as erro:            # o gancho é opcional: falha vira pendência
            pendentes.append(f"verificador visual falhou: {str(erro)[:80]}")
    return {"aprovada": not problemas, "problemas": problemas,
            "pendentes": pendentes, "medidas": medidas}


def _verificador_visual() -> Callable | None:
    """Gancho "modulo:funcao" em Ajustes › desenhista › verificador_visual."""
    alvo = str(config.carregar().get("desenhista", {}).get("verificador_visual") or "").strip()
    if not alvo or ":" not in alvo:
        return None
    modulo, funcao = alvo.split(":", 1)
    return getattr(importlib.import_module(modulo), funcao)


# --------------------------------------------------------------------------- #
# Desenhar com redesenho
# --------------------------------------------------------------------------- #

def _com_correcoes(prompt: str, problemas: list[dict[str, str]]) -> str:
    extra = [CORRECOES[p["chave"]] for p in problemas if CORRECOES.get(p["chave"])]
    return prompt if not extra else f"{prompt} FIX FROM PREVIOUS ATTEMPT: {' '.join(dict.fromkeys(extra))}"


def desenhar(pedido: Pedido, tentativas: int | None = None,
             gerar: Callable[..., Image.Image] | None = None) -> dict[str, Any]:
    """Desenha, confere e redesenha até `tentativas` vezes. Guarda a melhor.

    Se nenhuma passar, a melhor fica salva com aprovada=false: o Diretor de
    arte decide. O teto de gasto do Gemini (reserva) para tudo na hora.
    """
    tentativas = int(tentativas or config.carregar().get("desenhista", {}).get("tentativas", 3))
    tentativas = max(1, min(tentativas, 6))           # limite duro: nada de laço caro
    gerar = gerar or imagem_ia._gerar
    referencia = Image.open(pedido.referencia) if pedido.referencia else None
    melhor: tuple[Image.Image, dict] | None = None
    historico = []
    problemas: list[dict[str, str]] = []
    for n in range(tentativas):
        prompt = _com_correcoes(pedido.prompt, problemas)
        partes = ([referencia] if referencia is not None else []) + [prompt]
        try:
            img = gerar(partes, proporcao=pedido.proporcao, episodio_id=pedido.episodio_id,
                        detalhe=f"desenhista {pedido.destino.name} t{n + 1}", semente=1000 + n)
        except imagem_ia.ErroLicencaImagem:
            raise                      # instalação errada: parar, não seguir com pose
        except imagem_ia.ErroImagem as erro:
            historico.append({"tentativa": n + 1, "erro": str(erro)[:200]})
            break
        laudo = conferir(img, pedido)
        laudo["origem"] = imagem_ia.ultima_origem()
        historico.append({"tentativa": n + 1, **laudo})
        if melhor is None or len(laudo["problemas"]) < len(melhor[1]["problemas"]):
            melhor = (img, laudo)
        if laudo["aprovada"]:
            break
        problemas = laudo["problemas"]

    resultado: dict[str, Any] = {"destino": str(pedido.destino), "tipo": pedido.tipo,
                                 "contexto": pedido.contexto, "tentativas": historico}
    if melhor is None:
        resultado.update(aprovada=False, salva=False)
        return resultado
    img, laudo = melhor
    pedido.destino.parent.mkdir(parents=True, exist_ok=True)
    final = imagem_ia.tirar_fundo(img) if pedido.tipo == "personagem" else img.convert("RGB")
    final.save(pedido.destino)
    resultado.update(aprovada=laudo["aprovada"], salva=True, problemas=laudo["problemas"],
                     pendentes=laudo["pendentes"], origem=laudo.get("origem", {}))
    return resultado


# --------------------------------------------------------------------------- #
# Planejar um episódio: folhas do elenco + 1 imagem por personagem por cena
# --------------------------------------------------------------------------- #

# Ordem de força das ações: a mais forte da cena vira o desenho; as outras
# viram movimento (diretor de cena + câmera), sem trocar a imagem (regra 18).
FORCA_ACAO = ("falling", "fall", "shouting", "screaming", "shaking", "trembling", "jumping",
              "running", "pushing", "throwing", "crying", "hiding", "hugging", "dancing",
              "laughing", "eating", "drinking", "grabbing", "holding", "pointing", "writing",
              "sleeping")


def _forca(acao: str) -> int:
    texto = (acao or "").lower()
    for i, verbo in enumerate(FORCA_ACAO):
        if texto.startswith(verbo) or f" {verbo}" in texto:
            return i
    return len(FORCA_ACAO)


def _visual_da_arte(cena: dict[str, Any], nome: str) -> str:
    """Como o personagem ESTÁ na cena (transformação, objetos), campo `arte`.

    Aceita os dois formatos: o da v3, lista [{"personagem", "desenho"}], e o
    dicionário {"personagens": {nome: texto}, "cenario": texto}.
    """
    arte = cena.get("arte")
    if isinstance(arte, list):
        for item in arte:
            if isinstance(item, dict) and item.get("personagem") == nome and item.get("desenho"):
                return str(item["desenho"])
    if isinstance(arte, dict):
        por_nome = arte.get("personagens") or {}
        if isinstance(por_nome, dict) and por_nome.get(nome):
            return str(por_nome[nome])
    return ""


def _acao_da_cena(cena: dict[str, Any], nome: str, emocao: str) -> str:
    """O que vai no desenho do personagem NESTA cena (1 imagem por cena):
    o `arte` da cena (como ele está) + a ação mais forte dele nas falas.
    Sem nenhum dos dois, a pose da emoção."""
    visual = _visual_da_arte(cena, nome)
    acoes = [str(f.get("acao_visual") or (f.get("_direcao") or {}).get("prompt") or "")
             for f in cena.get("falas", []) if f.get("personagem") == nome]
    acoes = [a for a in acoes if a.strip()]
    acao = min(acoes, key=_forca) if acoes else ""
    if visual and acao:
        return f"{visual}. In this scene: {acao}"
    return visual or acao or imagem_ia.POSES.get(emocao, imagem_ia.POSES["neutro"])


def _fundo_da_cena(cena: dict[str, Any]) -> str:
    arte = cena.get("arte")
    if isinstance(arte, list):      # formato da v3: arte é dos personagens, não do fundo
        arte = None
    if isinstance(arte, str) and arte.strip():
        return arte
    if isinstance(arte, dict) and arte.get("cenario"):
        return str(arte["cenario"])
    from . import cenarios
    return (f"{cenarios.descricao(cena.get('cenario', ''))}. "
            f"{imagem_ia.HORAS.get(cena.get('hora', 'dia'), imagem_ia.HORAS['dia'])}")


def _fundo_especial(cena: dict[str, Any]) -> bool:
    """A cena pede um fundo próprio do enredo (campo arte/cenario)? Senão, vale o da biblioteca."""
    arte = cena.get("arte")
    return (isinstance(arte, str) and bool(arte.strip())) or (isinstance(arte, dict) and bool(arte.get("cenario")))


def _regras_julio() -> str:
    """As revisões do Julio para o desenhista (página Melhorias), coladas no fim do pedido."""
    from . import revisoes
    ativas = revisoes.ids_ativos("desenhista")
    if not ativas:
        return ""
    textos = [r["regra"] for r in revisoes.regras() if r["id"] in ativas]
    return " Owner's rules (follow them): " + " ".join(textos)


def inserto_arquivo(desenhos: Path, cena_id: int, k: int) -> Path:
    return desenhos / f"cena-{int(cena_id):02d}-inserto-{k}.png"


def planejar_episodio(roteiro: dict[str, Any], personagens: dict[str, dict],
                      pasta: Path, episodio_id: int | None = None) -> list[Pedido]:
    from .produtor import apelido

    from .vetor import escolha
    vetoriais = {n for n, tipo in escolha.tipos().items() if tipo == "vetor"}
    nomes = [n for n in personagens if n]
    pedidos: list[Pedido] = []
    # personagem vetorial não precisa de imagem: o esqueleto anima ele
    usados = sorted({p["nome"] for c in roteiro.get("cenas", []) for p in c.get("personagens", [])
                     if p.get("nome") and str(p.get("nome")).lower() != "narrador"
                     and p.get("nome") not in vetoriais})
    for nome in usados:
        ficha = personagens.get(nome) or {"nome": nome}
        folha = config.PERSONAGENS / apelido(nome) / "referencia.png"
        if not folha.exists():
            desc = imagem_ia.limpar_prompt_arte(
                ficha.get("prompt_arte") or ficha.get("descricao", ""), nomes, proprio=nome)
            pedidos.append(Pedido(
                "personagem",
                f"{imagem_ia.ESTILO} Character: {desc}. Standing straight, neutral friendly "
                f"expression, arms relaxed at the sides. {imagem_ia.NO_CHAO} {imagem_ia.FUNDO_LIMPO}",
                folha, contexto={"personagem": nome, "etapa": "folha do elenco"},
                episodio_id=episodio_id))

    desenhos = pasta / "desenhos"
    from . import cenarios
    for cena in roteiro.get("cenas", []):
        cid = int(cena.get("id", 0))
        alvo_fundo = desenhos / f"cena-{cid:02d}-fundo.png"
        da_biblioteca = cenarios.imagem(cena.get("cenario") or "rua", cena.get("hora") or "dia", "h")
        if not _fundo_especial(cena) and da_biblioteca.exists():
            # cena sem nada especial no fundo: reaproveita o cenário da biblioteca (não paga outro)
            if not alvo_fundo.exists():
                alvo_fundo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(da_biblioteca, alvo_fundo)
        else:
            fundo = imagem_ia.limpar_prompt_arte(_fundo_da_cena(cena), nomes)
            pedidos.append(Pedido(
                "cenario",
                f"{imagem_ia.ESTILO_CENARIO} An empty stage set, deserted, before anyone arrives: {fundo}. "
                "Full bleed, no border. Only 3 to 5 big simple objects, flat colors, no white areas. "
                "Keep the lower middle area empty. Any sign or word is in BRAZILIAN PORTUGUESE."
                + _regras_julio(),
                alvo_fundo, proporcao="16:9",
                contexto={"cena": cid, "enredo": cena.get("descricao_visual", "")},
                episodio_id=episodio_id))
        for k, ins in enumerate(cena.get("insertos") or []):
            desenho = imagem_ia.limpar_prompt_arte(str(ins.get("desenho") or ""), nomes)
            if not desenho:
                continue
            pedidos.append(Pedido(
                "inserto",
                f"{imagem_ia.ESTILO} A full-frame cartoon shot that shows this situation, filling "
                f"the whole picture edge to edge: {desenho}. Full bleed, no border, no white areas, "
                "flat colors. Any sign or word is in BRAZILIAN PORTUGUESE." + _regras_julio(),
                inserto_arquivo(desenhos, cid, k), proporcao="9:16",
                contexto={"cena": cid, "inserto": k, "enredo": str(ins.get("desenho"))[:200]},
                episodio_id=episodio_id))
        for p in cena.get("personagens", []):
            nome = p.get("nome")
            if not nome or str(nome).lower() == "narrador" or nome in vetoriais:
                continue
            acao = imagem_ia.limpar_prompt_arte(
                _acao_da_cena(cena, nome, p.get("emocao", "neutro")), nomes, proprio=nome)
            pedidos.append(Pedido(
                "personagem",
                f"{imagem_ia.MESMO}Redraw this exact character doing this, and follow it to "
                f"the letter: {acao}. If the description gives the character extra body parts "
                f"or things growing from the body, DRAW THEM. No props unless the description "
                f"names them. {imagem_ia.NO_CHAO} {imagem_ia.FUNDO_LIMPO}",
                desenhos / f"cena-{cid:02d}-{apelido(nome)}.png",
                referencia=config.PERSONAGENS / apelido(nome) / "referencia.png",
                contexto={"cena": cid, "personagem": nome,
                          "enredo": cena.get("descricao_visual", "")},
                episodio_id=episodio_id))
    return pedidos


def desenhar_episodio(roteiro: dict[str, Any], personagens: dict[str, dict], pasta: Path,
                      episodio_id: int | None = None, rascunho: bool = False,
                      progresso: Callable[[int, int, str], None] | None = None,
                      refazer: bool = False) -> dict[str, Any]:
    """Desenha tudo o que o episódio precisa e grava desenhos/laudo-desenhista.json."""
    marca = imagem_ia.RENDER_FINAL.set(not rascunho)
    try:
        with trava.trabalho_pesado(f"Desenhista: {roteiro.get('titulo', pasta.name)}"):
            pedidos = planejar_episodio(roteiro, personagens, pasta, episodio_id)
            gasto_antes = gastos.total_do_dia()
            itens = []
            for i, pedido in enumerate(pedidos, 1):
                if pedido.destino.exists() and not refazer:
                    itens.append({"destino": str(pedido.destino), "aprovada": None,
                                  "reaproveitada": True, "contexto": pedido.contexto})
                    continue
                if pedido.referencia and not pedido.referencia.exists():
                    itens.append({"destino": str(pedido.destino), "aprovada": False, "salva": False,
                                  "contexto": pedido.contexto,
                                  "erro": "sem folha do personagem: desenhe o elenco primeiro"})
                    continue
                itens.append(desenhar(pedido))
                if progresso:
                    progresso(i, len(pedidos), pedido.destino.name)
            laudo = {
                "episodio_id": episodio_id, "rascunho": rascunho, "total": len(itens),
                "aprovadas": sum(1 for x in itens if x.get("aprovada")),
                "reprovadas": [x["destino"] for x in itens if x.get("aprovada") is False],
                "gasto_gemini_usd": round(gastos.total_do_dia() - gasto_antes, 4),
                "itens": itens,
            }
            destino = pasta / "desenhos" / "laudo-desenhista.json"
            destino.parent.mkdir(parents=True, exist_ok=True)
            config.gravar_json(destino, laudo, ensure_ascii=False, indent=2, default=str)
            return laudo
    finally:
        imagem_ia.RENDER_FINAL.reset(marca)
