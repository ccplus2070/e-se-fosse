"""PR 0: o que a junção das mitigações com a v3 precisa garantir."""
from __future__ import annotations

import json

from app import config
from app.servicos import comfyui, desenhista, gastos, imagem_ia


# --------------------------------------------------------------- config.migrar
def test_migrar_aplica_decisoes_com_backup(dados_temporarios):
    config.CONFIG_JSON.write_text(json.dumps({
        "voz": {"provedor": "voicestudio"},
        "imagem": {"provedor": "gemini", "dirigir_por_fala": True},
    }), "utf-8")
    r = config.migrar()
    assert r and r["para"] == config.CONFIG_VERSAO
    gravado = json.loads(config.CONFIG_JSON.read_text("utf-8"))
    assert gravado["voz"]["provedor"] == "edge"
    assert gravado["voz"]["cair_para_edge"] is True
    assert gravado["imagem"]["provedor"] == "comfyui"
    assert gravado["imagem"]["teto_usd_dia"] == 10.0
    assert "dirigir_por_fala" not in gravado["imagem"]
    assert (dados_temporarios / r["backup"]).exists()
    # segunda vez: nada a fazer
    assert config.migrar() is None


def test_migrar_respeita_teto_ja_escolhido(dados_temporarios):
    config.CONFIG_JSON.write_text(json.dumps({"imagem": {"teto_usd_dia": 3.0}}), "utf-8")
    config.migrar()
    assert json.loads(config.CONFIG_JSON.read_text("utf-8"))["imagem"]["teto_usd_dia"] == 3.0


def test_migrar_sem_arquivo_nao_faz_nada():
    assert config.migrar() is None


# --------------------------------------------------------------- gasto único
def test_contador_antigo_migra_uma_vez(dados_temporarios):
    (dados_temporarios / "gasto_imagens.json").write_text(json.dumps(
        {"2026-11-28": {"gemini-3-pro-image": 3}, "2026-11-29": {"gemini-3.1-flash-image": 2}}), "utf-8")
    g = imagem_ia.gasto_total()
    assert g["imagens"] == 5
    assert g["usd"] == round(3 * 0.134 + 2 * 0.039, 2)
    assert not (dados_temporarios / "gasto_imagens.json").exists()
    assert (dados_temporarios / "gasto_imagens.json.migrado").exists()
    assert imagem_ia.gasto_total()["imagens"] == 5          # não duplica


def test_gasto_total_conta_o_dia_e_o_teto(ajustes):
    ajustes(imagem={"teto_usd_dia": 2.5})
    gastos.registrar_gasto("gemini-imagem", "gemini-3-pro-image", 0.134)
    g = imagem_ia.gasto_total()
    assert g["hoje"] == 1 and g["teto_usd"] == 2.5 and "imagens" in g["detalhe"]


def test_limite_de_imagens_trava_antes_do_teto(ajustes):
    ajustes(imagem={"limite_diario_gemini": 1, "teto_usd_dia": 100})
    gastos.registrar_gasto("gemini-imagem", "gemini-3-pro-image", 0.134)
    try:
        imagem_ia._conferir_limite()
    except imagem_ia.ErroImagem as erro:
        assert "limite diário" in str(erro)
    else:
        raise AssertionError("deveria travar no limite de imagens")


# --------------------------------------------------------------- Desenhista + arte da v3
def test_desenhista_junta_arte_da_v3_com_a_acao_mais_forte():
    cena = {"arte": [{"personagem": "Léo", "desenho": "with three arms"}],
            "falas": [{"personagem": "Léo", "acao_visual": "pointing at the board"},
                      {"personagem": "Léo", "acao_visual": "falling backwards, arms flailing"}]}
    acao = desenhista._acao_da_cena(cena, "Léo", "neutro")
    assert acao.startswith("with three arms")
    assert "falling backwards" in acao and "pointing" not in acao


def test_desenhista_aceita_arte_em_dicionario_e_sem_arte():
    cena = {"arte": {"personagens": {"Mel": "holding a giant pencil"}}, "falas": []}
    assert desenhista._acao_da_cena(cena, "Mel", "neutro") == "holding a giant pencil"
    so_fala = {"falas": [{"personagem": "Mel", "acao_visual": "running fast"}]}
    assert desenhista._acao_da_cena(so_fala, "Mel", "neutro") == "running fast"


def test_fundo_ignora_arte_de_personagem_em_lista():
    cena = {"arte": [{"personagem": "Léo", "desenho": "with three arms"}],
            "cenario": "sala-de-aula", "hora": "dia"}
    assert "three arms" not in desenhista._fundo_da_cena(cena)


# --------------------------------------------------------------- dois fluxos FLUX
def _comfy_falso(monkeypatch, nos):
    monkeypatch.setattr(comfyui, "no_ar", lambda: True)
    monkeypatch.setattr(comfyui, "_modelos_disponiveis", lambda: {
        "checkpoints": [], "gguf": [], "unet": ["flux-2-klein-4b-fp8.safetensors"],
        "clip": ["qwen_3_4b.safetensors"], "vae": ["flux2-vae.safetensors"], "nos": nos})


def test_fluxo_v3_e_o_padrao(monkeypatch):
    _comfy_falso(monkeypatch, ["ReferenceLatent", "FluxGuidance", "Flux2Scheduler",
                               "EmptyFlux2LatentImage"])
    c = comfyui.caminho_disponivel(final=True)
    assert c["ok"] and c["modo"] == "flux2-klein" and c["fluxo"] == "v3"


def test_fluxo_oficial_por_ajuste(monkeypatch, ajustes):
    ajustes(imagem={"fluxo_klein": "oficial"})
    _comfy_falso(monkeypatch, ["ReferenceLatent", "FluxGuidance", "Flux2Scheduler",
                               "EmptyFlux2LatentImage"])
    assert comfyui.caminho_disponivel(final=True)["fluxo"] == "oficial"


def test_comfyui_antigo_sem_nos_novos_usa_o_fluxo_v3(monkeypatch):
    _comfy_falso(monkeypatch, ["ReferenceLatent", "FluxGuidance"])
    c = comfyui.caminho_disponivel(final=True)
    assert c["ok"] and c["fluxo"] == "v3" and c["tem_oficial"] is False


def test_trava_de_licenca_vale_para_o_fluxo_v3(monkeypatch):
    monkeypatch.setattr(comfyui, "no_ar", lambda: True)
    monkeypatch.setattr(comfyui, "_modelos_disponiveis", lambda: {
        "checkpoints": [], "gguf": [], "unet": ["flux-2-klein-9b.safetensors"],
        "clip": ["qwen_3_4b.safetensors"], "vae": ["flux2-vae.safetensors"],
        "nos": ["ReferenceLatent", "FluxGuidance"]})
    c = comfyui.caminho_disponivel(final=True)
    assert not c["ok"] and c.get("licenca") is False
    assert comfyui.caminho_disponivel(final=False)["ok"]    # rascunho só avisa
