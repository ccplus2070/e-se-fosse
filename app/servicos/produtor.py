"""Produz o episódio inteiro a partir do roteiro, sem intervenção.

roteiro.json -> vozes -> cenas -> áudio -> short.mp4 + longo.mp4 + capas
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import tempfile
import unicodedata
import wave
from pathlib import Path
from typing import Any, Iterator

import numpy as np
from PIL import Image, ImageDraw

from .. import config
from . import (arte, camera, ceu, conferencia_fala, diretor, elenco_audio, encenacao,
               imagem_ia, melhorias, mola, montagem, som_sintetico, trava, vida, voz)
from .montagem import LONGO, RASCUNHO_LONGO, RASCUNHO_SHORT, SHORT, Formato

CORES_LEGENDA = [(255, 255, 255), (255, 212, 59), (142, 230, 255), (255, 154, 200),
                 (167, 243, 143), (255, 182, 120)]


def apelido(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else "-" for c in t.lower()).strip("-") or "x"


# --------------------------------------------------------------------------- #
# Arte do elenco
# --------------------------------------------------------------------------- #

APARENCIA = {
    # cada personagem precisa ser reconhecível de longe: cor, penteado e porte diferentes
    "Léo": dict(pele="clara", camisa=(255, 216, 74, 255), calca=(86, 119, 184, 255),
                cabelo=(63, 127, 224, 255), bone=True, porte=0.95),
    "Mel": dict(pele="clara", camisa=(91, 200, 91, 255), calca=(126, 100, 190, 255),
                cabelo=(230, 126, 34, 255), bone=False, penteado="maria-chiquinha",
                oculos=True, porte=0.88),
    "Dona Sônia": dict(pele="media", camisa=(155, 123, 224, 255), calca=(60, 60, 70, 255),
                       cabelo=(90, 62, 44, 255), bone=False, penteado="coque",
                       oculos=True, porte=1.12),
    "Tucano": dict(pele="media", camisa=(107, 112, 132, 255), calca=(54, 58, 72, 255),
                   cabelo=(40, 40, 46, 255), bone=False, penteado="espetado", porte=1.05),
    "Seu Jorge": dict(pele="clara", camisa=(229, 83, 75, 255), calca=(110, 110, 120, 255),
                      cabelo=(205, 205, 210, 255), bone=False, penteado="grisalho",
                      bigode=True, porte=1.08),
    "Diretor Paulo": dict(pele="escura", camisa=(40, 70, 120, 255), calca=(44, 44, 54, 255),
                          cabelo=(30, 30, 34, 255), bone=False, penteado="careca",
                          barba=True, porte=1.18),
}
ANIMAIS = {"Bolinha": dict(cor=(232, 201, 143, 255), escura=(185, 130, 76, 255))}

# Altura relativa de cada personagem. Sem isso o cachorro ficava do tamanho
# do menino e a professora do tamanho do aluno.
PORTE = {
    "Bolinha": 0.62,          # cachorro: baixo
    "Mel": 0.88,
    "Léo": 0.95,
    "Tucano": 1.05,
    "Seu Jorge": 1.06,
    "Dona Sônia": 1.10,
    "Diretor Paulo": 1.16,
}


# A IA desenha o elenco; o desenho por código fica como reserva quando falta imagem.
EQUIVALENTE_EMOCAO = {
    "susto": "panico", "irritado": "bravo", "triste": "neutro",
    "surpresa": "surpresa", "empolgado": "feliz",
}
_aviso_reserva: set[str] = set()


def arte_personagem(nome: str, emocao: str, boca: str = "C") -> Image.Image:
    pasta = config.PERSONAGENS / apelido(nome)
    pasta.mkdir(parents=True, exist_ok=True)

    # 1) imagem da IA exatamente como pedida
    for emo in (emocao, EQUIVALENTE_EMOCAO.get(emocao, emocao), "neutro"):
        for b in (boca, "C", "A", "D"):
            alvo = pasta / f"{emo}-{b}.png"
            if alvo.exists():
                return Image.open(alvo).convert("RGBA")
    # 2) folha de referência, se o kit ainda não tem essa pose
    ref = pasta / "referencia.png"
    if ref.exists():
        from .imagem_ia import tirar_fundo
        limpa = pasta / "referencia-limpa.png"
        if not limpa.exists():
            tirar_fundo(Image.open(ref)).save(limpa)
        return Image.open(limpa).convert("RGBA")

    # 3) reserva: o estúdio desenha
    if nome not in _aviso_reserva:
        print(f"    (sem arte de IA para {nome}: usando o desenho de reserva)")
        _aviso_reserva.add(nome)
    alvo = pasta / f"desenho-{emocao}-{boca}.png"
    if not alvo.exists():
        if nome in ANIMAIS:
            arte.desenhar_cachorro(alvo, **ANIMAIS[nome], lingua=emocao != "triste")
        else:
            arte.desenhar_humano(alvo, emocao=emocao, boca=boca,
                                 **APARENCIA.get(nome, APARENCIA["Léo"]))
    return Image.open(alvo).convert("RGBA")


def recorte_rosto(img: Image.Image, margem: float = 0.10) -> Image.Image:
    """Corta só a cabeça e os ombros: é isso que enche a tela no quadro 0."""
    caixa = img.getbbox() or (0, 0, img.width, img.height)
    x0, y0, x1, y1 = caixa
    alt = y1 - y0
    fim = y0 + int(alt * 0.48)          # cabeça + ombros
    folga = int((x1 - x0) * margem)
    return img.crop((max(0, x0 - folga), max(0, y0 - folga),
                     min(img.width, x1 + folga), min(img.height, fim)))


# cache simples, para não reabrir o PNG a cada quadro
_cache_seq: dict[tuple[str, str], list[Image.Image]] = {}


def arte_sequencia(nome: str, seq: str, t: float, fps_seq: float = 3.5, *,
                   repetir: bool = True) -> Image.Image | None:
    """Toca a sequência em vaivém (1-2-3-2), que é o que dá movimento de verdade."""
    chave = (nome, seq)
    if chave not in _cache_seq:
        from .banco_imagens import quadros_das_sequencias
        arquivos = quadros_das_sequencias(nome).get(seq, [])
        _cache_seq[chave] = [Image.open(a).convert("RGBA") for a in arquivos]
    quadros = _cache_seq[chave]
    if len(quadros) < 2:
        return None
    if not repetir:
        return quadros[min(len(quadros) - 1, int(max(0, t) * fps_seq))]
    ordem = list(range(len(quadros))) + list(range(len(quadros) - 2, 0, -1))
    return quadros[ordem[int(t * fps_seq) % len(ordem)]]


_cache_momento: dict[tuple[str, str], Image.Image | None] = {}


def chave_momento(chave: str, episodio_id: int | None = None) -> str:
    """Nome do desenho de ação, com o id do episódio no começo.

    Sem o id, o episódio 2 reaproveitava a imagem da cena 1 do episódio 1, que
    é outra fala. Quem produz sem episódio (CLI dos roteiros) fica sem prefixo.
    """
    return f"e{episodio_id}-{chave}" if episodio_id else chave


def arte_momento(nome: str, cena: dict[str, Any], linha: int | None = None,
                 episodio_id: int | None = None) -> Image.Image | None:
    """Desenho do personagem fazendo o que a cena (ou a fala) descreve.

    linha=None usa o desenho da cena; linha=<índice> usa o desenho daquela
    fala ("comendo banana"), que o diretor preparou.
    """
    chave = f"{cena.get('id', 0):02d}"
    if linha is not None:
        chave = f"{chave}-f{linha}"
    chave = chave_momento(chave, episodio_id)
    cache = (nome, chave)
    if cache in _cache_momento:
        return _cache_momento[cache]
    alvo = config.PERSONAGENS / apelido(nome) / f"momento-{chave}.png"
    img = Image.open(alvo).convert("RGBA") if alvo.exists() else None
    _cache_momento[cache] = img
    return img


def desenho_por_fala_ligado() -> bool:
    """Só volta ao desenho por fala se você ligou a chave NOVA de propósito.

    A chave antiga `dirigir_por_fala` é ignorada: ela ficou gravada como true
    no config.json de quem salvou os Ajustes e quebraria a regra 18 calada.
    """
    return bool(config.carregar()["imagem"].get("voltar_desenho_por_fala", False))


_cache_desenho: dict[tuple[str, str], Image.Image | None] = {}


def desenho_da_cena(nome: str, cena: dict[str, Any], pasta: Path | None) -> Image.Image | None:
    """O desenho do Desenhista para este personagem nesta cena (regra 18).

    Fica em <episódio>/desenhos/cena-XX-<personagem>.png e vale a cena INTEIRA:
    3 falas do mesmo personagem usam a mesma imagem; o movimento vem da
    animação (balanço, giro, câmera), não de outro desenho.
    """
    if pasta is None:
        return None
    alvo = pasta / "desenhos" / f"cena-{int(cena.get('id', 0)):02d}-{apelido(nome)}.png"
    chave = (str(alvo), "")
    if chave not in _cache_desenho:
        _cache_desenho[chave] = Image.open(alvo).convert("RGBA") if alvo.exists() else None
    return _cache_desenho[chave]


def fundo_da_cena(cena: dict[str, Any], pasta: Path | None, f: Formato) -> Image.Image:
    """Fundo desenhado pelo Desenhista para a cena; sem ele, o cenário genérico.

    O Desenhista entrega 16:9; aqui ele é recortado para cobrir o quadro do
    formato (o Short corta as laterais), e a câmera anda por cima como antes.
    """
    if pasta is not None:
        alvo = pasta / "desenhos" / f"cena-{int(cena.get('id', 0)):02d}-fundo.png"
        if alvo.exists():
            return _cobrir(Image.open(alvo).convert("RGBA"), f.largura, f.altura)
    return arte_cenario(cena.get("cenario", "rua"), cena.get("hora", "dia"), f)


_JANELAS_BOCA_POR_SEGUNDO = 50


def _energia_da_fala(arquivo: Path) -> np.ndarray:
    """Energia a cada 20 ms, normalizada pelo volume da própria fala."""
    voz = montagem._ler_wav(arquivo)
    amostras = montagem.TAXA // _JANELAS_BOCA_POR_SEGUNDO
    if not voz.size:
        return np.zeros(1)
    blocos = np.pad(voz, (0, -voz.size % amostras)).reshape(-1, amostras)
    energia = np.sqrt(np.mean(blocos ** 2, axis=1))
    referencia = max(float(np.percentile(energia, 90)), 0.025)
    return np.clip(energia / referencia, 0, 1)


def _nivel_da_fala(fala: dict, t: float, cache: dict[Path, np.ndarray | None]) -> float | None:
    arquivo = fala.get("arquivo")
    if not arquivo:
        return None
    arquivo = Path(arquivo)
    if arquivo not in cache:
        try:
            cache[arquivo] = _energia_da_fala(arquivo)
        except (OSError, EOFError, ValueError, wave.Error):
            cache[arquivo] = None
    niveis = cache[arquivo]
    if niveis is None:
        return None
    indice = int(max(0.0, t - fala["inicio"]) * _JANELAS_BOCA_POR_SEGUNDO)
    return float(niveis[indice]) if indice < len(niveis) else 0.0


_cache_alinhamento: dict[Path, tuple | None] = {}


def _cues_da_fala(bloco: dict) -> tuple | None:
    """Alinhamento do Rhubarb ao lado do áudio da fala (opcional e cacheado).

    O Rhubarb é uma etapa à parte: quando o .json existe, a boca segue o som em
    vez do texto; quando não existe, nada muda. Por quadro o custo é só a busca
    no dicionário.
    """
    if bloco.get("cues"):
        return bloco["cues"]
    arquivo = bloco.get("arquivo")
    if not arquivo:
        return None
    caminho = Path(arquivo).with_suffix(".json")
    if caminho not in _cache_alinhamento:
        from .vetor import fala as fonemas
        _cache_alinhamento[caminho] = fonemas.alinhamento(caminho)
    return _cache_alinhamento[caminho]


def _funcao_boca():
    alvo = str(config.carregar()["imagem"].get("camada_boca") or "").strip()
    if not alvo or ":" not in alvo:
        return None
    import importlib
    modulo, nome = alvo.split(":", 1)
    try:
        return getattr(importlib.import_module(modulo), nome)
    except (ImportError, AttributeError) as erro:
        raise RuntimeError(f"imagem.camada_boca = '{alvo}' não carregou ({erro}). "
                           "Corrija em Ajustes › imagem ou deixe vazio.") from None


def com_boca(imagem: Image.Image, nome: str, fala: dict[str, Any] | None, t: float,
             desenhar_boca=None) -> Image.Image:
    """Gancho da boca (Rhubarb, depois). Hoje, sem gancho, devolve o mesmo desenho.

    A boca é uma CAMADA por cima do desenho da cena. Se o gancho devolver
    outro tamanho (ou seja, outro desenho), o resultado é descartado: trocar
    o desenho inteiro para mexer a boca é exatamente o que a regra 18 proíbe.
    """
    if desenhar_boca is None or fala is None:
        return imagem
    try:
        nova = desenhar_boca(imagem, nome=nome, fala=fala, t=t)
    except Exception as erro:            # boca nunca derruba um render
        print(f"    (camada da boca falhou para {nome}: {erro}; segue sem boca)")
        return imagem
    if not isinstance(nova, Image.Image) or nova.size != imagem.size:
        return imagem
    return nova


_cache_travessia: dict[str, Image.Image | None] = {}


def arte_travessia(tipo: str) -> Image.Image | None:
    """Objeto que cruza a tela. Usa um desenho pronto, se existir."""
    if tipo in _cache_travessia:
        return _cache_travessia[tipo]
    alvo = config.CENARIOS / f"objeto-{tipo}.png"
    img = Image.open(alvo).convert("RGBA") if alvo.exists() else None
    if img is None and tipo == "bando":
        # o bando é o mascote repetido: não precisa de desenho novo
        base = arte_personagem("Bolinha", "feliz")
        larg = int(base.width * 2.2)
        img = Image.new("RGBA", (larg, base.height), (0, 0, 0, 0))
        for k, x in enumerate((0, int(base.width * 0.55), int(base.width * 1.1))):
            peca = base.resize((int(base.width * (0.9 - k * 0.08)),
                                int(base.height * (0.9 - k * 0.08))), Image.LANCZOS)
            img.alpha_composite(peca, (x, img.height - peca.height))
    _cache_travessia[tipo] = img
    return img


def arte_cenario(tipo: str, hora: str, f: Formato) -> Image.Image:
    sufixo = "v" if f.vertical else "h"
    # 1) cenário da IA, na orientação certa
    for t, h in ((tipo, hora), (tipo, "dia"), ("rua", hora), ("rua", "dia")):
        ia = config.CENARIOS / f"{t}-{h}-{sufixo}.png"
        if ia.exists():
            img = Image.open(ia).convert("RGBA")
            if img.size != (f.largura, f.altura):
                img = _cobrir(img, f.largura, f.altura)
            return img
    # 2) reserva: o estúdio desenha
    alvo = config.CENARIOS / f"desenho-{apelido(tipo)}-{hora}-{f.largura}x{f.altura}.png"
    if not alvo.exists():
        arte.desenhar_cenario(alvo, tipo=tipo, hora=hora, largura=f.largura, altura=f.altura)
    return Image.open(alvo).convert("RGBA")


def _cobrir(img: Image.Image, larg: int, alt: int) -> Image.Image:
    """Redimensiona cobrindo o quadro inteiro, cortando o excesso."""
    escala = max(larg / img.width, alt / img.height)
    nova = img.resize((max(1, int(img.width * escala)), max(1, int(img.height * escala))),
                      Image.LANCZOS)
    x = (nova.width - larg) // 2
    y = (nova.height - alt) // 2
    return nova.crop((x, y, x + larg, y + alt))


# --------------------------------------------------------------------------- #
# Vozes
# --------------------------------------------------------------------------- #

def _origem_voz(wav: Path) -> dict[str, Any] | None:
    """De onde veio um áudio já gravado (provedor, motor, se é comercial)."""
    alvo = wav.with_suffix(".origem.json")
    if not alvo.exists():
        return None
    try:
        return json.loads(alvo.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _pode_reaproveitar(wav: Path, escolha: dict[str, Any], rascunho: bool,
                      assinatura: str | None = None) -> bool:
    """Reaproveita a mesma fala e voz. O render final também confere a licença."""
    if not wav.exists():
        return False
    origem = _origem_voz(wav)
    if assinatura is not None and (origem or {}).get("assinatura") != assinatura:
        return False
    if rascunho:
        return True
    return bool(origem and origem.get("comercial")
                and origem.get("provedor") == escolha["provedor"])


async def gerar_vozes(roteiro: dict, personagens: dict[str, dict], pasta: Path,
                      rascunho: bool = False) -> list[dict]:
    """Gera um arquivo por fala e devolve a lista com duração."""
    pasta.mkdir(parents=True, exist_ok=True)
    # A voz do episódio é decidida uma vez só (e o motor é conferido aqui).
    escolha = await voz.provedor_do_episodio(rascunho)
    if escolha.get("aviso"):
        print(f"    voz: {escolha['aviso']}")
    try:
        return await _gerar_vozes_com(roteiro, personagens, pasta, escolha, rascunho)
    except voz.ErroVoz as erro:
        # Caiu no meio (o VoiceStudio reinicia em laço): refaz o episódio
        # INTEIRO no Edge, em vez de misturar duas vozes no mesmo personagem.
        if escolha["provedor"] == "edge" or not config.carregar()["voz"].get("cair_para_edge", True):
            raise
        print(f"    voz {escolha['provedor']} caiu no meio ({str(erro)[:70]}); "
              "refazendo todas as falas no Edge")
        escolha = {"provedor": "edge", "comercial": True, "motor": "edge-tts",
                   "aviso": f"{escolha['provedor']} caiu no meio da produção"}
        return await _gerar_vozes_com(roteiro, personagens, pasta, escolha, rascunho,
                                      refazer=True)


def _texto_do_cta(roteiro: dict) -> str:
    """A última fala do vídeo.

    Sketch: o pedido de comentário, emendando no primeiro quadro. O gancho do
    próximo não entra: ele vive na descrição e no título do vídeo seguinte.

    Novelinha: a última fala é a PERGUNTA do próximo episódio (o gancho). É ela
    que faz voltar amanhã; o pedido de comentário vai para a descrição e para o
    comentário fixado, para não gastar os últimos segundos em dois pedidos.
    """
    if str(roteiro.get("formato") or "") == "novelinha":
        gancho = " ".join(str(roteiro.get("gancho") or "").split())
        if gancho:
            return gancho
    # o molde do episódio decide o fecho (variação: nem todo vídeo termina igual)
    final = (roteiro.get("molde") or {}).get("final") if isinstance(roteiro.get("molde"), dict) else None
    if final == "corte_seco":
        return ""                                   # acaba na piada, sem narrador
    if final == "pergunta":
        return str(roteiro.get("pergunta") or roteiro.get("comentario") or "").strip()
    return str(roteiro.get("comentario") or roteiro.get("pergunta") or "").strip()


async def _gerar_vozes_com(roteiro: dict, personagens: dict[str, dict], pasta: Path,
                           escolha: dict[str, Any], rascunho: bool,
                           refazer: bool = False) -> list[dict]:
    falas: list[dict] = []
    indice = 0
    laudo: list[dict] = []
    # Uma voz por personagem, decidida uma vez para o episódio inteiro: sem isto o
    # elenco inteiro saía nas três vozes pt-BR do Edge, com o mesmo timbre.
    elenco_voz = dict(personagens)
    if _texto_do_cta(roteiro) and "Narrador" not in elenco_voz:
        elenco_voz["Narrador"] = {"nome": "Narrador", "papel": "narrador"}
    vozes = voz.vozes_do_elenco(elenco_voz)
    tons = voz.tons_do_elenco(vozes)

    async def gerar(nome: str, original: str, emocao: str, cena_id: int,
                    movimento: str = "fala", final: bool = False, tom_voz: str | None = None,
                    fala_roteiro: dict | None = None) -> dict:
        """Uma fala: perfil, cache pela assinatura e o wav que a montagem usa."""
        nonlocal indice
        perfil = elenco_audio.escolher_perfil(personagens.get(nome, {"nome": nome}))
        # a emoção da fala mexe no tom e na velocidade: é o que dá cara de desenho
        perfil = elenco_audio.ajustar_por_emocao(perfil, emocao)
        if escolha.get("provedor") == "edge" and vozes.get(nome):
            perfil.voz_edge = vozes[nome]      # a voz fixa do elenco, não a do sexo
            perfil.altura = round(perfil.altura + tons.get(nome, 0.0), 2)   # timbre próprio na voz dividida
        texto = original
        if perfil.especie != "humano":
            texto = elenco_audio.fala_de_animal(texto, perfil.especie)["texto"]
        mp3 = pasta / f"{indice:02d}-{apelido(nome)}.mp3"
        wav = mp3.with_suffix(".wav")
        tom = elenco_audio.tom_da_fala(tom_voz)
        entonacao = voz.entonacao_da_fala(fala_roteiro, emocao)
        parametros = [texto, perfil.como_dict(), escolha["provedor"], escolha.get("motor")]
        if escolha["provedor"] == "chatterbox":
            parametros.append({"entonacao": entonacao})
        if tom != "normal":
            parametros.append({"tom_voz": tom})
        assinatura = hashlib.sha256(json.dumps(
            parametros,
            sort_keys=True, ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        reutilizar = not refazer and _pode_reaproveitar(wav, escolha, rascunho, assinatura)
        if reutilizar:
            try:
                reutilizar = _energia_da_fala(wav).max() >= 0.08
            except (OSError, ValueError, EOFError, wave.Error):
                reutilizar = False
        if reutilizar:
            # wav guardado não é desculpa para manter fala cortada: mede a duração
            # de novo (sem transcrever) e refaz quando o fim foi comido.
            try:
                guardada = conferencia_fala.conferir_duracao(
                    texto, montagem.duracao_wav(wav), perfil.velocidade)
            except (OSError, ValueError, EOFError, wave.Error):
                guardada = {"cortada": False}
            if guardada["cortada"] and escolha.get("provedor") == "edge":
                reutilizar = False
        if not reutilizar:
            # O reconhecedor confere a voz limpa. O efeito de roteiro entra depois.
            with tempfile.TemporaryDirectory(dir=wav.parent) as tmp:
                base = Path(tmp) / wav.name
                chatter = escolha.get("provedor") == "chatterbox"
                for tentativa in range(3 if chatter else 2):
                    # no Chatterbox, a fala que embolou volta com um pouco menos de exagero
                    ent = {**entonacao, "ajuste": -0.2 * tentativa} if chatter else None
                    usado = await voz.falar(texto, perfil, mp3, provedor=escolha["provedor"],
                                            cair_para_edge=False, entonacao=ent)
                    montagem.mp3_para_wav(mp3, base)
                    if _energia_da_fala(base).max() < 0.08:
                        raise voz.ErroVoz(f"A fala {indice + 1} de {nome} veio sem áudio audível.")
                    conf = await trava.em_thread(conferencia_fala.conferir, base, texto, perfil.velocidade)
                    if tentativa:
                        conf["nova_tentativa"] = True
                    if chatter:
                        if conf.get("ok", True) and not conf.get("cortada"):
                            break
                    elif not conf.get("cortada") or escolha.get("provedor") != "edge":
                        break
                if tom != "normal":
                    await trava.em_thread(montagem.alterar_tom_wav, base, base, elenco_audio.TOM_DE_FALA[tom])
                    if _energia_da_fala(base).max() < 0.08:
                        raise voz.ErroVoz(f"O efeito de voz deixou a fala {indice + 1} de {nome} inaudível.")
                base.replace(wav)
            wav.with_suffix(".origem.json").write_text(json.dumps({
                "provedor": usado.get("provedor", escolha["provedor"]),
                "motor": escolha.get("motor", ""),
                "comercial": bool(escolha.get("comercial")),
                "rascunho": rascunho, "assinatura": assinatura, "tom_voz": tom,
            }, ensure_ascii=False), "utf-8")
            if not conf.get("ok", True):
                print(f"    fala {indice + 1} ({nome}) está incompleta: "
                      f"{conf.get('duracao_s')}s para {conf.get('esperado_s')}s"
                      + (f", faltou: {' '.join(conf['faltou'])}" if conf.get("faltou") else ""))
        else:
            conf = {"ok": True, "reaproveitada": True}
        laudo.append({"indice": indice, "personagem": nome, "texto": original, **conf})
        indice += 1
        return {
            "cena": cena_id, "personagem": nome, "texto": original,
            "arquivo": wav, "duracao": montagem.duracao_wav(wav),
            "emocao": emocao, "tom_voz": tom, "provedor": escolha["provedor"],
            # o diretor decidiu o corpo desta fala; a linha do tempo leva
            "movimento": movimento, "final": final,
        }

    for cena in roteiro["cenas"]:
        for fala in cena.get("falas", []):
            falas.append(await gerar(fala["personagem"], fala["texto"],
                                     fala.get("emocao", "neutro"), cena["id"],
                                     fala.get("movimento", "fala"), tom_voz=fala.get("tom_voz"),
                                     fala_roteiro=fala))
    # O pedido de comentário é uma fala de verdade: é a última coisa que se ouve.
    cta = _texto_do_cta(roteiro)
    if cta:
        falas.append(await gerar("Narrador", cta, "feliz", 0, "fala", final=True))
    if laudo:
        # fica ao lado dos áudios: é o que se lê antes de mandar o vídeo ao ar
        (pasta / "laudo-falas.json").write_text(
            json.dumps(laudo, ensure_ascii=False, indent=2), "utf-8")
    return falas


# --------------------------------------------------------------------------- #
# Linha do tempo
# --------------------------------------------------------------------------- #

def indexar_capitulos(roteiro: dict) -> None:
    """Marca em qual cena cada capítulo começa, para a cartela aparecer uma vez."""
    por_cena: dict[int, str] = {}
    visto: set[str] = set()
    for cena in roteiro.get("cenas", []):
        cap = cena.get("capitulo")
        if cap and cap not in visto:
            por_cena[cena.get("id")] = cap
            visto.add(cap)
    roteiro["_capitulo_por_cena"] = por_cena


def montar_linha(roteiro: dict, falas: list[dict]) -> list[dict]:
    """Define quando cada cena começa e termina, pelo tempo real das falas."""
    linha, tempo = [], 0.0
    # Gancho: 1 segundo no máximo. Cartela de título longa derruba a retenção
    # nos primeiros três segundos, que é o que decide o Short.
    abertura = max(0.6, min(1.0, float(roteiro.get("quadro0", {}).get("duracao", 0.9))))
    linha.append({"tipo": "quadro0", "inicio": 0.0, "fim": abertura,
                  **roteiro.get("quadro0", {})})
    tempo = abertura

    for cena in roteiro["cenas"]:
        minhas = [f for f in falas if f["cena"] == cena["id"]]
        pausa = 0.5 if cena.get("piada") else 0.0
        inicio = tempo
        momentos = []
        reacoes: list[dict] = []
        t = tempo + 0.25
        insertos: list[dict] = []
        pendentes = list(enumerate(cena.get("insertos") or []))

        def _encaixar(depois: int) -> None:
            nonlocal t
            for k, ins in pendentes:
                if int(ins.get("depois_da_fala", 0)) == depois:
                    dur = float(ins.get("duracao", 1.6))
                    insertos.append({**ins, "k": k, "inicio": t, "fim": t + dur})
                    t += dur

        _encaixar(-1)
        for i, f in enumerate(minhas):
            if cena.get("piada") and i == len(minhas) - 1:
                t += pausa
            momentos.append({**f, "inicio": t, "fim": t + f["duracao"]})
            # Quem fala em seguida reage antes de abrir a boca: a batida muda que
            # o desenho de TV usa entre duas falas (e que segura a piada no ar).
            proxima = minhas[i + 1] if i + 1 < len(minhas) else None
            espera = RESPIRO_ENTRE_FALAS
            if proxima is not None and proxima["personagem"] != f["personagem"]:
                espera = BATIDA_DE_REACAO
                reacoes.append({"personagem": proxima["personagem"],
                                "emocao": proxima.get("emocao", "neutro"),
                                "inicio": t + f["duracao"],
                                "fim": t + f["duracao"] + espera})
            t += f["duracao"] + espera
            _encaixar(i)
        fim = max(t, inicio + 2.2)
        linha.append({"tipo": "cena", "cena": cena, "inicio": inicio, "fim": fim,
                      "falas": momentos, "reacoes": reacoes, "pausa": pausa, "insertos": insertos})
        tempo = fim

    cta = _texto_do_cta(roteiro)
    if cta:
        # Quem fecha o vídeo é o pedido de comentário, falado. Antes disto entrava
        # um bloco mudo de 3,2 s com a legenda trocando para o gancho — o trecho
        # em que quem assiste desiste. O gancho do próximo vai na descrição.
        fala_cta = next((f for f in falas if f.get("final")), None)
        inicio = tempo + 0.12
        duracao = fala_cta["duracao"] if fala_cta else 2.0
        finais = [{**fala_cta, "inicio": inicio, "fim": inicio + duracao}] if fala_cta else []
        linha.append({"tipo": "final", "inicio": tempo, "fim": inicio + duracao + 0.35,
                      "pergunta": roteiro.get("pergunta", ""),
                      "comentario": roteiro.get("comentario", ""),
                      "cta": cta, "falas": finais, "pausa": 0})
    return linha


# --------------------------------------------------------------------------- #
# Render
# --------------------------------------------------------------------------- #

POSICOES = {1: [0.5], 2: [0.3, 0.7], 3: [0.22, 0.5, 0.78], 4: [0.18, 0.39, 0.61, 0.82]}


def no_ar_nomes(cena: dict) -> list[str]:
    return [p["nome"] if isinstance(p, dict) else p for p in cena.get("personagens", [])]


def imagem_do_ator(nome: str, cena: dict[str, Any], emocao: str, t: float, acao: str,
                   pasta: Path | None, episodio_id: int | None = None,
                   indice_fala: int = -1, fala_agora: bool = False,
                   por_fala: bool = False) -> Image.Image:
    """Escolhe o desenho do personagem num quadro.

    Regra 18: o desenho é o mesmo na cena inteira (o do Desenhista). Só a
    sequência de caminhada (quadros feitos para isso) anima o corpo. Com
    `voltar_desenho_por_fala` ligado, volta o comportamento antigo da v2.
    """
    seq = camera.SEQUENCIA_DA_ACAO.get(acao) if acao in ("caminha", "atravessa") else None
    andamento = arte_sequencia(nome, seq, t) if seq else None
    if andamento is not None:
        return andamento
    if por_fala:
        return ((arte_momento(nome, cena, indice_fala, episodio_id)
                 if fala_agora and indice_fala >= 0 else None)
                or arte_momento(nome, cena, episodio_id=episodio_id)
                or arte_personagem(nome, emocao, "C"))
    return (desenho_da_cena(nome, cena, pasta)
            or arte_momento(nome, cena, episodio_id=episodio_id)
            or arte_personagem(nome, emocao, "C"))


# O personagem vetorial ocupa ~575 das 760 unidades de altura da área de
# desenho (o resto é folga para pulo e braço levantado). Compensar tudo deixava
# o vetor maior que os personagens de imagem; este valor iguala no olho.
_FOLGA_VETOR = 1.12


def fala_do_roteiro(cena: dict, bloco: dict, fala: dict | None) -> dict:
    """A fala do roteiro (com objeto, efeito…) que corresponde a um momento da linha do tempo."""
    if not fala:
        return {}
    falas_r = cena.get("falas", [])
    for fr in falas_r:
        if fr.get("texto") == fala.get("texto") and fr.get("personagem") == fala.get("personagem"):
            return fr
    momentos = bloco.get("falas", [])
    i = next((j for j, m in enumerate(momentos) if m is fala), -1)
    return falas_r[i] if 0 <= i < len(falas_r) else {}


def objeto_na_cena(cena: dict, nome: str) -> str | None:
    """O personagem segura o objeto da primeira fala dele que tem objeto, a cena inteira."""
    return next((str(fr["objeto"]) for fr in cena.get("falas", [])
                 if fr.get("personagem") == nome and fr.get("objeto")), None)


def efeito_agora(cena: dict, bloco: dict, falando: dict | None, t: float) -> tuple[str, float] | None:
    """(efeito, p) da fala que está tocando, se ela pediu um efeito e ele ainda não acabou."""
    from .vetor import efeitos
    nome = efeitos.nome_do_efeito(fala_do_roteiro(cena, bloco, falando).get("efeito"))
    if not nome or not falando:
        return None
    p = efeitos.progresso(nome, t - falando["inicio"])
    return (nome, p) if p is not None else None


def emocao_do_ator(p: Any, falando: dict | None) -> str:
    """A emoção da fala manda no rosto; a da cena é só o que sobra quando ele cala.

    Antes era o contrário: a cena ganhava e a fala só valia quando a cena estava
    "neutro", então uma fala em pânico saía com a cara calma da cena.
    """
    da_cena = (p.get("emocao") if isinstance(p, dict) else None) or "neutro"
    if falando:
        return falando.get("emocao") or da_cena
    return da_cena


def _ator_vetorial(nome: str, i: int, t: float, bloco: dict, cena: dict,
                   falando: dict | None, emocao: str, pos: dict, enquadramento: float,
                   f: Formato, fala_agora: bool, nivel_boca: float | None = None,
                   acao_dirigida: dict | None = None, progresso: float = 0.0,
                   reagindo: dict | None = None) -> dict[str, Any]:
    from .vetor import movimentos, render as vetor_render
    objeto = objeto_na_cena(cena, nome)
    efeito = efeito_agora(cena, bloco, falando, t)
    ultima = next((fa for fa in reversed(bloco.get("falas", []))
                   if fa["personagem"] == nome and fa["fim"] <= t), None)
    if acao_dirigida is not None:
        movimento = acao_dirigida["movimento"]
        gesto = movimentos.MOVIMENTOS[movimento]
        if gesto["loop"] and movimento != "pular":
            segundos = progresso * (acao_dirigida["fim"] - acao_dirigida["inicio"]) * (bloco["fim"] - bloco["inicio"])
        else:
            segundos = progresso * gesto["duracao"]
        if acao_dirigida["objeto"]:
            objeto = acao_dirigida["objeto"]
    elif reagindo is not None:
        # batida muda: a cara reage antes da fala, sem boca mexendo
        movimento, segundos = "reacao", t - reagindo["inicio"]
    elif falando:
        movimento = falando.get("movimento") or "fala"
        segundos = t - falando["inicio"]
        gesto = movimentos.MOVIMENTOS[movimentos.nome_do_movimento(movimento)]
        if movimento == "pular" and segundos >= gesto["duracao"]:
            segundos = 0.0
        if gesto.get("ajustar_a_fala"):
            duracao = max(0.001, falando["fim"] - falando["inicio"])
            segundos = segundos / duracao * gesto["duracao"]
    elif ultima and ultima.get("movimento") in ("cair", "tropecar_e_cair", "sentar", "soltar"):
        movimento = ultima["movimento"]
        segundos = movimentos.MOVIMENTOS[movimento]["duracao"]
    elif cena.get("_reacao") and not cena.get("acoes"):
        movimento, segundos = "reacao", t - bloco["inicio"]
    else:
        movimento, segundos = "parado", t + i * 0.7     # cada um respira no seu tempo
    altura_rel = enquadramento * PORTE.get(nome, 1.0) * _FOLGA_VETOR
    alvo = int(f.altura * altura_rel * pos["escala"] * 1.06)
    altura_px = max(128, min(2048, (alvo // 48 + 1) * 48))     # degraus: reaproveita o cache
    imagem = vetor_render.quadro_do_ator(nome, movimento, segundos, t, emocao, fala_agora,
                                         altura_px, objeto=objeto, efeito=efeito,
                                         nivel_boca=nivel_boca, fala=falando,
                                         cues=_cues_da_fala(falando) if fala_agora else None)
    caixa = imagem.getbbox() or (0, 0, imagem.width, imagem.height)
    return {"imagem": imagem, "altura_rel": altura_rel, "x_rel": pos["x_rel"],
            "y_rel": pos["y_rel"], "giro": pos["giro"],
            "caixa": (caixa[0] / imagem.width, caixa[1] / imagem.height,
                      caixa[2] / imagem.width, caixa[3] / imagem.height),
            "contorno": fala_agora, "etiqueta": nome,
            "escala": pos["escala"], "vetor": True}


ALTURA_FIGURANTE = 0.6      # figurante ≈ 60% da altura do elenco: fica ao fundo


def figurantes_da_cena(cena: dict, close: bool) -> list[dict]:
    """Os figurantes desenhados como bonecos (grupo e criado). No close não há
    ninguém ao fundo; a multidão é uma camada à parte."""
    if close:
        return []
    return [i for i in cena.get("figurantes") or []
            if isinstance(i, dict) and i.get("modo") in ("grupo", "criado")]


def atores_figurantes(cena: dict, *, t: float, dentro: float, enquadramento: float,
                      ocupados_x: list[float], episodio_id: int | None,
                      close: bool = False) -> list[dict[str, Any]]:
    """Atores dos figurantes da cena, para entrar ANTES do elenco na lista (o
    compor_quadro desenha na ordem: quem vem antes fica atrás)."""
    from .vetor import figurantes
    semente = int(episodio_id or 0) * 100 + int(cena.get("id") or 0)
    saida: list[dict[str, Any]] = []
    k = 0
    for item in figurantes_da_cena(cena, close):
        if item["modo"] == "grupo":
            nomes = [figurantes.nome(semente, k + j) for j in range(int(item.get("quantidade") or 1))]
        else:
            nomes = [item["nome"]]
        lugares = figurantes.posicoes(item.get("acao", "parados"), len(nomes),
                                      ocupados_x + [a["x_rel"] for a in saida], dentro)
        for nome, lugar in zip(nomes, lugares):
            ficha = figurantes.ficha(nome) or {}
            porte = figurantes.PORTES.get(ficha.get("porte", "adulto"), 1.0)
            altura_rel = enquadramento * ALTURA_FIGURANTE * porte * _FOLGA_VETOR
            altura_px = max(128, min(1024, (int(1920 * altura_rel) // 48 + 1) * 48))
            movimento, segundos = figurantes.movimento_em(k, t, item.get("acao", "parados"))
            try:
                if figurantes.eh_figurante(nome):
                    imagem = figurantes.imagem(nome, movimento, segundos, altura_px)
                else:          # figurante criado pela história: o boneco dele
                    from .vetor import render as vetor_render
                    imagem = vetor_render.imagem(nome, movimento, segundos, "neutro",
                                                 altura=altura_px, _sem_smear=True)
            except Exception:          # sem versão vetorial: fica de fora, a cena segue
                k += 1
                continue
            if lugar.get("espelhar"):
                imagem = imagem.transpose(Image.FLIP_LEFT_RIGHT)
            caixa = imagem.getbbox() or (0, 0, imagem.width, imagem.height)
            saida.append({"imagem": imagem, "altura_rel": altura_rel, "x_rel": lugar["x_rel"],
                          "y_rel": lugar["y_rel"], "escala": lugar["escala"], "pode_sair": True,
                          "caixa": (caixa[0] / imagem.width, caixa[1] / imagem.height,
                                    caixa[2] / imagem.width, caixa[3] / imagem.height),
                          "figurante": True})
            k += 1
    return saida


_cache_multidao: dict[tuple, Image.Image | None] = {}

# a multidão fica entre estes tamanhos (fração da altura do quadro): menor que o
# elenco (está mais longe), mas nunca formiguinha
MULTIDAO_ALTURA_MIN = 0.14
MULTIDAO_ALTURA_MAX = 0.40
# onde ficam os pés da multidão: atrás do elenco, mas no chão. No deitado o elenco
# pisa mais embaixo (quadro largo), e com 0,70 a multidão boiava sobre as casas
MULTIDAO_PES = {False: 0.72, True: 0.82}     # chave: horizontal
_SOBRA_MULTIDAO = 1.04       # 4% a mais de largura: o balanço nunca mostra a borda


def _faixa_multidao(img: Image.Image, proporcao_quadro: float) -> Image.Image | None:
    """Recorta o vazio em volta da gente desenhada e repete a faixa espelhada até
    cobrir a largura do quadro no tamanho máximo. None se a imagem está vazia."""
    caixa = img.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox()
    if not caixa:
        return None
    img = img.crop(caixa)
    precisa = proporcao_quadro * _SOBRA_MULTIDAO / MULTIDAO_ALTURA_MAX   # largura/altura mínima
    if img.width / img.height < precisa:
        vezes = math.ceil(precisa * img.height / img.width)
        largo = Image.new("RGBA", (img.width * vezes, img.height), (0, 0, 0, 0))
        espelho = img.transpose(Image.FLIP_LEFT_RIGHT)
        for i in range(vezes):
            largo.alpha_composite(espelho if i % 2 else img, (i * img.width, 0))
        img = largo
    return img


def ator_multidao(caminho: Path, t: float, *, horizontal: bool) -> dict[str, Any] | None:
    """A camada de multidão como ator: atrás de todos, balançando de leve (sobe e
    desce em ~3 s, vai e volta em ~5 s). O tamanho sai da própria imagem: a faixa
    recortada cobre a largura do quadro, entre MULTIDAO_ALTURA_MIN e _MAX. Sem o
    arquivo, ou com ele vazio, None (a cena segue sem a camada)."""
    proporcao = 16 / 9 if horizontal else 9 / 16
    chave = (str(caminho), horizontal)
    if chave not in _cache_multidao:
        if not Path(caminho).exists():
            return None
        img = _faixa_multidao(Image.open(caminho).convert("RGBA"), proporcao)
        if len(_cache_multidao) > 16:
            _cache_multidao.clear()
        _cache_multidao[chave] = img
    img = _cache_multidao[chave]
    if img is None:
        return None
    altura = proporcao * _SOBRA_MULTIDAO / (img.width / img.height)
    altura = max(MULTIDAO_ALTURA_MIN, min(MULTIDAO_ALTURA_MAX, altura))
    return {"imagem": img, "altura_rel": altura,
            "x_rel": 0.5 + 0.003 * math.sin(2 * math.pi * t / 5.0),
            "y_rel": MULTIDAO_PES[horizontal] + 0.004 * math.sin(2 * math.pi * t / 3.0),
            "pode_sair": True, "figurante": True}


LOOP = 0.35          # segundos finais que emendam no primeiro quadro (loop do Short)
RESPIRO_ENTRE_FALAS = 0.28   # respiro entre duas falas do mesmo personagem
BATIDA_DE_REACAO = 0.6       # cara de quem vai falar, antes de abrir a boca (0,5–0,8 s)
EMENDA_SOM = 0.15    # sobreposição da música/ambiente entre cenas (sem buraco de som)
WHIP = 0.16          # segundos do chicote de câmera na troca de cena
CLARAO = 0.14        # segundos do flash branco

_PALAVRAS_DO_PEDIDO = {"comenta", "comente", "escreve", "escreva", "digita", "digite", "manda",
                       "mande", "responde", "responda", "aqui", "nos", "comentarios", "comentários",
                       "e", "a", "o", "um", "uma", "se", "você", "voce", "pra", "para"}


def palavra_do_comentario(comentario: str, pergunta: str = "") -> str:
    """A palavra que o público deve comentar: "Comenta BANANA" -> "BANANA".

    Prefere a palavra em MAIÚSCULA; senão a última palavra do pedido que não é
    verbo de pedido. Vazio quando não há pedido (o painel não aparece)."""
    import re as _re
    texto = (comentario or "").strip()
    if not texto:
        return ""
    palavras = _re.findall(r"[0-9A-Za-zÀ-ÿ]+", texto)
    maiusculas = [p for p in palavras if len(p) > 1 and p.isupper()]
    if maiusculas:
        return maiusculas[-1][:18]
    sobra = [p for p in palavras if p.lower() not in _PALAVRAS_DO_PEDIDO]
    return (sobra[-1] if sobra else "").upper()[:18]


def _suave_saida(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _clarao(cena: dict, bloco: dict, t: float) -> float:
    """Força do flash branco agora: no estalo da onomatopeia e quando entra um efeito."""
    instantes = []
    if cena.get("onomatopeia"):
        instantes.append(bloco["inicio"] + 0.5 * (bloco["fim"] - bloco["inicio"]))
    for fa in bloco.get("falas", []):
        if fala_do_roteiro(cena, bloco, fa).get("efeito"):
            instantes.append(fa["inicio"])
    forca = 0.0
    for ini in instantes:
        x = (t - ini) / CLARAO
        if 0 <= x <= 1:
            forca = max(forca, 1 - x)
    return forca


def render_formato(roteiro: dict, linha: list[dict], personagens: dict[str, dict],
                   f: Formato, fps: int = montagem.FPS,
                   episodio_id: int | None = None,
                   pasta: Path | None = None) -> Iterator[Image.Image]:
    """Gera um quadro por vez.

    Antes devolvia a lista inteira: a 30 fps um Short passava de 3 GB e o
    vídeo longo estourava a memória. Agora o ffmpeg consome enquanto renderiza.
    """
    duracao = linha[-1]["fim"]
    total = int(duracao * fps)
    cores = {nome: CORES_LEGENDA[i % len(CORES_LEGENDA)]
             for i, nome in enumerate(sorted(personagens))}
    resolvidos = 0
    melhorias_ligadas = melhorias.ligadas(roteiro)

    cache_fundo: dict[tuple, Image.Image] = {}
    cache_inserto: dict[tuple, Image.Image | None] = {}
    cache_boca: dict[Path, np.ndarray | None] = {}
    cache_objetos: dict[str, Image.Image | None] = {}
    marcacoes = {id(b): encenacao.preparar(b["cena"]) for b in linha if b["tipo"] == "cena"}
    por_fala = desenho_por_fala_ligado()
    desenhar_boca = _funcao_boca()
    from .vetor import escolha as escolha_arte
    tipos_arte = escolha_arte.tipos()     # {nome: "vetor"|"imagem"}

    def quadro_abertura(t: float, bloco: dict) -> Image.Image:
        cena_cfg = roteiro["cenas"][0]
        chave = (cena_cfg.get("cenario", "rua"), cena_cfg.get("hora", "dia"), f.nome)
        base0 = cache_fundo.setdefault(chave, arte_cenario(chave[0], chave[1], f))
        d0 = (t - bloco["inicio"]) / max(0.001, bloco["fim"] - bloco["inicio"])
        fundo = camera.recortar(base0, f.largura, f.altura, 1.18 + 0.10 * d0, 0.5)
        nome = roteiro.get("quadro0", {}).get("personagem") or list(personagens)[0]
        if tipos_arte.get(nome) == "vetor":
            from .vetor import render as vetor_render
            rosto = recorte_rosto(vetor_render.imagem(nome, "tremer", t, "panico", "O",
                                                      altura=1200))
        else:
            rosto = recorte_rosto(arte_personagem(nome, "panico", "D"))
        # o rosto enche a tela (~40% da altura no celular), já reagindo
        ator = {"imagem": rosto, "escala": 1.0,
                "altura_rel": 0.60 if f.vertical else 0.70,
                "x_rel": 0.5, "y_rel": 1.0, "contorno": True,
                "pode_cortar": True, "sangra": 0.04}
        return montagem.compor_quadro(
            f, fundo, [ator], titulo=roteiro.get("quadro0", {}).get("texto", roteiro["titulo"]),
            t=t, tremida=math.sin(t * 22) * 3)

    abertura = next((b for b in linha if b["tipo"] == "quadro0"), None)
    primeiro_quadro: list[Image.Image] = []

    for q in range(total):
        t = q / fps
        bloco = next((b for b in linha if b["inicio"] <= t < b["fim"]), linha[-1])

        if bloco["tipo"] == "quadro0":
            quadro = quadro_abertura(t, bloco)
            if not primeiro_quadro:
                primeiro_quadro.append(quadro)
            yield quadro
            continue

        if bloco["tipo"] == "final":
            cena_cfg = roteiro["cenas"][-1]
            chave = (cena_cfg.get("cenario", "rua"), "roxo", f.nome)
            basef = cache_fundo.setdefault(chave, arte_cenario(chave[0], chave[1], f))
            df = (t - bloco["inicio"]) / max(0.001, bloco["fim"] - bloco["inicio"])
            fundo = camera.recortar(basef, f.largura, f.altura, 1.04 + 0.10 * df,
                                    0.5 + 0.12 * df)
            mascote = roteiro.get("mascote")
            atores = []
            if mascote:
                if tipos_arte.get(mascote) == "vetor":
                    from .vetor import render as vetor_render
                    figura = vetor_render.imagem(mascote, "pular", t, "feliz", altura=900)
                else:
                    figura = arte_personagem(mascote, "feliz")
                atores.append({"imagem": figura,
                               "altura_rel": 0.40, "x_rel": 0.5, "y_rel": 0.99,
                               "contorno": True})
            segundos = t - bloco["inicio"]
            # CTA das aulas: um painel de comentário sobe e a palavra é digitada;
            # quem assiste só precisa repetir UMA palavra. Sem "se inscreve".
            palavra = palavra_do_comentario(bloco.get("comentario", ""), bloco.get("pergunta", ""))
            # A legenda é o mesmo pedido que está sendo falado, do começo ao fim
            # do bloco: sem troca de texto no meio (aquele "gancho" mudo no fim).
            legenda_final = bloco.get("cta") or bloco.get("pergunta", "")
            cor = (255, 255, 255)
            quadro = montagem.compor_quadro(
                f, fundo, atores, titulo="", legenda=legenda_final, cor_legenda=cor, t=t, tremida=0)
            if palavra:
                quadro = montagem.painel_comentario(quadro, f, palavra, segundos,
                                                    canal=roteiro.get("canal_nome", "E Se Fosse?"))
            # loop: os últimos instantes emendam no primeiro quadro do vídeo
            falta = bloco["fim"] - t
            if abertura is not None and primeiro_quadro and falta < LOOP:
                quadro = Image.blend(quadro, primeiro_quadro[0], 1 - falta / LOOP)
            yield quadro
            continue

        cena = bloco["cena"]
        ins = next((x for x in bloco.get("insertos") or [] if x["inicio"] <= t < x["fim"]), None)
        if ins is not None and pasta is not None:
            chave_i = (cena.get("id"), ins["k"], f.nome)
            if chave_i not in cache_inserto:
                from .desenhista import inserto_arquivo
                arq = inserto_arquivo(pasta / "desenhos", cena.get("id", 0), ins["k"])
                cache_inserto[chave_i] = (_cobrir(Image.open(arq).convert("RGBA"), f.largura, f.altura)
                                          if arq.exists() else None)
            img = cache_inserto[chave_i]
            if img is not None:
                p = (t - ins["inicio"]) / max(0.001, ins["fim"] - ins["inicio"])
                mov = ins.get("movimento", "zoom")
                zoom = 1.02 + (0.14 * p if mov == "zoom" else 0.06)
                pan = p if mov == "pan_dir" else (1 - p) if mov == "pan_esq" else 0.5
                yield montagem.compor_quadro(f, camera.recortar(img, f.largura, f.altura, zoom, pan), [],
                                             legenda=ins.get("legenda", ""), t=t, tremida=0)
                continue
        chave = ("cena", cena.get("id"), cena.get("cenario", "rua"), cena.get("hora", "dia"), f.nome)
        if chave not in cache_fundo:
            cache_fundo[chave] = fundo_da_cena(cena, pasta, f)
        fundo_base = cache_fundo[chave]

        dentro = (t - bloco["inicio"]) / max(0.001, bloco["fim"] - bloco["inicio"])
        acoes, objetos_cena = marcacoes[id(bloco)]
        duracao_cena = bloco["fim"] - bloco["inicio"]

        # --- câmera: uma troca de imagem a cada ~1 s (ritmo dos virais) ---
        # Corta em toda fala nova e, dentro da fala, alterna o close de quem
        # fala com o plano médio. O plano aberto preserva a ação entre closes.
        acao = bloco.setdefault("_acao", camera.acao_da_cena(cena))
        if "_tomadas" not in bloco:
            encenada = bool(acoes or objetos_cena) or acao in ("atravessa", "caminha")
            bloco["_tomadas"] = camera.tomadas_da_cena(
                cena, bloco["inicio"], bloco["fim"], bloco["falas"], encenada,
                len(no_ar_nomes(cena)), bloco.get("reacoes"), vertical=f.vertical)
        tomada, _ = camera.tomada_em(bloco["_tomadas"], t)
        plano = tomada.plano
        zoom, pan, enquadramento = plano.em(tomada.p(t))

        falando_agora = next((fa for fa in bloco["falas"]
                              if fa["inicio"] <= t < fa["fim"]), None)
        indice_fala = bloco["falas"].index(falando_agora) if falando_agora else -1
        fechar_no_falante = tomada.foco is not None

        # Zoom de impacto na palavra forte e no estalo da onomatopeia.
        if cena.get("palavra_chave"):
            zoom *= 1 + 0.10 * camera.pulso(dentro * duracao_cena, 0.24 * duracao_cena, 0.9)
        if cena.get("onomatopeia"):
            zoom *= 1 + 0.08 * camera.pulso(dentro * duracao_cena, 0.5 * duracao_cena, 0.5)
        travessias = bloco.setdefault("_travessias", camera.travessias_da_cena(cena))

        # "whip": nos primeiros instantes da cena nova o cenário chega de lado
        segundos_na_cena = t - bloco["inicio"]
        if segundos_na_cena < WHIP and linha.index(bloco) > 1:
            pan += (1 - _suave_saida(segundos_na_cena / WHIP)) * 0.45
        # o fundo anda menos que a frente: isso é o que dá profundidade
        fundo = camera.recortar(fundo_base, f.largura, f.altura, zoom,
                                0.5 + (pan - 0.5) * 0.65)
        if melhorias_ligadas:
            # vida no fundo (atrás dos atores) e a luz do céu seguindo o relógio do episódio
            fundo = ceu.aplicar(vida.desenhar(fundo, cena, t),
                                ceu.tom(ceu.minutos_do_bloco(linha, bloco), cena.get("hora")))

        no_ar = [p for p in cena.get("personagens", [])]
        if fechar_no_falante:
            # no close, só quem fala aparece
            no_ar = [p for p in no_ar
                     if (p["nome"] if isinstance(p, dict) else p) == tomada.foco]
            if not no_ar:
                no_ar = [p for p in cena.get("personagens", [])]
        if f.vertical and len(no_ar) > camera.MAX_NO_QUADRO_VERTICAL:
            # Short: quem fala (ou quem reage) e os mais próximos; a 4ª pessoa ficaria minúscula
            nomes_ar = [p["nome"] if isinstance(p, dict) else p for p in no_ar]
            chave = (falando_agora or {}).get("personagem")
            centro = nomes_ar.index(chave) if chave in nomes_ar else 0
            ini = max(0, min(centro - 1, len(no_ar) - camera.MAX_NO_QUADRO_VERTICAL))
            no_ar = no_ar[ini:ini + camera.MAX_NO_QUADRO_VERTICAL]
        if len(no_ar) > 2:
            enquadramento *= 0.88 if f.vertical else 0.80
        falando = next((fa for fa in bloco["falas"] if fa["inicio"] <= t < fa["fim"]), None)
        atores = []
        for i, p in enumerate(no_ar):
            nome = p["nome"] if isinstance(p, dict) else p
            fala_agora = falando is not None and falando["personagem"] == nome
            # a emoção da fala manda no rosto; a da cena só preenche quando ele cala
            emocao = emocao_do_ator(p, falando if fala_agora else None)
            reagindo = next((r for r in bloco.get("reacoes", [])
                             if r.get("personagem") == nome and r["inicio"] <= t < r["fim"]), None)
            if reagindo:
                emocao = reagindo.get("emocao") or emocao

            acao_dirigida, p_acao = encenacao.acao_do_ator(acoes, nome, dentro)
            acao_base = "parado" if acoes else acao
            pos = camera.posicao_ator(i, len(no_ar), acao_base, dentro, vertical=f.vertical)
            dx, dy = encenacao.deslocamento(acoes, nome, dentro)
            pos["x_rel"] += dx
            pos["y_rel"] += dy
            vetorial = tipos_arte.get(nome) == "vetor"
            if vetorial:
                nivel_boca = _nivel_da_fala(falando, t, cache_boca) if fala_agora else None
                # Personagem vetorial: o corpo é animado pose a pose pelo
                # esqueleto (quadros-chave com suavização), com piscar e boca.
                ator = _ator_vetorial(nome, i, t, bloco, cena, falando if fala_agora else None,
                                      emocao, pos, enquadramento, f, fala_agora, nivel_boca,
                                      acao_dirigida, p_acao, reagindo)
                atores.append(ator)
                continue
            # UMA imagem por personagem na cena inteira (regra 18), a do
            # Desenhista. Trocar de desenho a cada fala fazia o personagem
            # piscar. O movimento vem da animação, abaixo; a boca, quando o
            # Rhubarb entrar, é uma camada por cima (com_boca).
            arte_acao = "caminha" if acao_dirigida and acao_dirigida["movimento"] == "andar" else acao_base
            imagem = imagem_do_ator(nome, cena, emocao, t, arte_acao, pasta, episodio_id,
                                    indice_fala, fala_agora, por_fala)
            if fala_agora:
                sequencia = {"erguer_braco": "erguer-braco", "recuar": "levar-susto"}.get(falando.get("movimento"))
                if sequencia:
                    quadro = arte_sequencia(nome, sequencia, t - falando["inicio"], repetir=False)
                    if quadro is not None:
                        imagem = quadro
                imagem = com_boca(imagem, nome, falando, t, desenhar_boca)

            # O diretor manda no corpo: cada ação tem um movimento próprio
            # (mastigar, tremer, correr) e quem assiste reage nas cenas fortes.
            if acao_dirigida:
                mov = diretor.movimento_do_ator(acao_dirigida["movimento"], p_acao)
            elif fala_agora and falando:
                p_fala = ((t - falando["inicio"]) /
                          max(0.001, falando["fim"] - falando["inicio"]))
                mov = diretor.movimento_do_ator(falando.get("movimento", "fala"), p_fala)
            elif cena.get("_reacao") and not cena.get("acoes"):
                mov = diretor.movimento_do_ator("reacao", dentro, reacao=True)
            else:
                mov = {}

            atores.append({
                "imagem": imagem,
                "altura_rel": enquadramento * PORTE.get(nome, 1.0),
                "x_rel": pos["x_rel"] + mov.get("x", 0.0),
                "y_rel": pos["y_rel"] + mov.get("y", 0.0),
                "giro": pos["giro"] + mov.get("giro", 0.0),
                "contorno": fala_agora, "etiqueta": nome,
                "escala": pos["escala"] * mov.get("escala", 1.0),
                "escala_x": mov.get("escala_x", 1.0),
                "escala_y": mov.get("escala_y", 1.0),
            })

            if fala_agora:
                efeito = efeito_agora(cena, bloco, falando, t)
                if efeito:
                    from .vetor import efeitos
                    nome_efeito, progresso = efeito
                    ator = atores[-1]
                    altura = ator["altura_rel"] * ator["escala"]
                    tamanho = altura * 0.55
                    ancora = efeitos.EFEITOS[nome_efeito]["ancora"]
                    nivel = {"pes": 0.05, "corpo": 0.5, "cabeca": 0.8, "acima": 1.02}[ancora]
                    atores.append({"imagem": efeitos.quadro(nome_efeito, round(progresso * 30)),
                                   "altura_rel": tamanho, "x_rel": ator["x_rel"],
                                   "y_rel": ator["y_rel"] - altura * nivel + tamanho / 2,
                                   "pode_sair": True})

        # gente ao fundo: entra ANTES do elenco (o compor_quadro desenha em ordem):
        # multidão, depois os bonecos, depois o elenco
        if cena.get("figurantes") and not fechar_no_falante:
            ocupados_x = [a["x_rel"] for a in atores if a.get("etiqueta")]
            fundo_gente = atores_figurantes(cena, t=t, dentro=dentro, enquadramento=enquadramento,
                                            ocupados_x=ocupados_x, episodio_id=episodio_id)
            from . import elenco_dinamico
            for item in cena["figurantes"]:
                if isinstance(item, dict) and item.get("modo") == "multidao":
                    camada = ator_multidao(elenco_dinamico.caminho_multidao(
                        cena.get("cenario") or "rua", cena.get("hora") or "dia",
                        item.get("densidade") or "cheia"), t, horizontal=not f.vertical)
                    if camada:
                        fundo_gente.insert(0, camada)
                    break
            atores[0:0] = fundo_gente

        from .vetor import movimentos, objetos
        for item in objetos_cena:
            if dentro < item["inicio"]:
                continue
            chave_objeto = item["objeto"]
            if chave_objeto not in cache_objetos:
                cache_objetos[chave_objeto] = objetos.imagem(chave_objeto)
            sprite = cache_objetos[chave_objeto]
            if sprite is None:
                continue
            progresso_obj = (dentro - item["inicio"]) / (item["fim"] - item["inicio"])
            if melhorias_ligadas:
                # objeto em ação: entra com mola, pulo, giro ou queda ("boing"), não só deslizando
                m = mola.objeto(item.get("acao", "surge"), progresso_obj)
                p_obj = m["p"]
            else:
                m, p_obj = None, movimentos.suavizar("inOut", progresso_obj)
            peca_obj = {"imagem": sprite, "altura_rel": item["altura"], "pode_sair": True,
                        "x_rel": item["x"] + p_obj * (item["x_final"] - item["x"]),
                        "y_rel": item["y"] + p_obj * (item["y_final"] - item["y"]),
                        "giro": item["giro"] + p_obj * (item["giro_final"] - item["giro"])}
            if m is not None:
                peca_obj.update(y_rel=peca_obj["y_rel"] + m["dy"], giro=peca_obj["giro"] + m["giro"],
                                escala_x=m["escala_x"], escala_y=m["escala_y"])
            atores.append(peca_obj)

        # algo cruzando a tela (ônibus, bando de cachorro, pombo)
        for tv in travessias:
            if not tv.visivel(dentro):
                continue
            peca = arte_travessia(tv.tipo)
            if peca is None:
                continue
            atores.append({"imagem": peca, "altura_rel": tv.altura_rel,
                           "x_rel": tv.x(dentro), "y_rel": tv.y_rel,
                           "contorno": False, "pode_sair": True})
        if resolvidos != cena.get("resolvidos", resolvidos):
            resolvidos = cena.get("resolvidos", resolvidos)
        minutos = ceu.minutos_do_bloco(linha, bloco)
        hud = {"rotulo": roteiro.get("hud_rotulo", "RESOLVIDOS"),
               "valor": cena.get("resolvidos", 0),
               "relogio": f"{int(minutos // 60):02d}:{int(minutos % 60):02d}"}

        # cartela de capítulo: aparece no começo de cada bloco novo do vídeo longo
        cap = roteiro.get("_capitulo_por_cena", {}).get(cena.get("id"))
        if cap and dentro < 0.22:
            fc = montagem._fonte_que_cabe(
                montagem.ImageDraw.Draw(Image.new("RGB", (10, 10))), cap,
                int(f.altura * 0.045), int(f.largura * 0.86))
            faixa = Image.new("RGBA", (f.largura, int(f.altura * 0.10)), (26, 26, 26, 215))
            dc = montagem.ImageDraw.Draw(faixa)
            dc.text((faixa.width / 2, faixa.height / 2), cap, font=fc,
                    fill=(255, 212, 59), anchor="mm")
            cartela = faixa
        else:
            cartela = None

        mostrar_palavra = cena.get("palavra_chave") and 0.24 < dentro < 0.56
        forca_tremida = plano.tremida
        mostrar_ono = cena.get("onomatopeia") and 0.5 < dentro < 0.85
        tremida = math.sin(t * 26) * (5 if mostrar_ono else 1.2) * forca_tremida

        quadro_final = montagem.compor_quadro(
            f, fundo, atores,
            legenda=falando["texto"] if falando else "",
            cor_legenda=cores.get(falando["personagem"], (255, 255, 255)) if falando else (255, 255, 255),
            palavra_chave=cena.get("palavra_chave", "") if mostrar_palavra else "",
            onomatopeia=cena.get("onomatopeia", "") if mostrar_ono else "",
            hud=hud, t=t, tremida=tremida)
        if cartela is not None:
            base = quadro_final.convert("RGBA")
            base.alpha_composite(cartela, (0, int(f.altura * 0.74)))
            quadro_final = base.convert("RGB")
        clarao = _clarao(cena, bloco, t)
        if clarao > 0.01:
            quadro_final = Image.blend(quadro_final, Image.new("RGB", quadro_final.size, (255, 255, 255)),
                                       min(0.75, clarao * 0.75))
        yield quadro_final


# Som de fundo (trilha e ambiente) 20% mais baixo que antes: as vozes estavam disputando com a música.
FUNDO = 0.8


def render_audio(roteiro: dict, linha: list[dict], personagens: dict[str, dict],
                 destino: Path, sons_voz: list[dict] | None = None,
                 batidas: list[tuple[float, str]] | None = None) -> Path:
    """`sons_voz` e `batidas` só vêm com as melhorias do motor ligadas (ver sons_voz.py)."""
    duracao = linha[-1]["fim"]
    mix = montagem.Mixer(duracao + 1.0)
    trilhas = config.TRILHAS

    def som(tipo: str, nome: str) -> np.ndarray | None:
        alvo = trilhas / tipo / f"{nome}.wav"
        return montagem._ler_wav(alvo) if alvo.exists() else None

    from . import sons_voz as reacoes_voz
    for item in sons_voz or []:
        # "Argh!", risada, "Ai!": cabe na batida de reação, 6 dB abaixo da fala
        mix.por(reacoes_voz.recortar(montagem._ler_wav(item["arquivo"]), item["fim"] - item["t"]),
                item["t"], 1.15 * reacoes_voz.GANHO)
    for instante, nome in batidas or []:
        s = som("efeitos", nome)
        if s is not None:
            mix.por(s, instante, 0.4)

    for i, bloco in enumerate(linha):
        if bloco["tipo"] == "quadro0":
            s = som("efeitos", "susto")
            if s is not None:
                mix.por(s, 0.1, 0.35)
            continue
        if bloco["tipo"] == "final":
            mus = som("musicas", "coracao")
            if mus is not None:
                mix.em_loop(mus, max(0.0, bloco["inicio"] - EMENDA_SOM), bloco["fim"], 0.18 * FUNDO,
                            rampa_s=EMENDA_SOM)
            s = som("efeitos", "plim")
            if s is not None:
                mix.por(s, bloco["inicio"] + 1.6, 0.42)
            continue
        cena = bloco["cena"]
        mapa_amb = elenco_audio.escolher_ambiente(cena)
        # Emenda entre cenas: cada camada começa um pouco antes e termina um
        # pouco depois, com rampa curta. Antes cada uma sumia em 0,5 s e a
        # seguinte entrava em 0,5 s: ~1 s de buraco a cada troca de cena (as
        # aulas mostram que o som caindo 10 dB entre falas derruba a retenção).
        ini_som = max(0.0, bloco["inicio"] - EMENDA_SOM)
        fim_som = bloco["fim"] + EMENDA_SOM
        amb = som("ambientes", mapa_amb["camada"])
        if amb is not None:
            mix.em_loop(amb, ini_som, fim_som, mapa_amb["volume"] * FUNDO, rampa_s=EMENDA_SOM)
        n_cenas = sum(1 for b in linha if b["tipo"] == "cena")
        tr = elenco_audio.escolher_trilha(i - 1, n_cenas)
        mus = som("musicas", tr["faixa"])
        if mus is not None:
            # na pausa cômica a música BAIXA (não some): o silêncio total era buraco
            if bloco["pausa"] and bloco["falas"]:
                virada = bloco["falas"][-1]["inicio"]
                corte = max(bloco["inicio"], virada - bloco["pausa"])
                mix.em_loop(mus, ini_som, corte, tr["volume"] * FUNDO, rampa_s=EMENDA_SOM)
                mix.em_loop(mus, corte, virada, tr["volume"] * FUNDO * 0.35, rampa_s=0.05)
                mix.em_loop(mus, virada, fim_som, tr["volume"] * FUNDO, rampa_s=EMENDA_SOM)
            else:
                mix.em_loop(mus, ini_som, fim_som, tr["volume"] * FUNDO, rampa_s=EMENDA_SOM)
        from .vetor import efeitos as efeitos_visuais
        sons_das_falas = {efeitos_visuais.EFEITOS[ef]["som"] for fala in bloco["falas"]
                          if (ef := efeitos_visuais.nome_do_efeito(fala_do_roteiro(cena, bloco, fala).get("efeito")))}
        for j, efeito in enumerate(elenco_audio.escolher_efeitos(cena)):
            if efeito in sons_das_falas:
                continue
            s = som("efeitos", efeito)
            if s is not None:
                mix.por(s, bloco["inicio"] + 0.35 + j * 0.45, 0.38)
        if cena.get("piada"):
            s = som("efeitos", "tambor-piada")
            if s is not None:
                mix.por(s, bloco["fim"] - 1.0, 0.28)
        for fala in bloco["falas"]:
            # efeito animado da fala (explosão…) com o som combinando, no mesmo instante
            ef = efeitos_visuais.nome_do_efeito(fala_do_roteiro(cena, bloco, fala).get("efeito"))
            if ef and efeitos_visuais.EFEITOS[ef]["som"]:
                s = som("efeitos", efeitos_visuais.EFEITOS[ef]["som"])
                if s is not None:
                    mix.por(s, fala["inicio"], 0.4)
            # a fala entra acima de tudo: é o que a pessoa precisa ouvir
            mix.por(montagem._ler_wav(fala["arquivo"]), fala["inicio"], 1.15)
    cru = mix.salvar(destino)
    # Duas passadas de loudness: o YouTube toca a ~-14 LUFS. Se falhar, o mix
    # cru ainda é válido e a produção não para.
    try:
        return montagem.normalizar_audio(
            cru, destino.with_name("mix-normalizado.wav"))
    except Exception as erro:
        print(f"    loudness não aplicado ({str(erro)[:60]}); usando o mix cru")
        return cru


# --------------------------------------------------------------------------- #
# Capas
# --------------------------------------------------------------------------- #

def _cena_da_capa(roteiro: dict, dados: dict) -> dict:
    cenas = roteiro["cenas"]
    for cena in cenas:
        if str(cena.get("id")) == str(dados.get("cena", "")):
            return cena

    # Roteiros antigos só informavam o texto: procure o acontecimento que a capa promete.
    termos = {p for p in apelido(str(dados.get("texto") or roteiro["titulo"])).split("-")
              if len(p) >= 4 and p not in {"fosse", "quando", "como", "nossa", "nosso"}}

    def afinidade(cena: dict) -> tuple[int, bool]:
        descricao = set(apelido(cena.get("descricao_visual") or cena.get("descricao") or "").split("-"))
        falas = set(apelido(" ".join(f.get("texto", "") for f in cena.get("falas", []))).split("-"))
        return (3 * len(termos & descricao) + 2 * len(termos & falas),
                dados.get("personagem") in no_ar_nomes(cena))

    return max(cenas, key=afinidade)


def _ator_da_capa(nome: str, cena: dict, pasta: Path, vetores: dict) -> Image.Image:
    from .vetor import movimentos, render

    personagem = next((p for p in cena.get("personagens", [])
                       if isinstance(p, dict) and p.get("nome") == nome), {})
    fala = next((f for f in cena.get("falas", []) if f["personagem"] == nome), {})
    emocao = personagem.get("emocao") or fala.get("emocao") or "neutro"
    if vetores.get(nome) == "vetor":
        acoes, _ = encenacao.preparar(cena)
        acao = next((a for a in acoes if a["personagem"] == nome), {})
        gesto_fala = fala.get("movimento") or (diretor.dirigir_fala(fala, cena)["movimento"] if fala else "parado")
        gesto = movimentos.nome_do_movimento(acao.get("movimento") or gesto_fala)
        instante = movimentos.MOVIMENTOS[gesto]["duracao"] * 0.50
        return render.imagem(nome, gesto, instante, emocao, altura=720,
                             objeto=acao.get("objeto") or fala.get("objeto"))
    return desenho_da_cena(nome, cena, pasta) or arte_personagem(nome, emocao)


def gerar_capas(roteiro: dict, pasta: Path, pasta_episodio: Path | None = None) -> list[Path]:
    """Três miniaturas com elenco, cenário e ação da cena escolhida no roteiro."""
    from .vetor import escolha, objetos

    pasta.mkdir(parents=True, exist_ok=True)
    pasta_episodio = pasta_episodio or pasta.parent
    quadro = Formato("capa", 1280, 720)
    capas = [c for c in (roteiro.get("capas") or []) if isinstance(c, dict)] or [{"texto": roteiro["titulo"]}]
    vetores = escolha.tipos()
    saidas = []

    def colocar(img: Image.Image, peca: Image.Image, cx: int, tamanho: tuple[int, int]) -> None:
        caixa = peca.getbbox()
        if caixa:
            peca = peca.crop(caixa)
            escala = min(tamanho[0] / peca.width, tamanho[1] / peca.height)
            peca = peca.resize((max(1, round(peca.width * escala)),
                                max(1, round(peca.height * escala))), Image.LANCZOS)
            com_folga = Image.new("RGBA", (peca.width + 10, peca.height + 10))
            com_folga.alpha_composite(peca, (5, 5))
            peca = arte.contorno_branco(com_folga, 5)
            img.alpha_composite(peca, (cx - peca.width // 2, 705 - peca.height))

    for i in range(3):
        dados = capas[i % len(capas)]
        cena = _cena_da_capa(roteiro, dados)
        img = fundo_da_cena(cena, pasta_episodio, quadro).convert("RGBA")
        elenco = no_ar_nomes(cena)
        protagonista = dados.get("personagem")
        if protagonista not in elenco:
            protagonista = next((f["personagem"] for f in cena.get("falas", [])
                                if f["personagem"] in elenco), elenco[0] if elenco else None)
        secundario = dados.get("coadjuvante")
        candidatos = [n for n in elenco if n != protagonista]
        descricao = apelido(cena.get("descricao_visual") or cena.get("descricao") or "")
        coadjuvante = (secundario if secundario in candidatos else
                       max(candidatos, key=lambda n: f"-{apelido(n)}-" in f"-{descricao}-", default=None))
        item = objetos.imagem(dados.get("objeto")) if dados.get("objeto") else None
        if item is not None:
            colocar(img, item, (910, 390, 950)[i], (430, 390))
        elif coadjuvante:
            colocar(img, _ator_da_capa(coadjuvante, cena, pasta_episodio, vetores),
                    (890, 365, 865)[i], (490, 445))
        if protagonista:
            centro = (390, 930, 500)[i] if coadjuvante or item is not None else (510, 770, 640)[i]
            colocar(img, _ator_da_capa(protagonista, cena, pasta_episodio, vetores), centro, (640, 520))

        img.alpha_composite(Image.new("RGBA", (1280, 158), (12, 17, 26, 172)))
        desenho = ImageDraw.Draw(img)
        texto = str(dados.get("texto") or roteiro["titulo"]).strip().upper() or roteiro["titulo"]
        fonte = montagem._fonte(86)
        linhas = montagem._quebrar(texto, fonte, 1040, desenho)
        if len(linhas) > 2:
            palavras = texto.split()
            meio = (len(palavras) + 1) // 2
            linhas = [" ".join(palavras[:meio]), " ".join(palavras[meio:])]
        limite = 72 if len(linhas) > 1 else 86
        fonte = montagem._fonte_que_cabe(desenho, max(linhas, key=lambda l: desenho.textlength(l, font=fonte)),
                                        limite, 1040)
        for j, texto_linha in enumerate(linhas):
            y = 80 + (j - (len(linhas) - 1) / 2) * 68
            montagem._texto_contornado(desenho, (640, y), texto_linha, fonte,
                                       (255, 226, 79) if i != 1 else (255, 255, 255), espessura=6)
        alvo = pasta / f"capa_{'abc'[i]}.png"
        img.convert("RGB").save(alvo)
        saidas.append(alvo)
    return saidas


def metadados_publicacao(roteiro: dict, feito: dict[str, Any]) -> dict[str, Any]:
    """O que vai no YouTube: título de feed, descrição e hashtags.

    O título do feed é a SITUAÇÃO ("Seu professor repete a mesma frase?"),
    não o nome do formato. "E Se Fosse?" fica na marca e na capa.
    """
    hashtags = [str(h).strip() for h in (roteiro.get("hashtags") or []) if str(h).strip()]
    if not hashtags:
        hashtags = ["#animação", "#escola", "#humor"]
    partes = []
    if roteiro.get("pergunta"):
        partes.append(str(roteiro["pergunta"]).strip())
    if roteiro.get("gancho"):
        partes.append(str(roteiro["gancho"]).strip())
    # Aulas 9 e 11: Short de história vive do feed (95% das views), não da
    # busca. Descrição curta e sem hashtag; as hashtags vão só nas tags.
    descricao = "Animação original do canal E Se Fosse?"
    titulo = (roteiro.get("titulo_feed") or roteiro.get("titulo", ""))[:100]
    testes = [t for t in (roteiro.get("titulos_teste") or []) if t][:3] or [titulo]
    return {
        "titulo": titulo,
        "titulo_marca": roteiro.get("titulo", ""),
        "titulos_teste": testes,
        "descricao": descricao,
        "descricao_longa": "\n\n".join(p for p in partes if p),
        "hashtags": hashtags,
        "comentario_fixado": roteiro.get("comentario_fixado") or roteiro.get("pergunta", ""),
        "capas": feito.get("capas", []),
        "duracao": feito.get("duracao"),
        "checklist": [
            "Feito para crianças: NÃO (já vai no upload)",
            "Conteúdo alterado/sintético: NÃO (desenho 2D não parece real; já vai no upload)",
            "Agendar no horário fixo, nunca \"publicar agora\"",
            "Teste A/B: até 3 títulos e 3 capas (Studio › Testar e comparar)",
            "Quando entrar no ar: fixar o comentário e responder os primeiros",
            "Nunca apagar e repostar um Short fraco",
        ],
    }


def gerar_momentos(roteiro: dict, personagens: dict[str, dict], pasta: Path,
                   progresso=None, episodio_id: int | None = None) -> dict[str, int]:
    """Desenha a AÇÃO de cada fala — o diretor já marcou o que aparece.

    Uma imagem por fala do falante ("comendo banana"), reaproveitada se já
    existir. Sem chave de imagem, retorna erros e o render cai na pose.
    """
    alvos = [(cena, i, fala) for cena in roteiro.get("cenas", [])
             for i, fala in enumerate(cena.get("falas", []))
             if str(fala.get("personagem", "")).lower() != "narrador"]
    # Desenho da CENA para quem tem "arte" (transformação, objetos): é o que
    # aparece enquanto o personagem só escuta. Quem não tem usa a pose do kit.
    de_cena = [(cena, item["personagem"], item["desenho"])
               for cena in roteiro.get("cenas", [])
               for item in (cena.get("arte") or [])
               if item.get("personagem") in personagens and item.get("desenho")]
    total = len(alvos) + len(de_cena)
    gerados = erros = pulados = 0
    for cena, nome, desenho in de_cena:
        chave = chave_momento(f"{cena.get('id', 0):02d}", episodio_id)
        try:
            alvo = imagem_ia.momento_da_cena(
                personagens[nome], config.PERSONAGENS / apelido(nome), chave, desenho)
        except imagem_ia.ErroImagem:
            alvo = None
        if alvo:
            gerados += 1
        else:
            erros += 1
        if progresso:
            progresso(gerados + erros, total, f"{nome} (cena {cena.get('id')})")
    for cena, i, fala in alvos:
        if fala.get("_sem_momento"):
            # você desligou a imagem desta fala no painel: ela usa a pose
            pulados += 1
            if progresso:
                progresso(gerados + erros + pulados, total, f"{fala.get('personagem')} (sem imagem)")
            continue
        nome = fala["personagem"]
        p = personagens.get(nome)
        # _direcao já resolveu a ordem (correção do painel > acao_visual > palpite);
        # ler acao_visual primeiro ignorava o que você corrigiu na tela Direção.
        acao = fala.get("_direcao", {}).get("prompt") or fala.get("acao_visual", "")
        if p is None or not acao:
            erros += 1
            continue
        # como o personagem está nesta cena (três braços, caldeirão na mão)
        visual = next((a["desenho"] for a in (cena.get("arte") or [])
                       if a.get("personagem") == nome and a.get("desenho")), "")
        if visual:
            acao = f"{visual}. In this moment: {acao}"
        chave = chave_momento(f"{cena.get('id', 0):02d}-f{i}", episodio_id)
        objeto = (fala.get("_direcao") or {}).get("objeto") or ""
        try:
            alvo = imagem_ia.momento_da_cena(
                p, config.PERSONAGENS / apelido(nome), chave, acao,
                nomes=list(personagens), objetos=[objeto] if objeto else [],
                episodio_id=episodio_id)
        except imagem_ia.ErroImagem:
            alvo = None
        if alvo:
            gerados += 1
        else:
            erros += 1
        if progresso:
            progresso(gerados + erros, total, nome)
    return {"gerados": gerados, "erros": erros, "pulados": pulados, "total": total}


# --------------------------------------------------------------------------- #
# Tudo junto
# --------------------------------------------------------------------------- #

async def produzir(roteiro: dict, pasta: Path, personagens: dict[str, dict],
                   rascunho: bool = False,
                   formatos: tuple[str, ...] | None = None,
                   momentos: bool | None = None,
                   episodio_id: int | None = None,
                   desenhar: bool = True, estilo: str = "2d",
                   ao_andar=None, apenas_video: bool = False) -> dict[str, Any]:
    """Produz o episódio segurando a trava de trabalho pesado.

    A trava vale entre processos: o painel e o `produzir.py` no terminal não
    renderizam juntos (disputariam a placa e as mesmas pastas).
    """
    marca = imagem_ia.RENDER_FINAL.set(not rascunho)
    try:
        with trava.trabalho_pesado(f"render de {roteiro.get('titulo', pasta.name)}"):
            return await _produzir(roteiro, pasta, personagens, rascunho, formatos,
                                   momentos, episodio_id, desenhar, estilo, ao_andar, apenas_video)
    finally:
        imagem_ia.RENDER_FINAL.reset(marca)


async def _produzir(roteiro: dict, pasta: Path, personagens: dict[str, dict],
                    rascunho: bool = False,
                    formatos: tuple[str, ...] | None = None,
                    momentos: bool | None = None,
                    episodio_id: int | None = None,
                    desenhar: bool = True, estilo: str = "2d",
                    ao_andar=None, apenas_video: bool = False) -> dict[str, Any]:
    """momentos=True força o desenho por fala antigo; desenhar=False pula o
    Desenhista (o painel já chamou ele na etapa "Desenhos de cada cena").
    estilo="2-5d": mesmas vozes e som, mas o vídeo sai do motor 2,5D do PC (diretor25d)."""
    # Uma produção não guarda os desenhos da anterior na memória.
    _cache_momento.clear()
    _cache_desenho.clear()
    _cache_seq.clear()
    # O diretor marca a ação de cada fala antes de qualquer desenho ou render.
    diretor.planejar(roteiro)
    if momentos is None:
        momentos = desenho_por_fala_ligado()
    if estilo == "2-5d":
        momentos, desenhar = False, False
    if formatos is None:
        # Roteiro curto só vira Short. O 16:9 seria o MESMO vídeo de 50 s e o
        # YouTube trata como conteúdo duplicado. O longo precisa de roteiro
        # próprio (10+ cenas), que o piloto --longo já pede.
        formatos = (("short",) if len(roteiro.get("cenas", [])) < 10
                    else ("short", "longo"))
    pasta.mkdir(parents=True, exist_ok=True)
    saida = pasta / "saida"
    saida.mkdir(exist_ok=True)
    config.gravar_json((pasta / "roteiro.json"), roteiro, ensure_ascii=False, indent=2)

    await trava.em_thread(som_sintetico.gerar_tudo, config.TRILHAS)

    indexar_capitulos(roteiro)
    if momentos:
        feitos_mom = await trava.em_thread(
            gerar_momentos, roteiro, personagens, pasta, episodio_id=episodio_id)
        print(f"    diretor: {feitos_mom['gerados']} ações desenhadas"
              + (f" ({feitos_mom['erros']} sem arte)" if feitos_mom["erros"] else ""))
    elif desenhar:
        from . import desenhista
        try:
            laudo = await trava.em_thread(desenhista.desenhar_episodio, roteiro, personagens,
                                            pasta, episodio_id, rascunho)
        except imagem_ia.ErroLicencaImagem:
            raise                      # a mensagem já diz qual modelo instalar
        except Exception as erro:      # teto do Gemini, ComfyUI fora: segue com as poses
            print(f"    desenhista: sem desenhos de cena ({str(erro)[:120]}); usando as poses")
        else:
            print(f"    desenhista: {laudo['aprovadas']} de {laudo['total']} aprovadas"
                  + (f" ({len(laudo['reprovadas'])} para revisar)" if laudo["reprovadas"] else ""))
    falas = await gerar_vozes(roteiro, personagens, pasta / "audio", rascunho=rascunho)
    linha = montar_linha(roteiro, falas)
    # Daqui para baixo é trabalho pesado de CPU. Em outra linha de execução,
    # para o painel continuar respondendo e a linha do tempo não congelar.
    extras_som: dict[str, Any] = {}
    if melhorias.ligadas(roteiro):
        from . import sons_voz
        # a mesma voz das falas (o provedor que de fato falou, o Narrador no elenco como nas falas)
        extras_som = {"sons_voz": await sons_voz.preparar(
                          linha, personagens, pasta / "audio" / "reacoes",
                          provedor=next((f["provedor"] for f in falas if f.get("provedor")), "edge"),
                          narrador=bool(_texto_do_cta(roteiro))),
                      "batidas": sons_voz.batidas(linha)}
    trilha = await trava.em_thread(
        render_audio, roteiro, linha, personagens, pasta / "audio" / "mix.wav", **extras_som)

    feitos: dict[str, Any] = {"duracao": round(linha[-1]["fim"], 2), "falas": len(falas)}
    pares = {"short": RASCUNHO_SHORT if rascunho else SHORT,
             "longo": RASCUNHO_LONGO if rascunho else LONGO}
    async def render_25d(formatos_25d, sufixo: str = "") -> None:
        # o mesmo roteiro, enquadramento calculado para cada formato: Short (9:16) e YouTube (16:9)
        from . import diretor25d, motor25d
        tamanhos = {"short": (720, 1280) if rascunho else (1080, 1920),
                    "longo": (1280, 720) if rascunho else (1920, 1080)}
        feitos["render_s"] = 0
        formatos = formatos_25d
        for i, nome in enumerate(formatos):
            pacote, arquivos = await trava.em_thread(diretor25d.montar_pacote, roteiro, linha, personagens,
                                                       trilha, tamanhos[nome])
            config.gravar_json((pasta / f"pacote-25d-{nome}.json"), pacote, ensure_ascii=False)
            feitos["tomadas"] = len(pacote["tomadas"])
            if ao_andar and i == 0:
                await ao_andar(0.0, f"câmera 3D: {len(pacote['tomadas'])} tomadas em "
                                    f"{len(pacote['cenarios'])} cenário(s)")

            async def andar_formato(fr, txt, i=i, nome=nome, n=len(formatos)):
                if ao_andar:
                    await ao_andar((i + fr) / n if fr > 0 else fr, f"{nome}: {txt}" if n > 1 else txt)
            r = await motor25d.renderizar(pacote, arquivos, saida / f"{nome}{sufixo}.mp4", ao_andar=andar_formato)
            feitos[nome + sufixo] = str(saida / f"{nome}{sufixo}.mp4")
            feitos["render_s"] += r.get("segundos") or 0

    if estilo == "2-5d":
        await render_25d(formatos)
        formatos = ()
    for nome in formatos:
        f = pares[nome]
        quadros = render_formato(roteiro, linha, personagens, f,
                                 episodio_id=episodio_id, pasta=pasta)
        destino = saida / f"{nome}.mp4"
        await trava.em_thread(montagem.montar_video, quadros, trilha, destino)
        feitos[nome] = str(destino)

    if apenas_video:
        return feitos

    if estilo == "ambos":
        # a versão 2,5D do MESMO áudio fica ao lado (short-outra.mp4); você escolhe qual publica
        try:
            await render_25d(tuple(f for f in pares if f in feitos), sufixo="-outra")
            gravar_versoes(saida, {"short": "2d", "outra": "2-5d"})
            feitos["outra_versao"] = True
        except Exception as erro:                  # sem o PC: fica só o 2D, e o trabalho avisa
            feitos["erro_25d"] = str(erro)[:120]

    # Conferência automática (ritmo, close, tela parada, buraco de som, volume)
    # antes da prévia chegar ao Julio. Nunca derruba a produção.
    # A linha do tempo fica gravada: o portal cruza o "degrau" da curva de
    # retenção com a fala que estava na tela naquele segundo.
    try:
        from . import analises
        analises.gravar_linha(saida, linha)
    except Exception as erro:
        print(f"    linha do tempo não gravada ({str(erro)[:60]})")
    if "short" in feitos:
        from . import conferencia_video
        try:
            laudo = await trava.em_thread(
                conferencia_video.conferir, linha, Path(feitos["short"]), trilha)
            conferencia_video.gravar(saida, laudo)
            feitos["conferencia"] = {"avisos": laudo["avisos"],
                                     "trocas_por_10s": laudo["ritmo"]["trocas_por_10s"],
                                     "pct_close": laudo["ritmo"]["pct_close"]}
            print(f"    conferência: {laudo['ritmo']['trocas_por_10s']} trocas/10 s, "
                  f"{laudo['ritmo']['pct_close'] * 100:.0f}% close, {laudo['avisos']} aviso(s)")
        except Exception as erro:
            print(f"    conferência não rodou ({str(erro)[:80]})")

    capas = await trava.em_thread(gerar_capas, roteiro, saida)
    feitos["capas"] = [str(c) for c in capas]

    # quadro0 separado, que é a capa no feed (no 2,5D: um quadro do próprio vídeo)
    if estilo == "2-5d":
        await trava.em_thread(_quadro_do_video, Path(feitos.get("short") or feitos.get("longo")), 0.5,
                                saida / "quadro0.png")
    else:
        f0 = pares.get("short", SHORT)
        q0 = await trava.em_thread(
            lambda: next(render_formato(roteiro, linha[:1], personagens, f0,
                                        episodio_id=episodio_id, pasta=pasta)))
        q0.save(saida / "quadro0.png")
    feitos["quadro0"] = str(saida / "quadro0.png")

    # Metadados prontos para colar no YouTube (ou para o publicar.py usar).
    (saida / "publicacao.json").write_text(
        json.dumps(metadados_publicacao(roteiro, feitos), ensure_ascii=False, indent=2),
        "utf-8")
    feitos["publicacao"] = str(saida / "publicacao.json")
    return feitos


def versoes(saida: Path) -> dict[str, Any] | None:
    """Qual estilo está no short.mp4 (o que vai ao ar) e qual está ao lado (short-outra.mp4)."""
    try:
        v = json.loads((saida / "versoes.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return v if (saida / "short-outra.mp4").exists() else None


def gravar_versoes(saida: Path, v: dict[str, Any]) -> None:
    config.gravar_json(saida / "versoes.json", v)


def trocar_versao(saida: Path, estilo: str) -> dict[str, Any]:
    """Põe a versão pedida no short.mp4 (e no longo.mp4); a outra fica ao lado. Nada é apagado."""
    v = versoes(saida)
    if not v:
        raise ValueError("Este episódio não tem duas versões.")
    if v["short"] == estilo:
        return v
    for nome in ("short", "longo"):
        a, b = saida / f"{nome}.mp4", saida / f"{nome}-outra.mp4"
        if a.exists() and b.exists():
            tmp = saida / f".{nome}-troca.mp4"
            a.replace(tmp)
            b.replace(a)
            tmp.replace(b)
    v = {"short": v["outra"], "outra": v["short"]}
    gravar_versoes(saida, v)
    return v


def _quadro_do_video(video: Path, segundo: float, destino: Path) -> None:
    import subprocess
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-ss", str(segundo), "-i", str(video),
                    "-frames:v", "1", str(destino)], check=True)


def produzir_sync(*a, **kw) -> dict[str, Any]:
    return asyncio.run(produzir(*a, **kw))
