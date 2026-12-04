"""Configuração do Estúdio E Se Fosse.

Segredos (chaves de API) ficam no cofre do Windows via keyring, nunca em arquivo.
O resto fica em dados/config.json, editável pela tela de Ajustes.
"""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import keyring
except Exception:  # pragma: no cover
    keyring = None

RAIZ = Path(__file__).resolve().parent.parent
# ESTUDIO_DADOS troca a pasta de dados (testes do CLI, outra instalação)
DADOS = Path(__import__("os").environ.get("ESTUDIO_DADOS") or RAIZ / "dados")
EPISODIOS = DADOS / "episodios"
PERSONAGENS = DADOS / "personagens"
VOZES = DADOS / "vozes"
CENARIOS = DADOS / "cenarios"
RADAR = DADOS / "radar"
TRILHAS = DADOS / "trilhas"
CONFIG_JSON = DADOS / "config.json"
BANCO = DADOS / "estudio.db"

SERVICO_KEYRING = "e-se-fosse"

PADRAO: dict[str, Any] = {
    "canal": {
        "destinos": {
            "avulso": {"youtube": True, "tiktok": True, "instagram": True},
            "serie": {"youtube": False, "tiktok": True, "instagram": True},
        },
        "nome": "E Se Fosse?",
        "idioma": "pt-BR",
        "publico": "10-16",
        "feito_para_criancas": False,
        "horario_short": "08:00",
        "dias_longo": ["qua", "sab"],
        "hora_longo": "17:00",
        "fila_minima_dias": 7,
    },
    "voz": {
        # "edge"        = vozes prontas da Microsoft. PADRÃO (decisão do Julio,
        #                 29/11/2026): o VoiceStudio reinicia em laço e o motor
        #                 padrão dele não é comercial.
        # "voicestudio" = API local compatível com ElevenLabs (grátis)
        # "elevenlabs"  = API oficial (precisa de plano pago para uso comercial)
        # "chatterbox"  = PADRÃO (decisão do Julio, 02/12/2026): entonação de desenho na placa do PC,
        #                 dada pelo roteiro; Edge de reserva com o PC desligado.
        "provedor": "chatterbox",
        "base_url": "http://127.0.0.1:3900",
        "modelo": "chatterbox-pt-br",
        "bloquear_nao_comercial": True,
        "modelos_nao_comerciais": ["omnivoice", "f5-tts", "xtts"],
        # Edge TTS como reserva quando outro provedor cai, inclusive no render
        # final (decisão do Julio). A troca vale para o episódio inteiro.
        "cair_para_edge": True,
    },
    "video": {
        # Melhorias do motor no E se fosse? (vida no fundo, céu, objeto em ação, sons pela voz).
        # Fica desligada até o Julio aprovar o "comparar"; o roteiro pode mandar por cima.
        "melhorias_motor": False,
    },
    "imagem": {
        # "comfyui" (local, grátis) é o PADRÃO; o Gemini (pago) só entra como
        # reserva quando o ComfyUI falha, e só ele conta para o teto diário.
        "provedor": "comfyui",
        # Cai no Gemini (pago) quando o ComfyUI falha? A tela usa esta chave;
        # o código também aceita o nome antigo "cair_para_gemini".
        "gemini_reserva": True,
        "modelo": "gemini-3-pro-image",
        "comfyui_url": "http://127.0.0.1:8188",
        # Dois limites para o Gemini pago; vale o que bater primeiro (decisão do Julio):
        # quantidade de imagens por dia (0 = sem limite) e o teto em US$ abaixo.
        "limite_diario_gemini": 40,
        # Regra 18: UMA imagem por personagem por cena, desenhada pelo Desenhista.
        # O jeito antigo (um desenho novo a cada fala) fazia o personagem
        # "piscar" e mudar de cara no meio da cena, porque cada desenho da IA
        # sai um pouco diferente, e multiplicava o custo de arte. Só ligue
        # isto para comparar com o antigo. É uma chave NOVA de propósito: a
        # antiga "dirigir_por_fala" ficou gravada como true no config.json de
        # quem salvou os Ajustes, e voltaria ao jeito antigo sem ninguém pedir.
        "voltar_desenho_por_fala": False,
        # Gancho para a boca (Rhubarb, depois): "modulo:funcao" que recebe o
        # desenho da cena e devolve o MESMO desenho com a boca por cima, do
        # mesmo tamanho. Nunca troca o desenho inteiro. Vazio = sem boca.
        "camada_boca": "",
        # Modelo local recomendado: FLUX.2 [klein] 4B, Apache 2.0 (uso comercial).
        # Os nomes são os da ComfyUI (models/diffusion_models, text_encoders, vae).
        "comfyui_modelo": "flux-2-klein-4b-fp8.safetensors",
        "comfyui_texto": "qwen_3_4b.safetensors",
        "comfyui_vae": "flux2-vae.safetensors",
        # Qual fluxo do FLUX.2 [klein] usar com a folha do personagem:
        # "v3" = o testado pelo Julio (KSampler, 20 passos); "oficial" = o modelo
        # da ComfyUI (4 passos, mais rápido). Sem folha, sempre o oficial.
        "fluxo_klein": "v3",
        # Checkpoints que VOCÊ conferiu como comerciais e quer liberar além da
        # lista do código. Formato: {"pedaço-do-nome": "licença e link"}.
        "modelos_comerciais_extra": {},
        # Teto de gasto em imagem PAGA (Gemini, reserva) por dia (US$). 0 = sem teto.
        "teto_usd_dia": 10.0,
        # Preço estimado por imagem; confira na página de preços do Gemini.
        "custo_usd": {"gemini-3-pro-image": 0.134, "gemini-3.1-flash-image": 0.039},
        # Modelos locais que NÃO podem entrar: qualidade ruim já medida
        # (Qwen-Image-Edit Q3_K_M deforma e leva 5 min) ou licença não comercial.
        "modelos_bloqueados": ["q3_k_m"],
        # SDXL img2img não muda a pose: só serve para comparar_imagem.py.
        "permitir_sdxl_img2img": False,
        "estilo": (
            "2D hand-drawn comedy cartoon, thick wobbly black ink outlines, flat vibrant colors, "
            "big round expressive eyes, exaggerated funny expression, simple doodle style, "
            "minimal shading, motion lines and sweat drops where fitting. Original character design."
        ),
    },
    "roteiro": {
        # "cli" usa a assinatura do Claude Code; "api" usa a chave da Anthropic
        "provedor": "cli",
        "modelo": "claude-opus-5-5",
        "min_falas_personagem": 0.6,
        # True mantém nome de obra no tema; o YouTube pode derrubar
        "permitir_marcas": False,
    },
    "desenhista": {
        # Quantas vezes o Desenhista redesenha uma imagem reprovada na
        # autoconferência antes de desistir (e cair na reserva).
        "tentativas": 3,
        # Gancho para um modelo de visão conferir enredo, placas em português
        # e 4 a 6 objetos. Vazio = essas regras ficam para o Diretor de arte.
        # Formato "modulo:funcao", que recebe (imagem, pedido) e devolve
        # uma lista de problemas em português.
        "verificador_visual": "",
    },
    # Radar de virais: termos de busca (vazio = os padrão de radar.py). Os
    # canais vigiados ficam em dados/radar/canais.json.
    "radar": {
        "termos": [],
    },
    # DECISÃO DO JULIO: quem aprova cada etapa ("julio_ou_agente" | "julio").
    # Etapa "julio" exige o token humano (X-Estudio-Aprovacao).
    "aprovacoes": {
        "roteiro": "julio_ou_agente",
        "arte": "julio_ou_agente",
        "previa": "julio",
        "publicacao": "julio",
        # render final recusa (409) se roteiro ou arte não estiverem aprovados
        "exigir_antes_do_final": True,
    },
    # DECISÃO DO JULIO: pela API do agente, todo envio passa por pedido aprovado.
    "publicacao": {
        "agente_pode_subir_privado": False,
    },
    "youtube": {
        "conectado": False,
        "canal_id": "",
        "projeto_radar_separado": True,
        # Enquanto o projeto do Google não passar na auditoria da API, todo
        # upload fica travado em privado. Mude para True quando o Google aprovar.
        "auditoria_aprovada": False,
    },
}


def _fundir(base: dict, novo: dict) -> dict:
    saida = dict(base)
    for chave, valor in (novo or {}).items():
        if isinstance(valor, dict) and isinstance(saida.get(chave), dict):
            saida[chave] = _fundir(saida[chave], valor)
        else:
            saida[chave] = valor
    return saida


def garantir_pastas() -> None:
    for pasta in (DADOS, EPISODIOS, PERSONAGENS, VOZES, CENARIOS, RADAR, TRILHAS):
        pasta.mkdir(parents=True, exist_ok=True)


def _do_ambiente(cfg: dict) -> dict:
    """No Docker, os endereços dos serviços vêm do docker-compose.

    ESTUDIO_COMFYUI_URL e ESTUDIO_VOZ_URL valem mais que o config.json, porque
    dentro do container 127.0.0.1 é o próprio container, não o ComfyUI.
    """
    import os
    if os.environ.get("ESTUDIO_COMFYUI_URL"):
        cfg["imagem"]["comfyui_url"] = os.environ["ESTUDIO_COMFYUI_URL"]
    if os.environ.get("ESTUDIO_VOZ_URL"):
        cfg["voz"]["base_url"] = os.environ["ESTUDIO_VOZ_URL"]
    return cfg


def _json_valido(caminho: Path) -> dict | None:
    """Lê um JSON de objeto; qualquer problema devolve None (nunca levanta)."""
    try:
        dados = json.loads(caminho.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return dados if isinstance(dados, dict) else None


def gravar_json(caminho: Path, dados: Any, **kw: Any) -> None:
    """Grava JSON de forma atômica (temporário + os.replace): quem lê no meio nunca vê arquivo pela metade.

    Use para todo JSON que o painel lê enquanto a produção grava (conversa ao vivo, laudos, roteiro).
    """
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    kw.setdefault("ensure_ascii", False)
    tmp = caminho.with_name(f".{caminho.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(dados, **kw), "utf-8")
    os.replace(tmp, caminho)


def _escrever_atomico(caminho: Path, dados: dict) -> None:
    """Grava num temporário ao lado e troca de uma vez com os.replace.

    write_text direto deixava o config.json pela metade se o processo caísse
    no meio da gravação; e um config.json pela metade fazia o estúdio voltar
    aos padrões, perdendo os Ajustes.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), "utf-8")
    os.replace(temporario, caminho)


BACKUP_CONFIG = "config.json.bak"


def _recuperar_config() -> dict | None:
    """config.json ilegível: guarda o arquivo quebrado e usa o backup mais novo.

    Antes, JSONDecodeError devolvia os padrões em silêncio e o próximo salvar()
    sobrescrevia o arquivo quebrado: o usuário perdia todos os Ajustes.
    """
    quebrado = CONFIG_JSON.with_name(f"config.json.corrompido-{datetime.now():%Y%m%d-%H%M%S}")
    try:
        CONFIG_JSON.replace(quebrado)
    except OSError:
        return None
    backups = sorted(CONFIG_JSON.parent.glob("config.json.bak*"),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    for backup in backups:
        dados = _json_valido(backup)
        if dados is not None:
            _escrever_atomico(CONFIG_JSON, dados)   # o recuperado vira o atual
            print(f"config.json ilegível; Ajustes recuperados de {backup.name} "
                  f"(o arquivo quebrado ficou em {quebrado.name})")
            return dados
    print("config.json ilegível e nenhum backup válido; o arquivo quebrado ficou "
          f"em {quebrado.name}")
    return None


def carregar() -> dict:
    garantir_pastas()
    dados = _json_valido(CONFIG_JSON) if CONFIG_JSON.exists() else None
    if dados is None and CONFIG_JSON.exists():
        dados = _recuperar_config()
    if dados is not None:
        return _do_ambiente(_fundir(PADRAO, dados))
    return _do_ambiente(json.loads(json.dumps(PADRAO)))


def salvar(novo: dict) -> dict:
    garantir_pastas()
    atual = _fundir(carregar(), novo)
    if CONFIG_JSON.exists():        # ponto de volta antes de trocar o arquivo
        try:
            shutil.copy2(CONFIG_JSON, CONFIG_JSON.with_name(BACKUP_CONFIG))
        except OSError:
            pass
    _escrever_atomico(CONFIG_JSON, atual)
    return atual


# Versão do formato do dados/config.json. O arquivo gravado vale POR CIMA dos
# padrões, então decisões novas não chegam sozinhas a quem já salvou Ajustes:
# migrar() aplica cada uma uma vez, com backup antes.
CONFIG_VERSAO = 3


def migrar() -> dict[str, Any] | None:
    """Leva o config.json gravado para a versão atual. Devolve o que mudou
    (para virar evento) ou None se não havia nada a fazer."""
    if not CONFIG_JSON.exists():
        return None
    try:
        atual = json.loads(CONFIG_JSON.read_text("utf-8")) or {}
    except (OSError, json.JSONDecodeError):
        return None
    versao = int(atual.get("config_versao") or 0)
    if versao >= CONFIG_VERSAO:
        return None

    backup = CONFIG_JSON.with_name(f"config.json.bak-{datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(CONFIG_JSON, backup)
    mudou: dict[str, Any] = {}

    def trocar(secao: str, chave: str, valor: Any, so_se_faltar: bool = False) -> None:
        grupo = atual.setdefault(secao, {})
        if so_se_faltar and chave in grupo:
            return
        if grupo.get(chave) != valor:
            mudou[f"{secao}.{chave}"] = {"antes": grupo.get(chave), "depois": valor}
            grupo[chave] = valor

    # Decisões do Julio (29–30/11/2026)
    trocar("voz", "provedor", "edge")
    trocar("voz", "cair_para_edge", True)
    trocar("imagem", "provedor", "comfyui")
    trocar("imagem", "teto_usd_dia", 10.0, so_se_faltar=True)
    if "dirigir_por_fala" in atual.get("imagem", {}):
        mudou["imagem.dirigir_por_fala"] = {"antes": atual["imagem"].pop("dirigir_por_fala"),
                                            "depois": "removida (vale voltar_desenho_por_fala)"}
    atual["config_versao"] = CONFIG_VERSAO
    _escrever_atomico(CONFIG_JSON, atual)
    return {"de": versao, "para": CONFIG_VERSAO, "backup": backup.name, "mudou": mudou}


# No Docker não há cofre do Windows: as chaves ficam neste arquivo, fora de
# dados/ (que pode ir para backup) e com permissão só do dono. Nunca versionar.
# ESTUDIO_SEGREDOS aponta para uma pasta FORA do projeto (no PC do Julio:
# %LOCALAPPDATA%\e-se-fosse\segredos): copiar, zipar ou mandar a pasta do projeto
# para outra IA nunca leva chave. Sem ela, vale a pasta segredos/ do projeto.
SEGREDOS = Path(os.environ.get("ESTUDIO_SEGREDOS") or (RAIZ / "segredos")) / "chaves.json"


def _dentro_docker() -> bool:
    import os
    return os.environ.get("ESTUDIO_DENTRO_DOCKER") == "1"


def _ler_arquivo_segredos() -> dict[str, str]:
    try:
        return json.loads(SEGREDOS.read_text("utf-8"))
    except Exception:
        return {}


def segredo(nome: str) -> str | None:
    """Lê uma chave: variável de ambiente > arquivo de segredos > cofre do Windows.

    nome: gemini | elevenlabs | anthropic | voicestudio | youtube
    """
    import os

    do_ambiente = os.environ.get(f"ESTUDIO_{nome.upper()}")
    if do_ambiente:
        return do_ambiente
    do_arquivo = _ler_arquivo_segredos().get(nome)
    if do_arquivo:
        return do_arquivo
    if keyring is None or _dentro_docker():
        return None
    try:
        return keyring.get_password(SERVICO_KEYRING, nome)
    except Exception:
        return None


def guardar_segredo(nome: str, valor: str) -> bool:
    if keyring is not None and not _dentro_docker():
        try:
            keyring.set_password(SERVICO_KEYRING, nome, valor)
            return True
        except Exception:
            pass
    # Docker (ou Windows sem cofre): arquivo de segredos. No Linux (o .24) o chmod 600 deixa só o
    # dono ler; no Windows o chmod quase não tem efeito (não restringe outros usuários): lá o caminho
    # seguro é o cofre do Windows (keyring), tentado acima.
    try:
        SEGREDOS.parent.mkdir(parents=True, exist_ok=True)
        dados = _ler_arquivo_segredos()
        dados[nome] = valor
        gravar_json(SEGREDOS, dados, indent=2)
        try:
            os.chmod(SEGREDOS, 0o600)
        except OSError:
            pass
        return True
    except Exception:
        return False


def tem_segredo(nome: str) -> bool:
    return bool(segredo(nome))
