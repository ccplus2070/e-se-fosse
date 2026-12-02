"""Personagens vetoriais: o esqueleto comum e as partes em SVG.

Todo personagem vetorial usa o MESMO esqueleto (pontos de articulação),
por isso qualquer movimento de movimentos.py vale para todos, inclusive os
novos. Duas fontes de partes:

  - parâmetros (cores, cabelo, acessórios): o código desenha as partes. É o
    elenco fixo, abaixo em ELENCO;
  - partes prontas em SVG (dados/vetores/personagens/<apelido>.json), por
    exemplo vetorizadas de uma folha de partes do Gemini (etapa 2).

Coordenadas: tela de 400 x 620 com os pés em y=600. Cada parte é desenhada
no espaço do próprio osso, com o ponto de articulação na origem (0, 0).
"""
from __future__ import annotations

import json
from typing import Any

from ... import config

CONTORNO = "#1d1b18"
LINHA = f'stroke="{CONTORNO}" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"'

# Pontos de articulação (relativos ao osso pai). Igual para todo humano.
ESQUELETO_HUMANO = {
    "raiz": {"pai": None, "pivo": (200, 405)},
    "perna_e": {"pai": "raiz", "pivo": (-30, 0)},
    "perna_d": {"pai": "raiz", "pivo": (30, 0)},
    "tronco": {"pai": "raiz", "pivo": (0, 0)},
    "braco_e_sup": {"pai": "tronco", "pivo": (-60, -142)},
    "braco_e_inf": {"pai": "braco_e_sup", "pivo": (0, 82)},
    "braco_d_sup": {"pai": "tronco", "pivo": (60, -142)},
    "braco_d_inf": {"pai": "braco_d_sup", "pivo": (0, 82)},
    "cabeca": {"pai": "tronco", "pivo": (0, -160)},
}
# O cão usa os mesmos nomes: braco_e = pata da frente, braco_d = rabo.
ESQUELETO_CAO = {
    "raiz": {"pai": None, "pivo": (200, 500)},
    "perna_e": {"pai": "raiz", "pivo": (-60, 10)},
    "perna_d": {"pai": "raiz", "pivo": (55, 10)},
    "tronco": {"pai": "raiz", "pivo": (0, 0)},
    "braco_e_sup": {"pai": "tronco", "pivo": (25, 15)},
    "braco_e_inf": {"pai": "braco_e_sup", "pivo": (0, 60)},
    "braco_d_sup": {"pai": "tronco", "pivo": (-95, -30)},
    "braco_d_inf": {"pai": "braco_d_sup", "pivo": (0, 0)},
    "cabeca": {"pai": "tronco", "pivo": (85, -45)},
}
ESQUELETOS = {"humano": ESQUELETO_HUMANO, "cao": ESQUELETO_CAO}

# Ordem de desenho: quem vem depois fica por cima.
ORDEM = ["perna_d", "perna_e", "tronco", "braco_d_sup", "braco_d_inf",
         "braco_e_sup", "braco_e_inf", "cabeca"]

ELENCO: dict[str, dict[str, Any]] = {
    "Léo": {"esqueleto": "humano", "pele": "#F6CFA0", "cabelo": "#F08A2C", "estilo_cabelo": "bone",
            "bone": "#2E6BE6", "roupa": "#FFD84A", "calca": "#3B6FD8", "sapato": "#E5534B"},
    "Mel": {"esqueleto": "humano", "pele": "#F6CFA0", "cabelo": "#F08A2C", "estilo_cabelo": "chiquinhas",
            "oculos": True, "roupa": "#5BC85B", "calca": "#3B6FD8", "sapato": "#FFFFFF", "raio": True},
    "Dona Sônia": {"esqueleto": "humano", "pele": "#E9B58A", "cabelo": "#6B4226", "estilo_cabelo": "coque",
                   "oculos": True, "roupa": "#9B7BE0", "calca": "#4A4A5A", "sapato": "#2B2B2B"},
    "Tucano": {"esqueleto": "humano", "pele": "#D6A06E", "cabelo": "#1D1B18", "estilo_cabelo": "baguncado",
               "roupa": "#8A8F9C", "calca": "#2E3A55", "sapato": "#FFFFFF", "sono": True},
    "Seu Jorge": {"esqueleto": "humano", "pele": "#E2A77F", "cabelo": "#C8C8C8", "estilo_cabelo": "careca",
                  "roupa": "#E5534B", "calca": "#8A8F9C", "sapato": "#5A3A22", "xadrez": True,
                  "sobrancelha_grossa": True},
    "Bolinha": {"esqueleto": "cao", "pelo": "#E8C98F", "mancha": "#B9824C"},
}

# Boca por expressão (quando não está falando)
BOCA_DA_EXPRESSAO = {"neutro": "X", "feliz": "sorriso", "empolgado": "A", "panico": "O",
                     "surpresa": "O", "bravo": "bravo", "triste": "triste"}
BOCAS = ("X", "M", "E", "A", "O", "sorriso", "bravo", "triste")


# --------------------------------------------------------------------------- #
# Rosto
# --------------------------------------------------------------------------- #

def _olhos(spec: dict[str, Any], expressao: str, piscando: bool,
           olhar: tuple[float, float] = (0.0, 0.0), sobrancelha: float = 0.0) -> str:
    """Olhos e sobrancelhas. As pupilas andam dentro do branco do olho e a
    sobrancelha sobe/desce — é a atuação do rosto (`olhar`, `sobrancelha`).

    As duas camadas ficam marcadas (data-pupila / data-sobrancelha) para a prévia
    do painel mexer nelas a cada quadro, como as camadas do boneco.
    """
    y = -92
    olhos = pupila = ""
    if piscando or (spec.get("sono") and expressao == "neutro"):
        olhos = f'<path d="M-44 {y} h26 M18 {y} h26" stroke="{CONTORNO}" stroke-width="6" stroke-linecap="round"/>'
    else:
        r = 17 if expressao in ("panico", "surpresa") else 14
        pup = 7 if expressao != "panico" else 5
        olhos = (f'<circle cx="-31" cy="{y}" r="{r}" fill="#fff" {LINHA}/>'
                 f'<circle cx="31" cy="{y}" r="{r}" fill="#fff" {LINHA}/>')
        limite = 0.42 * r                    # a pupila não sai do branco do olho
        dx = max(-limite, min(limite, float(olhar[0])))
        dy = max(-limite, min(limite, float(olhar[1])))
        pupila = (f'<g data-pupila="" transform="translate({dx:.2f},{dy:.2f})">'
                  f'<circle cx="-28" cy="{y + 2}" r="{pup}" fill="{CONTORNO}"/>'
                  f'<circle cx="28" cy="{y + 2}" r="{pup}" fill="{CONTORNO}"/></g>')
    larg = 10 if spec.get("sobrancelha_grossa") else 6
    sobe = {"surpresa": -14, "panico": -12, "bravo": 4, "triste": -6}.get(expressao, -6)
    if expressao == "bravo":
        sob = f'M-50 {y - 30} L-16 {y - 20} M50 {y - 30} L16 {y - 20}'
    elif expressao == "triste":
        sob = f'M-48 {y - 22} L-16 {y - 30} M48 {y - 22} L16 {y - 30}'
    else:
        sob = f'M-48 {y - 24 + sobe} Q-32 {y - 34 + sobe} -16 {y - 24 + sobe} M48 {y - 24 + sobe} Q32 {y - 34 + sobe} 16 {y - 24 + sobe}'
    oculos = ""
    if spec.get("oculos"):
        oculos = (f'<circle cx="-31" cy="{y}" r="24" fill="none" {LINHA}/><circle cx="31" cy="{y}" r="24" fill="none" {LINHA}/>'
                  f'<path d="M-7 {y} h14" {LINHA}/>')
    sobrancelhas = (f'<g data-sobrancelha="" transform="translate(0,{-float(sobrancelha) + 0.0:.2f})">'
                    f'<path d="{sob}" fill="none" stroke="{CONTORNO}" stroke-width="{larg}" '
                    f'stroke-linecap="round"/></g>')
    return olhos + pupila + sobrancelhas + oculos


def _boca(forma: str) -> str:
    y = -42
    fundo = f'fill="#7A2E2E" {LINHA}'
    return {
        "X": f'<path d="M-16 {y} Q0 {y + 8} 16 {y}" fill="none" {LINHA}/>',
        "M": f'<path d="M-14 {y} h28" {LINHA}/>',
        "E": f'<path d="M-18 {y - 4} Q0 {y + 14} 18 {y - 4} Z" {fundo}/>',
        "A": f'<path d="M-22 {y - 8} Q0 {y + 28} 22 {y - 8} Z" {fundo}/>',
        "O": f'<ellipse cx="0" cy="{y + 2}" rx="11" ry="15" {fundo}/>',
        "sorriso": f'<path d="M-24 {y - 6} Q0 {y + 22} 24 {y - 6} Z" {fundo}/>',
        "bravo": f'<path d="M-18 {y + 4} Q0 {y - 8} 18 {y + 4}" fill="none" {LINHA}/>',
        "triste": f'<path d="M-16 {y + 6} Q0 {y - 6} 16 {y + 6}" fill="none" {LINHA}/>',
    }.get(forma, "")


def _cabelo(spec: dict[str, Any]) -> tuple[str, str]:
    """(atrás da cabeça, na frente da cabeça)"""
    c = spec.get("cabelo", "#333")
    estilo = spec.get("estilo_cabelo", "curto")
    if estilo == "careca":
        return "", (f'<path d="M-80 -78 q-6 -30 10 -46 M80 -78 q6 -30 -10 -46" fill="none" '
                    f'stroke="{c}" stroke-width="18" stroke-linecap="round"/>')
    if estilo == "bone":
        return "", (f'<path d="M-78 -112 Q0 -205 78 -112 Z" fill="{spec.get("bone", "#2E6BE6")}" {LINHA}/>'
                    f'<path d="M60 -116 L118 -108 L62 -96 Z" fill="{spec.get("bone", "#2E6BE6")}" {LINHA}/>'
                    f'<path d="M-80 -104 q-10 22 4 38" fill="none" stroke="{c}" stroke-width="14" stroke-linecap="round"/>')
    atras = ""
    if estilo == "coque":
        atras = (f'<circle cx="0" cy="-178" r="30" fill="{c}" {LINHA}/>'
                 f'<path d="M14 -196 l20 -22" stroke="#F0C040" stroke-width="7" stroke-linecap="round"/>')
    if estilo == "chiquinhas":
        atras = (f'<circle cx="-92" cy="-104" r="26" fill="{c}" {LINHA}/>'
                 f'<circle cx="92" cy="-104" r="26" fill="{c}" {LINHA}/>')
    if estilo == "baguncado":
        frente = (f'<path d="M-84 -90 L-90 -130 L-60 -120 L-55 -165 L-20 -140 L0 -176 L22 -142 L58 -166 '
                  f'L60 -122 L92 -128 L84 -90 Q0 -132 -84 -90 Z" fill="{c}" {LINHA}/>')
        return atras, frente
    frente = f'<path d="M-82 -92 Q-86 -172 0 -170 Q86 -172 82 -92 Q50 -128 0 -124 Q-50 -128 -82 -92 Z" fill="{c}" {LINHA}/>'
    return atras, frente


# --------------------------------------------------------------------------- #
# Partes
# --------------------------------------------------------------------------- #

def _partes_humano(spec: dict[str, Any]) -> dict[str, str]:
    pele, roupa = spec.get("pele", "#F6CFA0"), spec.get("roupa", "#8CC8FF")
    calca, sapato = spec.get("calca", "#3B6FD8"), spec.get("sapato", "#FFFFFF")
    perna = (f'<rect x="-17" y="-6" width="34" height="180" rx="14" fill="{calca}" {LINHA}/>'
             f'<ellipse cx="8" cy="182" rx="28" ry="15" fill="{sapato}" {LINHA}/>')
    detalhe = ""
    if spec.get("xadrez"):
        detalhe = "".join(f'<path d="M-50 {y} h100" stroke="#9E2F2A" stroke-width="5"/>' for y in (-120, -80, -40))
        detalhe += "".join(f'<path d="M{x} -150 v150" stroke="#9E2F2A" stroke-width="5"/>' for x in (-25, 25))
    if spec.get("raio"):
        detalhe = f'<path d="M6 -120 L-14 -78 L4 -78 L-8 -38 L22 -88 L4 -88 L16 -120 Z" fill="#FFD84A" {LINHA}/>'
    tronco = (f'<rect x="-64" y="-168" width="128" height="182" rx="42" fill="{roupa}" {LINHA}/>{detalhe}'
              f'<path d="M-22 -166 Q0 -146 22 -166" fill="none" {LINHA}/>')
    braco_sup = f'<rect x="-15" y="-8" width="30" height="96" rx="15" fill="{roupa}" {LINHA}/>'
    braco_inf = (f'<rect x="-12" y="-4" width="24" height="70" rx="12" fill="{pele}" {LINHA}/>'
                 f'<circle cx="0" cy="74" r="19" fill="{pele}" {LINHA}/>')
    atras, frente = _cabelo(spec)
    cabeca = (f'{atras}<rect x="-16" y="-24" width="32" height="34" fill="{pele}" {LINHA}/>'
              f'<ellipse cx="0" cy="-88" rx="84" ry="80" fill="{pele}" {LINHA}/>'
              f'<ellipse cx="-86" cy="-84" rx="12" ry="18" fill="{pele}" {LINHA}/>'
              f'<ellipse cx="86" cy="-84" rx="12" ry="18" fill="{pele}" {LINHA}/>{frente}'
              '{ROSTO}')
    return {"perna_e": perna, "perna_d": perna, "tronco": tronco,
            "braco_e_sup": braco_sup, "braco_d_sup": braco_sup,
            "braco_e_inf": braco_inf, "braco_d_inf": braco_inf, "cabeca": cabeca}


def _partes_cao(spec: dict[str, Any]) -> dict[str, str]:
    pelo, mancha = spec.get("pelo", "#E8C98F"), spec.get("mancha", "#B9824C")
    perna = (f'<rect x="-15" y="-10" width="30" height="92" rx="14" fill="{pelo}" {LINHA}/>'
             f'<ellipse cx="6" cy="84" rx="22" ry="12" fill="{pelo}" {LINHA}/>')
    tronco = f'<ellipse cx="0" cy="-10" rx="115" ry="62" fill="{pelo}" {LINHA}/>'
    cabeca = (f'<path d="M-62 -80 q-40 50 -10 96 q18 -6 22 -40 Z" fill="{mancha}" {LINHA}/>'
              f'<path d="M62 -80 q40 50 10 96 q-18 -6 -22 -40 Z" fill="{mancha}" {LINHA}/>'
              f'<ellipse cx="0" cy="-60" rx="74" ry="66" fill="{pelo}" {LINHA}/>'
              f'<ellipse cx="-26" cy="-72" rx="26" ry="22" fill="{mancha}"/>'
              f'<ellipse cx="0" cy="-26" rx="16" ry="11" fill="{CONTORNO}"/>'
              '{ROSTO_CAO}')
    rabo = f'<path d="M0 0 q-30 -40 -10 -80" fill="none" stroke="{CONTORNO}" stroke-width="20" stroke-linecap="round"/>' \
           f'<path d="M0 0 q-30 -40 -10 -80" fill="none" stroke="{pelo}" stroke-width="10" stroke-linecap="round"/>'
    return {"perna_e": perna, "perna_d": perna, "tronco": tronco, "braco_e_sup": perna,
            "braco_e_inf": "", "braco_d_sup": rabo, "braco_d_inf": "", "cabeca": cabeca}


def _rosto_cao(expressao: str, piscando: bool, boca: str) -> str:
    if piscando:
        olhos = f'<path d="M-40 -78 h22 M18 -78 h22" stroke="{CONTORNO}" stroke-width="6" stroke-linecap="round"/>'
    else:
        olhos = (f'<circle cx="-28" cy="-78" r="15" fill="#fff" {LINHA}/><circle cx="28" cy="-78" r="15" fill="#fff" {LINHA}/>'
                 f'<circle cx="-24" cy="-76" r="7" fill="{CONTORNO}"/><circle cx="30" cy="-76" r="7" fill="{CONTORNO}"/>')
    lingua = ('<path d="M-8 -6 q8 30 16 0 Z" fill="#F07C8F" stroke="#1d1b18" stroke-width="4"/>'
              if boca in ("A", "E", "sorriso", "O") or expressao in ("feliz", "empolgado") else
              '<path d="M-14 -10 q14 10 28 0" fill="none" stroke="#1d1b18" stroke-width="5"/>')
    return olhos + lingua


# --------------------------------------------------------------------------- #
# Carregar
# --------------------------------------------------------------------------- #

def _pasta():
    return config.DADOS / "vetores" / "personagens"


def _apelido(nome: str) -> str:
    from ..produtor import apelido
    return apelido(nome)


def personalizados() -> dict[str, dict[str, Any]]:
    saida = {}
    if _pasta().exists():
        for arq in sorted(_pasta().glob("*.json")):
            try:
                spec = json.loads(arq.read_text("utf-8"))
                saida[spec.get("nome") or arq.stem] = spec
            except (OSError, ValueError):
                continue
    return saida


def spec(nome: str) -> dict[str, Any] | None:
    """Ficha vetorial do personagem (personalizada vence a do elenco fixo)."""
    from . import figurantes
    if figurantes.eh_figurante(nome):
        return figurantes.ficha(nome)
    feita = personalizados().get(nome)
    if feita:
        return {**feita, "origem": feita.get("origem", "vetorizado")}
    base = ELENCO.get(nome)
    return {**base, "nome": nome, "origem": "codigo"} if base else None


def disponiveis() -> list[str]:
    return sorted(set(ELENCO) | set(personalizados()))


def partes(s: dict[str, Any]) -> dict[str, str]:
    if s.get("partes"):
        return dict(s["partes"])
    return _partes_cao(s) if s.get("esqueleto") == "cao" else _partes_humano(s)


def rosto(s: dict[str, Any], expressao: str, piscando: bool, boca: str,
          olhar: tuple[float, float] = (0.0, 0.0), sobrancelha: float = 0.0) -> str:
    if s.get("esqueleto") == "cao":
        return _rosto_cao(expressao, piscando, boca)
    return _olhos(s, expressao, piscando, olhar, sobrancelha) + _boca(boca)


def gravar_personalizado(dados: dict[str, Any]) -> None:
    _pasta().mkdir(parents=True, exist_ok=True)
    (_pasta() / f"{_apelido(dados['nome'])}.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=2), "utf-8")
