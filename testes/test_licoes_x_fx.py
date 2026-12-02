"""Lições do X pelos perfis: posts da FxTwitter (grátis) e técnicas tiradas pela IA do estúdio."""
from __future__ import annotations

import asyncio

from app.servicos import licoes_x


def test_perfis_pela_fxtwitter_e_ia_do_estudio(monkeypatch):
    licoes_x.salvar_perfis(["fulano", "sumido"])
    pedidos = []

    class R:
        def __init__(self, code, dados):
            self.status_code, self._d = code, dados

        def json(self):
            return self._d

    class Cliente:
        def __init__(self, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, params):
            if "sumido" in url:
                return R(404, {"code": 404, "message": "User not found", "results": []})
            return R(200, {"code": 200, "results": [
                {"type": "status", "url": "https://x.com/fulano/status/1", "text": "gancho nos 2 primeiros segundos",
                 "likes": 900, "replies": 50},
                {"type": "status", "url": "https://x.com/fulano/status/2", "text": "bom dia", "likes": 3}]})

    async def autor(prompt):
        pedidos.append(prompt)
        return {"licoes": [{"tecnica": "Gancho em 2 s", "perfil": "fulano"}]}, "deepseek"

    import httpx

    from app.servicos import roteirista as rt
    monkeypatch.setattr(httpx, "AsyncClient", Cliente)
    monkeypatch.setattr(rt, "_pedir_autor", autor)
    r = asyncio.run(licoes_x.coletar(modo="perfis"))
    assert r["novas"] == 1 and r["custo_usd"] == 0.0 and r["posts_lidos"] == 2
    assert any("sumido" in a for a in r["avisos"])
    assert pedidos[0].index("gancho nos 2") < pedidos[0].index("bom dia")     # mais engajado primeiro
