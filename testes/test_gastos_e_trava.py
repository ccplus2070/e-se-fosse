import json
import time

import pytest

from app import config
from app.servicos import gastos, trava


def test_registrar_e_somar_o_dia():
    gastos.registrar_gasto("gemini-imagem", "gemini-3.1-flash-image", 0.04, episodio_id=7)
    gastos.registrar_gasto("gemini-imagem", "gemini-3.1-flash-image", 0.04, episodio_id=7)
    r = gastos.resumo()
    assert r["hoje_usd"] == pytest.approx(0.08)
    assert r["por_episodio"]["7"] == pytest.approx(0.08)


def test_teto_recusa_antes_de_gastar(ajustes):
    ajustes(imagem={"teto_usd_dia": 0.1})
    gastos.registrar_gasto("gemini-imagem", "x", 0.09)
    with pytest.raises(gastos.TetoDeGastoAtingido, match="ComfyUI"):
        gastos.conferir_teto(0.04)


def test_teto_zero_e_sem_limite(ajustes):
    ajustes(imagem={"teto_usd_dia": 0})
    gastos.registrar_gasto("gemini-imagem", "x", 999)
    gastos.conferir_teto(1)


def test_trava_reentrante_e_limpa_no_fim():
    with trava.trabalho_pesado("a"):
        with trava.trabalho_pesado("b"):
            assert trava.quem_esta_usando()["descricao"] == "a"
    assert trava.quem_esta_usando() is None


def test_trava_recusa_outro_processo():
    alvo = config.DADOS / ".trabalho-pesado.lock"
    alvo.write_text(json.dumps({"pid": 999999, "descricao": "produzir.py ep01"}), "utf-8")
    with pytest.raises(trava.OcupadoErro, match="produzir.py ep01"):
        with trava.trabalho_pesado("painel"):
            pass


def test_trava_velha_e_ignorada():
    import os
    alvo = config.DADOS / ".trabalho-pesado.lock"
    alvo.write_text("{}", "utf-8")
    velho = time.time() - trava.VELHA_DEPOIS_DE_S - 10
    os.utime(alvo, (velho, velho))
    with trava.trabalho_pesado("painel"):
        pass
