"""Movimentos do esqueleto vetorial, em quadros-chave com suavização.

O mesmo formato serve o vídeo (Python, render.py) e a prévia ao vivo no
painel (JavaScript, app.js lê GET /api/vetor/movimentos): é animação "de
site", com curvas de suavização (ease) como no CSS.

Cada movimento:
    {"duracao": s, "loop": bool, "trilhas": {osso: [quadro, ...]}}
Cada quadro:
    {"t": 0..1, "r": graus, "x": px, "y": px, "sx": escala, "sy": escala,
     "ease": "linear|in|out|inOut|back|elastic"}
`ease` vale para o trecho que CHEGA naquele quadro. Propriedade que um
quadro não cita continua com o valor do quadro anterior.

Ossos: raiz (quadril), tronco, cabeca, braco_e_sup, braco_e_inf,
braco_d_sup, braco_d_inf, perna_e, perna_d. "e" = esquerda de quem olha a
tela. Ângulo positivo gira no sentido horário.
"""
from __future__ import annotations

import math
from typing import Any

PROPS = ("r", "x", "y", "sx", "sy")
PADRAO = {"r": 0.0, "x": 0.0, "y": 0.0, "sx": 1.0, "sy": 1.0}


# --------------------------------------------------------------------------- #
# Curvas de suavização (as mesmas do app.js)
# --------------------------------------------------------------------------- #

def suavizar(nome: str, p: float) -> float:
    p = max(0.0, min(1.0, p))
    if nome == "linear":
        return p
    if nome == "in":
        return p * p * p
    if nome == "out":
        return 1 - (1 - p) ** 3
    if nome == "back":            # passa um pouco do ponto e volta
        c1, c3 = 1.70158, 2.70158
        return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2
    if nome == "elastic":         # chega balançando
        if p in (0.0, 1.0):
            return p
        return 2 ** (-10 * p) * math.sin((p * 10 - 0.75) * (2 * math.pi) / 3) + 1
    return 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2   # inOut


# --------------------------------------------------------------------------- #
# Biblioteca
# --------------------------------------------------------------------------- #

def _k(t: float, ease: str = "inOut", **v: float) -> dict[str, Any]:
    return {"t": t, "ease": ease, **v}


def _respira(base: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, list[dict[str, Any]]]:
    """Respiração e braços soltos: o corpo nunca fica parado."""
    trilhas = {
        "tronco": [_k(0, sy=1.0), _k(0.5, sy=1.018), _k(1, sy=1.0)],
        "cabeca": [_k(0, r=-1.5), _k(0.5, r=1.5), _k(1, r=-1.5)],
        "braco_e_sup": [_k(0, r=6), _k(0.5, r=8), _k(1, r=6)],
        "braco_d_sup": [_k(0, r=-6), _k(0.5, r=-8), _k(1, r=-6)],
        "braco_e_inf": [_k(0, r=-4), _k(1, r=-4)],
        "braco_d_inf": [_k(0, r=4), _k(1, r=4)],
    }
    trilhas.update(base or {})
    return trilhas


MOVIMENTOS: dict[str, dict[str, Any]] = {
    "parado": {"duracao": 3.2, "loop": True, "trilhas": _respira()},
    "fala": {"duracao": 1.6, "loop": True, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-10), _k(0.35, "back", r=-55), _k(0.7, r=-40), _k(1, r=-10)],
        "braco_d_inf": [_k(0, r=10), _k(0.35, "back", r=-50), _k(0.7, r=-35), _k(1, r=10)],
        "cabeca": [_k(0, r=-3), _k(0.3, r=4), _k(0.65, r=-2), _k(1, r=-3)],
        "tronco": [_k(0, r=0), _k(0.35, r=-3), _k(1, r=0)],
    })},
    "apontar": {"duracao": 1.4, "loop": False, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-6), _k(0.3, "back", r=-100), _k(1, r=-96)],
        "braco_d_inf": [_k(0, r=4), _k(0.3, "back", r=-5), _k(1, r=-2)],
        "tronco": [_k(0, r=0), _k(0.3, "out", r=-6), _k(1, r=-5)],
        "cabeca": [_k(0, r=0), _k(0.3, "out", r=-6), _k(1, r=-4)],
    })},
    "pular": {"duracao": 1.0, "loop": True, "trilhas": {
        "raiz": [_k(0, y=0, sy=1.0), _k(0.15, "out", y=6, sy=0.9), _k(0.45, "out", y=-90, sy=1.06),
                 _k(0.75, "in", y=0, sy=1.0), _k(0.85, "out", y=6, sy=0.92), _k(1, y=0, sy=1.0)],
        "braco_e_sup": [_k(0, r=10), _k(0.45, "out", r=150), _k(0.85, r=20), _k(1, r=10)],
        "braco_d_sup": [_k(0, r=-10), _k(0.45, "out", r=-150), _k(0.85, r=-20), _k(1, r=-10)],
        "perna_e": [_k(0, r=0), _k(0.45, r=-14), _k(0.75, r=0)],
        "perna_d": [_k(0, r=0), _k(0.45, r=14), _k(0.75, r=0)],
    }},
    "cair": {"duracao": 1.3, "loop": False, "trilhas": {
        # cai para trás e fica deitado no chão (quadril desce até perto dos pés)
        "raiz": [_k(0, r=0, x=0, y=0), _k(0.25, "out", r=12, x=-10, y=-20),
                 _k(0.7, "in", r=-84, x=110, y=150), _k(0.8, "out", r=-78, x=104, y=140),
                 _k(1, "elastic", r=-82, x=108, y=146)],
        "braco_e_sup": [_k(0, r=6), _k(0.3, "out", r=140), _k(1, r=120)],
        "braco_d_sup": [_k(0, r=-6), _k(0.3, "out", r=-150), _k(1, r=-120)],
        "perna_e": [_k(0, r=0), _k(0.5, r=-35), _k(1, r=-20)],
        "perna_d": [_k(0, r=0), _k(0.5, r=30), _k(1, r=15)],
        "cabeca": [_k(0, r=0), _k(0.7, r=-10), _k(1, r=-6)],
    }},
    "tremer": {"duracao": 0.24, "loop": True, "trilhas": _respira({
        "raiz": [_k(0, "linear", x=-4), _k(0.25, "linear", x=4), _k(0.5, "linear", x=-3),
                 _k(0.75, "linear", x=3), _k(1, "linear", x=-4)],
        "braco_e_sup": [_k(0, r=25), _k(0.5, r=30), _k(1, r=25)],
        "braco_d_sup": [_k(0, r=-25), _k(0.5, r=-30), _k(1, r=-25)],
        "braco_e_inf": [_k(0, r=-70), _k(1, r=-70)],
        "braco_d_inf": [_k(0, r=70), _k(1, r=70)],
    })},
    "rir": {"duracao": 0.7, "loop": True, "trilhas": _respira({
        "tronco": [_k(0, r=0, sy=1.0), _k(0.5, "out", r=6, sy=0.95), _k(1, r=0, sy=1.0)],
        "cabeca": [_k(0, r=-8), _k(0.5, "out", r=10), _k(1, r=-8)],
        "braco_e_sup": [_k(0, r=30), _k(0.5, r=38), _k(1, r=30)],
        "braco_e_inf": [_k(0, r=-90), _k(1, r=-90)],
        "braco_d_sup": [_k(0, r=-30), _k(0.5, r=-38), _k(1, r=-30)],
        "braco_d_inf": [_k(0, r=90), _k(1, r=90)],
    })},
    "chorar": {"duracao": 1.2, "loop": True, "trilhas": _respira({
        "cabeca": [_k(0, r=10, y=4), _k(0.5, r=6, y=8), _k(1, r=10, y=4)],
        "braco_e_sup": [_k(0, r=-30), _k(1, r=-30)],
        "braco_e_inf": [_k(0, r=-120), _k(0.5, r=-128), _k(1, r=-120)],
        "braco_d_sup": [_k(0, r=30), _k(1, r=30)],
        "braco_d_inf": [_k(0, r=120), _k(0.5, r=128), _k(1, r=120)],
        "tronco": [_k(0, sy=1.0), _k(0.25, "out", sy=0.97), _k(0.5, sy=1.0), _k(0.75, sy=0.97), _k(1, sy=1.0)],
    })},
    "comer": {"duracao": 1.0, "loop": True, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-25), _k(0.4, "out", r=-40), _k(0.6, r=-40), _k(1, r=-25)],
        "braco_d_inf": [_k(0, r=-60), _k(0.4, "out", r=-130), _k(0.6, r=-130), _k(1, r=-60)],
        "cabeca": [_k(0, r=0, y=0), _k(0.45, r=4, y=3), _k(0.55, r=-2, y=-1), _k(1, r=0, y=0)],
    })},
    "correr": {"duracao": 0.5, "loop": True, "trilhas": {
        "raiz": [_k(0, y=0), _k(0.25, "out", y=-14), _k(0.5, "in", y=0), _k(0.75, "out", y=-14), _k(1, "in", y=0)],
        "tronco": [_k(0, r=-10), _k(1, r=-10)],
        "perna_e": [_k(0, r=-35), _k(0.5, r=35), _k(1, r=-35)],
        "perna_d": [_k(0, r=35), _k(0.5, r=-35), _k(1, r=35)],
        "braco_e_sup": [_k(0, r=-45), _k(0.5, r=45), _k(1, r=-45)],
        "braco_d_sup": [_k(0, r=45), _k(0.5, r=-45), _k(1, r=45)],
        "braco_e_inf": [_k(0, r=-60), _k(1, r=-60)],
        "braco_d_inf": [_k(0, r=60), _k(1, r=60)],
    }},
    "dancar": {"duracao": 1.0, "loop": True, "trilhas": {
        "raiz": [_k(0, x=-14, r=-6), _k(0.5, "back", x=14, r=6), _k(1, "back", x=-14, r=-6)],
        "braco_e_sup": [_k(0, r=150), _k(0.5, r=60), _k(1, r=150)],
        "braco_d_sup": [_k(0, r=-60), _k(0.5, r=-150), _k(1, r=-60)],
        "perna_e": [_k(0, r=-12), _k(0.5, r=8), _k(1, r=-12)],
        "perna_d": [_k(0, r=-8), _k(0.5, r=12), _k(1, r=-8)],
        "cabeca": [_k(0, r=-8), _k(0.5, r=8), _k(1, r=-8)],
    }},
    "gritar": {"duracao": 0.9, "loop": True, "trilhas": _respira({
        "braco_e_sup": [_k(0, r=150), _k(0.5, r=160), _k(1, r=150)],
        "braco_d_sup": [_k(0, r=-150), _k(0.5, r=-160), _k(1, r=-150)],
        "cabeca": [_k(0, r=0, sy=1.0), _k(0.5, "out", r=-4, sy=1.05), _k(1, r=0, sy=1.0)],
        "tronco": [_k(0, sy=1.0), _k(0.5, "out", sy=1.04), _k(1, sy=1.0)],
    })},
    "acenar": {"duracao": 0.8, "loop": True, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-140), _k(1, r=-140)],
        "braco_d_inf": [_k(0, r=-20), _k(0.5, r=30), _k(1, r=-20)],
    })},
    "pegar": {"duracao": 1.2, "loop": False, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-6), _k(0.4, "back", r=-75), _k(1, r=-60)],
        "braco_d_inf": [_k(0, r=4), _k(0.4, "back", r=-40), _k(1, r=-70)],
        "tronco": [_k(0, r=0), _k(0.4, r=-8), _k(1, r=-3)],
    })},
    "empurrar": {"duracao": 1.0, "loop": True, "trilhas": {
        "tronco": [_k(0, r=-14), _k(0.5, r=-20), _k(1, r=-14)],
        "raiz": [_k(0, x=0), _k(0.5, x=-8), _k(1, x=0)],
        "braco_e_sup": [_k(0, r=-85), _k(1, r=-85)],
        "braco_d_sup": [_k(0, r=-80), _k(1, r=-80)],
        "braco_e_inf": [_k(0, r=0), _k(0.5, r=10), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.5, r=10), _k(1, r=0)],
        "perna_e": [_k(0, r=-20), _k(1, r=-20)],
        "perna_d": [_k(0, r=15), _k(1, r=15)],
    }},
    "abracar": {"duracao": 1.4, "loop": False, "trilhas": _respira({
        "braco_e_sup": [_k(0, r=6), _k(0.4, "out", r=80), _k(1, "back", r=40)],
        "braco_d_sup": [_k(0, r=-6), _k(0.4, "out", r=-80), _k(1, "back", r=-40)],
        "braco_e_inf": [_k(0, r=0), _k(1, r=-70)],
        "braco_d_inf": [_k(0, r=0), _k(1, r=70)],
    })},
    "dormir": {"duracao": 4.0, "loop": True, "trilhas": _respira({
        "cabeca": [_k(0, r=14, y=4), _k(0.5, r=18, y=6), _k(1, r=14, y=4)],
        "tronco": [_k(0, sy=1.0, r=3), _k(0.5, sy=1.03, r=3), _k(1, sy=1.0, r=3)],
    })},
    "escrever": {"duracao": 0.6, "loop": True, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-35), _k(1, r=-35)],
        "braco_d_inf": [_k(0, r=-80), _k(0.5, r=-95), _k(1, r=-80)],
        "cabeca": [_k(0, r=8), _k(1, r=8)],
    })},
    "jogar": {"duracao": 1.0, "loop": False, "trilhas": _respira({
        "braco_d_sup": [_k(0, r=-6), _k(0.35, "out", r=150), _k(0.6, "in", r=-90), _k(1, r=-40)],
        "braco_d_inf": [_k(0, r=4), _k(0.35, r=40), _k(0.6, r=-10), _k(1, r=0)],
        "tronco": [_k(0, r=0), _k(0.35, r=8), _k(0.6, r=-10), _k(1, r=-3)],
    })},
    "esconder": {"duracao": 1.0, "loop": True, "trilhas": _respira({
        "raiz": [_k(0, sy=0.9, y=12), _k(1, sy=0.9, y=12)],
        "braco_e_sup": [_k(0, r=-60), _k(1, r=-60)],
        "braco_e_inf": [_k(0, r=-110), _k(1, r=-110)],
        "braco_d_sup": [_k(0, r=60), _k(1, r=60)],
        "braco_d_inf": [_k(0, r=110), _k(1, r=110)],
        "cabeca": [_k(0, y=8), _k(1, y=8)],
    })},
    "reacao": {"duracao": 0.8, "loop": False, "trilhas": {
        "raiz": [_k(0, y=0, sy=1.0), _k(0.2, "out", y=-26, sy=1.05), _k(0.5, "in", y=0, sy=0.95), _k(1, "elastic", y=0, sy=1.0)],
        "braco_e_sup": [_k(0, r=6), _k(0.2, "out", r=60), _k(1, r=10)],
        "braco_d_sup": [_k(0, r=-6), _k(0.2, "out", r=-60), _k(1, r=-10)],
    }},
    "cambalear": {"duracao": 1.2, "loop": True, "trilhas": _respira({
        "raiz": [_k(0, r=-8, x=-6), _k(0.5, r=8, x=6), _k(1, r=-8, x=-6)],
        "braco_e_sup": [_k(0, r=50), _k(0.5, r=20), _k(1, r=50)],
        "braco_d_sup": [_k(0, r=-20), _k(0.5, r=-50), _k(1, r=-20)],
    })},
}

# nomes do diretor de cena (movimento ou ação) → movimento do esqueleto
APELIDOS = {
    "mastigar": "comer", "beber": "comer", "comendo": "comer", "inclinar": "apontar",
    "abraçar": "abracar", "dançar": "dancar", "pulo": "pular", "caminha": "correr",
    "atravessa": "correr", "andar": "correr", "falando": "fala", "neutro": "parado",
}


def nome_do_movimento(nome: str | None) -> str:
    nome = (nome or "parado").lower()
    nome = APELIDOS.get(nome, nome)
    return nome if nome in MOVIMENTOS else "fala"


# --------------------------------------------------------------------------- #
# Avaliar uma pose
# --------------------------------------------------------------------------- #

def _valor(quadros: list[dict[str, Any]], prop: str, p: float) -> float:
    """Valor de uma propriedade no instante p (0..1) de uma trilha."""
    com = [q for q in quadros if prop in q]
    if not com:
        return PADRAO[prop]
    if p <= com[0]["t"]:
        return float(com[0][prop])
    for a, b in zip(com, com[1:]):
        if a["t"] <= p <= b["t"]:
            local = (p - a["t"]) / max(1e-9, b["t"] - a["t"])
            return float(a[prop]) + (float(b[prop]) - float(a[prop])) * suavizar(b.get("ease", "inOut"), local)
    return float(com[-1][prop])


def pose(nome: str, segundos: float) -> dict[str, dict[str, float]]:
    """Pose do esqueleto: {osso: {r, x, y, sx, sy}} no segundo `segundos`."""
    mov = MOVIMENTOS[nome_do_movimento(nome)]
    dur = float(mov["duracao"])
    p = (segundos % dur) / dur if mov.get("loop") else min(1.0, max(0.0, segundos / dur))
    return {osso: {prop: _valor(quadros, prop, p) for prop in PROPS}
            for osso, quadros in mov["trilhas"].items()}


def catalogo() -> dict[str, Any]:
    """O que o painel e o agente leem (GET /api/vetor/movimentos)."""
    return {"movimentos": MOVIMENTOS, "apelidos": APELIDOS,
            "ossos": ["raiz", "tronco", "cabeca", "braco_e_sup", "braco_e_inf",
                      "braco_d_sup", "braco_d_inf", "perna_e", "perna_d"]}
