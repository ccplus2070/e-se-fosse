"""Login do Julio pela internet: Cloudflare Access na frente do painel.

A Cloudflare pede o login (e-mail) e manda ao estúdio um JWT assinado no cabeçalho
Cf-Access-Jwt-Assertion. Aqui a ASSINATURA é conferida com os certificados públicos
da equipe (não basta o cabeçalho existir: alguém na rede poderia forjá-lo), além do
público (AUD da aplicação), da validade e do e-mail, que precisa estar na lista.

Variáveis (no servidor, nunca em arquivo versionado):
  ESTUDIO_CF_EQUIPE     ex.: minhaequipe.cloudflareaccess.com
  ESTUDIO_CF_AUD        "Application Audience (AUD) Tag" da aplicação no Access
  ESTUDIO_EMAILS_ACESSO e-mails aceitos, separados por vírgula
Usa o google-auth (já instalado pelo cliente do YouTube): nada novo para instalar.
"""
from __future__ import annotations

import os
import time
from typing import Any

_certs: dict[str, Any] = {"quando": 0.0, "pem": {}}
VALIDADE_CERTS_S = 3600


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def configurado() -> bool:
    return bool(_env("ESTUDIO_CF_EQUIPE") and _env("ESTUDIO_CF_AUD") and emails())


def emails() -> set[str]:
    return {e.strip().lower() for e in _env("ESTUDIO_EMAILS_ACESSO").split(",") if e.strip()}


def _certificados() -> dict[str, str]:
    if time.time() - _certs["quando"] < VALIDADE_CERTS_S and _certs["pem"]:
        return _certs["pem"]
    import httpx
    r = httpx.get(f"https://{_env('ESTUDIO_CF_EQUIPE')}/cdn-cgi/access/certs", timeout=10)
    r.raise_for_status()
    pem = {c["kid"]: c["cert"] for c in r.json().get("public_certs", []) if c.get("kid") and c.get("cert")}
    _certs.update(quando=time.time(), pem=pem)
    return pem


def email_do_login(jwt_cf: str | None, certificados: dict[str, str] | None = None) -> str | None:
    """E-mail do JWT se a assinatura, o público, a validade e a lista conferem; senão None."""
    if not jwt_cf or not configurado():
        return None
    try:
        from google.auth import jwt as gjwt
        # A Cloudflare manda "aud" como LISTA; o google-auth só compara texto. Confere à parte.
        dados = gjwt.decode(jwt_cf, certs=certificados or _certificados(), verify=True)
    except Exception:
        return None
    aud = dados.get("aud")
    if _env("ESTUDIO_CF_AUD") not in (aud if isinstance(aud, list) else [aud]):
        return None
    if dados.get("iss") and _env("ESTUDIO_CF_EQUIPE") not in str(dados.get("iss")):
        return None
    email = str(dados.get("email") or "").lower()
    return email if email in emails() else None
