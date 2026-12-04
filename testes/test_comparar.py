import asyncio
import subprocess
from pathlib import Path

from app.servicos import comparar, montagem, produtor


def _mp4(destino: Path, cor: str) -> Path:
    subprocess.run([montagem.ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={cor}:s=64x96:d=1:r=10",
                    "-f", "lavfi", "-i", "sine=f=440:d=1", "-shortest", "-pix_fmt", "yuv420p", str(destino)],
                   check=True)
    return destino


def _medidas(arq: Path) -> str:
    return subprocess.run([montagem.ffmpeg(), "-i", str(arq)], capture_output=True, text=True).stderr


def test_juntar_poe_lado_a_lado_com_o_som_do_novo(tmp_path):
    destino = comparar.juntar(_mp4(tmp_path / "a.mp4", "red"), _mp4(tmp_path / "b.mp4", "blue"), tmp_path / "c.mp4")
    info = _medidas(destino)
    assert "128x96" in info and "Audio:" in info


def test_rodar_faz_a_mesma_cena_sem_e_com_as_melhorias(tmp_path, monkeypatch):
    pedidos = []

    async def produzir(roteiro, pasta, atores, **kw):
        pedidos.append((roteiro["melhorias_motor"], kw["estilo"], kw["apenas_video"], roteiro["cenas"]))
        Path(pasta).mkdir(parents=True, exist_ok=True)
        return {"short": str(_mp4(Path(pasta) / "short.mp4", "red" if not roteiro["melhorias_motor"] else "blue"))}

    monkeypatch.setattr(produtor, "produzir", produzir)
    trecho = {"titulo": "X", "cenas": [{"id": 3}]}
    destino = asyncio.run(comparar.rodar(trecho, {}, 7, "2d", tmp_path))
    assert [p[0] for p in pedidos] == [False, True]
    assert all(p[1:] == ("2d", True, [{"id": 3}]) for p in pedidos)
    assert destino == tmp_path / "comparar-2d.mp4" and destino.exists()
    assert "melhorias_motor" not in trecho                     # o roteiro do episódio não muda


def test_rota_comparar_sem_roteiro_explica_e_com_roteiro_poe_na_fila(monkeypatch):
    from app import banco
    from app.servicos import comparar as servico
    from app.servicos.fila import fila
    from testes.test_publicar_e_painel import _cliente
    banco.iniciar()
    with banco.conectar() as con:
        sem = con.execute("INSERT INTO episodio (titulo, criado_em, alterado_em) "
                          "VALUES ('a', '2026-12-04', '2026-12-04')").lastrowid
        roteiro = '{"titulo": "X", "cenas": [{"id": 1}, {"id": 2, "piada": true}]}'
        com = con.execute("INSERT INTO episodio (titulo, roteiro, criado_em, alterado_em) "
                          "VALUES ('b', ?, '2026-12-04', '2026-12-04')", (roteiro,)).lastrowid
    r = _cliente().post(f"/api/episodios/{sem}/comparar")
    assert r.status_code == 422
    feito = []

    async def rodar(trecho, atores, eid, estilo, alvo):
        feito.append((trecho["cenas"], eid, estilo))
    monkeypatch.setattr(servico, "rodar", rodar)
    r = _cliente().post(f"/api/episodios/{com}/comparar?estilo=2d")
    assert r.status_code == 202 and r.json()["tipo"] == "comparar"
    assert fila._trabalhos[r.json()["id"]].parametros == {"estilo": "2d"}


def test_rodar_reaproveita_as_vozes_do_primeiro_lado(tmp_path, monkeypatch):
    vistos = []

    async def produzir(roteiro, pasta, atores, **kw):
        pasta = Path(pasta)
        vistos.append((pasta / "audio" / "00-leo.wav").exists())
        (pasta / "audio").mkdir(parents=True, exist_ok=True)
        (pasta / "audio" / "00-leo.wav").write_bytes(b"voz")
        return {"short": str(_mp4(pasta / "short.mp4", "red"))}

    monkeypatch.setattr(produtor, "produzir", produzir)
    asyncio.run(comparar.rodar({"titulo": "X", "cenas": [{"id": 1}]}, {}, 7, "2d", tmp_path))
    assert vistos == [False, True]
