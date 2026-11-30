"""Peças vetoriais específicas de uma ação, sobre o esqueleto do elenco."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from threading import Lock

import numpy as np
from PIL import Image

from ... import banco, config
from .. import encenacao, imagem_ia
from . import arte, movimentos

# O braço é desenhado para baixo no arquivo. O esqueleto faz o giro no ombro.
POSES = {
    "apontar": (
        (0.24, "index finger beginning to extend, remaining fingers loosely curled"),
        (0.34, "index finger fully extended along the arm, other fingers curled"),
        (0.78, "index finger beginning to extend, remaining fingers loosely curled"),
    ),
    "acenar": (
        (0.16, "open hand with fingers relaxed and thumb slightly apart"),
        (0.24, "open palm facing the viewer, five fingers naturally spread"),
        (0.83, "open hand with fingers relaxed and thumb slightly apart"),
    ),
}
_geracao = Lock()


@lru_cache(maxsize=128)
def _carregar(caminho: Path, slug: str, movimento: str) -> dict | None:
    if not caminho.is_file():
        return None
    with banco.conectar() as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name = 'movimento_arte'").fetchone():
            return None
        linha = con.execute(
            "SELECT definicao_json FROM movimento_arte WHERE personagem = ? AND movimento = ?",
            (slug, movimento),
        ).fetchone()
    return json.loads(linha["definicao_json"]) if linha else None


def carregar(slug: str, movimento: str) -> dict | None:
    if movimento in POSES:
        return _carregar(config.BANCO, slug, movimento)
    return None


def para_render(slug: str, movimento: str) -> dict | None:
    """A geração produz candidatos. Só uma variante aprovada substitui a manga original."""
    dados = carregar(slug, movimento)
    return dados if dados and dados.get("aprovada") is True else None


def listar() -> list[dict]:
    with banco.conectar() as con:
        linhas = con.execute("SELECT personagem, movimento FROM movimento_arte ORDER BY personagem, movimento")
        return [
            {"personagem": linha["personagem"], "movimento": linha["movimento"]}
            for linha in linhas
        ]


def _vetorizar_braco(imagem: Image.Image) -> dict:
    im = np.array(imagem.convert("RGBA"))
    rotulos, _ = arte.rotular(im[..., 3] >= 100)
    areas = np.bincount(rotulos.ravel())[1:]
    if not areas.size:
        raise ValueError("imagem sem braço")
    mascara = rotulos == (1 + int(areas.argmax()))
    ys, xs = np.nonzero(mascara)
    altura = int(np.ptp(ys)) + 1
    largura = int(np.ptp(xs)) + 1
    if (altura < 48 or not 0.10 <= largura / altura <= 0.70
            or mascara.sum() < 0.92 * areas.sum()
            or ys.min() == 0 or ys.max() == im.shape[0] - 1
            or xs.min() == 0 or xs.max() == im.shape[1] - 1):
        raise ValueError("o desenho precisa ter um braço isolado, vertical e inteiro")
    peca = arte.vetorizar(im, mascara)
    if not peca["caminhos"]:
        raise ValueError("nenhum traçado encontrado no braço")
    # A faixa superior pertence à manga. Sua largura mantém a proporção no ombro.
    ombro = xs[ys <= ys.min() + 0.12 * altura]
    peca["ombro"] = [float(np.median(ombro)) - peca["x"], float(ys.min() + 0.12 * altura) - peca["y"]]
    return {campo: peca[campo] for campo in ("svg", "w", "h", "ombro")}


def _gerar(slug: str, movimento: str, episodio_id: int | None) -> bool:
    with _geracao:
        if carregar(slug, movimento):
            return False
        pasta = config.PERSONAGENS / slug
        original = next(iter(sorted(pasta.glob("neutro-*.png"))), None)
        if original is None:
            raise ValueError("falta a referência neutra do personagem")
        with Image.open(original) as imagem:
            base = imagem.convert("RGBA")
        pecas = {}
        quadros = []
        for tempo, descricao in POSES[movimento]:
            if descricao not in pecas:
                prompt = (
                    "Use this character as reference for exact skin, sleeve colors and line art. "
                    "Draw ONLY the arm from the viewer's right, detached at the shoulder, including the sleeve "
                    "if present. Straight vertical arm, shoulder at the top, wrist and fingers at the bottom. "
                    f"Hand pose: {descricao}. Single connected part, flat colors, plain white background, "
                    "generous margins on all sides. No head, torso, other limb, objects, writing or shadow."
                )
                imagem = imagem_ia._gerar([base, prompt], modelo=imagem_ia.MODELO_KIT,
                                          episodio_id=episodio_id, detalhe=f"{slug}: {movimento}")
                fornecedor = imagem_ia.ultima_origem()
                pecas[descricao] = {**_vetorizar_braco(imagem_ia.tirar_fundo(imagem)),
                                    "provedor": fornecedor.get("provedor")}
            quadros.append({"t": tempo, "peca": pecas[descricao]})
        definicao = {"versao": 1, "quadros": quadros, "fim": 0.86, "aprovada": False}
        with banco.conectar() as con:
            inseriu = con.execute(
                "INSERT OR IGNORE INTO movimento_arte (personagem, movimento, definicao_json) VALUES (?, ?, ?)",
                (slug, movimento, json.dumps(definicao, ensure_ascii=False)),
            ).rowcount
        _carregar.cache_clear()
        return bool(inseriu)


def preparar(roteiro: dict, vetoriais: set[str], episodio_id: int | None) -> dict:
    from ..produtor import apelido
    from . import boneco_arte

    pedidos = set()
    for cena in roteiro["cenas"]:
        acoes, _ = encenacao.preparar(cena)
        pedidos.update((apelido(a["personagem"]), a["movimento"]) for a in acoes
                       if a["personagem"] in vetoriais and a["movimento"] in POSES and not a["objeto"])
    resultado = {"novos": [], "erros": []}
    for slug, movimento in sorted(pedidos):
        if boneco_arte.carregar(slug) is None:
            continue
        try:
            if _gerar(slug, movimento, episodio_id):
                resultado["novos"].append(f"{slug}: {movimento}")
        except (RuntimeError, ValueError, OSError) as erro:
            resultado["erros"].append(f"{slug}: {movimento} ({erro})")
    return resultado


def peca_no_tempo(definicao: dict | None, movimento: str, segundos: float) -> dict | None:
    if not definicao:
        return None
    fracao = segundos / movimentos.MOVIMENTOS[movimento]["duracao"]
    if fracao >= definicao["fim"]:
        return None
    return next((q["peca"] for q in reversed(definicao["quadros"]) if fracao >= q["t"]), None)
