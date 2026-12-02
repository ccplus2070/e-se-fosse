import asyncio
import json

import httpx
import pytest

from app.servicos import motor25d


def _servidor_falso(estados, video=b"MP4", recusar=None):
    chamadas = []

    def tratar(req: httpx.Request) -> httpx.Response:
        chamadas.append((req.method, req.url.path))
        if req.method == "POST":
            corpo = json.loads(req.content)
            assert corpo["pacote"]["total"] == 3 and corpo["arquivos"]["leo-neutro-A.png"]
            return httpx.Response(recusar or 202, json={"id": "a" * 16})
        if req.method == "DELETE":
            return httpx.Response(200, json={"ok": True})
        if req.url.path.endswith("/video"):
            return httpx.Response(200, content=video)
        return httpx.Response(200, json=estados.pop(0) if len(estados) > 1 else estados[0])

    return httpx.MockTransport(tratar), chamadas


@pytest.fixture
def arte(tmp_path):
    a = tmp_path / "leo.png"
    a.write_bytes(b"png")
    return a


def _usar(monkeypatch, transporte):
    real = httpx.AsyncClient
    monkeypatch.setattr(motor25d.httpx, "AsyncClient", lambda **k: real(transport=transporte, **k))

    async def ja(*a, **k):
        return True
    monkeypatch.setattr(motor25d, "esperar", ja)


def test_renderiza_baixa_e_limpa(monkeypatch, tmp_path, arte):
    estados = [{"estado": "rodando", "quadro": 30, "total": 90}, {"estado": "montando", "quadro": 90, "total": 90},
               {"estado": "pronto", "quadro": 90, "total": 90, "segundos": 12}]
    transp, chamadas = _servidor_falso(estados)
    _usar(monkeypatch, transp)
    passos = []
    r = asyncio.run(motor25d.renderizar({"total": 3}, {"leo-neutro-A.png": arte}, tmp_path / "v.mp4",
                                        ao_andar=lambda f, t: passos.append((f, t)), intervalo_s=0))
    assert (tmp_path / "v.mp4").read_bytes() == b"MP4" and r["quadros"] == 90
    assert ("DELETE", "/trabalhos/" + "a" * 16) in chamadas          # não deixa lixo no PC
    assert passos[0][0] == pytest.approx(30 / 90) and passos[-1] == (1.0, "pronto")


def test_falha_do_render_vira_erro_e_limpa(monkeypatch, tmp_path, arte):
    transp, chamadas = _servidor_falso([{"estado": "falhou", "erro": "o motor não carregou"}])
    _usar(monkeypatch, transp)
    with pytest.raises(motor25d.ErroMotor, match="não carregou"):
        asyncio.run(motor25d.renderizar({"total": 3}, {"leo-neutro-A.png": arte}, tmp_path / "v.mp4", intervalo_s=0))
    assert chamadas[-1][0] == "DELETE"


def test_nome_de_arquivo_perigoso_e_recusado(tmp_path, arte):
    with pytest.raises(motor25d.ErroMotor):
        motor25d._codificar({"../segredo.png": arte})


def test_pc_desligado_avisa(monkeypatch, tmp_path, arte):
    async def nao(*a, **k):
        return False
    monkeypatch.setattr(motor25d, "esperar", nao)
    with pytest.raises(motor25d.ErroMotor, match="PC está ligado"):
        asyncio.run(motor25d.renderizar({"total": 3}, {"leo-neutro-A.png": arte}, tmp_path / "v.mp4"))


def test_esperar_pede_o_pc(monkeypatch):
    from app.servicos import pc_noturno
    pedidos = []
    monkeypatch.setattr(motor25d, "no_ar", lambda: False)
    monkeypatch.setattr(pc_noturno, "pedir_pc", lambda m, servicos=(): pedidos.append((m, tuple(servicos))))
    assert asyncio.run(motor25d.esperar(limite_s=0, intervalo_s=0)) is False
    assert pedidos == [("render 2,5D", ("motor25d",))]
