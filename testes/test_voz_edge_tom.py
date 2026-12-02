from app.servicos import voz
from app.servicos.elenco_audio import escolher_perfil


def test_idoso_nao_vira_monstro():
    p = escolher_perfil({"nome": "Seu Jorge", "papel": "Vizinho rabugento", "descricao": "senhor idoso"})
    assert p.altura <= -10                       # o perfil continua grave...
    assert voz.tom_edge_hz(p.altura) == voz.EDGE_HZ_GRAVE   # ...mas o Edge recebe no máximo -30 Hz


def test_crianca_continua_aguda_sem_esquilo():
    assert voz.tom_edge_hz(5.0) == 60
    assert voz.tom_edge_hz(40) == voz.EDGE_HZ_AGUDO
