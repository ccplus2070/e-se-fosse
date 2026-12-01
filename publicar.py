"""Publica um episódio pronto no YouTube, com revisão humana.

    python publicar.py dados/episodios/ep002-... --formato short
    python publicar.py dados/episodios/ep002-... --formato longo --publico
    python publicar.py dados/episodios/ep002-... --formato completo   (na pasta do último)
    python publicar.py dados/episodios/ep002-... --formato short --privacidade unlisted
    python publicar.py dados/episodios/ep002-... --formato short --aprovar

Travas (por que existem):
  - Público ou não listado só com aprovação do Julio gravada em
    saida/aprovacao-<formato>.json (--aprovar). A aprovação guarda o hash do
    vídeo: se o vídeo for renderizado de novo, ela deixa de valer.
  - Enquanto youtube.auditoria_aprovada for false em Ajustes, o Google trava
    todo upload em privado; o script recusa --publico em vez de fingir.
  - selfDeclaredMadeForKids é sempre False (canal de 10 a 16 anos).
  - Título, descrição e tags passam pelo filtro de marca registrada.

Por padrão sobe como PRIVADO: você confere no YouTube Studio e publica com um
clique. Use --publico só quando quiser que entre no ar direto.

Configuração (uma vez):
  1. Google Cloud Console -> ativar "YouTube Data API v3".
  2. Criar credencial OAuth do tipo "App para computador" e baixar o JSON.
  3. Salvar como dados/youtube-client.json (NÃO versionar).
  4. Rodar qualquer comando acima: o navegador abre para autorizar e o token
     fica em dados/youtube-token.json.

A pasta do episódio precisa ter saida/publicacao.json (o produtor gera) e o
vídeo em saida/short.mp4 ou saida/longo.mp4.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

from app import config
from app.servicos import marcas

ESCOPOS = ["https://www.googleapis.com/auth/youtube.upload"]


def _servico():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as erro:
        raise SystemExit("Faltam as bibliotecas do YouTube.\n"
                         "Rode: pip install google-api-python-client google-auth-oauthlib") from erro

    cliente = config.DADOS / "youtube-client.json"
    token = config.DADOS / "youtube-token.json"
    if not cliente.exists():
        raise SystemExit(
            f"Não achei {cliente}.\n"
            "Baixe o JSON de credencial OAuth (App para computador) no Google Cloud "
            "e salve com esse nome. Veja o topo de publicar.py.")

    credenciais = None
    if token.exists():
        credenciais = Credentials.from_authorized_user_file(str(token), ESCOPOS)
    if not credenciais or not credenciais.valid:
        if credenciais and credenciais.expired and credenciais.refresh_token:
            credenciais.refresh(Request())
        else:
            fluxo = InstalledAppFlow.from_client_secrets_file(str(cliente), ESCOPOS)
            if os.environ.get("ESTUDIO_DENTRO_DOCKER") == "1":
                # No servidor não há navegador: o link aparece no Monitor do
                # painel. O Google devolve para localhost:8812, então no PC
                # rode antes: ssh -L 8812:localhost:8812 usuario@notebook
                credenciais = fluxo.run_local_server(
                    host="localhost", bind_addr="0.0.0.0", port=8812, open_browser=False,
                    authorization_prompt_message=(
                        "YouTube: abra este link no navegador para autorizar "
                        "(com o túnel ssh na porta 8812 aberto): {url}"),
                    success_message="Autorizado. Pode fechar esta aba e voltar ao estúdio.")
            else:
                credenciais = fluxo.run_local_server(port=0)
        token.write_text(credenciais.to_json(), "utf-8")
    return build("youtube", "v3", credentials=credenciais)


def _metadados(pasta: Path, formato: str = "short") -> dict:
    """O texto do vídeo: publicacao.json no Short/longo, o do completo ao lado dele."""
    nome = "publicacao-completo.json" if formato == "completo" else "publicacao.json"
    arquivo = pasta / "saida" / nome
    if not arquivo.exists():
        raise SystemExit(f"Falta {arquivo}. Produza o episódio de novo para gerar os metadados.")
    return json.loads(arquivo.read_text("utf-8"))


def _hash(video: Path) -> str:
    h = hashlib.sha256()
    with video.open("rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloco)
    return h.hexdigest()


def _arquivo_aprovacao(pasta: Path, formato: str) -> Path:
    return pasta / "saida" / f"aprovacao-{formato}.json"


def aprovar(pasta: Path, formato: str, responder=input) -> dict:
    """Mostra o que vai ao ar e grava a aprovação humana com o hash do vídeo."""
    meta = _metadados(pasta, formato)
    video = pasta / "saida" / f"{formato}.mp4"
    if not video.exists():
        raise SystemExit(f"Não existe {video}. Produza o render final antes de aprovar.")
    print(f"\nTítulo:    {meta['titulo']}\nDescrição: {meta['descricao'][:300]}\n"
          f"Vídeo:     {video}\n")
    if str(responder("Assistiu ao vídeo e aprova a publicação? Digite 'sim': ")).strip().lower() != "sim":
        raise SystemExit("Não aprovado. Nada foi gravado.")
    registro = {"aprovado_em": datetime.now().isoformat(timespec="seconds"),
                "formato": formato, "video_sha256": _hash(video), "titulo": meta["titulo"]}
    _arquivo_aprovacao(pasta, formato).write_text(
        json.dumps(registro, ensure_ascii=False, indent=2), "utf-8")
    return registro


def conferir_antes_de_subir(pasta: Path, formato: str, privacidade: str, meta: dict,
                            video: Path, publicar_em: str | None = None,
                            simular: bool = False) -> None:
    """Tudo que barra o upload, com o que fazer. Roda antes de abrir o OAuth.

    publicar_em (agendamento nativo do YouTube) conta como ir ao ar: exige a
    mesma auditoria e a mesma aprovação de "público".
    simular=True confere sem a aprovação (o pedido de publicação roda antes
    de o Julio aprovar).
    """
    from app.servicos import destinos
    from app.erros import ErroEstudio
    try:
        destinos.conferir("youtube", formato, pasta)
        from app.servicos.publicacao import conferir_resolucao
        conferir_resolucao(video)          # nada abaixo de 1080p (o rascunho é 720p)
    except ErroEstudio as erro:
        raise SystemExit(f"{erro.mensagem} {erro.como_resolver}") from None
    cfg = config.carregar()
    if cfg["canal"].get("feito_para_criancas"):
        raise SystemExit(
            "Ajustes diz feito_para_criancas=true, mas o canal é de 10 a 16 anos e a "
            "regra é selfDeclaredMadeForKids=false. Corrija em Ajustes › canal.")
    if privacidade != "private" or publicar_em:
        if not cfg["youtube"].get("auditoria_aprovada"):
            raise SystemExit(
                "O projeto do Google ainda não passou na auditoria da YouTube Data API: "
                "o YouTube trava o vídeo em privado de qualquer jeito (e não aceita "
                "agendamento). Suba como privado e publique pelo Studio, ou marque "
                "youtube.auditoria_aprovada quando o Google aprovar.")
    if (privacidade != "private" or publicar_em) and not simular:
        arq = _arquivo_aprovacao(pasta, formato)
        if not arq.exists():
            raise SystemExit(
                f"Sem aprovação para ir ao ar. Rode: python publicar.py {pasta} "
                f"--formato {formato} --aprovar  (ou suba como privado).")
        aprov = json.loads(arq.read_text("utf-8"))
        if aprov.get("video_sha256") != _hash(video):
            raise SystemExit(
                "O vídeo mudou depois da aprovação (outro render). Assista de novo e "
                "rode --aprovar outra vez.")
    if not cfg["roteiro"].get("permitir_marcas", False):
        texto = " ".join([meta.get("titulo", ""), meta.get("descricao", ""),
                          " ".join(meta.get("hashtags", []))])
        citadas = marcas.achar(texto)
        if citadas:
            raise SystemExit(
                f"Título, descrição ou tags citam marca registrada ({', '.join(citadas)}). "
                f"Edite {pasta / 'saida' / 'publicacao.json'} e troque pelo clichê.")
    if len(meta.get("titulo", "")) > 100:
        raise SystemExit("Título com mais de 100 caracteres: o YouTube recusa.")


def corpo_do_upload(meta: dict, privacidade: str, publicar_em: str | None = None) -> dict:
    """O que vai para o YouTube. selfDeclaredMadeForKids é SEMPRE False (regra 1).

    Com publicar_em, o vídeo sobe privado com status.publishAt: o próprio
    YouTube publica na hora marcada (agendamento nativo).
    """
    # containsSyntheticMedia=False: o rótulo de IA só é obrigatório quando o
    # vídeo PARECE real (pessoa real, lugar real alterado). Desenho 2D não é.
    status: dict = {"privacyStatus": privacidade, "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": False}
    if publicar_em:
        quando = datetime.fromisoformat(str(publicar_em).replace("Z", "+00:00"))
        if quando.tzinfo is None:
            quando = quando.astimezone()
        status.update(privacyStatus="private", publishAt=quando.isoformat(timespec="seconds"))
    return {
        "snippet": {
            "title": meta["titulo"],
            "description": meta["descricao"],
            "tags": [h.lstrip("#") for h in meta.get("hashtags", [])],
            "categoryId": "1",            # Film & Animation
            "defaultLanguage": "pt-BR",
            "defaultAudioLanguage": "pt-BR",
        },
        "status": status,
    }


def publicar(pasta: Path, formato: str, privacidade: str, publicar_em: str | None = None) -> dict:
    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError as erro:
        raise SystemExit("Rode: pip install google-api-python-client") from erro

    meta = _metadados(pasta, formato)
    video = pasta / "saida" / f"{formato}.mp4"
    if not video.exists():
        raise SystemExit(f"Não existe {video}. Esse episódio não tem esse formato.")
    conferir_antes_de_subir(pasta, formato, privacidade, meta, video, publicar_em)

    corpo = corpo_do_upload(meta, privacidade, publicar_em)

    youtube = _servico()
    pedido = youtube.videos().insert(
        part="snippet,status",
        body=corpo,
        media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True),
    )
    resposta = None
    while resposta is None:
        estado, resposta = pedido.next_chunk()
        if estado:
            print(f"  enviando… {int(estado.progress() * 100)}%")

    video_id = resposta["id"]
    url = f"https://youtube.com/shorts/{video_id}" if formato == "short" else \
        f"https://youtube.com/watch?v={video_id}"      # longo e completo

    # Thumbnail 16:9 só faz sentido no vídeo longo; Short usa o primeiro frame.
    capas = meta.get("capas") or []
    if formato == "longo" and capas:
        try:
            youtube.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(capas[0]),
            ).execute()
        except Exception as erro:            # thumbnail é opcional
            print(f"  capa não enviada: {str(erro)[:100]}")

    registro = {"video_id": video_id, "url": url, "formato": formato,
                "privacidade": corpo["status"]["privacyStatus"], "titulo": meta["titulo"],
                "publish_at": corpo["status"].get("publishAt")}
    (pasta / "saida" / f"publicado-{formato}.json").write_text(
        json.dumps(registro, ensure_ascii=False, indent=2), "utf-8")
    return registro


def main() -> None:
    p = argparse.ArgumentParser(description="Publica um episódio no YouTube")
    p.add_argument("pasta", help="pasta do episódio (a que tem saida/)")
    p.add_argument("--formato", choices=("short", "longo", "completo"), default="short")
    p.add_argument("--publico", action="store_true",
                   help="publica direto (o padrão é privado, para revisão)")
    p.add_argument("--privacidade", choices=("private", "unlisted", "public"),
                   default=None)
    p.add_argument("--aprovar", action="store_true",
                   help="grava a sua aprovação deste render (não sobe nada)")
    args = p.parse_args()

    pasta = Path(args.pasta)
    if not pasta.is_absolute():
        pasta = (config.EPISODIOS.parent.parent / pasta).resolve()
    if not pasta.exists():
        raise SystemExit(f"Pasta não encontrada: {pasta}")

    if args.aprovar:
        r = aprovar(pasta, args.formato)
        print(f"aprovado: {r['titulo']} ({r['aprovado_em']})")
        return

    privacidade = args.privacidade or ("public" if args.publico else "private")
    print(f"Publicando {args.formato} de {pasta.name} como {privacidade}…")
    r = publicar(pasta, args.formato, privacidade)
    print(f"\nok: {r['url']}")
    print(f"revise em https://studio.youtube.com/video/{r['video_id']}/edit")


if __name__ == "__main__":
    main()
