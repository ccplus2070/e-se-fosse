"""Kit de ângulos do personagem para o estilo 2,5D: 3/4, perfil, 3/4 de costas e costas.

Quando a câmera do 2,5D gira em volta de alguém, o recorte de frente "desmente" a volta. Com o kit,
o motor troca a arte pelo lado de onde a câmera olha (o outro lado é espelhado), como nos jogos em
que o personagem é um desenho dentro de um mundo 3D.

As vistas saem do ComfyUI do PC (grátis, na placa de vídeo), com a referência do personagem e o
mesmo traço; o fundo é tirado e cada vista fica com a mesma altura e a mesma linha do pé da arte de
frente. Arquivos: dados/personagens/<id>/angulo-<vista>.png. A de frente é a própria arte do elenco.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image

from .. import config

VISTAS = {
    "tres-quartos": "Three-quarter view: body and head turned about 45 degrees to the viewer's right; we see the "
                    "left side of the face and one ear, the far eye partly hidden.",
    "perfil": "Strict side profile view facing right: only one eye, one ear and the nose in profile are visible.",
    "tres-quartos-costas": "Three-quarter back view: turned away from the viewer about 135 degrees; we see the back "
                           "of the head, one ear and a sliver of the cheek, no eyes.",
    "costas": "Back view: we see the back of the head, hair and clothes; no face visible.",
}
BASE = ("The SAME cartoon character from the reference image: {desc}. Same flat colors, same thick black "
        "outlines, same proportions (big round head, small body). Full body, standing still, arms relaxed at "
        "the sides, calm neutral face. Plain pure white background, no shadow, no text, character centered and "
        "fully visible. ")


# vistas em que a boca aparece: o kit tem também a boca meio aberta (C) e aberta (D), desenhadas DE LADO
# a partir da própria vista, para o personagem continuar falando quando a câmera gira
COM_ROSTO = ("tres-quartos", "perfil")
BOCAS_LADO = {"C": "mouth half open, talking", "D": "mouth wide open, talking loudly"}


def arquivos_do_kit() -> list[str]:
    return [f"angulo-{v}" for v in VISTAS] + [f"angulo-{v}-{b}" for v in COM_ROSTO for b in BOCAS_LADO]


def pasta(nome: str) -> Path:
    from .produtor import apelido
    return config.PERSONAGENS / apelido(nome)


def tem_kit(nome: str) -> bool:
    return all((pasta(nome) / f"{a}.png").exists() for a in arquivos_do_kit())


def _caixa(img: Image.Image) -> tuple[int, int, int, int] | None:
    return img.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()


def _alinhar(img: Image.Image, frente: Image.Image) -> Image.Image:
    """Mesma altura e mesma linha do pé da arte de frente, centralizado numa tela 1024."""
    cf = _caixa(frente) or (0, 80, 1024, 978)
    alt, pe = cf[3] - cf[1], cf[3]
    c = _caixa(img)
    if not c:
        raise ValueError("vista sem personagem")
    img = img.crop(c)
    k = alt / img.height
    img = img.resize((max(1, round(img.width * k)), alt), Image.LANCZOS)
    tela = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    tela.paste(img, ((1024 - img.width) // 2, pe - alt), img)
    return tela


def _parece_personagem(img: Image.Image) -> bool:
    """Confere o básico: tem personagem (não saiu vazio) e não saiu um fundo inteiro."""
    c = _caixa(img)
    if not c:
        return False
    w, h = c[2] - c[0], c[3] - c[1]
    return h > 400 and w < 900


def gerar(personagem: dict[str, Any], vistas: list[str] | None = None, refazer: bool = False,
          tentativas: int = 2) -> dict[str, Any]:
    """Gera as vistas que faltam (ou todas, com refazer). Síncrono: chame numa thread."""
    from . import comfyui, imagem_ia
    nome = personagem["nome"]
    p = pasta(nome)
    frente_arq = p / "neutro-A.png"
    if not frente_arq.exists():
        raise FileNotFoundError(f"{nome} ainda não tem a arte de frente (neutro-A).")
    frente = Image.open(frente_arq).convert("RGBA")
    ref_arq = p / "referencia.png"
    referencia = Image.open(ref_arq if ref_arq.exists() else frente_arq).convert("RGB")
    desc = imagem_ia.limpar_prompt_arte(personagem.get("prompt_arte") or personagem.get("descricao", ""),
                                        [nome], proprio=nome) or "a cartoon character"
    feitas, falhas = [], []
    for vista in (vistas or list(VISTAS)):
        destino = p / f"angulo-{vista}.png"
        if destino.exists() and not refazer:
            continue
        ok = False
        for n in range(tentativas):
            try:
                img = comfyui.gerar(BASE.format(desc=desc) + VISTAS[vista], referencia=referencia,
                                    largura=1024, altura=1024, final=True, semente=1000 + n * 77 + len(vista))
                img = imagem_ia.tirar_fundo(img.convert("RGB"))
                if not _parece_personagem(img):
                    continue
                _alinhar(img, frente).save(destino)
                ok = True
                break
            except Exception as erro:              # ComfyUI fora: registra e segue para a próxima vista
                falhas.append(f"{vista}: {str(erro)[:120]}")
                break
        if ok:
            feitas.append(vista)
        elif not any(f.startswith(vista + ":") for f in falhas):
            falhas.append(f"{vista}: a imagem não passou na conferência")
    # bocas de lado: a mesma vista, com a boca meio aberta e aberta (olhos e boca no ângulo da vista)
    for vista in (v for v in (vistas or list(VISTAS)) if v in COM_ROSTO):
        base = p / f"angulo-{vista}.png"
        if not base.exists():
            continue
        for boca, txt in BOCAS_LADO.items():
            destino = p / f"angulo-{vista}-{boca}.png"
            if destino.exists() and not refazer:
                continue
            try:
                img = comfyui.gerar(BASE.format(desc=desc) + VISTAS[vista] + " Same pose and same angle as the "
                                    f"reference, eyes and mouth drawn in this angle, {txt}.",
                                    referencia=Image.open(base).convert("RGB"), largura=1024, altura=1024,
                                    final=True, semente=2000 + len(vista) + ord(boca))
                img = imagem_ia.tirar_fundo(img.convert("RGB"))
                if _parece_personagem(img):
                    _alinhar(img, frente).save(destino)
                    feitas.append(f"{vista}-{boca}")
                else:
                    falhas.append(f"{vista}-{boca}: a imagem não passou na conferência")
            except Exception as erro:
                falhas.append(f"{vista}-{boca}: {str(erro)[:120]}")
    return {"personagem": nome, "feitas": feitas, "falhas": falhas, "completo": tem_kit(nome)}
