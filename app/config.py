"""Configuração do Estúdio E Se Fosse.

Segredos (chaves de API) ficam no cofre do Windows via keyring, nunca em arquivo.
O resto fica em dados/config.json, editável pela tela de Ajustes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    import keyring
except Exception:  # pragma: no cover
    keyring = None

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
EPISODIOS = DADOS / "episodios"
PERSONAGENS = DADOS / "personagens"
VOZES = DADOS / "vozes"
CENARIOS = DADOS / "cenarios"
RADAR = DADOS / "radar"
TRILHAS = DADOS / "trilhas"
CONFIG_JSON = DADOS / "config.json"
BANCO = DADOS / "estudio.db"

SERVICO_KEYRING = "e-se-fosse"

PADRAO: dict[str, Any] = {
    "canal": {
        "nome": "E Se Fosse?",
        "idioma": "pt-BR",
        "publico": "10-16",
        "feito_para_criancas": False,
        "horario_short": "08:00",
        "dias_longo": ["qua", "sab"],
        "hora_longo": "17:00",
        "fila_minima_dias": 7,
    },
    "voz": {
        # "voicestudio" = API local compatível com ElevenLabs (grátis)
        # "elevenlabs"  = API oficial (precisa de plano pago para uso comercial)
        # "edge"        = vozes prontas da Microsoft, só para rascunho
        "provedor": "voicestudio",
        "base_url": "http://127.0.0.1:3900",
        "modelo": "chatterbox-pt-br",
        "bloquear_nao_comercial": True,
        "modelos_nao_comerciais": ["omnivoice", "f5-tts", "xtts"],
    },
    "imagem": {
        # "comfyui" (local, grátis) ou "gemini" (pago por imagem)
        "provedor": "comfyui",
        "modelo": "gemini-3-pro-image",
        "comfyui_url": "http://127.0.0.1:8188",
        # quando o ComfyUI falha ou está desligado, cai no Gemini (pago)?
        "gemini_reserva": True,
        # máximo de imagens pagas por dia; 0 = sem limite
        "limite_diario_gemini": 40,
        # uma imagem por fala, mostrando a ação (comer a banana, apontar)
        "dirigir_por_fala": True,
        "estilo": (
            "2D hand-drawn comedy cartoon, thick wobbly black ink outlines, flat vibrant colors, "
            "big round expressive eyes, exaggerated funny expression, simple doodle style, "
            "minimal shading, motion lines and sweat drops where fitting. Original character design."
        ),
    },
    "roteiro": {
        # "cli" usa a assinatura do Claude Code; "api" usa a chave da Anthropic
        "provedor": "cli",
        "modelo": "claude-opus-5-5",
        "min_falas_personagem": 0.6,
        # True mantém nome de obra no tema; o YouTube pode derrubar
        "permitir_marcas": False,
    },
    "youtube": {
        "conectado": False,
        "canal_id": "",
        "projeto_radar_separado": True,
    },
}


def _fundir(base: dict, novo: dict) -> dict:
    saida = dict(base)
    for chave, valor in (novo or {}).items():
        if isinstance(valor, dict) and isinstance(saida.get(chave), dict):
            saida[chave] = _fundir(saida[chave], valor)
        else:
            saida[chave] = valor
    return saida


def garantir_pastas() -> None:
    for pasta in (DADOS, EPISODIOS, PERSONAGENS, VOZES, CENARIOS, RADAR, TRILHAS):
        pasta.mkdir(parents=True, exist_ok=True)


def _do_ambiente(cfg: dict) -> dict:
    """No Docker, os endereços dos serviços vêm do docker-compose.

    ESTUDIO_COMFYUI_URL e ESTUDIO_VOZ_URL valem mais que o config.json, porque
    dentro do container 127.0.0.1 é o próprio container, não o ComfyUI.
    """
    import os
    if os.environ.get("ESTUDIO_COMFYUI_URL"):
        cfg["imagem"]["comfyui_url"] = os.environ["ESTUDIO_COMFYUI_URL"]
    if os.environ.get("ESTUDIO_VOZ_URL"):
        cfg["voz"]["base_url"] = os.environ["ESTUDIO_VOZ_URL"]
    return cfg


def carregar() -> dict:
    garantir_pastas()
    if CONFIG_JSON.exists():
        try:
            return _do_ambiente(_fundir(PADRAO, json.loads(CONFIG_JSON.read_text("utf-8"))))
        except json.JSONDecodeError:
            pass
    return _do_ambiente(json.loads(json.dumps(PADRAO)))


def salvar(novo: dict) -> dict:
    garantir_pastas()
    atual = _fundir(carregar(), novo)
    CONFIG_JSON.write_text(json.dumps(atual, ensure_ascii=False, indent=2), "utf-8")
    return atual


# No Docker não há cofre do Windows: as chaves ficam neste arquivo, fora de
# dados/ (que pode ir para backup) e com permissão só do dono. Nunca versionar.
SEGREDOS = RAIZ / "segredos" / "chaves.json"


def _dentro_docker() -> bool:
    import os
    return os.environ.get("ESTUDIO_DENTRO_DOCKER") == "1"


def _ler_arquivo_segredos() -> dict[str, str]:
    try:
        return json.loads(SEGREDOS.read_text("utf-8"))
    except Exception:
        return {}


def segredo(nome: str) -> str | None:
    """Lê uma chave: variável de ambiente > arquivo de segredos > cofre do Windows.

    nome: gemini | elevenlabs | anthropic | voicestudio | youtube
    """
    import os

    do_ambiente = os.environ.get(f"ESTUDIO_{nome.upper()}")
    if do_ambiente:
        return do_ambiente
    do_arquivo = _ler_arquivo_segredos().get(nome)
    if do_arquivo:
        return do_arquivo
    if keyring is None or _dentro_docker():
        return None
    try:
        return keyring.get_password(SERVICO_KEYRING, nome)
    except Exception:
        return None


def guardar_segredo(nome: str, valor: str) -> bool:
    if keyring is not None and not _dentro_docker():
        try:
            keyring.set_password(SERVICO_KEYRING, nome, valor)
            return True
        except Exception:
            pass
    # Docker (ou Windows sem cofre): arquivo com permissão 600
    try:
        import os
        SEGREDOS.parent.mkdir(parents=True, exist_ok=True)
        dados = _ler_arquivo_segredos()
        dados[nome] = valor
        SEGREDOS.write_text(json.dumps(dados, indent=2), "utf-8")
        try:
            os.chmod(SEGREDOS, 0o600)
        except OSError:
            pass
        return True
    except Exception:
        return False


def tem_segredo(nome: str) -> bool:
    return bool(segredo(nome))
