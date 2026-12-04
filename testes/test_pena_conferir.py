"""Motor pena: conferências antes do render (cada aviso disparado por uma cena mínima)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.servicos.pena import cena, conferir

PAL = ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"]
PALAVRAS = "a rainha olhou o ovo de ouro na mesa da cozinha e gritou alto para todo mundo ouvir".split()
EXEMPLO = Path("app/servicos/pena/exemplos/comedia_coroa.json")


def _plano(dur: float, enq: str = "aberto", x: float = 0.5, atos=None, quem: str = "rainha", **extra) -> tuple[dict, float]:
    n = max(1, round(3.0 * dur))                     # 3 palavras/s: ritmo bom
    p = {"fala": {"quem": quem, "texto": " ".join(PALAVRAS[:n])}, "cenario": "cozinha", "enquadramento": enq,
         "atores": [{"id": "rainha", "x": x, "atos": atos if atos is not None else
                     [{"quando": 0, "pose": "parado"}, {"quando": 0.5, "pose": "aponta"}]}], **extra}
    return p, dur


def _avisos(*planos: tuple[dict, float], elenco=None, **kw) -> list[str]:
    c = {"semente": 1, "paleta": PAL, "elenco": elenco or [{"id": "rainha", "sexo": "f"}],
         "planos": [p for p, _ in planos]}
    r = cena.resolver(c, [None] * len(planos), [d for _, d in planos])
    return [a["codigo"] for a in conferir.avisos(r, **kw)]


def test_cena_boa_sem_avisos():
    assert _avisos(_plano(1.0), _plano(1.0, "medio")) == []


def test_rosto_cortado():
    assert _avisos(_plano(1.0, x=0.01)) == ["ROSTO_CORTADO"]


def test_objeto_cortado():
    p = _plano(1.0, objetos=[{"tipo": "ovo", "x": 0.995, "y": 0.6}])
    assert _avisos(p) == ["OBJETO_CORTADO"]


def test_enquadramento_repetido():
    assert _avisos(_plano(1.0), _plano(1.0)) == ["ENQUADRAMENTO_REPETIDO"]


def test_plano_parado():
    assert _avisos(_plano(1.5, atos=[{"quando": 0, "pose": "aponta"}])) == ["PLANO_PARADO"]


def test_imagem_parada():
    assert _avisos(_plano(3.0, atos=[{"quando": 0, "pose": "parado"}, {"quando": 0.1, "pose": "aponta"}])) \
        == ["IMAGEM_PARADA"]


def _dupla(reage: int) -> list[str]:
    planos = []
    for i in range(4):
        p, d = _plano(1.0, "aberto" if i % 2 == 0 else "medio", x=0.35)
        atos = [{"quando": 0.3, "pose": "encolhe", "expressao": "medo"}] if i < reage else []
        p["atores"].append({"id": "cozinheiro", "x": 0.68, "virado": "esq", "atos": atos})
        planos.append((p, d))
    return _avisos(*planos, elenco=[{"id": "rainha", "sexo": "f"}, {"id": "cozinheiro"}])


def test_pouca_reacao():
    assert _dupla(0) == ["POUCA_REACAO"]
    assert _dupla(1) == []                            # 1 de 4 já basta


def test_voz_rapida_e_lenta():
    rapida = ({"fala": {"quem": "rainha", "texto": " ".join(PALAVRAS[:8])}, "cenario": "cozinha",
               "atores": [{"id": "rainha", "x": 0.5, "atos": [{"quando": 0, "pose": "parado"},
                                                             {"quando": 0.5, "pose": "aponta"}]}]}, 1.0)
    assert _avisos(rapida) == ["VOZ_RAPIDA"]
    lenta = ({**rapida[0], "fala": {"quem": "rainha", "texto": "ah ah"}}, 1.4)
    assert _avisos(lenta) == ["VOZ_LENTA"]
    assert _avisos(lenta, palavras_por_s=3.0) == []    # medida de fora (whisper) manda


def test_aviso_tem_plano_e_texto():
    a = conferir.avisos(cena.resolver({"semente": 1, "paleta": PAL, "elenco": [{"id": "rainha", "sexo": "f"}],
                                       "planos": [_plano(1.0)[0], _plano(1.0)[0]]}, [None, None], [1.0, 1.0]))
    assert a == [{"codigo": "ENQUADRAMENTO_REPETIDO", "plano": 2, "texto": a[0]["texto"]}] and a[0]["texto"]


def test_cena_exemplo_sem_avisos():
    if not EXEMPLO.exists():
        pytest.skip("exemplo chega na Task 13")
    c = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    durs = [max(1.0, len(p["fala"]["texto"].split()) / 3.0) for p in c["planos"]]
    assert conferir.avisos(cena.resolver(c, [None] * len(durs), durs)) == []


def test_silencio_nas_pontas_nao_deixa_a_voz_lenta():
    c = {"semente": 1, "paleta": PAL, "elenco": [{"id": "rainha", "sexo": "f"}], "planos": [_plano(1.0)[0]]}
    marcas = [[(0.4, 0.7, "a"), (0.75, 1.0, "rainha"), (1.05, 1.4, "olhou")]]     # 3 palavras em 1 s de fala
    r = cena.resolver(c, marcas, [2.0])                                          # mp3 de 2 s (silêncio nas pontas)
    assert [a["codigo"] for a in conferir.avisos(r)] == []
