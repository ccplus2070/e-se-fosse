"""Contador de gastos: toda chamada paga passa por registrar_gasto.

Por que existe: a v2 gera UMA imagem por fala no Gemini e nada contava isso.
Um longo de 14 cenas são ~40 imagens só de ação, fora o kit do elenco. Com o
ComfyUI desligado não há reserva grátis, então o teto diário é o que impede
uma produção (ou um agente em laço) de gastar sem ninguém ver.

Os valores por imagem são ESTIMATIVAS: confira o preço atual na página de
preços do Gemini e ajuste em Ajustes › imagem › custo_usd.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config

# Estimativa em US$ por imagem gerada, quando config não diz nada.
CUSTO_PADRAO_USD = {
    "gemini-3-pro-image": 0.134,
    "gemini-3.1-flash-image": 0.039,
}

_trava = threading.Lock()


class TetoDeGastoAtingido(RuntimeError):
    pass


def _arquivo() -> Path:
    return config.DADOS / "gastos.jsonl"


def custo_estimado(modelo: str) -> float:
    tabela = {**CUSTO_PADRAO_USD, **(config.carregar()["imagem"].get("custo_usd") or {})}
    return float(tabela.get(modelo, max(CUSTO_PADRAO_USD.values())))


def registrar_gasto(servico: str, modelo: str, custo_usd: float,
                    episodio_id: int | None = None, detalhe: str = "") -> dict[str, Any]:
    """Anota um gasto. Uma linha JSON por chamada, fácil de somar e auditar."""
    linha = {"quando": datetime.now().astimezone().isoformat(timespec="seconds"), "servico": servico,
             "modelo": modelo, "custo_usd": round(float(custo_usd), 4),
             "episodio_id": episodio_id, "detalhe": detalhe[:120]}
    with _trava:
        _arquivo().parent.mkdir(parents=True, exist_ok=True)
        with _arquivo().open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    return linha


def migrar_contador_antigo() -> int:
    """Traz uma vez o contador da v3 (dados/gasto_imagens.json, por quantidade
    de imagens por dia e modelo) para este arquivo, em US$ estimado.

    Depois de migrar, o antigo vira gasto_imagens.json.migrado e nada mais lê
    dele. Devolve quantas linhas entraram (0 se não havia o que migrar).
    """
    antigo = config.DADOS / "gasto_imagens.json"
    if not antigo.exists():
        return 0
    with _trava:
        if not antigo.exists():
            return 0
        try:
            dados = json.loads(antigo.read_text("utf-8")) or {}
        except (OSError, json.JSONDecodeError):
            return 0
        linhas = []
        for dia, modelos in sorted(dados.items()):
            for modelo, n in (modelos or {}).items():
                n = int(n or 0)
                if n <= 0:
                    continue
                linhas.append({"quando": f"{dia}T12:00:00", "servico": "gemini-imagem",
                               "modelo": modelo, "quantidade": n,
                               "custo_usd": round(n * custo_estimado(modelo), 4),
                               "episodio_id": None,
                               "detalhe": "migrado de gasto_imagens.json (estimativa)"})
        _arquivo().parent.mkdir(parents=True, exist_ok=True)
        with _arquivo().open("a", encoding="utf-8") as f:
            for l in linhas:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
        antigo.replace(antigo.with_name("gasto_imagens.json.migrado"))
        return len(linhas)


def lancamentos() -> list[dict[str, Any]]:
    if not _arquivo().exists():
        return []
    saida = []
    for texto in _arquivo().read_text("utf-8").splitlines():
        try:
            saida.append(json.loads(texto))
        except json.JSONDecodeError:
            continue
    return saida


def total_do_dia(dia: str | None = None) -> float:
    dia = dia or datetime.now().date().isoformat()
    return round(sum(l["custo_usd"] for l in lancamentos()
                     if str(l.get("quando", "")).startswith(dia)), 4)


def resumo() -> dict[str, Any]:
    todos = lancamentos()
    por_episodio: dict[str, float] = {}
    for l in todos:
        chave = str(l.get("episodio_id") or "avulso")
        por_episodio[chave] = round(por_episodio.get(chave, 0) + l["custo_usd"], 4)
    return {"hoje_usd": total_do_dia(), "teto_dia_usd": teto_do_dia(),
            "total_usd": round(sum(l["custo_usd"] for l in todos), 4),
            "por_episodio": por_episodio, "lancamentos": len(todos)}


def teto_do_dia() -> float:
    """0 ou negativo = sem teto (não recomendado)."""
    return float(config.carregar()["imagem"].get("teto_usd_dia", 10.0) or 0)


def conferir_teto(custo_previsto: float) -> None:
    """Recusa ANTES de gastar, com o que fazer, em vez de descobrir na fatura."""
    teto = teto_do_dia()
    if teto <= 0:
        return
    hoje = total_do_dia()
    if hoje + custo_previsto > teto:
        raise TetoDeGastoAtingido(
            f"Teto de gasto do dia atingido: US$ {hoje:.2f} de US$ {teto:.2f}. "
            "Ligue o ComfyUI (grátis), desligue 'Nova imagem' nas falas em "
            "Episódios › Direção, ou aumente 'imagem.teto_usd_dia' em Ajustes.")
