"""Conferência das vozes: o ouvido do PC primeiro; sem ele, o processador."""
from app.servicos import conferencia_fala as cf


class _R:
    def __init__(self, dados): self.dados = dados
    def raise_for_status(self): pass
    def json(self): return self.dados


def test_usa_o_ouvido_do_pc(monkeypatch, tmp_path):
    wav = tmp_path / "f.wav"; wav.write_bytes(b"RIFF")
    monkeypatch.setenv("ESTUDIO_OUVIDO_URL", "http://pc:8190")
    import httpx
    monkeypatch.setattr(httpx, "post", lambda url, **k: _R({"ok": True, "texto": " oi mundo "}))
    monkeypatch.setattr(cf, "_modelo", lambda: (_ for _ in ()).throw(AssertionError("não devia usar o processador")))
    assert cf.transcrever(wav) == "oi mundo"


def test_pc_fora_nao_roda_whisper_no_servidor(monkeypatch, tmp_path):
    wav = tmp_path / "f.wav"; wav.write_bytes(b"RIFF")
    monkeypatch.setenv("ESTUDIO_OUVIDO_URL", "http://pc:8190")
    import httpx

    def falha(*a, **k):
        raise httpx.ConnectError("fora")

    monkeypatch.setattr(httpx, "post", falha)
    monkeypatch.setattr(cf, "_modelo", lambda: (_ for _ in ()).throw(AssertionError("Whisper no servidor")))
    assert cf.transcrever(wav) is None


def test_sem_url_nem_tenta(monkeypatch):
    monkeypatch.delenv("ESTUDIO_OUVIDO_URL", raising=False)
    assert cf._pelo_ouvido("x.wav") is None
