"""Credenciais do Grok: ver e gerar de novo pelo painel (menu Integração).

O token do agente (cabeçalho X-Estudio-Token) e a chave só de leitura (?chave=) ficam em
<pasta de segredos>/tokens-agente.json, que o painel grava. Sem o arquivo, valem as
variáveis ESTUDIO_TOKEN e ESTUDIO_TOKEN_LEITURA do .env. Uma credencial nova vale na
hora, sem reiniciar, e a antiga deixa de funcionar.

Só o painel (o Julio) chama isto. O agente nunca vê nem troca as credenciais: as rotas
recusam pedidos com papel "agente".
"""
from __future__ import annotations

import json
import os
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

CAMPOS = {"token": "ESTUDIO_TOKEN", "leitura": "ESTUDIO_TOKEN_LEITURA"}
_cache: dict[str, Any] = {"mtime": None, "dados": {}}


def arquivo() -> Path:
    from .. import config
    return config.SEGREDOS.parent / "tokens-agente.json"


def lidos() -> dict[str, Any]:
    """Conteúdo do arquivo (com cache pela data do arquivo: é lido a cada pedido)."""
    arq = arquivo()
    try:
        mtime = arq.stat().st_mtime
    except OSError:
        _cache.update(mtime=None, dados={})
        return {}
    if mtime != _cache["mtime"]:
        try:
            _cache.update(mtime=mtime, dados=json.loads(arq.read_text("utf-8")))
        except (OSError, ValueError):
            _cache.update(mtime=mtime, dados={})
    return _cache["dados"]


def valor(campo: str) -> str:
    return str(lidos().get(campo) or os.environ.get(CAMPOS[campo]) or "").strip()


def _mascara(v: str) -> str:
    return (v[:4] + "…" + v[-4:]) if len(v) > 12 else ("•" * len(v))


def estado(mostrar: bool = False) -> dict[str, Any]:
    from .. import seguranca
    host = seguranca.host_agente()
    base = f"https://{host}" if host else ""
    d = lidos()
    saida: dict[str, Any] = {"endereco": base, "manual": f"{base}/grok" if base else "/grok",
                             "rede_tailscale": "http://100.80.78.66:8810/grok"}
    for campo in CAMPOS:
        v = valor(campo)
        saida[campo] = {"definido": bool(v), "valor": v if mostrar else _mascara(v),
                        "origem": "painel" if d.get(campo) else (".env" if v else ""),
                        "gerado_em": d.get(f"{campo}_gerado_em")}
    leitura = saida["leitura"]["valor"]
    saida["exemplo_leitura"] = f"{base or ''}/api/agente/resumo?chave={leitura}" if saida["leitura"]["definido"] else ""
    return saida


def gerar(campo: str) -> dict[str, Any]:
    if campo not in CAMPOS:
        raise ValueError(campo)
    from .. import seguranca
    novo = secrets.token_urlsafe(32)
    outros = {seguranca.token_humano(), valor("token" if campo == "leitura" else "leitura")}
    while novo in outros:
        novo = secrets.token_urlsafe(32)
    dados = dict(lidos())
    for c in CAMPOS:                      # na primeira vez, guarda o que vinha do .env para não perder
        if c != campo and not dados.get(c) and valor(c):
            dados[c] = valor(c)
    dados[campo] = novo
    dados[f"{campo}_gerado_em"] = datetime.now().isoformat(timespec="seconds")
    arq = arquivo()
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), "utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(arq)
    _cache["mtime"] = None
    return {"campo": campo, "valor": novo, "gerado_em": dados[f"{campo}_gerado_em"]}
