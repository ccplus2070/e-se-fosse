"""Agenda do canal alternando os modelos de vídeo."""
from __future__ import annotations

from datetime import datetime, timedelta

from app import banco
from app.servicos import agenda

BASE = datetime(2030, 1, 10, 9, 0)   # depois_de; a 1ª vaga candidata é 11/01 08:00


def _ep(modelo: str, publicar_em: datetime | None, status: str = "pronto") -> None:
    with banco.conectar() as con:
        con.execute("INSERT INTO episodio (titulo, tema, status, publicar_em, modelo, criado_em, alterado_em) "
                    "VALUES ('t','t',?,?,?,'x','x')",
                    (status, publicar_em.isoformat(timespec="minutes") if publicar_em else None, modelo))


def _dia(n: int) -> datetime:
    return (BASE + timedelta(days=n)).replace(hour=8, minute=0)


def test_pula_terceiro_dia_seguido_com_outro_pronto():
    banco.iniciar()
    _ep("nanquim", _dia(1))
    _ep("nanquim", _dia(2))
    _ep("e-se-fosse", None)                       # outro modelo pronto, esperando vaga
    quando = agenda.proximo_horario(depois_de=BASE, modelo="nanquim")
    assert quando == _dia(4)


def test_nao_pula_sem_outro_pronto():
    banco.iniciar()
    _ep("nanquim", _dia(1))
    _ep("nanquim", _dia(2))
    assert agenda.proximo_horario(depois_de=BASE, modelo="nanquim") == _dia(3)


def test_outro_modelo_pode_pegar_a_vaga():
    banco.iniciar()
    _ep("nanquim", _dia(1))
    _ep("nanquim", _dia(2))
    _ep("e-se-fosse", None)
    assert agenda.proximo_horario(depois_de=BASE, modelo="e-se-fosse") == _dia(3)


def test_sem_modelo_igual_a_hoje():
    banco.iniciar()
    _ep("nanquim", _dia(1))
    _ep("nanquim", _dia(2))
    _ep("e-se-fosse", None)
    assert agenda.proximo_horario(depois_de=BASE) == _dia(3)


def test_fila_7_dias_traz_modelo_e_alerta_repeticao(monkeypatch):
    banco.iniciar()
    hoje = datetime.now().replace(hour=8, minute=0, second=0, microsecond=0)
    for n in (1, 2, 3):
        _ep("nanquim", hoje + timedelta(days=n))
    f = agenda.fila_7_dias()
    assert f["dias"][0]["short"]["modelo"] == "nanquim"
    assert f["proximos"][0]["modelo"] == "nanquim"
    assert f["repeticao"] and f["repeticao"][0]["modelo"] == "nanquim" and f["repeticao"][0]["dias"] == 3
