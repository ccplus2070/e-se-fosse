"""config.json: gravação atômica e recuperação pelo backup.

Antes, um arquivo pela metade (ou um JSON inválido) fazia carregar() devolver
os padrões em silêncio, e o salvar() seguinte apagava os Ajustes do usuário.
"""
from __future__ import annotations

import json

import pytest

from app import config


def test_salvar_grava_de_uma_vez_e_nao_deixa_temporario(dados_temporarios):
    config.salvar({"canal": {"nome": "Primeiro"}})
    config.salvar({"canal": {"nome": "Segundo"}})

    assert config.carregar()["canal"]["nome"] == "Segundo"
    assert config.CONFIG_JSON.exists()
    assert not config.CONFIG_JSON.with_name("config.json.tmp").exists()


def test_backup_guarda_a_versao_anterior(dados_temporarios):
    config.salvar({"canal": {"nome": "Anterior"}})
    config.salvar({"canal": {"nome": "Atual"}})

    backup = config.CONFIG_JSON.with_name(config.BACKUP_CONFIG)
    assert backup.exists()
    assert json.loads(backup.read_text("utf-8"))["canal"]["nome"] == "Anterior"


def test_salvar_que_falha_no_meio_nao_estraga_o_arquivo(dados_temporarios):
    config.salvar({"canal": {"nome": "Bom"}})

    with pytest.raises(TypeError):                     # valor que não vira JSON
        config.salvar({"canal": {"nome": {1, 2}}})     # set não é serializável

    assert config.carregar()["canal"]["nome"] == "Bom"


def test_config_corrompido_usa_o_backup_em_vez_de_zerar(dados_temporarios):
    config.salvar({"canal": {"nome": "Canal do Julio", "horario_short": "09:30"}})
    config.salvar({"canal": {"nome": "Outro"}})        # gera o backup
    config.CONFIG_JSON.write_text('{"canal": {"nome": "Canal do Jul', "utf-8")

    cfg = config.carregar()

    assert cfg["canal"]["nome"] == "Canal do Julio"
    assert cfg["canal"]["horario_short"] == "09:30"
    quebrados = list(config.CONFIG_JSON.parent.glob("config.json.corrompido-*"))
    assert len(quebrados) == 1
    assert "Canal do Jul" in quebrados[0].read_text("utf-8")
    # o recuperado vira o arquivo atual: o próximo carregar não depende do backup
    atual = json.loads(config.CONFIG_JSON.read_text("utf-8"))
    assert atual["canal"]["nome"] == "Canal do Julio"


def test_config_corrompido_sem_backup_volta_aos_padroes_e_guarda_o_arquivo(dados_temporarios):
    config.CONFIG_JSON.write_text("isto não é json", "utf-8")

    cfg = config.carregar()

    assert cfg["canal"]["nome"] == config.PADRAO["canal"]["nome"]
    assert list(config.CONFIG_JSON.parent.glob("config.json.corrompido-*"))
