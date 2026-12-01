"""Gerentes do estúdio: o Gemini (ou o Grok) propõe, só o Julio aprova."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.servicos import consultoria, pilares


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _falso_gemini(resposta):
    async def falso(prompt, busca_web, imagens=None):
        assert "Gerente" in prompt and "RETRATO ATUAL DO PAINEL" in prompt
        return resposta, [{"titulo": "Guia de Shorts", "url": "https://exemplo.test/guia"}]
    return falso


def test_rodada_grava_relatorios_e_propostas_pendentes(cliente, monkeypatch):
    from app.servicos import radar
    monkeypatch.setattr(radar, "buscar_por_termo", lambda termo, quantos=12: [])   # sem rede no teste
    monkeypatch.setattr(consultoria, "_gemini", _falso_gemini({
        "resumo": "Canal novo, sem vídeo público ainda.",
        "propostas": [
            {"tipo": "novo_pilar", "titulo": "Testar sátira de novela", "prioridade": "alta",
             "pilar": {"nome": "Sátira > Novelas", "descricao": "Exagere clichês de novela."}},
            {"tipo": "acao", "titulo": "Renderizar de novo os episódios prontos", "motivo": "montagem antiga"},
        ]}))
    r = cliente.post("/api/consultoria/rodar").json()
    assert r["ok"] and set(r) >= {"qualidade", "estudio"}
    p = cliente.get("/api/consultoria").json()
    assert len(p["relatorios"]) == 2 and p["relatorios"][0]["fontes"][0]["url"].startswith("https://")
    assert len(p["pendentes"]) == 4 and all(x["status"] == "pendente" for x in p["pendentes"])
    pilar = next(x for x in p["pendentes"] if x["tipo"] == "novo_pilar")
    assert pilar["dados"]["validacao"]["veredito"] == "sem dados"   # a rodada já valida o pilar novo


def test_aprovar_pilar_novo_entra_na_lista_e_no_roteirista(cliente):
    prop = consultoria.criar_proposta("estudio", "gemini", {
        "tipo": "novo_pilar", "titulo": "Pilar de novela",
        "pilar": {"nome": "Sátira > Novelas", "descricao": "Exagere clichês de novela."}})
    assert "Sátira > Novelas" not in pilares.todos()
    r = cliente.post(f"/api/consultoria/propostas/{prop['id']}/aprovar", json={"nota": ""}).json()
    assert r["status"] == "feita" and r["pilar"]["nome"] == "Sátira > Novelas"
    assert "Sátira > Novelas" in cliente.get("/api/pilares").json()["todos"]
    assert pilares.orientacao("Sátira > Novelas") == "Exagere clichês de novela."
    ep = cliente.post("/api/agente/episodios", json={"tema": "E se a escola virasse novela?",
                                                      "pilar": "Sátira > Novelas"})
    assert ep.status_code == 201
    # não decide duas vezes
    assert cliente.post(f"/api/consultoria/propostas/{prop['id']}/aprovar").status_code == 409


def test_tema_aprovado_vira_episodio_e_acao_vai_para_a_fazer(cliente):
    tema = consultoria.criar_proposta("estudio", "grok", {"tipo": "tema", "titulo": "Variação do outlier",
                                                          "tema": "E se a vó virasse professora?"})
    r = cliente.post(f"/api/consultoria/propostas/{tema['id']}/aprovar").json()
    assert r["episodio"]["id"]
    acao = consultoria.criar_proposta("qualidade", "gemini", {"tipo": "acao", "titulo": "Fechar mais no rosto"})
    assert cliente.post(f"/api/consultoria/propostas/{acao['id']}/aprovar").json()["status"] == "aprovada"
    assert [p["id"] for p in cliente.get("/api/consultoria").json()["a_fazer"]] == [acao["id"]]
    assert cliente.post(f"/api/consultoria/propostas/{acao['id']}/feita").json()["status"] == "feita"
    ruim = consultoria.criar_proposta("qualidade", "gemini", {"tipo": "acao", "titulo": "Ideia ruim"})
    assert cliente.post(f"/api/consultoria/propostas/{ruim['id']}/recusar").json()["status"] == "recusada"


def test_grok_assume_papel_propoe_mas_nao_aprova(cliente):
    papeis = cliente.get("/api/agente/consultoria/papeis").json()
    assert set(papeis["papeis"]) == {"qualidade", "estudio"} and "novo_pilar" in papeis["tipos"]
    ctx = cliente.get("/api/agente/consultoria/contexto").json()["contexto"]
    assert "youtube" in ctx and "pilares" in ctx
    r = cliente.post("/api/agente/consultoria/relatorios", json={
        "papel": "qualidade", "resumo": "Ritmo bom, falta close.",
        "propostas": [{"tipo": "ajuste", "titulo": "Mais close nas reações"}]}).json()
    assert r["ok"] and len(r["propostas"]) == 1
    solta = cliente.post("/api/agente/consultoria/propostas", json={"papel": "estudio", "titulo": "Testar 18h"}).json()
    assert solta["proposta"]["id"]
    pend = cliente.get("/api/agente/consultoria").json()["pendentes"]
    assert all(p["autor"] == "grok" and p["status"] == "pendente" for p in pend)
    # não existe rota de aprovação na API do agente
    assert cliente.post(f"/api/agente/consultoria/propostas/{solta['proposta']['id']}/aprovar").status_code in (404, 405)
    assert cliente.post("/api/agente/consultoria/relatorios", json={"papel": "chefe", "resumo": "x"}).status_code == 400


def test_agente_nao_roda_gerentes_duas_vezes_em_6h(cliente, monkeypatch):
    monkeypatch.setattr(consultoria, "_gemini", _falso_gemini({"resumo": "ok", "propostas": []}))
    assert cliente.post("/api/agente/consultoria/rodar").status_code == 200
    assert cliente.post("/api/agente/consultoria/rodar").status_code == 429


def test_proxima_rodada_e_ajustes(cliente):
    assert consultoria.proxima_rodada() is not None
    r = cliente.post("/api/consultoria/ajustes", json={"ligada": False, "intervalo_horas": 2, "busca_web": False}).json()
    assert r["ajustes"]["ligada"] is False and r["ajustes"]["intervalo_horas"] == 12
    assert consultoria.proxima_rodada() is None


def test_cortes_mantem_os_essenciais():
    linha = [{"tipo": "quadro0", "inicio": 0, "fim": 0.9}] + [
        {"tipo": "cena", "cena": i + 1, "inicio": 0.9 + 8 * i, "fim": 0.9 + 8 * (i + 1)} for i in range(8)] + [
        {"tipo": "final", "inicio": 64.9, "fim": 68.1}]
    m = consultoria.momentos_de_corte(linha, {"video": {"parados": [{"inicio": 30.0, "duracao": 1.2}]}}, degrau_s=21.0)
    motivos = " | ".join(x[1] for x in m)
    assert len(m) <= consultoria.MAX_CORTES
    for essencial in ("1º quadro", "fim: pedido", "último quadro", "degrau"):
        assert essencial in motivos, essencial
    assert [t for t, _ in m] == sorted(t for t, _ in m)


def test_folha_de_cortes_e_visto_uma_vez(tmp_path):
    import subprocess
    from app import config
    from app.servicos import montagem
    pasta = config.EPISODIOS / "ep001-teste" / "saida"
    pasta.mkdir(parents=True)
    mp4 = pasta / "short.mp4"
    subprocess.run([montagem.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=360x640:rate=10",
                    "-t", "6", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    linha = [{"tipo": "quadro0", "inicio": 0, "fim": 0.9}, {"tipo": "cena", "cena": 1, "inicio": 0.9, "fim": 4.5},
             {"tipo": "final", "inicio": 4.5, "fim": 6.0}]
    folha = consultoria.folha_de_cortes(mp4, consultoria.momentos_de_corte(linha))
    assert folha[:2] == b"\xff\xd8" and len(folha) < 400_000
    consultoria.marcar_visto(mp4)
    assert consultoria._assinatura(mp4)
