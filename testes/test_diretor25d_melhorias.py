from app.servicos import diretor25d as d
from testes.test_diretor25d import _linha, _wav, estudio  # noqa: F401  (fixture)


def _pacote(tmp_path, ligada, monkeypatch=None):
    linha = _linha(tmp_path)
    linha[1]["cena"]["objetos_cena"] = [{"objeto": "bola", "inicio": 0.2, "fim": 0.6, "x": 0.3, "y": 0.9,
                                         "x_final": 0.7, "acao": "pulo"}]
    linha[2]["cena"]["hora"] = "noite"
    roteiro = {"titulo": "NPC", "palavra_chave": "NPC", "melhorias_motor": ligada}
    return d.montar_pacote(roteiro, linha, {}, _wav(tmp_path / "mix.wav", 9))


def test_chave_desligada_pacote_igual_ao_de_hoje(estudio, tmp_path):
    pacote, _ = _pacote(tmp_path, False)
    assert not {"ceu", "objetos", "vida"} & set(pacote)
    assert all("noite" not in c and "fumaca" not in c for c in pacote["cenarios"].values())


def test_chave_ligada_leva_ceu_objetos_e_vida(estudio, tmp_path, monkeypatch):
    from app.servicos.vetor import objetos
    monkeypatch.setattr(objetos, "carregar", lambda id_: {
        "w": 10, "h": 10, "svg": '<circle cx="5" cy="5" r="5" fill="red"/>'})
    pacote, arquivos = _pacote(tmp_path, True)
    assert pacote["vida"] == "normal"
    ceu = pacote["ceu"]
    assert ceu[0]["t"] == 0 and ceu[-1]["t"] >= pacote["total"] - 1
    assert all(0 <= p["forca"] <= 0.18 and p["cor"].startswith("#") and len(p["cor"]) == 7 for p in ceu)
    assert all(p["forca"] == 0 for p in ceu if 5.0 <= p["t"] < 9.0)          # cena de noite
    (obj,) = pacote["objetos"]
    assert obj["imagem"] in arquivos and arquivos[obj["imagem"]].exists()
    assert obj["acao"] == "pulo"
    assert obj["ini"] == round(0.9 + 0.2 * 4.1, 3) and obj["fim"] == round(0.9 + 0.6 * 4.1, 3)
    assert obj["ate"] == 5.0 and obj["x_final"] == 0.7
    assert obj["cenario"] == "sala-de-aula-dia" and obj["cenario"] in pacote["cenarios"] and obj["palco"] is False
    assert pacote["cenarios"]["corredor-escola-noite"]["noite"] is True


def test_ceu_do_25d_anda_por_cena_e_objeto_da_ultima_cena_fica_ate_o_fim(estudio, tmp_path, monkeypatch):
    from app.servicos import ceu
    from app.servicos.vetor import objetos
    monkeypatch.setattr(objetos, "carregar", lambda id_: {
        "w": 10, "h": 10, "svg": '<circle cx="5" cy="5" r="5" fill="red"/>'})
    linha = _linha(tmp_path)
    linha[2]["cena"]["objetos_cena"] = [{"objeto": "bola", "inicio": 0.2, "fim": 0.6}]
    pacote, _ = d.montar_pacote({"titulo": "NPC", "melhorias_motor": True}, linha, {},
                                _wav(tmp_path / "mix.wav", 9))
    tom = ceu.tom(ceu.minutos_do_bloco(linha, linha[1]), "dia")
    dentro = [p for p in pacote["ceu"] if 0.9 <= p["t"] < 5.0]
    assert dentro and all(p["cor"] == ceu.cor_hex(tom) and p["forca"] == tom[3] for p in dentro)
    assert pacote["objetos"][-1]["ate"] > pacote["total"]
