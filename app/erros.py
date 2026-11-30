"""Erro em JSON, sempre no mesmo formato e em português, dizendo o que fazer.

    {"ok": false, "detail": "<mensagem>",
     "erro": {"codigo": "...", "mensagem": "...", "como_resolver": "...",
              "regra": 19, "detalhes": {}}}

"detail" repete a mensagem para a tela antiga (que lê detail) continuar
funcionando. Token nunca entra aqui: nem em mensagem, nem em detalhes.
"""
from __future__ import annotations

from typing import Any

from fastapi.responses import JSONResponse


class ErroEstudio(Exception):
    """Erro com código e caminho de solução, que vira o envelope acima."""

    def __init__(self, status: int, codigo: str, mensagem: str, como_resolver: str = "",
                 regra: int | None = None, detalhes: dict[str, Any] | None = None) -> None:
        super().__init__(mensagem)
        self.status = status
        self.codigo = codigo
        self.mensagem = mensagem
        self.como_resolver = como_resolver
        self.regra = regra
        self.detalhes = detalhes or {}

    def corpo(self) -> dict[str, Any]:
        return envelope(self.codigo, self.mensagem, self.como_resolver, self.regra, self.detalhes)


def envelope(codigo: str, mensagem: str, como_resolver: str = "",
             regra: int | None = None, detalhes: dict[str, Any] | None = None) -> dict[str, Any]:
    erro: dict[str, Any] = {"codigo": codigo, "mensagem": mensagem,
                            "como_resolver": como_resolver, "detalhes": detalhes or {}}
    if regra is not None:
        erro["regra"] = regra
    return {"ok": False, "detail": mensagem, "erro": erro}


def resposta(status: int, codigo: str, mensagem: str, como_resolver: str = "",
             regra: int | None = None, detalhes: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(envelope(codigo, mensagem, como_resolver, regra, detalhes),
                        status_code=status)
