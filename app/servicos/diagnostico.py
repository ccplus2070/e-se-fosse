"""Diagnóstico honesto: o que está funcionando de verdade, agora.

Em vez de a tela de Ajustes listar opções que podem não existir, cada item é
testado e devolve um estado: ok, aviso ou falta.
"""
from __future__ import annotations

import asyncio
import shutil
import subprocess
from typing import Any

import httpx

from .. import banco, config
from . import biblioteca_som


def _item(nome: str, estado: str, detalhe: str, **extra) -> dict[str, Any]:
    """estado: ok | aviso | falta"""
    return {"nome": nome, "estado": estado, "detalhe": detalhe, **extra}


# --------------------------------------------------------------------------- #
# Voz
# --------------------------------------------------------------------------- #

async def _voz() -> list[dict[str, Any]]:
    cfg = config.carregar()["voz"]
    itens = []

    # Chatterbox (principal): entonação de desenho na placa do PC; sem PC, o episódio sai no Edge
    from .voz import chatterbox_no_ar, url_chatterbox
    no_ar = await chatterbox_no_ar(0)
    itens.append(_item(
        "Chatterbox (voz de desenho)", "ok" if no_ar else "aviso",
        ("no ar no PC · a entonação de cada fala vem do roteiro (intensidade, ritmo, ênfase). Licença MIT."
         if no_ar else f"PC desligado ({url_chatterbox()}): o porteiro liga quando houver produção; "
                       "sem o PC, o episódio sai no Edge."),
        id="chatterbox", usavel=True))

    # Edge TTS: funciona se a biblioteca estiver instalada
    try:
        import edge_tts  # noqa: F401
        itens.append(_item(
            "Edge TTS", "ok",
            "3 vozes em pt-BR, variadas por tom e velocidade. Grátis, uso comercial livre.",
            id="edge", usavel=True))
    except ImportError:
        itens.append(_item("Edge TTS", "falta",
                           "pip install edge-tts", id="edge", usavel=False))

    # VoiceStudio: só se estiver respondendo
    base = cfg.get("base_url", "http://127.0.0.1:3900")
    chave = config.segredo("voicestudio")
    try:
        cab = {"authorization": f"Bearer {chave}"} if chave else {}
        async with httpx.AsyncClient(timeout=6) as c:
            r = await c.get(f"{base.rstrip('/')}/engines/tts", headers=cab)
        if r.status_code == 200:
            d = r.json()
            ativo = d.get("active", "")
            from .voz import nao_comercial as _nao_comercial
            nao_comercial = _nao_comercial(ativo)
            itens.append(_item(
                "VoiceStudio", "aviso" if nao_comercial else "ok",
                (f"no ar, mas o motor {ativo} é NÃO COMERCIAL: troque em Settings › Models"
                 if nao_comercial else f"no ar · motor {ativo}"),
                id="voicestudio", usavel=not nao_comercial))
        else:
            itens.append(_item("VoiceStudio", "falta",
                               f"respondeu HTTP {r.status_code} em {base}",
                               id="voicestudio", usavel=False))
    except Exception:
        itens.append(_item(
            "VoiceStudio", "falta",
            f"não está rodando em {base}. Para usar: suba o container no Docker "
            "e instale um motor comercial (CosyVoice 3 ou GPT-SoVITS).",
            id="voicestudio", usavel=False))

    # ElevenLabs: só com chave
    tem = config.tem_segredo("elevenlabs")
    itens.append(_item(
        "ElevenLabs", "ok" if tem else "falta",
        ("chave guardada. Lembre: o plano grátis NÃO permite uso comercial."
         if tem else "sem chave. A partir de US$ 6/mês para uso comercial."),
        id="elevenlabs", usavel=tem))
    return itens


# --------------------------------------------------------------------------- #
# Imagem
# --------------------------------------------------------------------------- #

def _imagem() -> list[dict[str, Any]]:
    itens = []
    if not config.tem_segredo("gemini"):
        itens.append(_item("Gemini", "falta", "sem chave. Ajustes › Chaves.",
                           id="gemini", usavel=False))
    else:
        try:
            from .imagem_ia import testar
            r = testar()
            from .imagem_ia import gasto_total
            g = gasto_total()
            itens.append(_item("Gemini", "ok" if r["ok"] else "aviso",
                               f"{r['detalhe']} · gasto: {g['detalhe']}",
                               id="gemini", usavel=r["ok"], gasto=g))
        except Exception as erro:
            itens.append(_item("Gemini", "aviso", str(erro)[:140],
                               id="gemini", usavel=False))

    # O ComfyUI é o caminho principal: o diagnóstico já diz qual modelo vai
    # entrar no render final e se a licença dele é comercial.
    url = config.carregar()["imagem"].get("comfyui_url", "")
    from . import pc_noturno
    if pc_noturno.ativo() and not pc_noturno.online():
        # PC desligado: o porteiro liga o ComfyUI quando houver desenho; não é para cair no Gemini
        modo = pc_noturno.controle().get("modo")
        itens.append(_item("ComfyUI local (grátis)", "aviso",
                           ("Docker do PC desligado em Ajustes: desenho espera na fila." if modo == "desligado"
                            else f"PC desligado ({url}): o porteiro liga o ComfyUI quando houver desenho."),
                           id="comfyui", usavel=True))
        url = None
    try:
        from . import comfyui
        if url is None:
            raise StopIteration
        caminho = comfyui.caminho_disponivel(final=True)
        itens.append(_item("ComfyUI local (grátis)", "ok" if caminho["ok"] else "falta",
                           caminho["detalhe"], id="comfyui", usavel=caminho["ok"]))
    except StopIteration:
        pass
    except Exception as erro:
        itens.append(_item("ComfyUI local (grátis)", "falta",
                           f"não está rodando em {url} ({str(erro)[:60]})",
                           id="comfyui", usavel=False))

    # desenho de reserva: sempre existe
    itens.append(_item("Desenho do estúdio (reserva)", "ok",
                       "bonecos simples, sem custo. Entram quando falta arte da IA.",
                       id="reserva", usavel=True))
    return itens


# --------------------------------------------------------------------------- #
# Roteiro
# --------------------------------------------------------------------------- #

def _roteiro() -> list[dict[str, Any]]:
    itens = []
    claude = shutil.which("claude")
    itens.append(_item(
        "Claude Code", "ok" if claude else "falta",
        f"usa a sua assinatura · {claude}" if claude else "comando `claude` não está no PATH",
        id="cli", usavel=bool(claude)))

    gratis = config.tem_segredo("gemini_gratis")
    tem_g = gratis or config.tem_segredo("gemini")
    itens.append(_item("Gemini", "ok" if tem_g else "falta",
                       ("chave do plano grátis guardada" if gratis else "mesma chave dos desenhos, já guardada")
                       if tem_g else "sem chave",
                       id="gemini", usavel=tem_g))

    tem_d = config.tem_segredo("deepseek")
    itens.append(_item("DeepSeek", "ok" if tem_d else "falta",
                       "chave guardada · barato" if tem_d else "sem chave (opcional)",
                       id="deepseek", usavel=tem_d))

    tem_x = config.tem_segredo("xai")
    itens.append(_item("Grok (xAI)", "ok" if tem_x else "falta",
                       "chave guardada · a mesma do Radar do X" if tem_x else "sem chave (opcional)",
                       id="grok", usavel=tem_x))

    tem_a = config.tem_segredo("anthropic")
    itens.append(_item("Anthropic API", "ok" if tem_a else "falta",
                       "chave guardada" if tem_a else "sem chave (opcional)",
                       id="api", usavel=tem_a))
    return itens


# --------------------------------------------------------------------------- #
# Produção
# --------------------------------------------------------------------------- #

def _producao() -> list[dict[str, Any]]:
    itens = []
    try:
        from .montagem import ffmpeg
        exe = ffmpeg()
        r = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=20)
        versao = (r.stdout or "").splitlines()[0][:60] if r.stdout else "ok"
        itens.append(_item("ffmpeg", "ok", versao, id="ffmpeg", usavel=True))
    except Exception as erro:
        itens.append(_item("ffmpeg", "falta", str(erro)[:120], id="ffmpeg", usavel=False))

    som = biblioteca_som.situacao()
    itens.append(_item(
        "Biblioteca de som", "ok" if som["completo"] else "aviso",
        (f"{len(som['prontos'])} de {som['total']} sons, todos nossos"
         if som["completo"] else f"faltam {len(som['faltando'])} de {som['total']}"),
        id="som", usavel=som["completo"]))

    personagens = 0
    com_arte = 0
    with banco.conectar() as con:
        for p in con.execute("SELECT nome FROM personagem").fetchall():
            personagens += 1
            from .produtor import apelido
            pasta = config.PERSONAGENS / apelido(p["nome"])
            if pasta.exists() and any(
                    x for x in pasta.glob("*.png") if not x.name.startswith("desenho-")):
                com_arte += 1
    itens.append(_item(
        "Elenco desenhado", "ok" if com_arte == personagens else "aviso",
        f"{com_arte} de {personagens} personagens com desenho",
        id="elenco", usavel=com_arte > 0))

    cen = len(list(config.CENARIOS.glob("*.png"))) if config.CENARIOS.exists() else 0
    itens.append(_item("Cenários", "ok" if cen >= 6 else "aviso",
                       f"{cen} cenários prontos", id="cenarios", usavel=cen > 0))

    seqs = 0
    if config.PERSONAGENS.exists():
        seqs = len(list(config.PERSONAGENS.glob("*/seq-*-1.png")))
    itens.append(_item(
        "Sequências de movimento", "ok" if seqs else "aviso",
        f"{seqs} ações animadas (andar, erguer o braço, levar susto)"
        if seqs else "nenhuma: rode `python gerar_movimento.py`",
        id="movimento", usavel=seqs > 0))
    return itens


# --------------------------------------------------------------------------- #
# YouTube
# --------------------------------------------------------------------------- #

def _youtube() -> list[dict[str, Any]]:
    cfg = config.carregar()["youtube"]
    # O publicar.py guarda o OAuth em dados/youtube-token.json, não no cofre:
    # olhar só o cofre dizia "não conectado" mesmo com o upload funcionando.
    tem_token = (config.DADOS / "youtube-token.json").exists()
    conectado = (bool(cfg.get("conectado")) and config.tem_segredo("youtube")) or tem_token
    auditado = bool(cfg.get("auditoria_aprovada"))
    extra = [] if not conectado else [_item(
        "Auditoria da API", "ok" if auditado else "aviso",
        "aprovada: upload público liberado" if auditado else
        "pendente: todo upload fica PRIVADO até o Google aprovar (o publicar.py "
        "recusa --publico até lá)", id="auditoria", usavel=auditado)]
    return extra + [_item(
        "Upload automático", "ok" if conectado else "falta",
        "canal conectado" if conectado else
        "não conectado. Precisa de um projeto no Google Cloud com a YouTube Data API "
        "e da auditoria aprovada para publicar vídeo público.",
        id="youtube", usavel=conectado)]


# Custos e trava
# --------------------------------------------------------------------------- #

def _custos() -> list[dict[str, Any]]:
    from . import gastos, trava

    r = gastos.resumo()
    teto = r["teto_dia_usd"]
    perto = teto > 0 and r["hoje_usd"] >= 0.8 * teto
    itens = [_item(
        "Gasto com imagem hoje", "aviso" if perto or teto <= 0 else "ok",
        (f"US$ {r['hoje_usd']:.2f} de US$ {teto:.2f} (estimado)" if teto > 0 else
         f"US$ {r['hoje_usd']:.2f} hoje, SEM teto: defina imagem.teto_usd_dia em Ajustes"),
        id="gastos", usavel=True, total_usd=r["total_usd"])]
    ocupado = trava.quem_esta_usando()
    itens.append(_item(
        "Trabalho pesado", "aviso" if ocupado else "ok",
        (f"ocupado: {ocupado.get('descricao', '?')} desde {ocupado.get('desde', '?')}"
         if ocupado else "livre: pode produzir"),
        id="trava", usavel=not ocupado))
    return itens


# --------------------------------------------------------------------------- #

async def tudo() -> dict[str, Any]:
    cfg = config.carregar()
    # _imagem, _roteiro e _producao fazem rede e subprocess SÍNCRONOS (Gemini,
    # ComfyUI, ffmpeg -version). Rodando direto aqui, o painel inteiro
    # congelava por até ~30 s a cada abertura de Ajustes; em thread, não.
    imagem, roteiro, producao, custos = await asyncio.gather(
        asyncio.to_thread(_imagem), asyncio.to_thread(_roteiro),
        asyncio.to_thread(_producao), asyncio.to_thread(_custos))
    grupos = {
        "voz": {"titulo": "Voz", "escolhido": cfg["voz"]["provedor"], "itens": await _voz()},
        "imagem": {"titulo": "Desenho", "escolhido": cfg["imagem"]["provedor"],
                   "itens": imagem},
        "roteiro": {"titulo": "Roteiro", "escolhido": cfg["roteiro"]["provedor"],
                    "itens": roteiro},
        "producao": {"titulo": "Produção", "escolhido": "", "itens": producao},
        "custos": {"titulo": "Custos", "escolhido": "", "itens": custos},
        "youtube": {"titulo": "YouTube", "escolhido": "", "itens": _youtube()},
    }
    problemas = sum(1 for g in grupos.values() for i in g["itens"]
                    if i["estado"] == "falta" and i.get("id") == g["escolhido"])
    return {"grupos": grupos, "problemas": problemas, "canal": cfg["canal"],
            "roteiro": cfg["roteiro"], "voz": cfg["voz"], "imagem": cfg["imagem"]}
