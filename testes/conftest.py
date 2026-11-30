"""Cada teste roda com uma pasta dados/ própria, para não tocar na de verdade."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app import config  # noqa: E402


@pytest.fixture(autouse=True)
def dados_temporarios(tmp_path, monkeypatch):
    dados = tmp_path / "dados"
    for nome, sub in (("DADOS", ""), ("EPISODIOS", "episodios"), ("PERSONAGENS", "personagens"),
                      ("VOZES", "vozes"), ("CENARIOS", "cenarios"), ("RADAR", "radar"),
                      ("TRILHAS", "trilhas")):
        monkeypatch.setattr(config, nome, dados / sub if sub else dados)
    monkeypatch.setattr(config, "CONFIG_JSON", dados / "config.json")
    monkeypatch.setattr(config, "BANCO", dados / "estudio.db")
    monkeypatch.setattr(config, "keyring", None)
    # chaves e variáveis do estúdio também ficam isoladas: nenhum teste toca
    # nas chaves de verdade nem herda a configuração da máquina
    monkeypatch.setattr(config, "SEGREDOS", tmp_path / "segredos" / "chaves.json")
    import os
    for var in [v for v in os.environ if v.startswith("ESTUDIO_")]:
        monkeypatch.delenv(var, raising=False)
    config.garantir_pastas()
    # fila e cache do diagnóstico são globais: cada teste começa do zero
    from app.servicos.fila import fila
    fila._trabalhos.clear()
    fila._espera.clear()
    fila._rodando = None
    from app import agente_api
    agente_api._cache_diag.update(em=0.0, dados=None, atualizando=False)
    return dados


@pytest.fixture
def ajustes():
    """Grava ajustes parciais em dados/config.json."""
    def gravar(**grupos):
        config.salvar(grupos)
        return config.carregar()
    return gravar
