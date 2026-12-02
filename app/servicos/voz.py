"""Geração de voz, com provedores trocáveis.

Todos falam o mesmo "dialeto" da API do ElevenLabs, então o painel não muda
quando você troca de provedor:

  voicestudio  VoiceStudio rodando na sua máquina, com motor comercial dentro
               (Chatterbox pt-BR ou Qwen3-TTS). Grátis. É o padrão.
  elevenlabs   API oficial. Precisa de plano pago para uso comercial.
  edge         Vozes prontas da Microsoft em português, incluindo multilíngues.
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

# Padrões automáticos. As vozes multilíngues são escolhas manuais.
EDGE_PT_BR = {
    "masculino": "pt-BR-AntonioNeural",
    "feminino": "pt-BR-FranciscaNeural",
    "neutro": "pt-BR-FranciscaNeural",
}

VOZES_EDGE = {
    "pt-BR-AntonioNeural": "Antonio",
    "pt-BR-FranciscaNeural": "Francisca",
    "pt-BR-ThalitaMultilingualNeural": "Thalita",
    "en-US-AndrewMultilingualNeural": "Andrew",
    "en-US-AvaMultilingualNeural": "Ava",
    "en-US-BrianMultilingualNeural": "Brian",
    "en-US-EmmaMultilingualNeural": "Emma",
}


def voz_edge_do_perfil(perfil: PerfilVoz) -> str:
    if perfil.voz_edge in VOZES_EDGE:
        return perfil.voz_edge
    return EDGE_PT_BR.get(perfil.sexo, EDGE_PT_BR["neutro"])


# O automático usa só as vozes brasileiras "puras". As multilíngues (Thalita, Andrew, Ava, Brian,
# Emma) detectam o idioma sozinhas e escorregavam para o espanhol no meio da fala (o narrador do
# episódio 9): continuam disponíveis, mas só como escolha manual no Elenco. Quem divide a mesma voz
# ganha um tom um pouco diferente (tons_do_elenco), para mãe, vizinho e amigo não soarem iguais.
VOZES_POR_SEXO = {
    "masculino": ["pt-BR-AntonioNeural"],
    "feminino": ["pt-BR-FranciscaNeural"],
    "neutro": ["pt-BR-FranciscaNeural", "pt-BR-AntonioNeural"],
}
# variação de tom (em "altura" do perfil; 1 = 12 Hz) para quem repete a mesma voz, na ordem
VARIACOES_TOM = [0.0, 1.5, -1.0, 2.5, -2.0, 3.5, 0.75, -0.5]


def vozes_do_elenco(personagens: dict[str, dict]) -> dict[str, str]:
    """Uma voz do Edge por personagem, estável e sem repetir enquanto houver opção.

    Quem já tem `voz_edge` gravado no elenco (escolha sua, no painel) mantém a voz.
    O resto recebe o timbre do sexo/idade — criança começa pela mais aguda — e, se a
    paleta acabar, repete a menos usada para nenhum personagem ficar sem voz.
    """
    alvo: dict[str, str] = {}
    usadas: set[str] = set()
    nomes = sorted(n for n in personagens if n)
    for nome in nomes:                       # a voz fixada à mão ganha de tudo
        fixa = str((personagens.get(nome) or {}).get("voz_edge") or "")
        if fixa in VOZES_EDGE and fixa not in usadas:
            alvo[nome] = fixa
            usadas.add(fixa)
    for nome in nomes:
        if nome in alvo:
            continue
        perfil = escolher_perfil(personagens.get(nome) or {"nome": nome})
        preferidas = list(VOZES_POR_SEXO.get(perfil.sexo, VOZES_POR_SEXO["neutro"]))
        escolhida = next((v for v in preferidas if v not in usadas), None)
        if escolhida is None:                # elenco maior que a paleta: repete a menos usada
            contagem = {v: sum(1 for x in alvo.values() if x == v) for v in preferidas}
            escolhida = min(contagem, key=lambda v: (contagem[v], preferidas.index(v)))
        alvo[nome] = escolhida
        usadas.add(escolhida)
    return alvo


def tons_do_elenco(vozes: dict[str, str]) -> dict[str, float]:
    """Quem divide a mesma voz ganha um tom diferente (estável: mesma ordem de nomes)."""
    vistos: dict[str, int] = {}
    saida = {}
    for nome in sorted(vozes):
        n = vistos.get(vozes[nome], 0)
        vistos[vozes[nome]] = n + 1
        saida[nome] = VARIACOES_TOM[n % len(VARIACOES_TOM)]
    return saida


# Motores cujos pesos não permitem uso comercial: o painel recusa no render final.
MOTORES_BLOQUEADOS = {"omnivoice", "f5-tts", "f5tts", "f5", "xtts", "xtts-v2"}


def motores_bloqueados() -> set[str]:
    """A lista fixa MAIS a de Ajustes (voz.modelos_nao_comerciais).

    Antes a lista de Ajustes era gravada mas ninguém lia: acrescentar um motor
    lá não bloqueava nada. Agora as duas valem, aqui e no diagnóstico.
    """
    extra = {str(m).lower() for m in (_cfg().get("modelos_nao_comerciais") or []) if m}
    return MOTORES_BLOQUEADOS | extra


def nao_comercial(motor: str) -> bool:
    alvo = (motor or "").lower()
    return any(b in alvo for b in motores_bloqueados())


class ErroVoz(RuntimeError):
    pass


def _cfg() -> dict[str, Any]:
    return config.carregar()["voz"]


def conferir_licenca(modelo: str) -> None:
    cfg = _cfg()
    if not cfg.get("bloquear_nao_comercial", True):
        return
    if nao_comercial(modelo):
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
        if b.get("available") and not nao_comercial(b["id"]):
            comerciais.append(b["id"])
        elif any(lic in nome for lic in ("apache", "mit", "bsd")) and b.get("supports_cloning"):
            comerciais.append(f"{b['id']} (precisa instalar)")
    return {"ativo": ativo, "modelo": d.get("active_model", ""),
            "comercial": not nao_comercial(ativo),
            "opcoes_comerciais": comerciais[:8]}


# Limites do tom no Edge TTS. Abaixo de ~-30 Hz a voz do Antonio vira "monstro" (o Seu Jorge
# saía com -156 Hz); acima de ~+150 Hz vira esquilo. Voz de idoso: grave e devagar, mas humana.
EDGE_HZ_GRAVE, EDGE_HZ_AGUDO = -30, 150


def tom_edge_hz(altura: float) -> int:
    return int(max(EDGE_HZ_GRAVE, min(EDGE_HZ_AGUDO, round(altura * 12))))


async def _falar_edge(texto: str, perfil: PerfilVoz, destino: Path) -> Path:
    import edge_tts

    voz = voz_edge_do_perfil(perfil)
    # edge-tts aceita variação de tom e velocidade em porcentagem/Hz.
    taxa = f"{int(round((perfil.velocidade - 1) * 100)):+d}%"
    tom = f"{tom_edge_hz(perfil.altura):+d}Hz"
    destino.parent.mkdir(parents=True, exist_ok=True)
    fala = edge_tts.Communicate(texto, voz, rate=taxa, pitch=tom)
    try:
        await asyncio.wait_for(fala.save(str(destino)), timeout=35)
    except Exception as erro:
        raise ErroVoz("O Edge TTS não conseguiu gerar o áudio. Verifique a conexão do estúdio e tente de novo.") from erro
    return destino


# --------------------------------------------------------------------------- #
# Chatterbox (voz principal): entonação de desenho animado, decidida pelo roteiro
# --------------------------------------------------------------------------- #
# O roteiro diz, para cada fala: intensidade (1 contido .. 5 explosão), ritmo (lento|normal|rapido) e
# a palavra de ênfase. O Chatterbox reage ao "exagero" e a palavras em MAIÚSCULA e à pontuação.
EXAGERO_DA_INTENSIDADE = {1: 0.35, 2: 0.5, 3: 0.7, 4: 0.95, 5: 1.25}
INTENSIDADE_DA_EMOCAO = {"panico": 5, "susto": 5, "surpresa": 4, "bravo": 4, "empolgado": 4,
                         "feliz": 3, "falando": 3, "neutro": 2, "triste": 2}
CFG_DO_RITMO = {"rapido": 0.3, "normal": 0.5, "lento": 0.65}
TEMPO_DO_RITMO = {"rapido": 1.12, "normal": 1.0, "lento": 0.88}


def entonacao_da_fala(fala: dict[str, Any] | None, emocao: str = "neutro") -> dict[str, Any]:
    """intensidade/ritmo/ênfase do roteiro (ou da emoção, quando o roteiro não diz)."""
    fala = fala or {}
    try:
        intensidade = int(fala.get("intensidade") or 0)
    except (TypeError, ValueError):
        intensidade = 0
    if not 1 <= intensidade <= 5:
        intensidade = INTENSIDADE_DA_EMOCAO.get(str(emocao or "neutro").lower(), 3)
    ritmo = str(fala.get("ritmo") or "normal").lower()
    if ritmo not in CFG_DO_RITMO:
        ritmo = "normal"
    return {"intensidade": intensidade, "ritmo": ritmo, "enfase": str(fala.get("enfase") or "").strip()[:30]}


def texto_com_enfase(texto: str, enfase: str) -> str:
    """A palavra da ênfase vai em MAIÚSCULA (o Chatterbox "estoura" nela)."""
    if not enfase:
        return texto
    import re
    return re.sub(rf"(?i)\b({re.escape(enfase)})\b", lambda m: m.group(1).upper(), texto, count=1)


def url_chatterbox() -> str:
    import os
    return (os.environ.get("ESTUDIO_CHATTERBOX_URL") or "http://127.0.0.1:8192").rstrip("/")


async def chatterbox_no_ar(espera_s: int = 0) -> bool:
    """Confere o serviço do PC; com espera, pede o PC ao porteiro e aguarda ele ligar."""
    import time
    fim = time.monotonic() + espera_s
    while True:
        try:
            async with httpx.AsyncClient(timeout=5) as cli:
                if (await cli.get(f"{url_chatterbox()}/saude")).status_code == 200:
                    return True
        except Exception:
            pass
        if time.monotonic() >= fim:
            return False
        try:
            from . import pc_noturno
            pc_noturno.pedir_pc("voz (Chatterbox)", ("voz",))
        except Exception:
            pass
        await asyncio.sleep(10)


def referencia_do_personagem(perfil: PerfilVoz) -> Path:
    return config.VOZES / f"{_apelido(perfil.rotulo)}.wav"


async def _garantir_referencia(perfil: PerfilVoz) -> Path:
    """O timbre vem da referência do Elenco; sem ela, nasce uma do Edge com o tom do personagem."""
    ref = referencia_do_personagem(perfil)
    if ref.is_file():
        return ref
    ref.parent.mkdir(parents=True, exist_ok=True)
    tmp = ref.with_suffix(".tmp.mp3")
    await _falar_edge("Oi! Esse é o meu jeito de falar, todo dia, com a turma inteira da escola.", perfil, tmp)
    from . import montagem
    montagem.mp3_para_wav(tmp, ref)
    tmp.unlink(missing_ok=True)
    return ref


async def _falar_chatterbox(texto: str, perfil: PerfilVoz, destino: Path,
                            entonacao: dict[str, Any] | None = None) -> Path:
    import base64
    ent = entonacao or entonacao_da_fala(None)
    ref = await _garantir_referencia(perfil)
    corpo = {"texto": texto_com_enfase(texto, ent.get("enfase", "")), "idioma": "pt",
             "referencia": base64.b64encode(ref.read_bytes()).decode("ascii"),
             "exagero": EXAGERO_DA_INTENSIDADE.get(int(ent.get("intensidade", 3)), 0.7) + float(ent.get("ajuste", 0)),
             "cfg": CFG_DO_RITMO.get(ent.get("ritmo", "normal"), 0.5)}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120)) as cli:
            r = await cli.post(f"{url_chatterbox()}/falar", json=corpo)
    except httpx.HTTPError as erro:
        raise ErroVoz(f"A voz do PC (Chatterbox) não respondeu: {type(erro).__name__}") from erro
    if r.status_code != 200 or not r.content:
        raise ErroVoz(f"A voz do PC (Chatterbox) falhou: {r.status_code} {r.text[:200]}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    bruto = destino.with_suffix(".chatterbox.wav")
    bruto.write_bytes(r.content)
    # ritmo e velocidade do personagem: atempo (sem mudar o tom, que já vem da referência)
    tempo = max(0.75, min(1.35, TEMPO_DO_RITMO.get(ent.get("ritmo", "normal"), 1.0) * max(0.85, min(1.25, perfil.velocidade))))
    import subprocess
    import imageio_ffmpeg
    await asyncio.to_thread(subprocess.run, [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-i", str(bruto),
                                             "-filter:a", f"atempo={tempo:.3f}", str(destino)], check=True)
    bruto.unlink(missing_ok=True)
    return destino


async def provedor_do_episodio(rascunho: bool) -> dict[str, Any]:
    """Decide UMA vez, antes da primeira fala, a voz do episódio inteiro.

    Por que antes: o VoiceStudio reinicia em laço. Testando fala por fala, uma
    fala saía no VoiceStudio e a seguinte no Edge, e o personagem trocava de
    voz no meio do vídeo. E no render final o motor ativo tem de ser
    comercial (regra 19); o padrão do VoiceStudio não é.
    """
    cfg = _cfg()
    provedor = cfg.get("provedor", "edge")
    if provedor == "edge":
        return {"provedor": "edge", "comercial": True, "motor": "edge-tts", "aviso": ""}
    if provedor == "chatterbox":
        # o PC liga sozinho (porteiro); sem PC, o episódio inteiro sai no Edge (nenhum personagem troca de voz no meio)
        if await chatterbox_no_ar(espera_s=int(cfg.get("espera_pc_s", 240))):
            return {"provedor": "chatterbox", "comercial": True, "motor": "chatterbox-multilingual (MIT)", "aviso": ""}
        if not cfg.get("cair_para_edge", True):
            raise ErroVoz("A voz do PC (Chatterbox) não respondeu. Ligue o PC ou permita a reserva no Edge em Ajustes › Voz.")
        return {"provedor": "edge", "comercial": True, "motor": "edge-tts",
                "aviso": "PC desligado: o episódio inteiro saiu com o Edge TTS (reserva do Chatterbox)."}
    if provedor == "elevenlabs":
        modelo = cfg.get("modelo_elevenlabs", "eleven_multilingual_v2")
        conferir_licenca(modelo)
        return {"provedor": "elevenlabs", "comercial": True, "motor": modelo, "aviso": ""}

    try:
        motor = await asyncio.wait_for(
            motor_ativo(cfg["base_url"], config.segredo("voicestudio")), timeout=8)
    except Exception as erro:
        if not cfg.get("cair_para_edge", True):
            raise ErroVoz(
                f"O VoiceStudio não respondeu em {cfg['base_url']}. Abra o VoiceStudio "
                "e espere ele parar de reiniciar, ou ligue 'voz.cair_para_edge' em Ajustes."
            ) from erro
        return {"provedor": "edge", "comercial": True, "motor": "edge-tts",
                "aviso": "VoiceStudio fora do ar: o episódio inteiro saiu com o Edge TTS, "
                         "para nenhum personagem trocar de voz no meio."}
    if not motor["comercial"]:
        opcoes = ", ".join(motor["opcoes_comerciais"]) or "Chatterbox pt-BR (MIT) ou Qwen3-TTS (Apache 2.0)"
        if rascunho:
            return {"provedor": "voicestudio", "comercial": False, "motor": motor["ativo"],
                    "aviso": f"Rascunho com o motor {motor['ativo']}, NÃO COMERCIAL: "
                             "o render final vai recusar esse motor."}
        raise ErroVoz(
            f"O VoiceStudio está com o motor {motor['ativo']}, de licença NÃO COMERCIAL, "
            f"e este é o render final de um canal monetizado. Troque em Settings › Models "
            f"para: {opcoes}. Ou produza como rascunho.")
    return {"provedor": "voicestudio", "comercial": True, "motor": motor["ativo"], "aviso": ""}


async def falar(texto: str, perfil: PerfilVoz, destino: Path,
                voice_id: str = "", provedor: str | None = None,
                cair_para_edge: bool | None = None,
                entonacao: dict[str, Any] | None = None) -> dict[str, Any]:
    """Gera um arquivo de áudio para uma fala. Devolve o que foi usado.

    cair_para_edge=False é o que o render final usa: lá a troca de provedor é
    decidida para o episódio inteiro, nunca para uma fala só.
    """
    if not (texto or "").strip():
        raise ErroVoz("Fala vazia.")
    cfg = _cfg()
    provedor = provedor or cfg["provedor"]

    if provedor == "edge":
        caminho = await _falar_edge(texto, perfil, destino)
        return {"provedor": "edge", "voz": voz_edge_do_perfil(perfil), "arquivo": str(caminho),
                "aviso": "Amostra gerada com Edge TTS."}

    if provedor == "chatterbox":
        try:
            caminho = await _falar_chatterbox(texto, perfil, destino, entonacao)
            return {"provedor": "chatterbox", "voz": "chatterbox", "arquivo": str(caminho), "entonacao": entonacao}
        except ErroVoz:
            permitido = cfg.get("cair_para_edge", True) if cair_para_edge is None else cair_para_edge
            if not permitido:
                raise
            caminho = await _falar_edge(texto, perfil, destino)
            return {"provedor": "edge", "voz": voz_edge_do_perfil(perfil), "arquivo": str(caminho),
                    "aviso": "A voz do PC não respondeu: esta amostra saiu no Edge TTS."}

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
        permitido = cfg.get("cair_para_edge", True) if cair_para_edge is None else cair_para_edge
        if not permitido:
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
