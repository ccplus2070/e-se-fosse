"""Geração de voz, com provedores trocáveis.

Todos falam o mesmo "dialeto" da API do ElevenLabs, então o painel não muda
quando você troca de provedor:

  voicestudio  VoiceStudio rodando na sua máquina, com motor comercial dentro
               (Chatterbox pt-BR ou Qwen3-TTS). Grátis. É o padrão.
  elevenlabs   API oficial. Precisa de plano pago para uso comercial.
  edge         Vozes prontas da Microsoft. Grátis, não clona, só 3 em pt-BR.
               Serve para rascunho rápido e para conferir o tempo das falas.

O perfil de voz de cada personagem vem do elenco_audio, que decide sozinho.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

import httpx

from .. import config
from .elenco_audio import PerfilVoz, escolher_perfil

# As únicas vozes pt-BR que o edge-tts oferece hoje (conferido em 29/11/2026).
EDGE_PT_BR = {
    "masculino": "pt-BR-AntonioNeural",
    "feminino": "pt-BR-FranciscaNeural",
    "neutro": "pt-BR-ThalitaMultilingualNeural",
}

# Motores cujos pesos não permitem uso comercial: o painel recusa no render final.
MOTORES_BLOQUEADOS = {"omnivoice", "f5-tts", "f5tts", "xtts", "xtts-v2"}


class ErroVoz(RuntimeError):
    pass


def _cfg() -> dict[str, Any]:
    return config.carregar()["voz"]


def conferir_licenca(modelo: str) -> None:
    cfg = _cfg()
    if not cfg.get("bloquear_nao_comercial", True):
        return
    alvo = (modelo or "").lower()
    if any(b in alvo for b in MOTORES_BLOQUEADOS):
        raise ErroVoz(
            f"O motor '{modelo}' tem licença não comercial e o canal é monetizado. "
            "Troque para Chatterbox pt-BR (MIT) ou Qwen3-TTS (Apache 2.0) em Ajustes."
        )


# --------------------------------------------------------------------------- #
# Provedores
# --------------------------------------------------------------------------- #

async def _falar_elevenlabs_api(texto: str, voice_id: str, perfil: PerfilVoz,
                                destino: Path, base_url: str, chave: str | None,
                                modelo: str) -> Path:
    """API do ElevenLabs oficial."""
    conferir_licenca(modelo)
    cabecalhos = {"accept": "audio/mpeg", "content-type": "application/json"}
    if chave:
        cabecalhos["xi-api-key"] = chave
    corpo = {
        "text": texto,
        "model_id": modelo,
        "voice_settings": {
            "stability": perfil.estabilidade,
            "similarity_boost": 0.8,
            "style": perfil.exagero,
            "use_speaker_boost": True,
            "speed": perfil.velocidade,
        },
    }
    url = f"{base_url.rstrip('/')}/v1/text-to-speech/{voice_id}"
    async with httpx.AsyncClient(timeout=180) as cliente:
        try:
            resposta = await cliente.post(url, headers=cabecalhos, json=corpo)
        except httpx.ConnectError as erro:
            raise ErroVoz(f"Não consegui falar com o ElevenLabs em {base_url}.") from erro
    if resposta.status_code >= 400:
        raise ErroVoz(f"ElevenLabs respondeu {resposta.status_code}: {resposta.text[:300]}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(resposta.content)
    return destino


async def _falar_voicestudio(texto: str, voice_id: str, perfil: PerfilVoz,
                             destino: Path, base_url: str, chave: str | None) -> Path:
    """VoiceStudio: API compatível com a da OpenAI (/v1/audio/speech)."""
    cabecalhos = {"content-type": "application/json"}
    if chave:
        cabecalhos["authorization"] = f"Bearer {chave}"
    corpo = {
        "model": "tts-1",
        "input": texto,
        "voice": voice_id or "alloy",
        "response_format": "mp3",
        # o VoiceStudio aceita a velocidade da OpenAI; o tom vem do perfil da voz
        "speed": max(0.25, min(4.0, perfil.velocidade)),
    }
    url = f"{base_url.rstrip('/')}/v1/audio/speech"
    async with httpx.AsyncClient(timeout=300) as cliente:
        try:
            resposta = await cliente.post(url, headers=cabecalhos, json=corpo)
        except httpx.ConnectError as erro:
            raise ErroVoz(
                f"Não consegui falar com o VoiceStudio em {base_url}. "
                "Ele está rodando? (Ajustes › Voz)") from erro
    if resposta.status_code >= 400:
        raise ErroVoz(f"VoiceStudio respondeu {resposta.status_code}: {resposta.text[:300]}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(resposta.content)
    return destino


async def motor_ativo(base_url: str, chave: str | None) -> dict[str, Any]:
    """Qual motor o VoiceStudio está usando, e se ele serve para canal monetizado."""
    cabecalhos = {"authorization": f"Bearer {chave}"} if chave else {}
    async with httpx.AsyncClient(timeout=20) as cliente:
        r = await cliente.get(f"{base_url.rstrip('/')}/engines/tts", headers=cabecalhos)
    if r.status_code >= 400:
        raise ErroVoz(f"Não consegui ler os motores ({r.status_code}).")
    d = r.json()
    ativo = d.get("active", "")
    comerciais = []
    for b in d.get("backends", []):
        nome = (b.get("display_name") or "").lower()
        if b.get("available") and not any(x in b["id"] for x in MOTORES_BLOQUEADOS):
            comerciais.append(b["id"])
        elif any(lic in nome for lic in ("apache", "mit", "bsd")) and b.get("supports_cloning"):
            comerciais.append(f"{b['id']} (precisa instalar)")
    return {"ativo": ativo, "modelo": d.get("active_model", ""),
            "comercial": not any(x in ativo for x in MOTORES_BLOQUEADOS),
            "opcoes_comerciais": comerciais[:8]}


async def _falar_edge(texto: str, perfil: PerfilVoz, destino: Path) -> Path:
    import edge_tts

    voz = EDGE_PT_BR.get(perfil.sexo, EDGE_PT_BR["neutro"])
    # edge-tts aceita variação de tom e velocidade em porcentagem/Hz.
    taxa = f"{int(round((perfil.velocidade - 1) * 100)):+d}%"
    tom = f"{int(round(perfil.altura * 12)):+d}Hz"
    destino.parent.mkdir(parents=True, exist_ok=True)
    fala = edge_tts.Communicate(texto, voz, rate=taxa, pitch=tom)
    await fala.save(str(destino))
    return destino


async def falar(texto: str, perfil: PerfilVoz, destino: Path,
                voice_id: str = "", provedor: str | None = None) -> dict[str, Any]:
    """Gera um arquivo de áudio para uma fala. Devolve o que foi usado."""
    if not (texto or "").strip():
        raise ErroVoz("Fala vazia.")
    cfg = _cfg()
    provedor = provedor or cfg["provedor"]

    if provedor == "edge":
        caminho = await _falar_edge(texto, perfil, destino)
        return {"provedor": "edge", "voz": EDGE_PT_BR.get(perfil.sexo), "arquivo": str(caminho),
                "aviso": "Voz de rascunho: só 3 vozes em pt-BR e sem clonagem."}

    if provedor == "elevenlabs":
        chave = config.segredo("elevenlabs")
        if not chave:
            raise ErroVoz("Falta a chave do ElevenLabs. Ajustes › Voz › Chave.")
        caminho = await _falar_elevenlabs_api(
            texto, voice_id or "Rachel", perfil, destino,
            "https://api.elevenlabs.io", chave, cfg.get("modelo_elevenlabs", "eleven_multilingual_v2"))
        return {"provedor": "elevenlabs", "voz": voice_id, "arquivo": str(caminho)}

    try:
        caminho = await _falar_voicestudio(
            texto, voice_id, perfil, destino,
            cfg["base_url"], config.segredo("voicestudio"))
    except ErroVoz as erro:
        # O VoiceStudio não está no ar. Em vez de derrubar a produção no meio,
        # o estúdio cai no Edge TTS e avisa. A voz fica mais simples, mas sai.
        if not cfg.get("cair_para_edge", True):
            raise
        caminho = await _falar_edge(texto, perfil, destino.with_suffix(".mp3"))
        return {"provedor": "edge", "arquivo": str(caminho),
                "aviso": f"VoiceStudio fora do ar, usei o Edge TTS. ({str(erro)[:80]})"}
    return {"provedor": "voicestudio", "voz": voice_id or perfil.rotulo,
            "modelo": cfg["modelo"], "arquivo": str(caminho)}


def falar_sync(texto: str, perfil: PerfilVoz, destino: Path, **kw) -> dict[str, Any]:
    return asyncio.run(falar(texto, perfil, destino, **kw))


# --------------------------------------------------------------------------- #
# Banco de vozes
# --------------------------------------------------------------------------- #

async def criar_voz_por_descricao(nome: str, descricao: str) -> dict[str, Any]:
    """Cria uma voz nova a partir de uma descrição em texto.

    Nenhuma pessoa real é clonada: a voz nasce do texto e o áudio gerado vira
    o arquivo de referência daquele personagem.
    """
    cfg = _cfg()
    if cfg["provedor"] == "edge":
        raise ErroVoz("O edge-tts não cria vozes novas. Troque para VoiceStudio em Ajustes.")

    base = (cfg["base_url"] if cfg["provedor"] == "voicestudio" else "https://api.elevenlabs.io")
    if cfg["provedor"] == "voicestudio":
        return await _criar_voz_voicestudio(nome, descricao, base,
                                            config.segredo("voicestudio"))
    chave = config.segredo("elevenlabs" if cfg["provedor"] == "elevenlabs" else "voicestudio")
    cabecalhos = {"content-type": "application/json"}
    if chave:
        cabecalhos["xi-api-key"] = chave

    destino = config.VOZES / f"{_apelido(nome)}.wav"
    destino.parent.mkdir(parents=True, exist_ok=True)
    corpo = {"voice_description": descricao, "text":
             "Oi! Essa é a minha voz. Vou contar uma história bem engraçada pra você agora."}
    async with httpx.AsyncClient(timeout=240) as cliente:
        try:
            r = await cliente.post(f"{base.rstrip('/')}/v1/text-to-voice/create-previews",
                                   headers=cabecalhos, json=corpo)
        except httpx.ConnectError as erro:
            raise ErroVoz(f"Não consegui falar com o provedor em {base}.") from erro
    if r.status_code >= 400:
        raise ErroVoz(f"Criação de voz falhou ({r.status_code}): {r.text[:300]}")

    dados = r.json()
    previas = dados.get("previews") or []
    if not previas:
        raise ErroVoz("O provedor não devolveu nenhuma prévia de voz.")
    import base64
    destino.write_bytes(base64.b64decode(previas[0]["audio_base_64"]))
    return {"nome": nome, "arquivo": str(destino), "voice_id": previas[0].get("generated_voice_id", ""),
            "descricao": descricao, "origem": "criada", "comercial": True}


async def _criar_voz_voicestudio(nome: str, descricao: str, base: str,
                                 chave: str | None) -> dict[str, Any]:
    """Cria um perfil de voz no VoiceStudio a partir de uma descrição em texto."""
    cabecalhos = {"content-type": "application/json"}
    if chave:
        cabecalhos["authorization"] = f"Bearer {chave}"
    corpo = {"name": nome, "description": descricao, "instruct": descricao,
             "language": "Portuguese", "kind": "design"}
    async with httpx.AsyncClient(timeout=300) as cliente:
        try:
            r = await cliente.post(f"{base.rstrip('/')}/profiles",
                                   headers=cabecalhos, json=corpo)
        except httpx.ConnectError as erro:
            raise ErroVoz(f"VoiceStudio fora do ar em {base}.") from erro
    if r.status_code >= 400:
        raise ErroVoz(f"Criação de voz falhou ({r.status_code}): {r.text[:200]}")
    dados = r.json() if r.content else {}
    return {"nome": nome, "voice_id": str(dados.get("id", "")),
            "descricao": descricao, "origem": "criada", "comercial": True,
            "arquivo": ""}


def _apelido(texto: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9]+", "-", (texto or "voz").strip().lower()).strip("-")
    return base or "voz"


async def escalar_personagem(personagem: dict[str, Any]) -> dict[str, Any]:
    """Decide o perfil, cria a voz se ainda não existir e devolve tudo pronto.

    É o que faz o app escalar a voz sozinho: você cadastra o personagem e ele
    já sai com voz, sem você escolher nada.
    """
    perfil = escolher_perfil(personagem)
    arquivo = config.VOZES / f"{_apelido(personagem.get('nome', ''))}.wav"
    resultado: dict[str, Any] = {"perfil": perfil.como_dict(), "arquivo": str(arquivo)}
    if arquivo.exists():
        resultado["estado"] = "ja_existia"
        return resultado
    try:
        criada = await criar_voz_por_descricao(personagem.get("nome", "voz"), perfil.descricao)
        resultado.update(criada)
        resultado["estado"] = "criada"
    except ErroVoz as erro:
        resultado["estado"] = "pendente"
        resultado["erro"] = str(erro)
    return resultado


async def testar_provedor() -> dict[str, Any]:
    """Diz se o provedor de voz está no ar, para a tela de Ajustes."""
    cfg = _cfg()
    if cfg["provedor"] == "edge":
        return {"ok": True, "provedor": "edge", "detalhe": "Rascunho, 3 vozes pt-BR, sem clonagem."}
    if cfg["provedor"] == "voicestudio":
        base = cfg["base_url"]
        chave = config.segredo("voicestudio")
        try:
            motor = await motor_ativo(base, chave)
        except Exception:
            return {
                "ok": False, "provedor": "voicestudio",
                "detalhe": f"O VoiceStudio não está rodando em {base}. "
                           "Abra o programa, ou troque para o Edge TTS.",
                "sugestao": "edge",
            }
        if motor["comercial"]:
            detalhe = f"no ar · motor {motor['ativo']} ({motor['modelo']})"
        else:
            opcoes = ", ".join(motor["opcoes_comerciais"]) or "nenhuma instalada"
            detalhe = (f"no ar, MAS o motor {motor['ativo']} é NÃO COMERCIAL. "
                       f"Troque em Settings › Models. Opções: {opcoes}")
        return {"ok": motor["comercial"], "provedor": "voicestudio",
                "detalhe": detalhe, "motor": motor["ativo"]}

    base = "https://api.elevenlabs.io"
    chave = config.segredo("elevenlabs")
    cabecalhos = {"xi-api-key": chave} if chave else {}
    async with httpx.AsyncClient(timeout=15) as cliente:
        try:
            r = await cliente.get(f"{base.rstrip('/')}/v1/voices", headers=cabecalhos)
        except Exception:
            if cfg["provedor"] == "voicestudio":
                return {
                    "ok": False, "provedor": "voicestudio",
                    "detalhe": f"O VoiceStudio não está rodando em {base}. "
                               "Abra o programa, ou troque para o Edge TTS.",
                    "sugestao": "edge",
                }
            return {"ok": False, "provedor": cfg["provedor"],
                    "detalhe": "Sem resposta do provedor."}
    if r.status_code >= 400:
        return {"ok": False, "provedor": cfg["provedor"], "detalhe": f"HTTP {r.status_code}"}
    try:
        vozes = r.json().get("voices", [])
    except Exception:
        vozes = []
    return {"ok": True, "provedor": cfg["provedor"], "vozes": len(vozes),
            "detalhe": f"{len(vozes)} vozes disponíveis"}
