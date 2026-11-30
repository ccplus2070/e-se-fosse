"""Ajustes que o agente pode mudar: lista BRANCA, com tipo e faixa.

Qualquer chave fora da lista (inclusive uma que ainda não existe) é só com o
Julio: feito_para_criancas (regra 1), permitir_marcas (regra 2), voz e
licenças (regra 19), provedor e teto da imagem, aprovações, publicação,
YouTube. Mudança gera o evento ajustes.alterado com o antes e o depois.
"""
from __future__ import annotations

import re
from typing import Any, Callable

from .. import config
from ..erros import ErroEstudio
from . import eventos

DIAS = ("seg", "ter", "qua", "qui", "sex", "sab", "dom")


def _hora(v: Any) -> str:
    if not isinstance(v, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
        raise ValueError("use HH:MM, ex.: 08:00")
    return v


def _dias(v: Any) -> list[str]:
    if not isinstance(v, list) or not v or any(d not in DIAS for d in v):
        raise ValueError(f"lista com dias de {', '.join(DIAS)}")
    return list(dict.fromkeys(v))


def _inteiro(minimo: int, maximo: int) -> Callable[[Any], int]:
    def validar(v: Any) -> int:
        if isinstance(v, bool) or not isinstance(v, int) or not minimo <= v <= maximo:
            raise ValueError(f"número inteiro de {minimo} a {maximo}")
        return v
    return validar


def _texto(maximo: int) -> Callable[[Any], str]:
    def validar(v: Any) -> str:
        if not isinstance(v, str) or len(v) > maximo:
            raise ValueError(f"texto de até {maximo} caracteres")
        return v.strip()
    return validar


def _termos(v: Any) -> list[str]:
    if not isinstance(v, list) or len(v) > 50 or any(not isinstance(t, str) or len(t) > 80 for t in v):
        raise ValueError("lista de até 50 textos (até 80 caracteres cada)")
    return [t.strip() for t in v if t.strip()]


def _canais(v: Any) -> list[dict[str, str]]:
    if not isinstance(v, list) or len(v) > 50:
        raise ValueError("lista de até 50 canais")
    saida = []
    for c in v:
        cid = (c.get("channel_id") if isinstance(c, dict) else c) or ""
        if not re.fullmatch(r"UC[\w-]{10,40}", str(cid)):
            raise ValueError("cada canal precisa de channel_id começando com UC")
        saida.append({"channel_id": str(cid), "nome": str((c or {}).get("nome", "") if isinstance(c, dict) else "")[:80]})
    return saida


PERMITIDAS: dict[str, Callable[[Any], Any]] = {
    "canal.horario_short": _hora,
    "canal.hora_longo": _hora,
    "canal.dias_longo": _dias,
    "desenhista.tentativas": _inteiro(1, 6),
    "radar.termos": _termos,
    "radar.canais": _canais,
    "roteiro.modelo": _texto(80),
    "imagem.estilo": _texto(600),
}


def _ler(cfg: dict[str, Any], chave: str) -> Any:
    if chave == "radar.canais":
        from . import radar
        return radar.canais()
    grupo, nome = chave.split(".", 1)
    return (cfg.get(grupo) or {}).get(nome)


def aplicar(mudancas: dict[str, Any], por: str = "agente") -> dict[str, Any]:
    if not mudancas:
        raise ErroEstudio(400, "NADA_A_MUDAR", "Nenhuma chave enviada.",
                          'Ex.: {"canal.horario_short": "08:00"}.')
    proibidas = [k for k in mudancas if k not in PERMITIDAS]
    if proibidas:
        raise ErroEstudio(403, "AJUSTE_SO_JULIO",
                          f"Só o Julio muda: {', '.join(proibidas)}.",
                          f"O agente pode mudar: {', '.join(PERMITIDAS)}.",
                          detalhes={"permitidas": list(PERMITIDAS)})
    validados: dict[str, Any] = {}
    problemas = []
    for chave, valor in mudancas.items():
        try:
            validados[chave] = PERMITIDAS[chave](valor)
        except ValueError as erro:
            problemas.append(f"{chave}: {erro}")
    if problemas:
        raise ErroEstudio(400, "AJUSTE_INVALIDO", "Valor fora da faixa: " + "; ".join(problemas),
                          "Corrija os valores e mande de novo.", detalhes={"problemas": problemas})
    cfg = config.carregar()
    antes = {k: _ler(cfg, k) for k in validados}
    novo: dict[str, dict[str, Any]] = {}
    for chave, valor in validados.items():
        if chave == "radar.canais":
            from . import radar
            radar.salvar_canais(valor)
            continue
        grupo, nome = chave.split(".", 1)
        novo.setdefault(grupo, {})[nome] = valor
    if novo:
        config.salvar(novo)
    eventos.publicar("ajustes.alterado", f"Ajustes alterados por {por}: {', '.join(validados)}.",
                     dados={"antes": antes, "depois": validados, "por": por})
    return {"alterado": validados, "antes": antes}
