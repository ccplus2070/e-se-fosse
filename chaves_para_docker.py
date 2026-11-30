"""Copia as chaves do cofre do Windows para o arquivo de chaves que o container lê.

    .\\.venv\\Scripts\\python.exe chaves_para_docker.py

O arquivo é <ESTUDIO_SEGREDOS>/chaves.json: uma pasta FORA do projeto (no PC do Julio,
%LOCALAPPDATA%\\e-se-fosse\\segredos), para a pasta do projeto nunca levar chave. Sem a variável,
segredos/ do projeto (fora do Git e do build). Nunca imprime valor de chave: só o nome de cada
uma. Não sobrescreve o que já está no arquivo. Ver docs/DOCKER-WINDOWS.md.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from app import config  # noqa: E402

NOMES = ("gemini", "elevenlabs", "anthropic", "voicestudio", "youtube")


def main() -> None:
    destino = config.SEGREDOS
    atuais = json.loads(destino.read_text("utf-8")) if destino.exists() else {}
    copiadas = []
    for nome in NOMES:
        if nome in atuais or config.keyring is None:
            continue
        try:
            valor = config.keyring.get_password(config.SERVICO_KEYRING, nome)
        except Exception:
            valor = None
        if valor:
            atuais[nome] = valor
            copiadas.append(nome)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(atuais, indent=2), "utf-8")
    print(f"copiadas: {', '.join(copiadas) or 'nenhuma'} · no arquivo: {', '.join(sorted(atuais)) or 'nenhuma'}")


if __name__ == "__main__":
    main()
