"""Batida de reação muda entre falas e a emoção da fala mandando no rosto.

Duas mudanças do modelo de desenho de TV: (1) quando troca quem fala, o próximo
reage por 0,5–0,8 s antes de abrir a boca, e a câmera fecha na cara dele nesse
intervalo; (2) quem fala mostra a emoção DA FALA — antes a emoção da cena ganhava
e uma fala em pânico saía com a cara calma da cena.
"""
import pytest

from app.servicos import camera, produtor


def _fala(personagem: str, emocao: str = "neutro", duracao: float = 1.4,
          texto: str = "fala") -> dict:
    return {"cena": 1, "personagem": personagem, "texto": f"{texto} {personagem}",
            "duracao": duracao, "emocao": emocao, "movimento": "fala", "arquivo": None}


CENA = {"id": 1, "personagens": [{"nome": "Léo", "emocao": "feliz"},
                                 {"nome": "Mel", "emocao": "neutro"}],
        "falas": []}


def _roteiro() -> dict:
    return {"titulo": "E se ...?", "quadro0": {"texto": "T", "duracao": 0.9},
            "cenas": [CENA]}


def test_batida_de_reacao_entre_falantes_diferentes():
    linha = produtor.montar_linha(_roteiro(), [
        _fala("Léo", "feliz"), _fala("Mel", "surpresa")])
    bloco = linha[1]
    batidas = bloco["reacoes"]
    assert len(batidas) == 1
    batida = batidas[0]
    assert batida["personagem"] == "Mel"          # quem vai falar em seguida
    assert batida["emocao"] == "surpresa"
    assert batida["fim"] - batida["inicio"] == pytest.approx(produtor.BATIDA_DE_REACAO)
    assert 0.5 <= produtor.BATIDA_DE_REACAO <= 0.8
    # começa no quadro em que a fala anterior acaba
    assert batida["inicio"] == pytest.approx(bloco["falas"][0]["fim"])


def test_mesmo_falante_nao_ganha_batida_e_o_respiro_continua_curto():
    linha = produtor.montar_linha(_roteiro(), [_fala("Léo"), _fala("Léo")])
    bloco = linha[1]
    assert bloco["reacoes"] == []
    primeira, segunda = bloco["falas"]
    assert segunda["inicio"] - primeira["fim"] == pytest.approx(produtor.RESPIRO_ENTRE_FALAS)


def test_ultima_fala_nao_ganha_batida():
    linha = produtor.montar_linha(_roteiro(), [_fala("Léo"), _fala("Mel"), _fala("Léo")])
    assert len(linha[1]["reacoes"]) == 2
    assert all(r["inicio"] < linha[1]["falas"][-1]["inicio"] for r in linha[1]["reacoes"])


def test_close_da_batida_fica_em_quem_vai_falar():
    falas = [{"personagem": "Léo", "inicio": 0.5, "fim": 1.9},
             {"personagem": "Mel", "inicio": 2.5, "fim": 3.9}]
    reacoes = [{"personagem": "Mel", "emocao": "surpresa", "inicio": 1.9, "fim": 2.5}]
    tomadas = camera.tomadas_da_cena(CENA, 0.0, 4.2, falas, False, 2, reacoes)
    no_close = [t for t in tomadas if t.foco == "Mel"]
    assert no_close, "a batida tem de fechar na cara de quem reage"
    assert any(t.inicio <= 1.9 + 0.01 and t.fim >= 2.5 - 0.01 for t in no_close)


def test_sem_batida_o_intervalo_entre_falas_nao_fecha_no_proximo():
    falas = [{"personagem": "Léo", "inicio": 0.5, "fim": 1.9},
             {"personagem": "Mel", "inicio": 2.5, "fim": 3.9}]
    sem = camera.tomadas_da_cena(CENA, 0.0, 4.2, falas, False, 2)
    # Mel pode ganhar close na fala dela (2,5 s em diante), nunca no vazio antes
    assert not any(t.foco == "Mel" and t.inicio < 2.5 and t.fim > 1.9 for t in sem)


def test_emocao_da_fala_vence_a_da_cena():
    personagem = {"nome": "Léo", "emocao": "feliz"}
    assert produtor.emocao_do_ator(personagem, {"emocao": "panico"}) == "panico"
    assert produtor.emocao_do_ator(personagem, None) == "feliz"
    assert produtor.emocao_do_ator({"nome": "X"}, {"emocao": "triste"}) == "triste"
    assert produtor.emocao_do_ator({"nome": "X"}, None) == "neutro"
