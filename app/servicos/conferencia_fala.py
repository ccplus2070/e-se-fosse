"""Conferência de cada fala gerada, para pegar palavra cortada.

O Edge TTS às vezes come o fim da frase, e ninguém percebe até ouvir o vídeo
pronto. Duas camadas:

  - duração (sempre): o áudio ficou bem mais curto do que o texto pede;
  - transcrição (com `faster-whisper` ou `whisper` instalados): diz QUAIS
    palavras faltaram, comparando a fala esperada com a que saiu. O modelo
    baixa no primeiro uso; `ESTUDIO_WHISPER` escolhe o tamanho (padrão small).

Sem reconhecedor instalado a conferência continua valendo pela duração — ela só
não sabe apontar a palavra.
"""
from __future__ import annotations

import logging
import os
import re
import unicodedata
from pathlib import Path

# small acerta o pt-BR de fala curta sem pesar no CPU; tiny serve em máquina fraca.
MODELO = os.environ.get("ESTUDIO_WHISPER", "small")

# Ritmo de fala do português em desenho: ~2,4 palavras por segundo.
PALAVRAS_POR_SEGUNDO = 2.4
# Abaixo disto o áudio ficou curto demais para o texto: sinal de fim comido.
FALTA_MAXIMA = 0.72

_MODELO: object | None = None
_LOG = logging.getLogger(__name__)


def palavras(texto: str) -> list[str]:
    """Palavras comparáveis: sem acento, minúsculas, sem pontuação."""
    sem_acento = unicodedata.normalize("NFKD", texto or "")
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", sem_acento.lower())


def conferir_duracao(texto: str, duracao: float, velocidade: float = 1.0) -> dict:
    """A fala coube no tempo que o texto pede?"""
    n = len(palavras(texto))
    ritmo = max(0.5, PALAVRAS_POR_SEGUNDO * max(0.6, float(velocidade or 1.0)))
    esperado = n / ritmo
    return {
        "esperado_s": round(esperado, 2),
        "duracao_s": round(float(duracao or 0.0), 2),
        # frase de uma ou duas palavras é curta por natureza: não vale acusar
        "cortada": n >= 3 and float(duracao or 0.0) < esperado * FALTA_MAXIMA,
    }


def disponivel() -> bool:
    """Há reconhecedor instalado neste processo? (Não carrega o modelo.)"""
    import importlib.util
    return any(importlib.util.find_spec(nome) for nome in ("faster_whisper", "whisper"))


def _modelo():
    """Carrega o reconhecedor uma vez por processo; False quando não há nenhum."""
    global _MODELO
    if _MODELO is not None:
        return _MODELO
    try:
        from faster_whisper import WhisperModel
    except Exception:
        try:
            import whisper
        except Exception:
            _MODELO = False
            return _MODELO
        _MODELO = ("whisper", whisper.load_model(MODELO))
        return _MODELO
    _MODELO = ("faster", WhisperModel(MODELO, device="cpu", compute_type="int8"))
    return _MODELO


def transcrever(wav: Path) -> str | None:
    """O que foi realmente falado no arquivo; None quando não há reconhecedor."""
    global _MODELO
    try:
        modelo = _modelo()
    except Exception as erro:
        _MODELO = False
        _LOG.warning("Reconhecedor de fala indisponível (%s). Conferindo pela duração.",
                     type(erro).__name__)
        return None
    if not modelo:
        return None
    tipo, motor = modelo
    try:
        if tipo == "faster":
            trechos, _info = motor.transcribe(str(wav), language="pt", beam_size=1)
            return " ".join(t.text.strip() for t in trechos).strip()
        return str(motor.transcribe(str(wav), language="pt").get("text", "")).strip()
    except Exception:
        return None


def faltando(esperado: list[str], dito: list[str]) -> list[str]:
    """Palavras do texto que não apareceram, na ordem — pega o fim comido.

    Anda nas duas listas juntas: quando a transcrição pula uma palavra, o que
    ficou para trás no texto é faltante; quando ela inventa uma, é ignorada. Assim
    uma palavra ouvida errada no meio não condena a frase inteira, e o fim comido
    continua aparecendo.
    """
    faltou: list[str] = []
    j = 0
    for palavra in dito:
        if j < len(esperado) and palavra == esperado[j]:
            j += 1
            continue
        try:
            k = esperado.index(palavra, j)
        except ValueError:
            continue
        faltou.extend(esperado[j:k])
        j = k + 1
    faltou.extend(esperado[j:])
    return faltou


def conferir(wav: Path, texto: str, velocidade: float = 1.0,
             duracao: float | None = None) -> dict:
    """Laudo de uma fala: duração e, se der, as palavras que faltaram."""
    from .montagem import duracao_wav

    if duracao is None:
        try:
            duracao = duracao_wav(Path(wav))
        except Exception:
            duracao = 0.0
    laudo = conferir_duracao(texto, duracao, velocidade)
    dito = transcrever(Path(wav))
    laudo["transcrita"] = dito is not None
    laudo["faltou"] = []
    if dito is not None:
        laudo["faltou"] = faltando(palavras(texto), palavras(dito))
        laudo["texto_ouvido"] = dito[:200]
    laudo["ok"] = not laudo["cortada"] and not laudo["faltou"]
    return laudo
