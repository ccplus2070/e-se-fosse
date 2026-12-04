"""Publicação no YouTube: pedido → aprovação do Julio → envio.

Estados: aguardando_aprovacao → aprovado → enviando → enviado | falhou,
e também reprovado | cancelado | invalidado.

- Pedido (agente pode): confere o pacote e as travas do publicar.py em modo
  simulação, grava o sha256 do vídeo, o título e a descrição.
- Aprovação (só o Julio): o hash enviado tem que bater com o vídeo AGORA e com
  o do pedido. Grava saida/aprovacao-<formato>.json (o mesmo do
  `publicar.py --aprovar`), que é o que o upload confere.
- Envio (agente pode, só aprovado): confere o hash de novo; se mudou, o pedido
  vira "invalidado". Roda como tarefa leve publicar-<id>-<formato>.

selfDeclaredMadeForKids é sempre False (publicar.corpo_do_upload).
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from .. import banco
from ..erros import ErroEstudio
from . import checkpoints, eventos, galeria

FORMATOS = ("short", "longo", "completo")
PRIVACIDADES = ("private", "unlisted", "public")


def _pasta(eid: int) -> Path:
    from ..painel_api import _pasta_do_episodio
    pasta = _pasta_do_episodio(eid)
    if not pasta:
        raise ErroEstudio(400, "SEM_VIDEO", f"O episódio {eid} ainda não foi produzido.",
                          "Produza o episódio antes de pedir publicação.")
    return pasta


def _video(eid: int, formato: str, rede: str = "youtube") -> Path:
    from ..painel_api import _episodio
    from . import destinos
    pasta = _pasta(eid)
    destinos.conferir(rede, formato, pasta, _episodio(eid))
    video = pasta / "saida" / f"{formato}.mp4"
    if not video.exists():
        raise ErroEstudio(400, "SEM_VIDEO", f"Este episódio não tem o vídeo {formato}.",
                          "Produza o formato pedido (longo precisa de roteiro com 10+ cenas; "
                          "completo só existe na pasta do último episódio de uma novelinha).")
    conferir_resolucao(video)
    return video


RESOLUCAO_MINIMA = 1080      # lado menor: 1080x1920 (Short) ou 1920x1080 (longo)


def resolucao(video: Path) -> tuple[int, int] | None:
    """(largura, altura) pelo cabeçalho do ffmpeg; None se não der para ler."""
    from . import montagem
    d = montagem.descricao_video(video)
    return (d["largura"], d["altura"]) if d else None


def conferir_resolucao(video: Path) -> None:
    """Para o YouTube (e o TikTok) só sai vídeo com pelo menos 1080p.

    O rascunho (720x1280) é gravado no mesmo short.mp4 que o final; sem esta trava
    uma prévia podia ser pedida, aprovada e enviada. Arquivo que o ffmpeg não lê
    não é barrado aqui (a própria plataforma recusa).
    """
    r = resolucao(video)
    if r and min(r) < RESOLUCAO_MINIMA:
        raise ErroEstudio(422, "VIDEO_ABAIXO_1080P",
                          f"O {video.name} está em {r[0]}x{r[1]}: abaixo de 1080p não vai para o YouTube nem para o TikTok.",
                          "É o rascunho. Produza o final (produzir <id> -Final ou 'Produzir final' no painel).",
                          detalhes={"largura": r[0], "altura": r[1], "minimo": RESOLUCAO_MINIMA})


def _ler(pid: int, eid: int | None = None) -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM pedido_publicacao WHERE id = ?", (pid,)).fetchone()
    if linha is None or (eid is not None and linha["episodio_id"] != eid):
        raise ErroEstudio(404, "PEDIDO_NAO_EXISTE", f"Pedido de publicação {pid} não existe.",
                          "Veja os pedidos em GET …/episodios/{id}/publicacao.")
    return dict(linha)


def _mudar(pid: int, **campos: Any) -> None:
    sets = ", ".join(f"{k} = ?" for k in campos)
    with banco.conectar() as con:
        con.execute(f"UPDATE pedido_publicacao SET {sets} WHERE id = ?", [*campos.values(), pid])


def _so_julio(papel: str) -> None:
    if papel not in ("humano", "painel"):
        raise ErroEstudio(403, "APROVACAO_HUMANA", "Aprovar ou reprovar publicação é só com o Julio.",
                          "Mande o laudo e o link da prévia ao Julio; ele aprova no painel "
                          "(botão Aprovar publicação).")


def _sem_systemexit(fazer, *a, **k):
    """publicar.py avisa com SystemExit; aqui isso vira erro legível (422)."""
    try:
        return fazer(*a, **k)
    except SystemExit as erro:
        raise ErroEstudio(422, "PUBLICACAO_RECUSADA", str(erro) or "Upload recusado.",
                          "Leia a mensagem: ela diz o que corrigir.", regra=None) from None


def listar(eid: int) -> dict[str, Any]:
    with banco.conectar() as con:
        pedidos = banco.dics(con.execute(
            "SELECT * FROM pedido_publicacao WHERE episodio_id = ? ORDER BY id DESC", (eid,)).fetchall())
    from ..painel_api import _pasta_do_episodio
    pasta = _pasta_do_episodio(eid)
    publicados = []
    if pasta:
        for f in FORMATOS:
            arq = pasta / "saida" / f"publicado-{f}.json"
            if arq.exists():
                try:
                    publicados.append(json.loads(arq.read_text("utf-8")))
                except (OSError, ValueError):
                    pass
    return {"pedidos": pedidos, "publicados": publicados}


def pedir(eid: int, formato: str, privacidade: str, publicar_em: str | None, criado_por: str) -> dict[str, Any]:
    import publicar as pub
    from . import agenda, conformidade
    if formato not in FORMATOS:
        raise ErroEstudio(400, "FORMATO_INVALIDO", f"Formato '{formato}' não existe.",
                          "Use short, longo ou completo.")
    if privacidade not in PRIVACIDADES:
        raise ErroEstudio(400, "PRIVACIDADE_INVALIDA", f"Privacidade '{privacidade}' não existe.",
                          "Use private, unlisted ou public.")
    video = _video(eid, formato)
    pasta = video.parent.parent
    meta = _sem_systemexit(pub._metadados, pasta, formato)
    quando = agenda.sem_fuso(publicar_em) if publicar_em else None
    _sem_systemexit(pub.conferir_antes_de_subir, pasta, formato, privacidade, meta, video,
                    publicar_em, simular=True)
    pacote = conformidade.conferir_pacote(eid)
    if not pacote["ok"]:
        raise ErroEstudio(422, "PACOTE_REPROVADO",
                          f"Pacote reprovado nas regras {pacote['reprovadas']}.",
                          "Veja detalhes.conformidade.regras[*].correcao.",
                          detalhes={"conformidade": pacote})
    sha = galeria.sha256(video)
    with banco.conectar() as con:
        cur = con.execute(
            "INSERT INTO pedido_publicacao (episodio_id, formato, privacidade, publicar_em, video_sha256, "
            "titulo, descricao, estado, criado_por, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (eid, formato, privacidade, quando, sha, meta.get("titulo", ""), meta.get("descricao", ""),
             "aguardando_aprovacao", criado_por, eventos.agora_iso()))
        pid = cur.lastrowid
    checkpoints.reabrir(eid, "publicacao", f"pedido {pid}")
    eventos.publicar("publicacao.pedida", f"Episódio {eid}: pedido {pid} ({formato}, {privacidade}) "
                     "esperando o Julio aprovar.", episodio_id=eid,
                     dados={"pedido": pid, "formato": formato, "privacidade": privacidade})
    p = _ler(pid)
    p["link_previa"] = f"/api/arquivo/episodios/{pasta.name}/saida/{formato}.mp4"
    return p


def aprovar(eid: int, pid: int, sha_enviado: str, papel: str) -> dict[str, Any]:
    from datetime import datetime
    _so_julio(papel)
    p = _ler(pid, eid)
    if p["estado"] != "aguardando_aprovacao":
        raise ErroEstudio(409, "PEDIDO_NAO_ESPERA", f"O pedido {pid} está '{p['estado']}'.",
                          "Só se aprova pedido aguardando aprovação.")
    video = _video(eid, p["formato"])
    agora = galeria.sha256(video)
    if agora != p["video_sha256"]:
        _mudar(pid, estado="invalidado", erro="o vídeo mudou depois do pedido")
        eventos.publicar("publicacao.invalidada", f"Pedido {pid}: o vídeo mudou depois do pedido.",
                         "aviso", episodio_id=eid, dados={"pedido": pid})
        raise ErroEstudio(409, "VIDEO_MUDOU", "O vídeo foi renderizado de novo depois do pedido.",
                          "Peça a publicação de novo, com o vídeo atual.")
    if (sha_enviado or "").lower() != agora:
        raise ErroEstudio(409, "HASH_DIFERENTE", "O hash enviado não é o do vídeo atual.",
                          "Assista à prévia e aprove o vídeo que está lá agora.")
    from . import antes_de_publicar
    if not antes_de_publicar.conferir(eid)["pode_aprovar"]:
        raise ErroEstudio(409, "ANTES_DE_PUBLICAR", "A lista \"Antes de publicar\" ainda não está completa.",
                          "Resolva os itens com problema e marque os que você confere à mão, na aba Publicar.")
    quem = "julio"
    registro = {"aprovado_em": datetime.now().isoformat(timespec="seconds"), "formato": p["formato"],
                "video_sha256": agora, "titulo": p["titulo"], "pedido": pid, "por": quem}
    (video.parent / f"aprovacao-{p['formato']}.json").write_text(
        json.dumps(registro, ensure_ascii=False, indent=2), "utf-8")
    _mudar(pid, estado="aprovado", aprovado_por=quem, aprovado_em=eventos.agora_iso())
    checkpoints._gravar(eid, "publicacao", "aprovado", quem, f"pedido {pid}", agora)
    eventos.publicar("publicacao.aprovada", f"Pedido {pid} aprovado pelo Julio.", "bom",
                     episodio_id=eid, dados={"pedido": pid})
    return _ler(pid)


def reprovar(eid: int, pid: int, nota: str, papel: str) -> dict[str, Any]:
    _so_julio(papel)
    p = _ler(pid, eid)
    if p["estado"] not in ("aguardando_aprovacao", "aprovado"):
        raise ErroEstudio(409, "PEDIDO_NAO_ESPERA", f"O pedido {pid} está '{p['estado']}'.",
                          "Nada a reprovar.")
    _mudar(pid, estado="reprovado", erro=(nota or "")[:500])
    checkpoints._gravar(eid, "publicacao", "reprovado", "julio", nota)
    eventos.publicar("publicacao.reprovada", f"Pedido {pid} reprovado: {nota}", "aviso",
                     episodio_id=eid, dados={"pedido": pid, "nota": nota})
    return _ler(pid)


def cancelar(eid: int, pid: int) -> dict[str, Any]:
    p = _ler(pid, eid)
    if p["estado"] not in ("aguardando_aprovacao", "aprovado"):
        raise ErroEstudio(409, "NAO_DA_PARA_CANCELAR", f"O pedido {pid} está '{p['estado']}'.",
                          "Só se cancela antes do envio.")
    _mudar(pid, estado="cancelado")
    return _ler(pid)


def enviar(eid: int, pid: int) -> dict[str, Any]:
    """Começa o envio (tarefa leve). Chamar de dentro do loop (rota async)."""
    from . import tarefas
    p = _ler(pid, eid)
    if p["estado"] != "aprovado":
        raise ErroEstudio(403, "PEDIDO_NAO_APROVADO",
                          f"O pedido {pid} está '{p['estado']}': só sobe pedido aprovado pelo Julio.",
                          "Peça ao Julio para aprovar no painel.")
    video = _video(eid, p["formato"])
    if galeria.sha256(video) != p["video_sha256"]:
        _mudar(pid, estado="invalidado", erro="o vídeo mudou depois da aprovação")
        eventos.publicar("publicacao.invalidada", f"Pedido {pid}: o vídeo mudou depois da aprovação.",
                         "aviso", episodio_id=eid, dados={"pedido": pid})
        raise ErroEstudio(409, "VIDEO_MUDOU", "O vídeo mudou depois da aprovação.",
                          "Peça a publicação de novo; o Julio aprova o vídeo atual.")
    _mudar(pid, estado="enviando")
    pasta = video.parent.parent

    async def subir() -> dict[str, Any]:
        import publicar as pub
        from . import agenda
        quando = agenda.com_fuso(p["publicar_em"]) if p["publicar_em"] else None
        try:
            r = await asyncio.to_thread(pub.publicar, pasta, p["formato"], p["privacidade"], quando)
        except (Exception, SystemExit) as erro:
            _mudar(pid, estado="falhou", erro=str(erro)[:500])
            eventos.publicar("publicacao.falhou", f"Pedido {pid} falhou: {str(erro)[:200]}", "erro",
                             episodio_id=eid, dados={"pedido": pid})
            raise
        _mudar(pid, estado="enviado", video_id=r["video_id"])
        with banco.conectar() as con:
            con.execute("UPDATE episodio SET youtube_id = ?, status = 'publicado', alterado_em = ? "
                        "WHERE id = ?", (r["video_id"], banco.agora(), eid))
        eventos.publicar("publicacao.enviada", f"Pedido {pid} enviado: {r['url']}", "bom",
                         episodio_id=eid, dados={"pedido": pid, **r})
        return r

    return tarefas.rodar(f"publicar-{eid}-{p['formato']}", f"Publicar {p['formato']} do episódio {eid}",
                         subir, episodio_id=eid)
