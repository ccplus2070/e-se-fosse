"""Servidor 24 h: fila que espera o PC, endereço público do Grok e painel com login da Cloudflare."""
from __future__ import annotations

import asyncio
import datetime as dt
import time

import pytest
from fastapi.testclient import TestClient

from app import acesso_cloudflare, seguranca
from app.servicos import pc_noturno

GROK = "estudio-grok.exemplo.test"
PAINEL = "estudio.exemplo.test"


@pytest.fixture
def app_():
    from app.main import app
    return app


# ------------------------------------------------------------------ PC da noite
def test_fila_espera_o_pc_e_anda_quando_ele_liga(monkeypatch):
    from app.servicos.fila import Fila
    monkeypatch.setenv("ESTUDIO_ESPERAR_PC", "1")
    pc_noturno.marcar(False)
    assert pc_noturno.precisa_esperar("desenhista") and pc_noturno.precisa_esperar("producao")
    assert not pc_noturno.precisa_esperar("roteiro")

    async def cenario():
        f = Fila()
        rodou = []

        async def tarefa(t):
            rodou.append(t.id)
            return {}
        t = f.novo("Desenhista teste", etapas=[("desenhista", "Desenhista")], tipo="desenhista")
        f.enfileirar(t, tarefa)
        await asyncio.sleep(0.05)
        assert rodou == [] and f._espera                      # PC desligado: espera
        pc_noturno.marcar(True)
        f._puxar()
        await asyncio.sleep(0.05)
        assert rodou == [t.id]                                 # PC ligou: andou
    asyncio.run(cenario())
    assert pc_noturno.estado()["online"] is True


def test_sem_esperar_pc_nada_muda(monkeypatch):
    monkeypatch.delenv("ESTUDIO_ESPERAR_PC", raising=False)
    pc_noturno.marcar(False)
    assert not pc_noturno.precisa_esperar("desenhista") and pc_noturno.estado()["ativo"] is False


# ------------------------------------------------------------------ endereço do Grok
@pytest.fixture
def grok(monkeypatch, app_):
    monkeypatch.setenv("ESTUDIO_HOST_AGENTE", GROK)
    monkeypatch.setenv("ESTUDIO_TOKEN", "token-agente-teste")
    monkeypatch.setenv("ESTUDIO_TOKEN_LEITURA", "chave-leitura-teste")
    with TestClient(app_, base_url=f"https://{GROK}") as c:
        yield c


def test_grok_so_ve_o_manual_e_a_api_do_agente(grok):
    assert grok.get("/api/pilares").status_code == 404
    assert grok.get("/").status_code == 404
    assert grok.get("/api/ajustes").status_code == 404
    m = grok.get("/grok")
    assert m.status_code == 200 and f"https://{GROK}/grok" in m.text and "127.0.0.1:8810" not in m.text
    assert f"https://{GROK}" in grok.get("/grok.md").text
    assert grok.get("/grok/versao").status_code == 200


def test_grok_precisa_de_credencial(grok):
    assert grok.get("/api/agente/pilares").status_code == 401
    assert grok.get("/api/agente/pilares?chave=errada").status_code == 401
    assert grok.get("/api/agente/pilares?chave=chave-leitura-teste").status_code == 200        # leitura pela URL
    r = grok.post("/api/agente/consultoria/propostas?chave=chave-leitura-teste",
                  json={"papel": "estudio", "titulo": "x"})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "CHAVE_SO_LEITURA"
    ok = grok.get("/api/agente/pilares", headers={"X-Estudio-Token": "token-agente-teste"})
    assert ok.status_code == 200


def test_endereco_do_grok_sem_token_nao_sobe(monkeypatch, app_):
    monkeypatch.setenv("ESTUDIO_HOST_AGENTE", GROK)
    monkeypatch.delenv("ESTUDIO_TOKEN", raising=False)
    with pytest.raises(seguranca.ConfiguracaoInsegura):
        seguranca.conferir_inicio()


# ------------------------------------------------------------------ painel com login (Cloudflare Access)
def _chave_e_certificado():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "teste")])
    agora = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome).public_key(chave.public_key())
            .serial_number(1).not_valid_before(agora - dt.timedelta(days=1))
            .not_valid_after(agora + dt.timedelta(days=1)).sign(chave, hashes.SHA256()))
    pem_chave = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()).decode()
    return pem_chave, cert.public_bytes(serialization.Encoding.PEM).decode()


def _jwt(pem_chave, email, aud="aud-teste", kid="k1"):
    from google.auth import crypt, jwt as gjwt
    agora = int(time.time())
    signer = crypt.RSASigner.from_string(pem_chave, key_id=kid)
    return gjwt.encode(signer, {"email": email, "aud": aud, "iss": "https://equipe.exemplo.test",
                                "iat": agora, "exp": agora + 600}).decode()


@pytest.fixture
def access(monkeypatch):
    monkeypatch.setenv("ESTUDIO_CF_EQUIPE", "equipe.exemplo.test")
    monkeypatch.setenv("ESTUDIO_CF_AUD", "aud-teste")
    monkeypatch.setenv("ESTUDIO_EMAILS_ACESSO", "julio@exemplo.test")
    pem, cert = _chave_e_certificado()
    return pem, {"k1": cert}


def test_assinatura_do_login_e_conferida(access):
    pem, certs = access
    assert acesso_cloudflare.email_do_login(_jwt(pem, "julio@exemplo.test"), certs) == "julio@exemplo.test"
    assert acesso_cloudflare.email_do_login(_jwt(pem, "outro@exemplo.test"), certs) is None      # fora da lista
    assert acesso_cloudflare.email_do_login(_jwt(pem, "julio@exemplo.test", aud="outra"), certs) is None
    # a Cloudflare de verdade manda "aud" como lista
    assert acesso_cloudflare.email_do_login(_jwt(pem, "julio@exemplo.test", aud=["aud-teste"]), certs) == "julio@exemplo.test"
    assert acesso_cloudflare.email_do_login(_jwt(pem, "julio@exemplo.test", aud=["outra"]), certs) is None
    falso, _ = _chave_e_certificado()                                                       # outra chave
    assert acesso_cloudflare.email_do_login(_jwt(falso, "julio@exemplo.test"), certs) is None
    assert acesso_cloudflare.email_do_login("lixo", certs) is None


def test_painel_publico_exige_login(monkeypatch, access, app_):
    pem, certs = access
    monkeypatch.setenv("ESTUDIO_HOST_PAINEL", PAINEL)
    monkeypatch.setattr(acesso_cloudflare, "_certificados", lambda: certs)
    with TestClient(app_, base_url=f"https://{PAINEL}") as c:
        assert c.get("/api/pilares").status_code == 403
        assert c.get("/api/pilares", headers={"Cf-Access-Jwt-Assertion": _jwt(pem, "outro@exemplo.test")}).status_code == 403
        ok = c.get("/api/pilares", headers={"Cf-Access-Jwt-Assertion": _jwt(pem, "julio@exemplo.test")})
        assert ok.status_code == 200
        c.cookies.set("CF_Authorization", _jwt(pem, "julio@exemplo.test"))
        assert c.get("/").status_code == 200


def test_painel_publico_sem_access_nao_sobe(monkeypatch):
    monkeypatch.setenv("ESTUDIO_HOST_PAINEL", PAINEL)
    monkeypatch.delenv("ESTUDIO_CF_AUD", raising=False)
    with pytest.raises(seguranca.ConfiguracaoInsegura):
        seguranca.conferir_inicio()


def test_saude_sem_dado_e_sem_token(monkeypatch, app_):
    monkeypatch.setenv("ESTUDIO_TOKEN", "t")
    monkeypatch.setenv("ESTUDIO_LAN", "1")
    monkeypatch.setenv("ESTUDIO_HOSTS", "100.80.78.66")
    with TestClient(app_, base_url="http://100.80.78.66:8810") as c:
        assert c.get("/saude").json() == {"ok": True}
        assert c.get("/api/estado").status_code == 401
        assert "http://100.80.78.66:8810/grok" in c.get("/grok").text      # manual com o endereço da rede


def test_um_endereco_so_para_grok_e_painel(monkeypatch, access, app_):
    """estudio.roterizacao.cloud: /grok e /api/agente com token; o resto com o login do Access."""
    pem, certs = access
    unico = "estudio.exemplo.test"
    monkeypatch.setenv("ESTUDIO_HOST_AGENTE", unico)
    monkeypatch.setenv("ESTUDIO_HOST_PAINEL", unico)
    monkeypatch.setenv("ESTUDIO_TOKEN", "token-agente-teste")
    monkeypatch.setenv("ESTUDIO_TOKEN_LEITURA", "chave-leitura-teste")
    monkeypatch.setattr(acesso_cloudflare, "_certificados", lambda: certs)
    seguranca.conferir_inicio()                                   # mesmo nome é aceito
    with TestClient(app_, base_url=f"https://{unico}") as c:
        # lado do Grok
        assert c.get("/grok").status_code == 200
        assert c.get("/api/agente/pilares").status_code == 401
        assert c.get("/api/agente/pilares?chave=chave-leitura-teste").status_code == 200
        assert c.get("/api/agente/pilares", headers={"X-Estudio-Token": "token-agente-teste"}).status_code == 200
        # o token do Grok não abre o painel
        assert c.get("/api/pilares", headers={"X-Estudio-Token": "token-agente-teste"}).status_code == 403
        # lado do painel
        assert c.get("/api/pilares").status_code == 403
        ok = c.get("/api/pilares", headers={"Cf-Access-Jwt-Assertion": _jwt(pem, "julio@exemplo.test")})
        assert ok.status_code == 200


def test_credenciais_do_grok_so_o_julio_ve_e_troca(monkeypatch, app_, tmp_path):
    from app import config
    from app.servicos import credenciais_agente
    monkeypatch.setattr(config, "SEGREDOS", tmp_path / "chaves.json")
    monkeypatch.setenv("ESTUDIO_HOST_AGENTE", GROK)
    monkeypatch.setenv("ESTUDIO_TOKEN", "token-do-env")
    monkeypatch.setenv("ESTUDIO_TOKEN_LEITURA", "leitura-do-env")
    monkeypatch.setenv("ESTUDIO_TOKEN_HUMANO", "humano-teste")
    credenciais_agente._cache["mtime"] = None
    with TestClient(app_, base_url="http://127.0.0.1:8810") as local, TestClient(app_, base_url=f"https://{GROK}") as grok:
        # o Grok (token de agente) não vê nem troca
        assert local.get("/api/integracao/credenciais", headers={"X-Estudio-Token": "token-do-env"}).status_code == 403
        assert local.post("/api/integracao/credenciais/token/gerar",
                          headers={"X-Estudio-Token": "token-do-env"}).status_code == 403
        assert grok.get("/api/integracao/credenciais?chave=leitura-do-env").status_code == 404
        # o Julio (token humano) vê mascarado e, pedindo, inteiro
        jh = {"X-Estudio-Aprovacao": "humano-teste"}
        c = local.get("/api/integracao/credenciais", headers=jh).json()
        assert c["leitura"]["origem"] == ".env" and c["leitura"]["valor"] != "leitura-do-env"
        assert local.get("/api/integracao/credenciais?mostrar=1", headers=jh).json()["leitura"]["valor"] == "leitura-do-env"
        # gerar nova chave de leitura: vale na hora, a antiga para
        nova = local.post("/api/integracao/credenciais/leitura/gerar", headers=jh).json()["valor"]
        assert grok.get(f"/api/agente/pilares?chave={nova}").status_code == 200
        assert grok.get("/api/agente/pilares?chave=leitura-do-env").status_code == 401
        # o token do .env continua (foi guardado no arquivo junto)
        assert grok.get("/api/agente/pilares", headers={"X-Estudio-Token": "token-do-env"}).status_code == 200
        novo_token = local.post("/api/integracao/credenciais/token/gerar", headers=jh).json()["valor"]
        assert grok.get("/api/agente/pilares", headers={"X-Estudio-Token": "token-do-env"}).status_code == 401
        assert grok.get("/api/agente/pilares", headers={"X-Estudio-Token": novo_token}).status_code == 200
        assert (tmp_path / "tokens-agente.json").exists()
    credenciais_agente._cache["mtime"] = None
