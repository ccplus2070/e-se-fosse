"""Gera docs/openapi-agente.json: só a API do agente (/api/agente/*) e os esquemas usados.

    python exportar_openapi.py           grava o arquivo
    python exportar_openapi.py --conferir  só diz se o arquivo está igual (código 1 se não)

O teste testes/test_openapi.py falha se o arquivo commitado ficar velho.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
DESTINO = RAIZ / "docs" / "openapi-agente.json"


def gerar() -> str:
    from app.agente_api import openapi_agente
    from app.main import app
    app.openapi_schema = None
    return json.dumps(openapi_agente(app), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    texto = gerar()
    if "--conferir" in sys.argv:
        atual = DESTINO.read_text("utf-8") if DESTINO.exists() else ""
        if atual != texto:
            print("docs/openapi-agente.json está velho: rode python exportar_openapi.py")
            return 1
        print("docs/openapi-agente.json em dia")
        return 0
    DESTINO.parent.mkdir(parents=True, exist_ok=True)
    DESTINO.write_text(texto, "utf-8", newline="\n")
    print(f"gravado {DESTINO} ({len(json.loads(texto)['paths'])} caminhos)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
