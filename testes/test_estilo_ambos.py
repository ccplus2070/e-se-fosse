import pytest

from app.servicos import produtor
from app.servicos.episodios import normalizar_estilo


def test_ambos_e_um_estilo_valido():
    assert normalizar_estilo("ambos") == "ambos"


def test_troca_de_versao_nao_apaga_nada(tmp_path):
    (tmp_path / "short.mp4").write_bytes(b"2D")
    (tmp_path / "short-outra.mp4").write_bytes(b"25D")
    (tmp_path / "longo.mp4").write_bytes(b"L2D")
    (tmp_path / "longo-outra.mp4").write_bytes(b"L25D")
    produtor.gravar_versoes(tmp_path, {"short": "2d", "outra": "2-5d"})
    v = produtor.trocar_versao(tmp_path, "2-5d")
    assert v == {"short": "2-5d", "outra": "2d"}
    assert (tmp_path / "short.mp4").read_bytes() == b"25D" and (tmp_path / "short-outra.mp4").read_bytes() == b"2D"
    assert (tmp_path / "longo.mp4").read_bytes() == b"L25D"
    produtor.trocar_versao(tmp_path, "2d")                      # e volta
    assert (tmp_path / "short.mp4").read_bytes() == b"2D"
    assert produtor.trocar_versao(tmp_path, "2d")["short"] == "2d"   # pedir a que já está: nada muda


def test_sem_duas_versoes_recusa(tmp_path):
    (tmp_path / "short.mp4").write_bytes(b"2D")
    assert produtor.versoes(tmp_path) is None
    with pytest.raises(ValueError):
        produtor.trocar_versao(tmp_path, "2-5d")


def test_etapas_do_ambos():
    from app.servicos.producao import ETAPAS_AMBOS
    chaves = [c for c, _ in ETAPAS_AMBOS]
    assert "momentos" in chaves and "montagem" in chaves                 # o 2D de sempre
    assert chaves.index("render25d") < chaves.index("capas") and chaves[-1] == "agenda"
