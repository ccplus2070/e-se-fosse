"""Tipos de trabalho pesado e como (re)criar cada um a partir dos parâmetros.

Produção e Desenhista entram por aqui, venham do painel, da API do agente ou
do "repetir". Como os parâmetros ficam gravados na tabela trabalho, dá para
repetir até depois de o servidor reiniciar.

Um trabalho pesado por vez: a fila roda um de cada vez neste processo, e a
trava (trava.py) segura entre processos (painel × produzir.py × piloto.py).
Com a trava nas mãos de OUTRO processo, o pedido é recusado com 423.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from .. import banco, config
from ..erros import ErroEstudio
from . import trava
from .fila import Trabalho, fila


def _episodio(eid: int) -> dict[str, Any]:
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (eid,)).fetchone()
    if linha is None:
        raise ErroEstudio(404, "EPISODIO_NAO_EXISTE", f"Episódio {eid} não existe.",
                          "Liste os episódios com GET /api/agente/episodios.")
    return dict(linha)


def conferir_trava() -> None:
    """423 se outro processo (ex.: produzir.py no terminal) está com a máquina.

    O dono é conferido pelo boot_id, não só pelo PID: trava de um boot
    anterior com o mesmo PID (Docker, processo 1) é obsoleta e sai aqui."""
    trava.limpar_obsoleta()
    dono = trava.quem_esta_usando()
    if dono and trava.de_outro_processo(dono):
        raise ErroEstudio(423, "OCUPADO",
                          f"Outro processo está usando a máquina: {dono.get('descricao', '?')} "
                          f"(processo {dono.get('pid', '?')}, desde {dono.get('desde', '?')}).",
                          "Espere terminar. Se nada estiver rodando, o Julio apaga "
                          "dados/.trabalho-pesado.lock.",
                          detalhes={"trava": dono})


def roteiro_e_pasta(eid: int):
    from . import direcao, produtor
    ep = _episodio(eid)
    roteiro = direcao.ler_roteiro(eid)
    if not roteiro:
        try:
            roteiro = json.loads(ep.get("roteiro") or "{}")
        except json.JSONDecodeError:
            roteiro = {}
    if not roteiro.get("cenas"):
        raise ErroEstudio(400, "SEM_ROTEIRO",
                          "Este episódio ainda não tem roteiro.",
                          "Escreva o roteiro (POST …/roteiro/escrever) ou envie um (PUT …/roteiro).")
    pasta = config.EPISODIOS / f"ep{eid:03d}-{produtor.apelido(roteiro.get('titulo', ''))[:40]}"
    return roteiro, pasta


# --------------------------------------------------------------------------- #
# Produção
# --------------------------------------------------------------------------- #

async def conferir_licencas(eid: int) -> None:
    """Toda produção (decisão do Julio, 02/12/2026: não há mais rascunho; sai sempre em 1080p com
    qualidade final): confere só a licença comercial da voz e do desenho (regra 19). As aprovações
    de roteiro e desenhos ficaram opcionais; prévia e publicação continuam só do Julio."""
    from . import comfyui, voz
    # Chatterbox (MIT) e Edge são de uso comercial: nada a conferir, e sem esperar o PC ligar
    # (a escolha da voz do Chatterbox espera o PC; aqui travaria o botão "Produzir" por minutos).
    if voz._cfg().get("provedor", "edge") not in ("edge", "chatterbox"):
        try:
            await voz.provedor_do_episodio(rascunho=False)
        except voz.ErroVoz as erro:
            if "COMERCIAL" in str(erro).upper():
                raise ErroEstudio(422, "REGRA_19", str(erro), "Troque o motor de voz por um comercial.",
                                  regra=19) from erro
    from . import pc_noturno
    if config.carregar()["imagem"].get("provedor", "comfyui") == "comfyui" and             not (pc_noturno.ativo() and not pc_noturno.online()):       # PC desligado: confere na produção
        caminho = await asyncio.to_thread(comfyui.caminho_disponivel, None, True)
        if caminho.get("licenca") is False:
            raise ErroEstudio(422, "REGRA_19", caminho["detalhe"],
                              "Instale o FLUX.2 [klein] 4B (Apache 2.0).", regra=19)


async def conferir_final(eid: int) -> None:
    """Antes de enfileirar o render FINAL: checkpoints e regra 19.

    Recusa logo (sem gastar com imagem) se roteiro/arte não foram aprovados,
    se o motor de voz é não comercial ou se o modelo de imagem é não comercial.
    """
    from . import checkpoints, comfyui, voz
    faltam = checkpoints.aprovados_para_o_final(eid)
    if faltam:
        raise ErroEstudio(409, "CHECKPOINT_PENDENTE",
                          f"O render final precisa de {', '.join(faltam)} aprovado(s).",
                          "Aprove os checkpoints (ou produza rascunho). Só o Julio desliga "
                          "aprovacoes.exigir_antes_do_final.", detalhes={"faltam": faltam})
    try:
        await voz.provedor_do_episodio(rascunho=False)
    except voz.ErroVoz as erro:
        if "COMERCIAL" in str(erro).upper():
            raise ErroEstudio(422, "REGRA_19", str(erro), "Troque o motor de voz por um comercial.",
                              regra=19) from erro
    if config.carregar()["imagem"].get("provedor", "comfyui") == "comfyui":
        caminho = await asyncio.to_thread(comfyui.caminho_disponivel, None, True)
        if caminho.get("licenca") is False:
            raise ErroEstudio(422, "REGRA_19", caminho["detalhe"],
                              "Instale o FLUX.2 [klein] 4B (Apache 2.0).", regra=19)


def pedir_producao(eid: int, rascunho: bool = False, longo: bool = False,
                   estilo: str | None = None) -> tuple[Trabalho, bool]:
    """Põe a produção na fila. Devolve (trabalho, já_estava_na_fila).
    Para o render final, chame antes conferir_final(eid)."""
    from . import modelos, producao
    ep = _episodio(eid)
    modelos.exigir_pronto(ep.get("modelo"))   # modelo em construção: 409
    for t in fila.ativos():
        if t["episodio_id"] == eid and t["tipo"] == "producao":
            return fila.ver(t["id"]), True
    rascunho = False                    # sem rascunho: sempre 1080p e qualidade final
    conferir_trava()
    from . import episodios as _eps
    estilo = _eps.normalizar_estilo(estilo or ep.get("estilo") or "2d")
    if estilo != (ep.get("estilo") or "2d"):
        with banco.conectar() as con:
            con.execute("UPDATE episodio SET estilo = ? WHERE id = ?", (estilo, eid))
    parametros = {"episodio_id": eid, "rascunho": bool(rascunho), "longo": bool(longo), "estilo": estilo}
    etapas = producao.ETAPAS_25D if estilo == "2-5d" else producao.ETAPAS_AMBOS if estilo == "ambos" else None
    t = fila.novo(ep["titulo"] or ep["tema"], episodio_id=eid, tipo="producao",
                  parametros=parametros, **({"etapas": etapas} if etapas else {}))

    async def tarefa(trab):
        return await producao.produzir_episodio(trab, eid, rascunho=rascunho, longo=longo, estilo=estilo)

    fila.enfileirar(t, tarefa)
    return t, False


# --------------------------------------------------------------------------- #
# Desenhista
# --------------------------------------------------------------------------- #

def pedir_desenhista(eid: int, rascunho: bool = True, refazer: bool = False,
                     cenas: list[int] | None = None) -> Trabalho:
    from . import desenhista, producao
    roteiro, pasta = roteiro_e_pasta(eid)
    conferir_trava()
    cenas = sorted({int(c) for c in (cenas or [])})
    if cenas:
        existentes = {int(c.get("id", 0)) for c in roteiro.get("cenas", [])}
        fora = [c for c in cenas if c not in existentes]
        if fora:
            raise ErroEstudio(400, "CENA_NAO_EXISTE", f"Cena(s) {fora} não existem neste roteiro.",
                              f"Cenas válidas: {sorted(existentes)}.")
    parametros = {"episodio_id": eid, "rascunho": bool(rascunho), "refazer": bool(refazer),
                  "cenas": cenas}
    t = fila.novo(f"Desenhista: {roteiro.get('titulo', eid)}", etapas=[("desenhista", "Desenhista")],
                  episodio_id=eid, tipo="desenhista", parametros=parametros)

    async def tarefa(trab):
        fila.comecar(trab, "desenhista", "planejando os desenhos")
        por_nome = {x["nome"]: x for x in producao._elenco()}
        alvo = roteiro
        if cenas:   # redesenhar só algumas cenas: as outras ficam como estão
            alvo = {**roteiro, "cenas": [c for c in roteiro.get("cenas", [])
                                         if int(c.get("id", 0)) in cenas]}

        def andou(feitos: int, total: int, nome: str) -> None:
            fila.andar(trab, "desenhista", feitos / max(1, total), f"{nome} ({feitos}/{total})")

        arquivo_laudo = pasta / "desenhos" / "laudo-desenhista.json"
        anterior = {}
        if cenas and arquivo_laudo.exists():
            try:
                anterior = json.loads(arquivo_laudo.read_text("utf-8"))
            except (OSError, ValueError):
                anterior = {}
        laudo = await asyncio.to_thread(desenhista.desenhar_episodio, alvo, por_nome, pasta,
                                        eid, rascunho, andou, refazer or bool(cenas))
        if anterior:   # redesenho parcial: junta com o laudo das outras cenas
            novos = {i["destino"]: i for i in laudo["itens"]}
            itens = [novos.pop(i["destino"], i) for i in anterior.get("itens", [])] + list(novos.values())
            laudo.update(itens=itens, total=len(itens),
                         aprovadas=sum(1 for x in itens if x.get("aprovada")),
                         reprovadas=[x["destino"] for x in itens if x.get("aprovada") is False])
            config.gravar_json(arquivo_laudo, laudo, ensure_ascii=False, indent=2, default=str)
        from . import checkpoints
        checkpoints.reabrir(eid, "arte", "desenhos novos")
        fila.terminar(trab, "desenhista", f"{laudo['aprovadas']} de {laudo['total']} aprovadas")
        return {"aprovadas": laudo["aprovadas"], "total": laudo["total"],
                "reprovadas": laudo["reprovadas"], "gasto_gemini_usd": laudo["gasto_gemini_usd"]}

    fila.enfileirar(t, tarefa)
    return t


# --------------------------------------------------------------------------- #
# Repetir
# --------------------------------------------------------------------------- #

REPETIVEIS = {"falhou", "cancelado", "interrompido"}


def repetir(tid: int) -> Trabalho:
    t = fila.ver(tid)
    if t is None:
        raise ErroEstudio(404, "TRABALHO_NAO_EXISTE", f"Trabalho {tid} não existe.",
                          "Liste com GET /api/agente/trabalhos.")
    if t.estado not in REPETIVEIS:
        raise ErroEstudio(409, "NAO_DA_PARA_REPETIR",
                          f"O trabalho {tid} está '{t.estado}': só repete o que falhou, foi "
                          "cancelado ou interrompido.",
                          "Para produzir de novo um episódio pronto, use …/produzir.")
    p = t.parametros or {}
    if t.tipo == "producao":
        novo, _ = pedir_producao(int(p["episodio_id"]), p.get("rascunho", True), p.get("longo", False),
                                 p.get("estilo"))
        return novo
    if t.tipo == "desenhista":
        return pedir_desenhista(int(p["episodio_id"]), p.get("rascunho", True),
                                p.get("refazer", False), p.get("cenas") or [])
    raise ErroEstudio(409, "NAO_DA_PARA_REPETIR", f"Não sei repetir trabalhos do tipo '{t.tipo}'.",
                      "Peça de novo pela rota de origem.")
