"""Registro ao vivo do estúdio.

Tudo o que o estúdio escreve no terminal (avisos, erros, "ComfyUI desligado;
usando o Gemini") e cada passo da fila de produção ficam guardados aqui, para
o painel mostrar na tela Produção. Fica só na memória: reiniciou, zerou.
"""
from __future__ import annotations

import itertools
import sys
import threading
from collections import deque
from datetime import datetime
from typing import Any

_linhas: deque[dict[str, Any]] = deque(maxlen=3000)
_contador = itertools.count(1)
_trava = threading.Lock()
_ultimo = 0
INICIO = datetime.now()


def anotar(texto: str, nivel: str = "info", origem: str = "estúdio") -> None:
    """Guarda uma linha. nivel: info | bom | aviso | erro."""
    global _ultimo
    texto = str(texto).rstrip()
    if not texto.strip():
        return
    with _trava:
        _ultimo = next(_contador)
        _linhas.append({"n": _ultimo, "hora": datetime.now().strftime("%H:%M:%S"),
                        "nivel": nivel, "origem": origem, "texto": texto[:1200]})


def desde(n: int = 0, limite: int = 600) -> dict[str, Any]:
    with _trava:
        itens = [l for l in _linhas if l["n"] > n]
        ultimo = _ultimo
    return {"linhas": itens[-limite:], "ultimo": ultimo}


def ultimo() -> int:
    return _ultimo


def _nivel_do_texto(texto: str, padrao: str) -> str:
    t = texto.lower()
    if any(p in t for p in ("traceback", "error", "exception", "erro", "falhou")):
        return "erro"
    # frases que o estúdio imprime quando algo não saiu como devia (antes entravam como "info")
    if any(p in t for p in ("warning", "aviso", "atenção", "desligado", "usando o", "caiu", "não aplicado",
                            "incompleta", "sem arte", "sem desenhos", "não rodou", "não gravada", "sem curva",
                            "não encontrado", "ilegível", "sem boca", "falta ")):
        return "aviso"
    return padrao


class _Espelho:
    """Escreve no terminal como sempre e copia cada linha para o registro."""

    def __init__(self, original: Any, padrao: str) -> None:
        self._original = original
        self._padrao = padrao
        self._buf = ""
        self._trava = threading.Lock()

    def write(self, s: str) -> int:
        try:
            self._original.write(s)
        except Exception:
            pass
        with self._trava:
            self._buf += s
            partes = self._buf.split("\n")
            self._buf = partes.pop()
        for linha in partes:
            anotar(linha, _nivel_do_texto(linha, self._padrao), "terminal")
        return len(s)

    def flush(self) -> None:
        try:
            self._original.flush()
        except Exception:
            pass

    def __getattr__(self, nome: str) -> Any:
        return getattr(self._original, nome)


_ligado = False


def ligar() -> None:
    """Passa a espelhar print() e erros no registro. Pode chamar mais de uma vez."""
    global _ligado
    if _ligado:
        return
    sys.stdout = _Espelho(sys.stdout, "info")
    sys.stderr = _Espelho(sys.stderr, "aviso")
    _ligado = True
    anotar("Estúdio ligado. O registro ao vivo começou.", "bom")
