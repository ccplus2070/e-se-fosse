import time

import pytest
from PIL import Image, ImageDraw

from app.servicos import atelie, comfyui


def _frente(cor=(220, 160, 90)):
    im = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((380, 80, 640, 360), fill=cor + (255,))
    d.rectangle((430, 360, 590, 978), fill=(240, 200, 40, 255))
    return im


def _desenho(cor=(220, 160, 90)):
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((380, 120, 640, 400), fill=cor, outline="black", width=6)
    d.rectangle((430, 400, 590, 940), fill=(240, 200, 40), outline="black", width=6)
    return im


@pytest.fixture
def estudio(tmp_path, monkeypatch):
    monkeypatch.setattr(atelie.config, "DADOS", tmp_path)
    monkeypatch.setattr(atelie.config, "PERSONAGENS", tmp_path / "personagens")
    from app.servicos import angulos
    monkeypatch.setattr(angulos.config, "PERSONAGENS", tmp_path / "personagens")
    monkeypatch.setattr(atelie.config, "carregar", lambda: {"atelie": {"tentativas": 2}})
    p = tmp_path / "personagens" / "leo"
    p.mkdir(parents=True)
    _frente().save(p / "neutro-A.png")
    _frente().save(p / "neutro-C.png")
    _frente().save(p / "empolgado-A.png")
    return p


LEO = {"nome": "Léo", "id": 1, "prompt_arte": "boy with a blue cap"}


def test_inventario_mostra_o_que_falta(estudio):
    inv = atelie.inventario(LEO)
    alvos = {(f["tipo"], f["alvo"]) for f in inv["faltas"]}
    assert ("boca", "neutro-D") in alvos and ("boca", "empolgado-C") in alvos
    assert ("angulo", "perfil") in alvos and ("sequencia", "cair") in alvos
    assert 0 < inv["completo"] < 0.2


def test_planejar_poe_bocas_primeiro_e_pedido_passa_na_frente(estudio):
    n = atelie.planejar([LEO], maximo=5)
    fila = atelie.ler()["fila"]
    assert n == 5 and [t["tipo"] for t in fila[:3]] == ["boca"] * 3 and fila[3]["tipo"] == "angulo"
    atelie.pedir("Léo", "angulo", "perfil", origem="agente")
    assert atelie.ler()["fila"][0]["alvo"] == "perfil"


def test_trabalhar_gera_proposta_com_nota_e_aprovar_aplica_com_backup(estudio, monkeypatch):
    monkeypatch.setattr(comfyui, "gerar", lambda *a, **k: _desenho())
    atelie.pedir("Léo", "boca", "neutro-D")
    r = atelie.trabalhar_um({"Léo": LEO})
    (p,) = r["propostas"]
    assert p["estado"] == "proposta" and p["nota"] >= 7 and p["destino"] == "neutro-D.png"
    assert not (estudio / "neutro-D.png").exists()                       # nada entra sem aprovar
    atelie.decidir(p["id"], "aprovar")
    assert (estudio / "neutro-D.png").exists()
    # refazer algo que já existe guarda a arte antiga
    atelie.pedir("Léo", "refazer", "neutro-C", nota="olhos maiores")
    q = atelie.trabalhar_um({"Léo": LEO})["propostas"][0]
    atelie.decidir(q["id"], "aprovar")
    assert any((atelie.pasta() / "backup" / "leo").glob("*-neutro-C.png"))


def test_fiscal_reprova_cor_diferente(estudio):
    frente = Image.open(estudio / "neutro-A.png")
    ruim = _frente(cor=(60, 30, 10))                                       # pele bem mais escura
    bom = atelie.nota_consistencia(_frente(), frente)
    mau = atelie.nota_consistencia(ruim, frente)
    assert bom["nota"] > mau["nota"] and bom["nota"] >= 9


def test_descartar_e_refazer(estudio, monkeypatch):
    monkeypatch.setattr(comfyui, "gerar", lambda *a, **k: _desenho())
    atelie.pedir("Léo", "angulo", "perfil")
    p = atelie.trabalhar_um({"Léo": LEO})["propostas"][0]
    atelie.decidir(p["id"], "refazer")
    assert atelie.ler()["fila"][0]["alvo"] == "perfil"
    assert next(x for x in atelie.ler()["propostas"] if x["id"] == p["id"])["estado"] == "descartada"


def test_comfyui_fora_vira_historico_sem_quebrar(estudio, monkeypatch):
    def fora(*a, **k):
        raise RuntimeError("ComfyUI fora")
    monkeypatch.setattr(comfyui, "gerar", fora)
    atelie.pedir("Léo", "angulo", "costas")
    r = atelie.trabalhar_um({"Léo": LEO})
    assert "ComfyUI" in r["erro"] and atelie.ler()["historico"][0]["erro"]


def test_so_trabalha_ocioso(estudio, monkeypatch):
    from app.servicos import producao
    monkeypatch.setattr(atelie.config, "carregar", lambda: {"atelie": {"ocioso_min": 15}})
    monkeypatch.setattr(producao.fila, "ativos", lambda: [{"id": 1}])
    assert "fila" in atelie.motivo_parado()
    monkeypatch.setattr(producao.fila, "ativos", lambda: [])
    atelie._estado["ultima_ocupacao"] = time.time()
    assert "esperando" in atelie.motivo_parado()
    atelie._estado["ultima_ocupacao"] = time.time() - 3600
    assert atelie.motivo_parado() == ""
    monkeypatch.setattr(atelie.config, "carregar", lambda: {"atelie": {"ligado": False}})
    assert "desligado" in atelie.motivo_parado()
