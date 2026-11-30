"""Checagem de caminho por is_relative_to, não por prefixo de texto.

`dados/episodios-velho` começa com `dados/episodios`, então a checagem antiga
(`startswith`) aprovava uma pasta vizinha, fora da pasta de episódios. Com
`../` no nome, apagar e restaurar podiam mexer nela.
"""
from __future__ import annotations

import json

import pytest
from fastapi import HTTPException

from app import banco, config, painel_api
from app.servicos import galeria


def _vizinho(base, nome: str):
    pasta = base / nome
    pasta.mkdir(parents=True)
    (pasta / "recado.txt").write_text("não apague", "utf-8")
    return pasta


def test_apagar_nao_alcanca_pasta_vizinha_de_nome_parecido(dados_temporarios):
    vizinha = _vizinho(config.EPISODIOS.parent, "episodios-velho")

    with pytest.raises(FileNotFoundError):
        galeria.apagar("../episodios-velho")

    assert (vizinha / "recado.txt").exists()


def test_restaurar_nao_sai_da_pasta_de_arquivados(dados_temporarios):
    vizinha = _vizinho(config.EPISODIOS, "_arquivados-velho")

    with pytest.raises(ValueError):
        galeria.restaurar("../_arquivados-velho")

    assert (vizinha / "recado.txt").exists()


def test_apagar_continua_apagando_episodio_de_verdade(dados_temporarios):
    pasta = config.EPISODIOS / "ep001-teste"
    pasta.mkdir()
    (pasta / "a.txt").write_text("x", "utf-8")

    r = galeria.apagar("ep001-teste")

    assert r["apagado"] == "ep001-teste"
    assert not pasta.exists()


def test_usar_roteiro_nao_le_arquivo_fora_de_roteiros(dados_temporarios, tmp_path, monkeypatch):
    base = tmp_path / "roteiros"
    base.mkdir()
    fora = tmp_path / "roteiros-velho.json"
    fora.write_text(json.dumps({"titulo": "Fora", "cenas": [{"personagens": ["Léo"], "falas": []}]}),
                    "utf-8")
    monkeypatch.setattr(painel_api, "ROTEIROS", base)

    with pytest.raises(HTTPException) as erro:
        painel_api.usar_roteiro("../roteiros-velho")

    assert erro.value.status_code == 404


def test_usar_roteiro_continua_lendo_a_pasta_certa(dados_temporarios, tmp_path, monkeypatch):
    base = tmp_path / "roteiros"
    base.mkdir()
    (base / "ep01.json").write_text(
        json.dumps({"titulo": "Ep 1", "pilar": "Escola",
                    "cenas": [{"personagens": [{"nome": "Léo"}], "falas": []}]}),
        "utf-8")
    monkeypatch.setattr(painel_api, "ROTEIROS", base)
    banco.iniciar()

    criado = painel_api.usar_roteiro("ep01")

    with banco.conectar() as con:
        linha = con.execute("SELECT titulo, origem FROM episodio WHERE id = ?",
                            (criado["id"],)).fetchone()
    assert linha["titulo"] == "Ep 1"
    assert linha["origem"] == "roteiro:ep01"
