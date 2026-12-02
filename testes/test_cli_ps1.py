"""PR 8: estudio.ps1 contra um servidor de teste de verdade (só no Windows).

Sobe o uvicorn numa porta livre com dados/ temporário (ESTUDIO_DADOS) e roda
o CLI com ESTUDIO_URL apontando para ele. Confere JSON válido e os códigos
de saída 0 (ok), 1 (erro da API), 2 (fora do ar) e 4 (uso errado).
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
PS = shutil.which("powershell") or shutil.which("pwsh")
pytestmark = pytest.mark.skipif(sys.platform != "win32" or not PS, reason="só no Windows com PowerShell")


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def servidor(tmp_path_factory):
    porta = _porta_livre()
    dados = tmp_path_factory.mktemp("dados-cli")
    env = {k: v for k, v in os.environ.items() if not k.startswith("ESTUDIO_")}
    env["ESTUDIO_DADOS"] = str(dados)
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
                             "--port", str(porta)], cwd=RAIZ, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{porta}"
    import httpx
    for _ in range(60):
        try:
            if httpx.get(f"{url}/api/estado", timeout=1).status_code == 200:
                break
        except Exception:
            time.sleep(0.25)
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def cli(url: str, *args: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("ESTUDIO_")}
    env["ESTUDIO_URL"] = url
    env["LOCALAPPDATA"] = str(Path(env.get("TEMP", RAIZ)) / "estudio-cli-teste")
    return subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(RAIZ / "estudio.ps1"), *args, "-Modo", "local"],
                          capture_output=True, timeout=90, env=env)


def texto(r: subprocess.CompletedProcess) -> str:
    return (r.stdout or b"").decode("utf-8", "replace")


def test_resumo_json_valido(servidor):
    inicio = time.time()
    r = cli(servidor, "resumo", "-Json")
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    dados = json.loads(texto(r))
    assert dados["ok"] and "alertas" in dados
    assert time.time() - inicio < 20         # inclui subir o PowerShell


def test_versao_em_texto(servidor):
    r = cli(servidor, "versao")
    assert r.returncode == 0 and "API do agente 1" in texto(r)


def test_criar_com_acento_nao_vira_mojibake(servidor):
    r = cli(servidor, "criar", "E se a professora virasse pão de queijo?", "-Json")
    assert r.returncode == 0
    ep = json.loads(texto(r))["episodio"]
    assert ep["tema"] == "E se a professora virasse pão de queijo?"


def test_erro_da_api_sai_com_1(servidor):
    r = cli(servidor, "episodio", "99999")
    assert r.returncode == 1
    assert "EPISODIO_NAO_EXISTE" in (r.stderr or b"").decode("utf-8", "replace")


def test_ajuste_proibido_sai_com_1(servidor):
    r = cli(servidor, "ajustar", "canal.feito_para_criancas=true")
    assert r.returncode == 1


def test_uso_errado_sai_com_4(servidor):
    assert cli(servidor, "comando-que-nao-existe").returncode == 4
    assert cli(servidor, "aprovar").returncode == 4


def test_banco_e_vetor_pelo_cli(servidor):
    r = cli(servidor, "banco", "-Tipo", "vetor", "-Personagem", "Léo", "-Json")
    assert r.returncode == 0
    itens = json.loads(texto(r))["itens"]
    assert itens and all(i["tipo"] == "vetor" and i["personagem"] == "Léo" for i in itens)
    r = cli(servidor, "vetor")
    assert r.returncode == 0 and "Movimentos:" in texto(r)


def test_fora_do_ar_sai_com_2():
    r = cli(f"http://127.0.0.1:{_porta_livre()}", "resumo")
    assert r.returncode == 2


def test_gerentes_pelo_cli(servidor, tmp_path):
    """O Grok trabalha como gerente pelo CLI: lê papéis e contexto, entrega relatório e propostas."""
    assert "Manual do Grok" in texto(cli(servidor, "manual"))
    r = cli(servidor, "papeis")
    assert r.returncode == 0 and "Gerente de Qualidade" in texto(r)
    assert cli(servidor, "contexto").returncode == 0
    rel = tmp_path / "relatorio.json"
    rel.write_text(json.dumps({"resumo": "Canal novo, sem vídeo público ainda.", "propostas": [
        {"tipo": "novo_pilar", "titulo": "Testar sátira de novela",
         "pilar": {"nome": "Sátira > Novelas", "descricao": "Exagere clichês.", "termos": ["novela exagerada"]}}]},
        ensure_ascii=False), "utf-8")
    r = cli(servidor, "relatorio", "estudio", "-Arquivo", str(rel))
    assert r.returncode == 0 and "Relatório" in texto(r), r.stderr.decode("utf-8", "replace")
    prop = tmp_path / "proposta.json"
    prop.write_text(json.dumps({"tipo": "acao", "titulo": "Fechar mais no rosto"}), "utf-8")
    assert cli(servidor, "propor", "qualidade", "-Arquivo", str(prop)).returncode == 0
    g = json.loads(texto(cli(servidor, "gerentes", "-Json")))
    pilar = next(p for p in g["pendentes"] if p["tipo"] == "novo_pilar")
    assert {p["autor"] for p in g["pendentes"]} == {"grok"}
    r = cli(servidor, "validar", str(pilar["id"]))
    assert r.returncode == 0 and "nota" in texto(r)
    acao = next(p for p in g["pendentes"] if p["tipo"] == "acao")
    assert cli(servidor, "validar", str(acao["id"])).returncode == 1     # só pilar novo
    assert cli(servidor, "relatorio", "estudio").returncode == 4         # sem -Arquivo


def test_leituras_novas_pelo_cli(servidor):
    for comando in ("analises", "moldes", "pedidos", "pilares"):
        r = cli(servidor, comando)
        assert r.returncode == 0, (comando, r.stderr.decode("utf-8", "replace"))
    assert "Escola" in texto(cli(servidor, "pilares"))
    assert "ainda não tem conferência" in texto(cli(servidor, "conferencia", "999"))


def test_cli_identifica_agente_e_tarefa(servidor):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ESTUDIO_")}
    env.update({"ESTUDIO_URL": servidor, "ESTUDIO_AGENTE": "grok", "ESTUDIO_TAREFA": "revisão das métricas",
                "LOCALAPPDATA": str(Path(env.get("TEMP", RAIZ)) / "estudio-cli-teste")})
    r = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(RAIZ / "estudio.ps1"),
                        "pilares", "-Modo", "local"], capture_output=True, timeout=90, env=env)
    assert r.returncode == 0
    import httpx
    a = httpx.get(f"{servidor}/api/integracao/atividade?horas=1", headers={"host": "127.0.0.1:8810"}).json()
    ult = next(x for x in a["ultimas"] if x["caminho"] == "/api/agente/pilares")
    assert ult["origem"] == "estudio.ps1" and ult["agente"] == "grok" and ult["tarefa"] == "revisão das métricas"


def test_trabalho_por_id_monta_a_url_certa(servidor):
    """`trabalho <id>` chega na rota com o id (antes "$A1?linhas" sumia com a
    variável e a URL virava /api/agente/trabalhos/=50: 400 ENTRADA_INVALIDA)."""
    r = cli(servidor, "trabalho", "99999")
    erro = (r.stderr or b"").decode("utf-8", "replace")
    assert r.returncode == 1
    assert "TRABALHO_NAO_EXISTE" in erro and "ENTRADA_INVALIDA" not in erro


def test_nenhum_ps1_cola_interrogacao_na_variavel():
    """No PowerShell "$var?x" lê a variável `var?` (que não existe); use "${var}?x"."""
    import re
    padrao = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*\?")
    achados = [f"{p.name}:{n}" for p in RAIZ.glob("*.ps1")
               for n, linha in enumerate(p.read_text("utf-8-sig").splitlines(), 1)
               if padrao.search(linha)]
    assert not achados, achados
