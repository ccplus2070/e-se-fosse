import wave

import numpy as np
import pytest
from PIL import Image

from app.servicos import diretor25d as d


@pytest.fixture
def estudio(tmp_path, monkeypatch):
    pers = tmp_path / "personagens"
    for nome in ("leo", "mel", "dona-sonia"):
        (pers / nome).mkdir(parents=True)
        for rosto in ("neutro", "falando", "panico", "feliz"):
            for boca in "ACD":
                im = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
                im.paste((200, 100, 50, 255), (300, 80, 700, 975))
                im.save(pers / nome / f"{rosto}-{boca}.png")
    cen = tmp_path / "cenarios"
    cen.mkdir()
    fundo = Image.new("RGB", (1600, 900), (240, 230, 180))
    fundo.paste((180, 60, 160), (0, 560, 1600, 900))       # chão roxo: horizonte em ~0,62
    fundo.save(cen / "corredor-escola-dia-h.png")
    monkeypatch.setattr(d.config, "PERSONAGENS", pers)
    monkeypatch.setattr(d.config, "CENARIOS", cen, raising=False)
    from app.servicos import cenarios
    monkeypatch.setattr(cenarios.config, "CENARIOS", cen, raising=False)
    return tmp_path


def _wav(caminho, seg=1.0):
    sr = 16000
    t = np.arange(int(sr * seg)) / sr
    onda = (np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t)) * 20000).astype("<i2")
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(onda.tobytes())
    return caminho


def _linha(tmp):
    c1 = {"id": 1, "cenario": "sala-de-aula", "camera": "medio",
          "personagens": [{"nome": "Dona Sônia", "emocao": "neutro"}, {"nome": "Léo", "emocao": "neutro"}],
          "acoes": [{"personagem": "Léo", "movimento": "andar", "inicio": 0.1, "fim": 0.5, "dx": 0.25}]}
    c2 = {"id": 2, "cenario": "corredor-escola", "hora": "dia", "piada": True,
          "personagens": [{"nome": "Léo", "emocao": "feliz"}, {"nome": "Mel", "emocao": "neutro"}]}
    f = lambda quem, txt, emo, a, b, cena: {"personagem": quem, "texto": txt, "emocao": emo, "inicio": a, "fim": b,
                                           "cena": cena, "arquivo": _wav(tmp / f"{quem}{a}.wav", b - a)}
    return [
        {"tipo": "quadro0", "inicio": 0, "fim": 0.9, "texto": "E se a professora fosse uma NPC?"},
        {"tipo": "cena", "cena": c1, "inicio": 0.9, "fim": 5.0, "reacoes": [],
         "falas": [f("Dona Sônia", "Bom dia, turma!", "neutro", 1.1, 2.3, 1),
                   f("Léo", "Gente... ela tá repetindo!", "panico", 2.5, 4.8, 1)]},
        {"tipo": "cena", "cena": c2, "inicio": 5.0, "fim": 9.0,
         "reacoes": [{"personagem": "Mel", "emocao": "surpresa", "inicio": 6.5, "fim": 6.8}],
         "falas": [f("Léo", "Dá pra pular o diálogo?", "feliz", 5.3, 6.5, 2),
                   f("Mel", "Ela é uma NPC!", "surpresa", 6.8, 8.7, 2)]},
    ]


def test_pacote_completo(estudio, tmp_path):
    audio = _wav(tmp_path / "mix.wav", 9)
    pacote, arquivos = d.montar_pacote({"titulo": "NPC", "palavra_chave": "NPC"}, _linha(tmp_path), {}, audio)
    assert set(pacote["atores"]) == {"leo", "mel", "dona-sonia"}
    assert pacote["cenarios"]["sala-de-aula-dia"]["tipo"] == "sala-de-aula"
    palco = pacote["cenarios"]["corredor-escola-dia"]
    assert palco["tipo"] == "palco" and palco["imagem"] in arquivos and 0.55 <= palco["horizonte"] <= 0.68
    assert pacote["cenas"][0]["ini"] == 0 and pacote["cenas"][-1]["fim"] > pacote["total"]
    tm = pacote["tomadas"]
    assert tm[0]["tipo"] == "voo" and tm[0]["ini"] == 0
    assert all(a["fim"] == b["ini"] for a, b in zip(tm, tm[1:]))             # sem buraco nem sobreposição
    assert any(t["tipo"] == "orbita" and t["ator"] == "leo" for t in tm)       # pânico: órbita
    assert tm[-1]["tipo"] == "impacto" and tm[-1]["ator"] == "mel"            # fecho da piada
    assert any(t["tipo"] == "dois" for t in tm)                               # cena nova abre nos dois
    assert max(pacote["boca"]["leo"]) > 0.5 and pacote["boca"]["mel"][0] == 0
    assert any(a["tipo"] == "andar" and a["ator"] == "leo" for a in pacote["acoes"])
    assert any(a["tipo"] == "susto" for a in pacote["acoes"])
    assert any(l["cor"] == "#ff4d6d" for l in pacote["legendas"])           # palavra-chave em destaque
    assert pacote["titulo"]["linhas"][0].startswith("E SE")
    assert all(n.replace("-", "").replace(".", "").replace("_", "").isalnum() for n in arquivos)
    assert any(s["arquivo"] == "som-whoosh.wav" for s in pacote["sons"]) and "som-whoosh.wav" in arquivos


def test_rosto_cai_para_o_que_existe():
    tem = {"neutro-A", "falando-A", "feliz-A"}
    assert d.rosto_para("neutro", True, tem) == "falando"
    assert d.rosto_para("panico", True, tem) == "falando"
    assert d.rosto_para("empolgado", False, tem) == "feliz"
    assert d.rosto_para("empolgado", True, {"empolgado-A", "falando-A", "falando-C"}) == "falando"
    assert d.rosto_para("panico", True, {"panico-A", "panico-C", "falando-A"}) == "panico"
    assert d.rosto_para("triste", False, tem) == "neutro"


def test_estilo_normalizado():
    from app.erros import ErroEstudio
    from app.servicos.episodios import normalizar_estilo
    assert normalizar_estilo("2,5D") == "2-5d" and normalizar_estilo(None) == "2d"
    with pytest.raises(ErroEstudio):
        normalizar_estilo("4d")
