import pytest
from PIL import Image, ImageDraw

from app import config
from app.servicos import comfyui, desenhista, gastos, imagem_ia


# ------------------------------------------------------------------ licença
@pytest.mark.parametrize("nome,comercial", [
    ("flux-2-klein-4b-fp8.safetensors", True),
    ("flux-2-klein-base-4b.safetensors", True),
    ("flux1-schnell-fp8.safetensors", True),
    ("flux-2-klein-9b-fp8.safetensors", False),
    ("flux-2-klein-base-9b-fp8.safetensors", False),
    ("flux2_dev_fp8mixed.safetensors", False),
    ("flux1-dev-fp8.safetensors", False),
    ("flux1-kontext-dev.safetensors", False),
    ("modelo-qualquer.safetensors", None),
])
def test_lista_de_licencas(nome, comercial):
    assert comfyui.licenca_do_modelo(nome)["comercial"] is comercial


def test_final_recusa_nao_comercial_com_erro_que_explica():
    with pytest.raises(comfyui.ErroLicenca, match="klein\\] 4B"):
        comfyui.conferir_licenca("flux-2-klein-9b-fp8.safetensors", final=True)
    assert "render final vai recusar" in comfyui.conferir_licenca(
        "flux-2-klein-9b-fp8.safetensors", final=False)


def test_extra_de_ajustes_libera(ajustes):
    ajustes(imagem={"modelos_comerciais_extra": {"meu-modelo": "MIT, conferido"}})
    assert comfyui.licenca_do_modelo("Meu_Modelo_v2.safetensors")["comercial"] is True


def _comfy_com(monkeypatch, unet):
    monkeypatch.setattr(comfyui, "no_ar", lambda: True)
    monkeypatch.setattr(comfyui, "_modelos_disponiveis", lambda: {
        "checkpoints": [], "unet": unet, "gguf": [],
        "clip": ["qwen_3_4b.safetensors"], "vae": ["flux2-vae.safetensors"],
        "nos": ["ReferenceLatent", "Flux2Scheduler", "EmptyFlux2LatentImage"]})


def test_com_4b_e_9b_instalados_o_final_usa_o_4b(monkeypatch):
    _comfy_com(monkeypatch, ["flux-2-klein-9b-fp8.safetensors", "flux-2-klein-4b-fp8.safetensors"])
    r = comfyui.caminho_disponivel(final=True)
    assert r["ok"] and r["modelo"] == "flux-2-klein-4b-fp8.safetensors"


def test_so_9b_instalado_bloqueia_o_final(monkeypatch):
    _comfy_com(monkeypatch, ["flux-2-klein-9b-fp8.safetensors"])
    assert not comfyui.caminho_disponivel(final=True)["ok"]
    assert comfyui.caminho_disponivel(final=False)["ok"]


def test_fluxo_klein_com_referencia_usa_reference_latent():
    caminho = {"modelo": "flux-2-klein-4b-fp8.safetensors", "texto": "qwen_3_4b.safetensors",
               "vae": "flux2-vae.safetensors"}
    f = comfyui._fluxo_klein(caminho, "a cat", "ref.png", 1024, 1024, 7)
    tipos = {n["class_type"] for n in f.values()}
    assert {"ReferenceLatent", "CFGGuider", "SamplerCustomAdvanced", "Flux2Scheduler"} <= tipos
    assert f["12"]["inputs"]["steps"] == 4 and f["10"]["inputs"]["cfg"] == 1.0
    assert f["2"]["inputs"]["type"] == "flux2"
    sem_ref = comfyui._fluxo_klein(caminho, "a cat", None, 1024, 1024, 7)
    assert "ReferenceLatent" not in {n["class_type"] for n in sem_ref.values()}


# ---------------------------------------------- ComfyUI primeiro, Gemini reserva
def test_comfyui_e_o_padrao_e_nao_gasta(monkeypatch):
    assert config.carregar()["imagem"]["provedor"] == "comfyui"
    monkeypatch.setattr(comfyui, "gerar", lambda *a, **k: Image.new("RGB", (1024, 1024), "red"))
    imagem_ia._gerar(["a red square"])
    assert gastos.total_do_dia() == 0 and imagem_ia.ultima_origem()["provedor"] == "comfyui"


def test_comfyui_falha_cai_no_gemini_que_conta_gasto(monkeypatch):
    def falha(*a, **k):
        raise comfyui.ErroComfy("ComfyUI fora do ar")
    monkeypatch.setattr(comfyui, "gerar", falha)

    def gemini_falso(partes, proporcao, modelo, tentativas, episodio_id, detalhe):
        gastos.registrar_gasto("gemini-imagem", "x", 0.04)
        return Image.new("RGBA", (1024, 1024))
    monkeypatch.setattr(imagem_ia, "_gerar_gemini", gemini_falso)
    imagem_ia._gerar(["x"])
    assert imagem_ia.ultima_origem()["provedor"] == "gemini"
    assert gastos.total_do_dia() == pytest.approx(0.04)


def test_erro_de_licenca_nao_paga_gemini(monkeypatch):
    def recusa(*a, **k):
        raise comfyui.ErroLicenca("licença não comercial")
    monkeypatch.setattr(comfyui, "gerar", recusa)
    monkeypatch.setattr(imagem_ia, "_gerar_gemini", lambda *a: pytest.fail("pagou o Gemini"))
    with pytest.raises(imagem_ia.ErroImagem, match="licença"):
        imagem_ia._gerar(["x"])


# ------------------------------------------------------------ autoconferência
def _personagem(base=0.95, cor="orange"):
    img = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(img)
    d.rectangle([380, int(1024 * base) - 600, 640, int(1024 * base)], fill=cor, outline="black", width=8)
    return img


def test_personagem_bem_desenhado_passa():
    pedido = desenhista.Pedido("personagem", "x", config.DADOS / "a.png")
    laudo = desenhista.conferir(_personagem(), pedido)
    assert laudo["aprovada"], laudo["problemas"]
    assert laudo["pendentes"]          # enredo e traço continuam para o Diretor de arte


def test_personagem_flutuando_reprova():
    pedido = desenhista.Pedido("personagem", "x", config.DADOS / "a.png")
    laudo = desenhista.conferir(_personagem(base=0.65), pedido)
    assert any(p["chave"] == "pes" for p in laudo["problemas"])


def test_cenario_com_parede_branca_reprova_e_cheio_passa():
    pedido = desenhista.Pedido("cenario", "x", config.DADOS / "c.png", proporcao="16:9")
    branco = Image.new("RGB", (1344, 768), "white")
    ImageDraw.Draw(branco).rectangle([0, 500, 1344, 768], fill="green")
    assert any(p["chave"] == "branco" for p in desenhista.conferir(branco, pedido)["problemas"])
    cheio = Image.new("RGB", (1344, 768), (120, 170, 230))
    ImageDraw.Draw(cheio).rectangle([0, 500, 1344, 768], fill="green")
    assert desenhista.conferir(cheio, pedido)["aprovada"]


def test_proporcao_errada_reprova():
    pedido = desenhista.Pedido("cenario", "x", config.DADOS / "c.png", proporcao="16:9")
    assert any(p["chave"] == "tamanho" for p in desenhista.conferir(
        Image.new("RGB", (1024, 1024), "blue"), pedido)["problemas"])


def test_gancho_visual_entra_no_laudo(ajustes, monkeypatch):
    import types, sys
    modulo = types.ModuleType("olho_teste")
    modulo.olhar = lambda img, pedido: ["placa em inglês"]
    monkeypatch.setitem(sys.modules, "olho_teste", modulo)
    ajustes(desenhista={"verificador_visual": "olho_teste:olhar"})
    pedido = desenhista.Pedido("personagem", "x", config.DADOS / "a.png")
    laudo = desenhista.conferir(_personagem(), pedido)
    assert not laudo["aprovada"] and laudo["pendentes"] == []


# -------------------------------------------------------------- redesenho
def test_redesenha_com_correcao_e_para_quando_passa():
    prompts = []

    def gerar(partes, **k):
        prompts.append(partes[-1])
        return _personagem(base=0.65) if len(prompts) == 1 else _personagem()
    pedido = desenhista.Pedido("personagem", "draw", config.DADOS / "p.png")
    r = desenhista.desenhar(pedido, tentativas=3, gerar=gerar)
    assert r["aprovada"] and len(r["tentativas"]) == 2
    assert "feet" in prompts[1] and (config.DADOS / "p.png").exists()


def test_limite_de_tentativas_guarda_a_melhor_reprovada():
    chamadas = []

    def gerar(partes, **k):
        chamadas.append(1)
        return _personagem(base=0.65)
    r = desenhista.desenhar(desenhista.Pedido("personagem", "d", config.DADOS / "p.png"),
                            tentativas=50, gerar=gerar)
    assert len(chamadas) == 6 and r["salva"] and r["aprovada"] is False


# --------------------------------------------------------------- planejamento
def test_uma_imagem_por_personagem_por_cena_e_sem_nomes():
    roteiro = {"cenas": [
        {"id": 1, "cenario": "sala-de-aula", "hora": "dia", "descricao_visual": "Léo e Mel",
         "personagens": [{"nome": "Léo"}, {"nome": "Mel"}],
         "falas": [{"personagem": "Léo", "texto": "a", "acao_visual": "pointing at Mel"},
                   {"personagem": "Léo", "texto": "b", "acao_visual": "eating a banana"},
                   {"personagem": "Mel", "texto": "c"}]}]}
    elenco = {"Léo": {"nome": "Léo", "prompt_arte": "Léo, a boy with red cap"},
              "Mel": {"nome": "Mel", "prompt_arte": "Mel, a girl with braids"}}
    pedidos = desenhista.planejar_episodio(roteiro, elenco, config.EPISODIOS / "ep")
    da_cena = [p for p in pedidos if p.contexto.get("cena") == 1 and p.tipo == "personagem"]
    assert len(da_cena) == 2                                  # Léo 1x, Mel 1x
    assert sum(1 for p in pedidos if p.tipo == "cenario") == 1
    assert len([p for p in pedidos if p.contexto.get("etapa") == "folha do elenco"]) == 2
    for p in pedidos:
        assert "Léo" not in p.prompt and "Mel" not in p.prompt
