"""Monta o SVG de uma pose e transforma em imagem para a montagem.

pose = movimento (quadros-chave) + expressão + boca + piscar. O resultado é
o mesmo personagem em todo quadro (regra 18 por construção), com o corpo se
mexendo de verdade. Renderizado com resvg (MPL-2.0, sem dependência do
sistema); cada quadro fica em cache.
"""
from __future__ import annotations

import io
from collections import OrderedDict
from typing import Any

from PIL import Image

from . import boneco_arte, fala as fonemas, movimento_arte, movimentos, personagens

VIEWBOX = (-180, -140, 760, 760)    # cabe o pulo, o braço levantado e o corpo deitado
FPS_CACHE = 30


def _chao(esqueleto: dict[str, Any]) -> dict[str, float]:
    """Chão do esqueleto simplificado (pivô do quadril + comprimento da perna)."""
    perna = movimentos.PERNA if esqueleto is personagens.ESQUELETO_HUMANO else 92.0
    return {"x": esqueleto["raiz"]["pivo"][0], "y": esqueleto["raiz"]["pivo"][1] + perna,
            "raio": 0.5 * perna, "perna": perna, "escala": 1.0}


def _sombra_svg(pose: dict[str, dict[str, float]], esqueleto: dict[str, Any]) -> str:
    sm = movimentos.sombra(pose, _chao(esqueleto))
    return (f'<ellipse cx="{sm["cx"]:.1f}" cy="{sm["cy"]:.1f}" rx="{sm["rx"]:.1f}" '
            f'ry="{sm["ry"]:.1f}" fill="#000" opacity="{sm["opacidade"]:.2f}"/>')


def boneco_da_arte(nome: str) -> dict[str, Any] | None:
    """Boneco com as peças da arte original (cabeças, braço + manga, roupa, pernas), se já existir."""
    from ..produtor import apelido
    return boneco_arte.carregar(apelido(nome))


def _transformar(pivo: tuple[float, float], p: dict[str, float]) -> str:
    x, y = pivo
    return (f'translate({x + p.get("x", 0):.2f},{y + p.get("y", 0):.2f}) rotate({p.get("r", 0):.2f}) '
            f'scale({p.get("sx", 1):.4f},{p.get("sy", 1):.4f})')


def _braco_alternativo(nome: str, movimento: str, segundos: float, objeto: str | None) -> dict | None:
    if objeto or movimento not in movimento_arte.POSES:
        return None
    from ..produtor import apelido
    return movimento_arte.peca_no_tempo(
        movimento_arte.para_render(apelido(nome), movimento), movimento, segundos)


def svg(nome: str, movimento: str = "parado", segundos: float = 0.0, expressao: str = "neutro",
        boca: str | None = None, piscando: bool = False, pose_extra: dict | None = None,
        objeto: str | None = None, efeito: tuple[str, float] | None = None) -> str:
    """`objeto`: id da biblioteca de objetos (na mão); `efeito`: (nome, p) da biblioteca de efeitos.
    Os dois só no boneco da arte original."""
    pose = movimentos.pose(movimento, segundos)
    for osso, extra in (pose_extra or {}).items():
        pose.setdefault(osso, {}).update(extra)
    boneco = boneco_da_arte(nome)
    if boneco is not None:              # arte original vetorizada (traço do canal) vence o simplificado
        from . import objetos
        gesto = movimentos.MOVIMENTOS[movimentos.nome_do_movimento(movimento)]
        marco = gesto.get("solta_objeto_em")
        soltura = None
        if objeto and marco is not None:
            progresso = segundos / gesto["duracao"]
            if progresso >= marco:
                soltura = (movimentos.pose(movimento, gesto["duracao"] * marco),
                           min(1.0, (progresso - marco) / (1 - marco)))
        braco = _braco_alternativo(nome, movimentos.nome_do_movimento(movimento), segundos, objeto)
        return boneco_arte.svg(boneco, pose, expressao, boca, objetos.carregar(objeto), efeito, soltura, braco,
                              piscando=piscando)
    s = personagens.spec(nome)
    if s is None:
        raise KeyError(f"{nome} não tem versão vetorial")
    esqueleto = personagens.ESQUELETOS.get(s.get("esqueleto", "humano"), personagens.ESQUELETO_HUMANO)
    pecas = personagens.partes(s)
    boca = boca or personagens.BOCA_DA_EXPRESSAO.get(expressao, "X")
    # olhar e sobrancelha saem da própria pose: o rosto acompanha o gesto
    atuacao = movimentos.rosto(pose)
    cara = personagens.rosto(s, expressao, piscando, boca,
                             tuple(atuacao["olhar"]), atuacao["sobrancelha"])
    pecas["cabeca"] = pecas.get("cabeca", "").replace("{ROSTO}", cara).replace("{ROSTO_CAO}", cara)

    def grupo(osso: str, dentro: str) -> str:
        return f'<g transform="{_transformar(esqueleto[osso]["pivo"], pose.get(osso, {}))}">{dentro}</g>'

    braco_e = grupo("braco_e_sup", pecas.get("braco_e_sup", "") + grupo("braco_e_inf", pecas.get("braco_e_inf", "")))
    braco_d = grupo("braco_d_sup", pecas.get("braco_d_sup", "") + grupo("braco_d_inf", pecas.get("braco_d_inf", "")))
    cabeca = grupo("cabeca", pecas.get("cabeca", ""))
    tronco = grupo("tronco", braco_d + pecas.get("tronco", "") + braco_e + cabeca)
    raiz = grupo("raiz", grupo("perna_d", pecas.get("perna_d", "")) +
                 grupo("perna_e", pecas.get("perna_e", "")) + tronco)
    sombra = _sombra_svg(pose, esqueleto)
    x, y, w, h = VIEWBOX
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" '
            f'width="{w}" height="{h}">{sombra}{raiz}</svg>')


_cache: "OrderedDict[tuple, Image.Image]" = OrderedDict()
# Quadros RGBA em resolução de produção ocupam vários MiB cada.
_LIMITE = 160


def imagem(nome: str, movimento: str = "parado", segundos: float = 0.0, expressao: str = "neutro",
           boca: str | None = None, piscando: bool = False, altura: int = 760,
           objeto: str | None = None, efeito: tuple[str, float] | None = None,
           _sem_smear: bool = False) -> Image.Image:
    """PNG RGBA da pose, no tamanho pedido (cache por quadro de 1/30 s)."""
    import resvg_py
    efeito = (efeito[0], round(efeito[1] * 30) / 30) if efeito else None
    movimento = movimentos.nome_do_movimento(movimento)
    gesto = movimentos.MOVIMENTOS[movimento]
    duracao = gesto["duracao"]
    tempo = segundos % duracao if gesto["loop"] else min(duracao, max(0, segundos))
    tempo = min(duracao, round(tempo * FPS_CACHE) / FPS_CACHE)
    braco = _braco_alternativo(nome, movimento, tempo, objeto)
    variante = (braco["svg"], tuple(braco["ombro"]), braco["h"]) if braco else None
    chave = (nome, movimento, tempo, expressao, boca, piscando, altura, objeto, efeito, variante)
    if chave in _cache:
        _cache.move_to_end(chave)
        img = _cache[chave]
    else:
        texto = svg(nome, movimento, tempo, expressao, boca, piscando,
                    objeto=objeto, efeito=efeito)
        png = resvg_py.svg_to_bytes(svg_string=texto, height=altura)
        img = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
        _cache[chave] = img
        if len(_cache) > _LIMITE:
            _cache.popitem(last=False)
    if _sem_smear:
        return img
    return _com_arrasto(nome, movimento, tempo, expressao, boca, piscando, altura, objeto, efeito, img)


def _com_arrasto(nome: str, movimento: str, tempo: float, expressao: str, boca: str | None,
                 piscando: bool, altura: int, objeto: str | None,
                 efeito: tuple[str, float] | None, img: Image.Image) -> Image.Image:
    """Quadro com o anterior atrás, meio transparente: o arrasto do gesto rápido.

    Só entra quando `movimentos.smear` diz que o osso varreu rápido; devagar a
    imagem volta intacta. O quadro anterior já está no cache, então custa uma
    composição, não um render novo. O arrasto não é cacheado: cada quadro tem o
    seu, e o cache guarda só o desenho cru.
    """
    opacidade = movimentos.smear(movimento, tempo)
    if opacidade <= 0 or tempo < 1 / FPS_CACHE:
        return img
    fantasma = imagem(nome, movimento, tempo - 1 / FPS_CACHE, expressao, boca, piscando,
                      altura, objeto, efeito, _sem_smear=True).copy()
    if fantasma.size != img.size:
        return img
    # mistura (e não cola atrás): o corpo é opaco, então um fantasma por baixo
    # não apareceria. Um quadro anterior por cima é o que lê como arrasto.
    return Image.blend(img, fantasma, opacidade)


# boca falando: alterna formas no ritmo da fala (Rhubarb entra aqui depois)
_SEQ_BOCA = ("A", "E", "M", "O", "E", "A", "X", "E")


def boca_falando(t: float, nivel: float | None = None, texto: str | None = None,
                 duracao: float | None = None, cues=None) -> str:
    """Forma da boca agora.

    Com o alinhamento do áudio (Rhubarb), a boca segue o som de verdade; sem ele,
    segue os fonemas do texto (fala.py), que é o que dá a leitura de "está falando
    isto". O nível do áudio cala a boca no silêncio; sem texto, cai no nível e,
    sem nível, na sequência antiga.
    """
    if nivel is not None and nivel < 0.06:
        return "X"
    if cues:
        return fonemas.boca_do_alinhamento(cues, t)
    if texto and duracao and duracao > 0:
        return fonemas.boca(texto, duracao, t)
    if nivel is not None:
        if nivel < 0.32:
            return "E"
        return "O" if nivel < 0.56 else "A"
    return _SEQ_BOCA[int(t * 11) % len(_SEQ_BOCA)]


def piscando(nome: str, t: float) -> bool:
    desloca = (sum(map(ord, nome)) % 10) * 0.37
    return (t + desloca) % 3.7 < 0.13


def quadro_do_ator(nome: str, movimento: str, segundos: float, t: float, expressao: str,
                   falando: bool, altura: int = 760, objeto: str | None = None,
                   efeito: tuple[str, float] | None = None, nivel_boca: float | None = None,
                   fala: dict[str, Any] | None = None, cues=None) -> Image.Image:
    """O que a montagem chama: pose + piscar + boca (+ objeto na mão e efeito), prontos.

    `fala`: a fala da cena (início, fim e texto) — com ela a boca segue os fonemas.
    `cues`: alinhamento do áudio (fala.alinhamento), que vence o texto quando existe.
    """
    if not falando:
        boca = None
    elif fala:
        boca = boca_falando(t - float(fala.get("inicio", 0.0)), nivel_boca,
                            fala.get("texto"), float(fala["fim"]) - float(fala["inicio"]),
                            cues)
    else:
        boca = boca_falando(t, nivel_boca)
    return imagem(nome, movimento, segundos, expressao, boca, piscando(nome, t), altura,
                  objeto=objeto, efeito=efeito)


def info(nome: str) -> dict[str, Any]:
    """Esqueleto, partes e ordem: o que a prévia animada do painel usa."""
    boneco = boneco_da_arte(nome)
    if boneco is not None:              # o mesmo boneco que vai para o vídeo
        arte = boneco_arte.info(boneco)
        arte["bracos_por_movimento"] = {}
        for movimento in movimento_arte.POSES:
            dados = movimento_arte.para_render(boneco["slug"], movimento)
            if dados:
                arte["bracos_por_movimento"][movimento] = {
                    "fim": dados["fim"],
                    "quadros": [{"t": q["t"], "svg": boneco_arte.encaixar_braco(boneco["bracos"]["d"], q["peca"])}
                                for q in dados["quadros"]],
                }
        return {"nome": nome, "origem": "arte", "esqueleto": "humano", "arte": arte}
    s = personagens.spec(nome)
    if s is None:
        raise KeyError(nome)
    esq = personagens.ESQUELETOS.get(s.get("esqueleto", "humano"), personagens.ESQUELETO_HUMANO)
    pecas = personagens.partes(s)
    rostos = {f"{e}|{b}|{int(p)}": personagens.rosto(s, e, p, b)
              for e in ("neutro", "feliz", "panico", "surpresa", "bravo", "triste")
              for b in personagens.BOCAS for p in (False, True)}
    return {"nome": nome, "origem": s.get("origem"), "esqueleto": s.get("esqueleto", "humano"),
            "pivos": {k: v["pivo"] for k, v in esq.items()}, "partes": pecas, "rostos": rostos,
            "viewbox": VIEWBOX, "boca_da_expressao": personagens.BOCA_DA_EXPRESSAO,
            "chao": _chao(esq)}
