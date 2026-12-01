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

Três regras de desenho de TV entram na hora de avaliar a pose, e valem para o
vídeo e para a prévia do painel (o app.js lê as mesmas constantes em
GET /vetor/movimentos):
  - a pose é segurada no desenho atual (15 desenhos por segundo, "em duas"),
    em vez de interpolar todos os ossos a 30 fps — é o que tira o ar de
    "boneco de site";
  - antebraço e cabeça chegam depois do braço e do tronco (ação secundária);
  - sem passo, o pé fica no chão: quando o quadril balança, gira ou agacha, é
    a perna que se ajusta (IK), então o pé não escorrega pelo cenário.
"""
from __future__ import annotations

import math
from typing import Any

PROPS = ("r", "x", "y", "sx", "sy")
PADRAO = {"r": 0.0, "x": 0.0, "y": 0.0, "sx": 1.0, "sy": 1.0}

# Animação "em duas", como desenho de TV: a pose muda 15 vezes por segundo e
# cada desenho fica 2 quadros do vídeo de 30 fps.
DESENHOS_POR_SEGUNDO = 15
# Ação secundária: o antebraço e a cabeça chegam um pouco depois do braço e do
# tronco, e passam do ponto. Sem isso o gesto termina todo no mesmo quadro.
ATRASO_SECUNDARIO = 0.10        # segundos (~1,5 desenho)
SEGUIDORES = {                  # osso: (osso que ele segue, fração do atraso)
    "braco_e_inf": ("braco_e_sup", 0.30),
    "braco_d_inf": ("braco_d_sup", 0.30),
    "cabeca": ("tronco", 0.18),
}

# IK de perna: distância do quadril ao tornozelo no esqueleto (unidades dos
# movimentos). Serve para manter o pé parado no chão enquanto o quadril anda.
PERNA = 182.0
# Movimentos com passo (ou no ar): o pé pode sair do chão, a perna segue a trilha.
# Os demais prendem o pé no lugar onde ele estava.
PASSOS = ("pular", "cair", "correr", "andar", "tropecar", "tropecar_e_cair",
          "sentar", "levantar")
# Sombra no chão: achatada, clareia e encolhe conforme o corpo sobe.
SOMBRA_ALTURA = 0.22            # ry como fração de rx
SOMBRA_OPACIDADE = 0.30
# Smear: em movimento rápido o quadro anterior fica atrás, meio transparente, como
# o arrasto de um desenho feito à mão. Abaixo do limiar (graus/s somados nos ossos
# principais) não tem arrasto — senão até a respiração borrava.
SMEAR_LIMIAR = 420.0
SMEAR_MAXIMO = 0.45
OSSOS_SMEAR = ("raiz", "tronco", "braco_e_sup", "braco_d_sup", "perna_e", "perna_d")

# Atuação do rosto: o olhar vai para o gesto e a sobrancelha sobe com o braço,
# caindo quando o corpo empurra para a frente. Em px do desenho.
OLHAR_X = 6.0                   # deslocamento máximo da pupila
OLHAR_Y = 5.0
SOBRANCELHA = 7.0               # subida/descida máxima
BRACO_ERGUIDO = 40.0            # acima disso o braço já puxa o olhar
BRACO_ALTO = 70.0               # acima disso o olhar sobe junto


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
    "apontar": {"duracao": 1.4, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.16, r=13), _k(0.37, "back", r=-92),
                        _k(0.56, r=-86), _k(0.72, r=-90), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.16, r=-28), _k(0.38, r=-10),
                        _k(0.75, r=-8), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.23, r=-5), _k(0.57, r=-8), _k(1, r=0)],
    }},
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
        # antecipação (sobe e recua), queda acelerada, IMPACTO achata o corpo e ele quica
        "raiz": [_k(0, r=0, x=0, y=0, sy=1.0), _k(0.1, "out", r=-4, x=4, y=6, sy=0.94),
                 _k(0.25, "out", r=12, x=-10, y=-20, sy=1.05),
                 _k(0.7, "in", r=-84, x=110, y=150, sy=1.04), _k(0.74, "out", r=-84, x=110, y=152, sy=0.86),
                 _k(0.82, "out", r=-78, x=104, y=140, sy=1.03), _k(1, "elastic", r=-82, x=108, y=146, sy=1.0)],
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
        # achata quando o pé bate (contato) e estica no alto do passo
        "raiz": [_k(0, y=4, sy=0.93), _k(0.25, "out", y=-16, sy=1.05), _k(0.5, "in", y=4, sy=0.93),
                 _k(0.75, "out", y=-16, sy=1.05), _k(1, "in", y=4, sy=0.93)],
        "tronco": [_k(0, r=-12), _k(0.25, r=-9), _k(0.5, r=-12), _k(0.75, r=-9), _k(1, r=-12)],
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
    "acenar": {"duracao": 1.4, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.21, "out", r=-88), _k(0.37, r=-100),
                        _k(0.51, r=-82), _k(0.68, r=-101), _k(0.81, r=-83), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.22, r=-36), _k(0.37, r=-19),
                        _k(0.52, r=-49), _k(0.69, r=-17), _k(0.83, r=-37), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.38, r=-6), _k(0.66, r=-3), _k(1, r=0)],
    }},
    "pegar": {"duracao": 1.2, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.18, r=9), _k(0.42, "out", r=-78),
                        _k(0.57, r=-71), _k(0.76, r=-43), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.19, r=-28), _k(0.41, r=-9),
                        _k(0.62, r=-46), _k(0.79, r=-54), _k(1, r=0)],
        "tronco": [_k(0, r=0), _k(0.46, r=-5), _k(0.78, r=-2), _k(1, r=0)],
    }},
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
    "jogar": {"duracao": 1.15, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.21, r=22), _k(0.41, r=15),
                        _k(0.57, "out", r=-105), _k(0.7, r=-74), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.28, r=63), _k(0.43, r=69),
                        _k(0.58, "out", r=-19), _k(0.74, r=-37), _k(1, r=0)],
        "tronco": [_k(0, r=0), _k(0.32, r=8), _k(0.62, "out", r=-9), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.4, r=4), _k(0.69, r=-8), _k(1, r=0)],
    }},
    "esconder": {"duracao": 1.0, "loop": True, "trilhas": _respira({
        "raiz": [_k(0, sy=0.9, y=12), _k(1, sy=0.9, y=12)],
        "braco_e_sup": [_k(0, r=-60), _k(1, r=-60)],
        "braco_e_inf": [_k(0, r=-110), _k(1, r=-110)],
        "braco_d_sup": [_k(0, r=60), _k(1, r=60)],
        "braco_d_inf": [_k(0, r=110), _k(1, r=110)],
        "cabeca": [_k(0, y=8), _k(1, y=8)],
    })},
    # Caminhada (walk cycle) com as 4 poses de cada passo: CONTATO (pernas abertas,
    # calcanhar no chão), APOIO (o corpo afunda e achata um pouco: é o peso caindo),
    # PASSAGEM (pernas juntas, a perna de trás passa) e IMPULSO (o corpo sobe e estica).
    # Dois passos por ciclo = o corpo sobe e desce DUAS vezes. O braço vai ao contrário
    # da perna do mesmo lado; o tronco inclina para a frente e gira levemente com o passo.
    "andar": {"duracao": 1.0, "loop": True, "trilhas": {
        "raiz": [_k(0, y=0, sy=1.0), _k(0.12, "out", y=7, sy=0.97), _k(0.25, "inOut", y=-6, sy=1.02),
                 _k(0.37, "in", y=-2, sy=1.0), _k(0.5, y=0, sy=1.0), _k(0.62, "out", y=7, sy=0.97),
                 _k(0.75, "inOut", y=-6, sy=1.02), _k(0.87, "in", y=-2, sy=1.0), _k(1, y=0, sy=1.0)],
        "tronco": [_k(0, r=-4), _k(0.25, r=-2), _k(0.5, r=-4), _k(0.75, r=-2), _k(1, r=-4)],
        # perna: contato (aberta) -> apoio -> passagem (quase reta) -> impulso -> contato do outro lado;
        # sy < 1 na passagem imita o joelho dobrado (a perna é uma peça só)
        "perna_e": [_k(0, r=26, sy=1.0), _k(0.12, r=14, sy=1.0), _k(0.25, r=0, sy=1.0),
                    _k(0.37, r=-14, sy=1.0), _k(0.5, r=-26, sy=1.0), _k(0.62, r=-12, sy=0.9),
                    _k(0.75, r=2, sy=0.86), _k(0.87, r=16, sy=0.95), _k(1, r=26, sy=1.0)],
        "perna_d": [_k(0, r=-26, sy=1.0), _k(0.12, r=-12, sy=0.9), _k(0.25, r=2, sy=0.86),
                    _k(0.37, r=16, sy=0.95), _k(0.5, r=26, sy=1.0), _k(0.62, r=14, sy=1.0),
                    _k(0.75, r=0, sy=1.0), _k(0.87, r=-14, sy=1.0), _k(1, r=-26, sy=1.0)],
        "braco_e_sup": [_k(0, r=-14), _k(0.5, r=24), _k(1, r=-14)],
        "braco_d_sup": [_k(0, r=-24), _k(0.5, r=14), _k(1, r=-24)],
        "braco_e_inf": [_k(0, r=-8), _k(0.5, r=-18), _k(1, r=-8)],
        "braco_d_inf": [_k(0, r=18), _k(0.5, r=8), _k(1, r=18)],
        "cabeca": [_k(0, r=-2, y=0), _k(0.25, r=0, y=-2), _k(0.5, r=2, y=0), _k(0.75, r=0, y=-2), _k(1, r=-2, y=0)],
    }},
    "abaixar": {"duracao": 1.15, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "tronco": [_k(0, y=0, sy=1), _k(0.35, "out", y=53, sy=0.84),
                   _k(0.68, y=53, sy=0.84), _k(1, y=0, sy=1)],
        "cabeca": [_k(0, r=0), _k(0.42, r=12), _k(0.68, r=10), _k(1, r=0)],
        "perna_e": [_k(0, r=0), _k(0.37, r=-25), _k(0.68, r=-25), _k(1, r=0)],
        "perna_d": [_k(0, r=0), _k(0.37, r=25), _k(0.68, r=25), _k(1, r=0)],
    }},
    "sentar": {"duracao": 0.85, "loop": False, "trilhas": {
        "tronco": [_k(0, y=0), _k(0.57, "in", y=72), _k(0.78, "out", y=62), _k(1, y=65)],
        "perna_e": [_k(0, r=0), _k(0.63, "out", r=-70, y=32), _k(1, r=-68, y=32)],
        "perna_d": [_k(0, r=0), _k(0.68, "out", r=70, y=32), _k(1, r=68, y=32)],
        "cabeca": [_k(0, r=0), _k(0.44, r=8), _k(0.81, r=-3), _k(1, r=0)],
    }},
    "levantar": {"duracao": 0.85, "loop": False, "trilhas": {
        "tronco": [_k(0, y=65), _k(0.22, y=72, r=7), _k(0.73, "out", y=0, r=-3), _k(1, y=0, r=0)],
        "perna_e": [_k(0, r=-68, y=32), _k(0.17, r=-70, y=32), _k(0.72, "out", r=0, y=0)],
        "perna_d": [_k(0, r=68, y=32), _k(0.19, r=70, y=32), _k(0.77, "out", r=0, y=0)],
    }},
    "girar": {"duracao": 1.25, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "raiz": [_k(0, sx=1), _k(0.15, sx=1), _k(0.35, sx=-0.9), _k(0.55, sx=-0.85),
                 _k(0.78, sx=1), _k(1, sx=1)],
        "cabeca": [_k(0, r=0), _k(0.2, r=-13), _k(0.72, r=8), _k(1, r=0)],
        "braco_e_sup": [_k(0, r=0), _k(0.34, r=35), _k(0.72, r=31), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.34, r=-35), _k(0.72, r=-31), _k(1, r=0)],
    }},
    "soltar": {"duracao": 1.05, "loop": False, "ajustar_a_fala": True, "solta_objeto_em": 0.47, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.32, "out", r=-65), _k(0.47, r=-65),
                        _k(0.7, r=-39), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.32, r=-25), _k(0.47, r=-25), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.39, r=-4), _k(0.72, r=10), _k(1, r=0)],
    }},
    "tropecar": {"duracao": 0.85, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "raiz": [_k(0, x=0, r=0), _k(0.32, "out", x=19, r=11), _k(0.61, x=7, r=-7), _k(1, x=0, r=0)],
        "braco_e_sup": [_k(0, r=0), _k(0.31, "out", r=84), _k(0.62, r=42), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.38, "out", r=-93), _k(0.67, r=-29), _k(1, r=0)],
        "perna_e": [_k(0, r=0), _k(0.38, r=-38, y=-13), _k(0.68, r=16, y=0), _k(1, r=0, y=0)],
    }},
    "tropecar_e_cair": {"duracao": 1.6, "loop": False, "trilhas": {
        "raiz": [_k(0, x=0, y=0, r=0), _k(0.22, "out", x=16, y=-8, r=14),
                 _k(0.43, x=25, y=-14, r=9), _k(0.69, "in", x=98, y=150, r=-85),
                 _k(0.8, "out", x=92, y=140, r=-78), _k(1, x=96, y=146, r=-82)],
        "braco_e_sup": [_k(0, r=0), _k(0.28, "out", r=82), _k(0.55, r=140), _k(1, r=113)],
        "braco_d_sup": [_k(0, r=0), _k(0.32, "out", r=-91), _k(0.57, r=-148), _k(1, r=-108)],
        "perna_e": [_k(0, r=0), _k(0.25, r=-35), _k(0.48, r=17), _k(1, r=-20)],
        "perna_d": [_k(0, r=0), _k(0.35, r=23), _k(0.6, r=35), _k(1, r=15)],
    }},
    "assentir": {"duracao": 0.85, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "cabeca": [_k(0, r=0, y=0), _k(0.22, r=-5, y=-3), _k(0.48, "out", r=9, y=5),
                   _k(0.68, r=-4, y=-2), _k(1, r=0, y=0)],
    }},
    "negar": {"duracao": 1.0, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "cabeca": [_k(0, x=0, r=0), _k(0.25, x=-12, r=-7), _k(0.48, x=12, r=7),
                   _k(0.7, x=-6, r=-4), _k(1, x=0, r=0)],
    }},
    "olhar_de_lado": {"duracao": 1.1, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "cabeca": [_k(0, x=0, r=0), _k(0.26, "out", x=11, r=-7), _k(0.7, x=11, r=-7),
                   _k(1, x=0, r=0)],
    }},
    "dar_de_ombros": {"duracao": 1.15, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_e_sup": [_k(0, r=0, y=0), _k(0.32, "out", r=42, y=-9), _k(0.67, r=37, y=-8), _k(1, r=0, y=0)],
        "braco_d_sup": [_k(0, r=0, y=0), _k(0.37, "out", r=-42, y=-9), _k(0.67, r=-37, y=-8), _k(1, r=0, y=0)],
        "cabeca": [_k(0, r=0, y=0), _k(0.42, r=9, y=-5), _k(1, r=0, y=0)],
    }},
    "recuar": {"duracao": 0.9, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "tronco": [_k(0, r=0), _k(0.21, "out", r=-12), _k(0.53, r=-7), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.28, "out", r=-11), _k(0.55, r=5), _k(1, r=0)],
        "braco_e_sup": [_k(0, r=0), _k(0.27, "out", r=68), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.31, "out", r=-61), _k(1, r=0)],
    }},
    "sussurrar": {"duracao": 1.2, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "tronco": [_k(0, r=0), _k(0.3, r=8), _k(0.75, r=8), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.37, r=9), _k(0.72, r=6), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.32, r=-94), _k(0.76, r=-92), _k(1, r=0)],
        "braco_d_inf": [_k(0, r=0), _k(0.32, r=-75), _k(0.76, r=-72), _k(1, r=0)],
    }},
    "apresentar": {"duracao": 1.25, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [_k(0, r=0), _k(0.18, r=12), _k(0.45, "back", r=-78), _k(0.76, r=-75), _k(1, r=0)],
        "cabeca": [_k(0, r=0), _k(0.52, r=-8), _k(0.76, r=-5), _k(1, r=0)],
    }},
    "levitar": {"duracao": 1.6, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "raiz": [_k(0, y=0), _k(0.30, "out", y=-56), _k(0.52, y=-62),
                 _k(0.72, y=-56), _k(0.92, "in", y=0), _k(1, y=0)],
        "braco_e_sup": [_k(0, r=0), _k(0.28, r=40), _k(0.7, r=36), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.33, r=-42), _k(0.73, r=-36), _k(1, r=0)],
    }},
    "mexer": {"duracao": 1.4, "loop": False, "ajustar_a_fala": True, "trilhas": {
        "braco_d_sup": [
            _k(0, r=0, y=0), _k(0.18, r=-38, y=-4),
            _k(0.30, r=-58, y=-16), _k(0.43, r=-73, y=-8),
            _k(0.55, r=-56, y=1), _k(0.68, r=-39, y=-7),
            _k(0.80, r=-59, y=-15), _k(1, r=0, y=0),
        ],
        "cabeca": [_k(0, r=0), _k(0.32, r=5), _k(0.77, r=4), _k(1, r=0)],
    }},
    # Reação/susto: um instante de ANTECIPAÇÃO (encolhe), o corpo ESTICA para cima,
    # passa do ponto e volta ACHATANDO um pouco antes de assentar. Exagero controlado.
    "reacao": {"duracao": 0.8, "loop": False, "trilhas": {
        "raiz": [_k(0, y=0, sy=1.0), _k(0.08, "out", y=5, sy=0.95), _k(0.24, "out", y=-12, sy=1.07),
                 _k(0.5, "in", y=2, sy=0.97), _k(0.7, y=0, sy=1.01), _k(1, y=0, sy=1.0)],
        "cabeca": [_k(0, r=0), _k(0.08, r=3), _k(0.28, "out", r=-9), _k(1, r=0)],
        "braco_e_sup": [_k(0, r=0), _k(0.08, r=-6), _k(0.2, "back", r=26), _k(1, r=0)],
        "braco_d_sup": [_k(0, r=0), _k(0.08, r=6), _k(0.2, "back", r=-26), _k(1, r=0)],
    }},
    "cambalear": {"duracao": 1.2, "loop": True, "trilhas": _respira({
        "raiz": [_k(0, r=-8, x=-6), _k(0.5, r=8, x=6), _k(1, r=-8, x=-6)],
        "braco_e_sup": [_k(0, r=50), _k(0.5, r=20), _k(1, r=50)],
        "braco_d_sup": [_k(0, r=-20), _k(0.5, r=-50), _k(1, r=-20)],
    })},
}

for _passo in PASSOS:                 # "passo": True = o pé pode sair do chão
    if _passo in MOVIMENTOS:
        MOVIMENTOS[_passo]["passo"] = True

# Poses seguradas: nos gestos de impacto o desenho fica DOIS desenhos parado e a
# virada resolve num quadro só (hold + snap), em vez de deslizar contínuo. Não
# entram aqui os movimentos contínuos (respiração, andar, correr, dançar) nem os
# de loop: nesses a suavidade é a graça, e o loop precisa emendar sem solavanco.
SEGURADOS = ("apontar", "pegar", "cair", "apresentar", "reacao", "assentir")
for _nome in SEGURADOS:
    if _nome in MOVIMENTOS:
        MOVIMENTOS[_nome]["segura"] = 2

# nomes do diretor de cena (movimento ou ação) → movimento do esqueleto
APELIDOS = {
    "mastigar": "comer", "beber": "comer", "comendo": "comer", "inclinar": "apontar",
    "abraçar": "abracar", "dançar": "dancar", "pulo": "pular", "caminha": "andar",
    "atravessa": "correr", "erguer_braco": "apresentar", "agachar": "abaixar", "cair_no_chao": "cair", "falando": "fala", "neutro": "parado",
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


def _tempo(mov: dict[str, Any], segundos: float) -> float:
    """Segundo dentro do movimento (loop volta ao começo; sem loop, para no fim)."""
    dur = float(mov["duracao"])
    return segundos % dur if mov.get("loop") else min(dur, max(0.0, segundos))


def _desenho(mov: dict[str, Any], t: float) -> float:
    """Instante do desenho que está na tela: a pose fica segurada nele.

    `segura` = quantos desenhos a pose fica parada (1 = um desenho por 1/15 s,
    o "em duas" de sempre; 2 = hold de dois desenhos e virada num quadro só).
    """
    dur = float(mov["duracao"])
    if not mov.get("loop") and t >= dur:
        return dur          # o último desenho é a pose final, inteira
    passo = max(1, int(mov.get("segura", 1))) / DESENHOS_POR_SEGUNDO
    return math.floor(t / passo) * passo


def _fade_secundario(mov: dict[str, Any], t: float) -> float:
    """Some no começo e no fim do gesto, para o personagem não congelar torto."""
    if mov.get("loop"):
        return 1.0
    dur = float(mov["duracao"])
    return max(0.0, min(1.0, min(t / 0.10, (dur - t) / 0.15)))


def _pregar_pes(mov: dict[str, Any], pose: dict[str, dict[str, float]]) -> None:
    """Prende os pés no chão quando não há passo (IK de perna).

    O quadril pode balançar, girar ou descer, mas o tornozelo não pode escorregar
    pelo cenário: a perna gira e encurta o quanto for preciso para o pé continuar
    onde estava. Se o corpo sobe mais do que a perna alcança, não há o que
    prender — os pés saem do chão, que é justamente o pulo.
    """
    if mov.get("passo"):
        return
    raiz = pose.get("raiz")
    if raiz is None:
        return
    dx, dy = raiz.get("x", 0.0), raiz.get("y", 0.0)
    giro, baixo = raiz.get("r", 0.0), raiz.get("sy", 1.0) or 1.0
    if abs(dx) < 0.01 and abs(dy) < 0.01 and abs(giro) < 0.01 and abs(baixo - 1.0) < 0.01:
        return
    alvo = PERNA / baixo - dy          # o chão, no quadro do quadril
    a = math.radians(-giro)
    vx = -dx * math.cos(a) - alvo * math.sin(a)
    vy = -dx * math.sin(a) + alvo * math.cos(a)
    dist = math.hypot(vx, vy)
    if dist < 1e-6 or dist > PERNA * 1.18:
        return
    r = round(math.degrees(math.atan2(vx, vy)), 4)
    sy = round(min(1.18, max(0.55, dist / PERNA)), 4)
    for osso in ("perna_e", "perna_d"):
        destino = pose.setdefault(osso, dict(PADRAO))
        destino["r"] = r
        destino["sy"] = sy


def smear(nome: str, segundos: float) -> float:
    """Opacidade do arrasto no quadro, de 0 (sem) a SMEAR_MAXIMO (bem rápido).

    Mede quanto os ossos principais giraram entre este desenho e o anterior: é o
    que separa o gesto rápido (braço varrendo, corpo caindo) do passo macio.
    """
    mov = MOVIMENTOS[nome_do_movimento(nome)]
    dur = float(mov["duracao"])
    if dur <= 0:
        return 0.0
    t = _desenho(mov, _tempo(mov, segundos))
    antes = _desenho(mov, _tempo(mov, max(0.0, t - 1 / 30)))
    if antes == t:
        return 0.0
    giro = 0.0
    for osso in OSSOS_SMEAR:
        quadros = mov["trilhas"].get(osso)
        if quadros:
            giro += abs(_valor(quadros, "r", t / dur) - _valor(quadros, "r", antes / dur))
    velocidade = giro / (1 / 30)                     # graus por segundo
    if velocidade <= SMEAR_LIMIAR:
        return 0.0
    forca = min(1.0, (velocidade - SMEAR_LIMIAR) / SMEAR_LIMIAR)
    return round(SMEAR_MAXIMO * forca, 3)


def rosto(pose: dict[str, dict[str, float]]) -> dict[str, Any]:
    """Olhar e sobrancelha a partir da pose: o rosto acompanha o gesto.

    Cada braço levantado puxa o olhar para o seu lado; os dois levantados se
    anulam e o olhar sobe. A sobrancelha acompanha o esforço do braço e desce
    quando o tronco empurra para a frente (empurrar, correr).
    """
    ox = acima = esforco = 0.0
    for lado, tela in (("e", -1.0), ("d", 1.0)):
        r = pose.get(f"braco_{lado}_sup", PADRAO).get("r", 0.0)
        fora = r if lado == "e" else -r      # braço aberto para fora do corpo
        peso = max(0.0, min(1.0, (fora - BRACO_ERGUIDO) / 60.0))
        ox += tela * peso
        acima = max(acima, max(0.0, min(1.0, (fora - BRACO_ALTO) / 60.0)))
        esforco = max(esforco, peso)
    tronco = pose.get("tronco", PADRAO).get("r", 0.0)
    inclina = max(0.0, min(1.0, (-tronco - 8.0) / 12.0))
    return {"olhar": [round(max(-1.0, min(1.0, ox)) * OLHAR_X, 2),
                      round(-acima * OLHAR_Y, 2)],
            "sobrancelha": round((esforco * 0.6 - inclina * 0.7) * SOBRANCELHA, 2)}


def sombra(pose: dict[str, dict[str, float]], chao: dict[str, float]) -> dict[str, float]:
    """Elipse da sombra no chão embaixo do quadril.

    `chao`: {x, y, raio, perna, escala} no sistema em que o render desenha
    (escala = quanto os deslocamentos da pose andam nesse sistema). A sombra
    encolhe e clareia conforme o corpo sobe, para dar a altura do pulo.
    """
    raiz = pose.get("raiz") or PADRAO
    k = chao.get("escala", 1.0)
    altura = max(0.0, -raiz.get("y", 0.0) * k)
    encolhe = 1.0 / (1.0 + altura / max(1e-6, chao.get("perna", PERNA)))
    rx = chao["raio"] * encolhe
    ry = rx * SOMBRA_ALTURA
    return {"cx": round(chao["x"] + raiz.get("x", 0.0) * k, 2),
            "cy": round(chao["y"] - ry * 0.8, 2),
            "rx": round(rx, 2), "ry": round(ry, 2),
            "opacidade": round(SOMBRA_OPACIDADE * encolhe, 3)}


def pose(nome: str, segundos: float) -> dict[str, dict[str, float]]:
    """Pose do esqueleto: {osso: {r, x, y, sx, sy}} no segundo `segundos`.

    A pose é a do desenho atual (segurada, "em duas") e o antebraço/cabeça
    entram com atraso, como no desenho feito à mão.
    """
    mov = MOVIMENTOS[nome_do_movimento(nome)]
    dur = float(mov["duracao"])
    t = _desenho(mov, _tempo(mov, segundos))
    p = t / dur
    saida = {osso: {prop: _valor(quadros, prop, p) for prop in PROPS}
             for osso, quadros in mov["trilhas"].items()}
    _pregar_pes(mov, saida)

    fade = _fade_secundario(mov, t)
    if fade <= 0:
        return saida
    for osso, (pai, fator) in SEGUIDORES.items():
        quadros = mov["trilhas"].get(pai)
        if quadros is None:
            continue
        # o quadro de trás também é um desenho inteiro: o atraso não pode
        # interpolar a 30 fps e desmanchar o "em duas".
        antes_t = _desenho(mov, _tempo(mov, t - ATRASO_SECUNDARIO))
        antes = _valor(quadros, "r", antes_t / dur)
        delta = saida[pai]["r"] - antes
        if abs(delta) < 0.01:       # parado: nada para seguir
            continue
        destino = saida.setdefault(osso, dict(PADRAO))
        destino["r"] = round(destino["r"] - fator * delta * fade, 4)
    return saida


def catalogo(*, persistido: bool = False) -> dict[str, Any]:
    """O que o painel e o agente leem (GET /api/vetor/movimentos)."""
    from ... import banco
    from . import movimento_arte

    cadastrados = banco.listar_movimentos() if persistido else {}
    return {"movimentos": {chave: cadastrados.get(chave, mov) for chave, mov in MOVIMENTOS.items()},
            "variantes_arte": movimento_arte.listar() if persistido else [],
            "apelidos": APELIDOS,
            "ossos": ["raiz", "tronco", "cabeca", "braco_e_sup", "braco_e_inf",
                      "braco_d_sup", "braco_d_inf", "perna_e", "perna_d"],
            # o painel (app.js) aplica as mesmas duas regras da pose com estes números
            "animacao": {"desenhos_por_segundo": DESENHOS_POR_SEGUNDO,
                         "segurados": list(SEGURADOS),
                         "atraso_secundario": ATRASO_SECUNDARIO,
                         "seguidores": {osso: [pai, fator]
                                        for osso, (pai, fator) in SEGUIDORES.items()},
                         "perna": PERNA,
                         "sombra": {"altura": SOMBRA_ALTURA, "opacidade": SOMBRA_OPACIDADE},
                         "rosto": {"olhar_x": OLHAR_X, "olhar_y": OLHAR_Y,
                                   "sobrancelha": SOBRANCELHA,
                                   "braco_erguido": BRACO_ERGUIDO,
                                   "braco_alto": BRACO_ALTO}}}
