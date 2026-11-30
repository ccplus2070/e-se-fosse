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

from . import boneco_arte, movimento_arte, movimentos, personagens

VIEWBOX = (-180, -140, 760, 760)    # cabe o pulo, o braço levantado e o corpo deitado
FPS_CACHE = 30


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
        movimento_arte.carregar(apelido(nome), movimento), movimento, segundos)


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
        return boneco_arte.svg(boneco, pose, expressao, boca, objetos.carregar(objeto), efeito, soltura, braco)
    s = personagens.spec(nome)
    if s is None:
        raise KeyError(f"{nome} não tem versão vetorial")
    esqueleto = personagens.ESQUELETOS.get(s.get("esqueleto", "humano"), personagens.ESQUELETO_HUMANO)
    pecas = personagens.partes(s)
    boca = boca or personagens.BOCA_DA_EXPRESSAO.get(expressao, "X")
    cara = personagens.rosto(s, expressao, piscando, boca)
    pecas["cabeca"] = pecas.get("cabeca", "").replace("{ROSTO}", cara).replace("{ROSTO_CAO}", cara)

    def grupo(osso: str, dentro: str) -> str:
        return f'<g transform="{_transformar(esqueleto[osso]["pivo"], pose.get(osso, {}))}">{dentro}</g>'

    braco_e = grupo("braco_e_sup", pecas.get("braco_e_sup", "") + grupo("braco_e_inf", pecas.get("braco_e_inf", "")))
    braco_d = grupo("braco_d_sup", pecas.get("braco_d_sup", "") + grupo("braco_d_inf", pecas.get("braco_d_inf", "")))
    cabeca = grupo("cabeca", pecas.get("cabeca", ""))
    tronco = grupo("tronco", braco_d + pecas.get("tronco", "") + braco_e + cabeca)
    raiz = grupo("raiz", grupo("perna_d", pecas.get("perna_d", "")) +
                 grupo("perna_e", pecas.get("perna_e", "")) + tronco)
    x, y, w, h = VIEWBOX
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}" '
            f'width="{w}" height="{h}">{raiz}</svg>')


_cache: "OrderedDict[tuple, Image.Image]" = OrderedDict()
# Quadros RGBA em resolução de produção ocupam vários MiB cada.
_LIMITE = 160


def imagem(nome: str, movimento: str = "parado", segundos: float = 0.0, expressao: str = "neutro",
           boca: str | None = None, piscando: bool = False, altura: int = 760,
           objeto: str | None = None, efeito: tuple[str, float] | None = None) -> Image.Image:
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
        return _cache[chave]
    texto = svg(nome, movimento, tempo, expressao, boca, piscando,
                objeto=objeto, efeito=efeito)
    png = resvg_py.svg_to_bytes(svg_string=texto, height=altura)
    img = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
    _cache[chave] = img
    if len(_cache) > _LIMITE:
        _cache.popitem(last=False)
    return img


# boca falando: alterna formas no ritmo da fala (Rhubarb entra aqui depois)
_SEQ_BOCA = ("A", "E", "M", "O", "E", "A", "X", "E")


def boca_falando(t: float, nivel: float | None = None) -> str:
    if nivel is not None:
        if nivel < 0.08:
            return "X"
        if nivel < 0.32:
            return "E"
        return "O" if nivel < 0.56 else "A"
    return _SEQ_BOCA[int(t * 11) % len(_SEQ_BOCA)]


def piscando(nome: str, t: float) -> bool:
    desloca = (sum(map(ord, nome)) % 10) * 0.37
    return (t + desloca) % 3.7 < 0.13


def quadro_do_ator(nome: str, movimento: str, segundos: float, t: float, expressao: str,
                   falando: bool, altura: int = 760, objeto: str | None = None,
                   efeito: tuple[str, float] | None = None, nivel_boca: float | None = None) -> Image.Image:
    """O que a montagem chama: pose + piscar + boca (+ objeto na mão e efeito), prontos."""
    boca = boca_falando(t, nivel_boca) if falando else None
    return imagem(nome, movimento, segundos, expressao, boca, piscando(nome, t), altura,
                  objeto=objeto, efeito=efeito)


def info(nome: str) -> dict[str, Any]:
    """Esqueleto, partes e ordem: o que a prévia animada do painel usa."""
    boneco = boneco_da_arte(nome)
    if boneco is not None:              # o mesmo boneco que vai para o vídeo
        arte = boneco_arte.info(boneco)
        arte["bracos_por_movimento"] = {}
        for movimento in movimento_arte.POSES:
            dados = movimento_arte.carregar(boneco["slug"], movimento)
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
            "viewbox": VIEWBOX, "boca_da_expressao": personagens.BOCA_DA_EXPRESSAO}
