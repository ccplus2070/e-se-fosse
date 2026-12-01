"""Quem pode falar com o estúdio, e com que poderes.

Rede (decisão do Julio): o painel só atende pelo nome local (127.0.0.1,
localhost, [::1]). No notebook o Windows chega por túnel ssh. Isso também
barra "DNS rebinding" (um site aberto no navegador falando com o painel).
ESTUDIO_LAN=1 aceita também os nomes de ESTUDIO_HOSTS, e só sobe se houver
ESTUDIO_TOKEN: na rede, sem token, qualquer aparelho apagaria episódios.

Tokens (variáveis de ambiente; nunca em arquivo versionado nem em log):
  ESTUDIO_TOKEN         agente (Grok Bot) e painel → header X-Estudio-Token.
                        Se definido: obrigatório em /api/agente/* e em todo
                        POST/PUT/PATCH/DELETE de /api. Com ESTUDIO_LAN=1, em
                        todo /api (GET também).
  ESTUDIO_TOKEN_HUMANO  só o Julio → header X-Estudio-Aprovacao. Exigido para
                        apagar, gravar chave, mudar Ajustes fora da lista
                        branca e aprovar o que é "só Julio".

Papéis de cada pedido (request.state.papel):
  "humano"  trouxe o token humano válido;
  "agente"  trouxe o token do agente, ou chamou /api/agente/* ;
  "painel"  sem token, com o estúdio sem token configurado (uso local).

Endereços públicos (servidor 24 h, pelo túnel da Cloudflare):
  ESTUDIO_HOST_AGENTE   nome público do Grok (ex.: estudio-grok.roterizacao.cloud).
                        Por ele só abrem /grok* e /api/agente/*; o resto é 404.
                        Exige ESTUDIO_TOKEN. Em GET, aceita também ?chave=<ESTUDIO_TOKEN_LEITURA>
                        (só leitura), porque o Grok do navegador não manda cabeçalho.
  ESTUDIO_HOST_PAINEL   nome público do painel do Julio (ex.: estudio.roterizacao.cloud),
                        atrás do Cloudflare Access: o login é conferido pela assinatura
                        (app/acesso_cloudflare.py). Quem passa vira "painel".
                        Pode ser o MESMO nome do Grok: aí /grok e /api/agente seguem as
                        regras do Grok (no Access, esses caminhos ficam em "Bypass") e o
                        resto pede o login.

Limite honesto: o Grok Bot roda comandos no PC do Julio. A separação dos
tokens é regra de conduta + trilha de auditoria (docs/GROKBOT.md), não uma
barreira absoluta.
"""
from __future__ import annotations

import hmac
import os
import re

from .erros import resposta

HOSTS_LOCAIS = {"127.0.0.1", "localhost", "[::1]"}
LEITURA = {"GET", "HEAD", "OPTIONS"}

# O agente nunca apaga (menos cancelar trabalho) e nunca mexe em chave.
_CANCELAR_TRABALHO = re.compile(r"^/api/trabalhos/\d+$")


class ConfiguracaoInsegura(RuntimeError):
    pass


def _env(nome: str) -> str:
    return (os.environ.get(nome) or "").strip()


def _credencial(campo: str, variavel: str) -> str:
    """Token gerado pelo painel (segredos/tokens-agente.json) ou, sem ele, o do .env."""
    try:
        from .servicos import credenciais_agente
        return credenciais_agente.valor(campo)
    except Exception:
        return _env(variavel)


def token_agente() -> str:
    return _credencial("token", "ESTUDIO_TOKEN")


def token_humano() -> str:
    return _env("ESTUDIO_TOKEN_HUMANO")


def modo_lan() -> bool:
    return _env("ESTUDIO_LAN") == "1"


def token_leitura() -> str:
    return _credencial("leitura", "ESTUDIO_TOKEN_LEITURA")


def host_agente() -> str:
    return _env("ESTUDIO_HOST_AGENTE").lower()


def host_painel() -> str:
    return _env("ESTUDIO_HOST_PAINEL").lower()


def hosts_permitidos() -> set[str]:
    hosts = set(HOSTS_LOCAIS)
    if modo_lan():
        hosts |= {h.strip().lower() for h in _env("ESTUDIO_HOSTS").split(",") if h.strip()}
    hosts |= {h for h in (host_agente(), host_painel()) if h}
    return hosts


# O que o Grok pode abrir pelo endereço público dele.
_ROTAS_DO_AGENTE = re.compile(r"^/(grok(\.md)?(/.*)?|api/agente(/.*)?)$")


def conferir_inicio() -> None:
    """Recusa subir numa configuração que deixaria o estúdio aberto."""
    if modo_lan() and not token_agente():
        raise ConfiguracaoInsegura(
            "ESTUDIO_LAN=1 abre o painel para a rede, e sem ESTUDIO_TOKEN qualquer aparelho "
            "da rede poderia apagar episódios. Defina ESTUDIO_TOKEN (e ESTUDIO_TOKEN_HUMANO "
            "para as aprovações) ou tire ESTUDIO_LAN.")
    if host_agente() and not token_agente():
        raise ConfiguracaoInsegura(
            "ESTUDIO_HOST_AGENTE põe a API do agente na internet: defina ESTUDIO_TOKEN.")
    if token_leitura() and token_leitura() in (token_agente(), token_humano()):
        raise ConfiguracaoInsegura("ESTUDIO_TOKEN_LEITURA tem de ser diferente dos outros tokens.")
    if host_painel():
        from .acesso_cloudflare import configurado
        if not configurado():
            raise ConfiguracaoInsegura(
                "ESTUDIO_HOST_PAINEL põe o painel na internet: defina ESTUDIO_CF_EQUIPE, ESTUDIO_CF_AUD "
                "e ESTUDIO_EMAILS_ACESSO (login do Cloudflare Access).")
    if token_humano() and token_humano() == token_agente():
        raise ConfiguracaoInsegura(
            "ESTUDIO_TOKEN_HUMANO não pode ser igual a ESTUDIO_TOKEN: o humano aprova o que "
            "o agente não pode.")


def confere(recebido: str | None, esperado: str) -> bool:
    """Comparação em tempo constante. Sem token configurado, nunca confere."""
    if not esperado or not recebido:
        return False
    return hmac.compare_digest(recebido.encode("utf-8"), esperado.encode("utf-8"))


def nome_do_host(host: str) -> str:
    host = (host or "").lower()
    if host.startswith("["):
        return host.split("]")[0] + "]"
    return host.rsplit(":", 1)[0]


async def middleware(pedido, seguir):
    nome = nome_do_host(pedido.headers.get("host", ""))
    if nome not in hosts_permitidos():
        return resposta(403, "HOST_RECUSADO",
                        f"O painel só atende em http://127.0.0.1:8810 (pedido veio como '{nome}'). "
                        "Ele não abre pela rede.",
                        "Use o túnel ssh (iniciar.ps1) ou, na rede, ESTUDIO_LAN=1 + ESTUDIO_TOKEN.")
    try:
        conferir_inicio()
    except ConfiguracaoInsegura as erro:
        return resposta(503, "CONFIGURACAO_INSEGURA", str(erro),
                        "Corrija as variáveis ESTUDIO_* e reinicie o estúdio.")

    caminho = pedido.url.path
    metodo = pedido.method.upper()
    api = caminho.startswith("/api") or caminho == "/openapi.json"
    agente_rota = caminho.startswith("/api/agente")

    # Endereço público do Grok: só o manual e a API do agente. Se o painel usa o MESMO
    # endereço (estudio.roterizacao.cloud), o caminho decide: /grok e /api/agente são do
    # Grok (token); o resto é do painel (login do Access).
    rota_do_grok = bool(_ROTAS_DO_AGENTE.match(caminho))
    if host_agente() and nome == host_agente() and (rota_do_grok or nome != host_painel()):
        if not rota_do_grok:
            return resposta(404, "NAO_EXISTE_AQUI", "Por este endereço só abrem /grok e /api/agente.",
                            "Leia o manual em /grok.")
        if agente_rota and metodo in LEITURA and token_leitura() and confere(
                pedido.query_params.get("chave"), token_leitura()):
            pedido.state.papel = "agente"
            return await seguir(pedido)
        if agente_rota and pedido.query_params.get("chave") and metodo not in LEITURA:
            return resposta(403, "CHAVE_SO_LEITURA", "A chave na URL só vale para leitura (GET).",
                            "Para agir, mande o token no cabeçalho X-Estudio-Token.")

    # Endereço público do painel: só com o login do Cloudflare Access conferido.
    if host_painel() and nome == host_painel() and not (rota_do_grok and nome == host_agente()):
        from .acesso_cloudflare import email_do_login
        jwt_cf = pedido.headers.get("cf-access-jwt-assertion") or pedido.cookies.get("CF_Authorization")
        if not email_do_login(jwt_cf):
            return resposta(403, "LOGIN_NECESSARIO", "Este endereço exige o login do Julio (Cloudflare Access).",
                            "Abra o painel pelo endereço público e entre com o e-mail autorizado.")
        pedido.state.papel = "painel"
        return await seguir(pedido)

    humano = confere(pedido.headers.get("x-estudio-aprovacao"), token_humano())
    agente = confere(pedido.headers.get("x-estudio-token"), token_agente())
    pedido.state.papel = "humano" if humano else ("agente" if agente or agente_rota else "painel")

    if api and token_agente() and not (agente or humano):
        precisa = modo_lan() or agente_rota or metodo not in LEITURA
        if precisa:
            return resposta(401, "TOKEN_AUSENTE",
                            "Este pedido precisa do token do estúdio (header X-Estudio-Token).",
                            "No painel, digite o token quando ele pedir. No estudio.ps1, defina "
                            "ESTUDIO_TOKEN ou %LOCALAPPDATA%\\e-se-fosse\\token-agente.txt.")

    if pedido.state.papel == "agente" and api:
        if metodo == "DELETE" and not _CANCELAR_TRABALHO.match(caminho):
            return resposta(403, "APAGAR_SO_JULIO",
                            "Apagar é só com o Julio: o agente nunca apaga nada.",
                            "Arquive (é reversível) ou peça ao Julio para apagar no painel.")
        if caminho == "/api/ajustes/segredo":
            return resposta(403, "SEGREDO_SO_JULIO",
                            "Chaves de API só o Julio grava.",
                            "Peça ao Julio para guardar a chave em Ajustes › Chaves.")
        if caminho == "/api/ajustes" and metodo not in LEITURA:
            return resposta(403, "AJUSTE_SO_JULIO",
                            "Mudar Ajustes por esta rota é só com o Julio.",
                            "Use PATCH /api/agente/ajustes, que aceita a lista branca.")
    return await seguir(pedido)
