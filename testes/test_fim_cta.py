"""O fim do vídeo: pedido de comentário falado, loop em seguida, sem gancho mudo.

Antes, depois da última cena entrava um bloco de 3,2 s sem fala em que a legenda
trocava para o gancho do próximo episódio — som nenhum, só texto. É o trecho em
que quem assiste sai. Agora o pedido de comentário é uma fala de verdade e o que
vem depois dele é só a emenda no primeiro quadro.
"""
import json
import math
import struct
import wave
from pathlib import Path

import pytest

from app.servicos import montagem, produtor


def _fala(cena: int, texto: str, duracao: float, final: bool = False) -> dict:
    return {"cena": cena, "personagem": "Léo", "texto": texto,
            "arquivo": Path(f"{cena}-{texto[:4]}.wav"), "duracao": duracao,
            "emocao": "neutro", "movimento": "fala", "final": final}


ROTEIRO = {
    "titulo": "E se ...?",
    "quadro0": {"texto": "TÍTULO", "duracao": 0.9},
    "pergunta": "Você corre?",
    "comentario": "Comenta PASTEL",
    "gancho": "Próximo: e se a prova falasse?",
    "cenas": [{"id": 1, "falas": [{"personagem": "Léo", "texto": "Oi"}]}],
}


def test_fim_e_o_pedido_de_comentario_falado():
    linha = produtor.montar_linha(ROTEIRO, [
        _fala(1, "Oi", 1.2),
        _fala(0, "Comenta PASTEL", 1.6, final=True),
    ])
    final = linha[-1]
    assert final["tipo"] == "final"
    assert final["cta"] == "Comenta PASTEL"
    fala = final["falas"][0]
    assert final["inicio"] <= fala["inicio"] < fala["fim"] <= final["fim"]
    # sobra só a emenda no primeiro quadro, não uma cauda muda de segundos
    assert final["fim"] == pytest.approx(fala["fim"] + 0.35, abs=0.01)


def test_o_gancho_do_proximo_nao_entra_no_video():
    linha = produtor.montar_linha(ROTEIRO, [
        _fala(1, "Oi", 1.2), _fala(0, "Comenta PASTEL", 1.6, final=True)])
    assert "gancho" not in linha[-1]
    assert "Próximo" not in str(linha[-1].get("cta", ""))


def test_sem_cta_nao_cria_bloco_mudo():
    linha = produtor.montar_linha({**ROTEIRO, "comentario": "", "pergunta": ""},
                                  [_fala(1, "Oi", 1.2)])
    assert [b["tipo"] for b in linha] == ["quadro0", "cena"]


def test_texto_do_cta_prefere_o_pedido_de_comentario():
    assert produtor._texto_do_cta(ROTEIRO) == "Comenta PASTEL"
    assert produtor._texto_do_cta({"pergunta": "Você corre?"}) == "Você corre?"
    assert produtor._texto_do_cta({}) == ""


def _wav(destino: Path, segundos: float = 0.4) -> None:
    n = int(44100 * segundos)
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * 220 * i / 44100)))
            for i in range(n)))


def test_o_pedido_de_comentario_ganha_voz(monkeypatch, tmp_path):
    """A última fala gerada é do narrador e carrega o texto do pedido."""
    pedidos = []

    async def falar_falso(texto, perfil, destino, **kw):
        pedidos.append((texto, perfil.rotulo))
        destino.write_bytes(b"mp3")
        return {"provedor": "edge", "arquivo": str(destino)}

    def converter(mp3, wav):
        _wav(Path(wav))

    monkeypatch.setattr(produtor.voz, "falar", falar_falso)
    monkeypatch.setattr(montagem, "mp3_para_wav", converter)
    monkeypatch.setattr(produtor.montagem, "mp3_para_wav", converter, raising=False)

    falas = produtor.asyncio.run(produtor._gerar_vozes_com(
        ROTEIRO, {}, tmp_path, {"provedor": "edge", "motor": "edge-tts", "comercial": True},
        rascunho=True))

    ultima = falas[-1]
    assert ultima["final"] is True
    assert ultima["texto"] == "Comenta PASTEL"
    assert pedidos[-1] == ("Comenta PASTEL", "narrador")
    assert ultima["duracao"] > 0
    # cada fala conferida fica registrada ao lado dos áudios
    laudo = json.loads((tmp_path / "laudo-falas.json").read_text(encoding="utf-8"))
    assert [x["personagem"] for x in laudo] == ["Léo", "Narrador"]
    assert all("ok" in x for x in laudo)
