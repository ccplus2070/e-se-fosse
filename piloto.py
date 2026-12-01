"""Piloto automático: do nada ao vídeo pronto, sem intervenção.

    python piloto.py                    abre ou continua a novelinha: 1 episódio
    python piloto.py --quantos 3        3 episódios seguidos
    python piloto.py --episodios 3      novelinha nova com 3 episódios (2 a 5)
    python piloto.py --radar            pega o tema dos virais do dia
    python piloto.py --pilar Sátira     força o pilar
    python piloto.py --longo            vídeo longo de 5 a 6 min
    python piloto.py --tema "E se ..."  tema fixo
    python piloto.py --rascunho         resolução menor, mais rápido
    python piloto.py --sketch           sketch avulso, mesmo com novelinha aberta

Novelinha primeiro: com série aberta ele produz o episódio que falta; sem
série, planeja uma novelinha nova (`--episodios`, até cinco) e produz o
episódio 1. Os dois caminhos são os do painel (producao.produzir_episodio):
leem a bíblia da série e fazem o roteiro terminar no gancho do próximo.

O sketch (--sketch, --tema e --longo) continua sendo o caminho antigo, que faz
sozinho, em ordem:
  1. escolhe o tema (radar, pilar da vez ou o que você mandou);
  2. escreve o roteiro e confere contra as regras do canal;
  3. escala a voz de cada personagem;
  4. desenha o que faltar de arte;
  5. gera falas, som, cenas e monta Short e longo;
  6. gera as três capas e agenda no calendário.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import banco, config
from app.servicos import imagem_ia, produtor, radar, roteirista, serie, voz

PILARES = ["Escola", "Jogo", "Família", "Sátira", "Brasil"]


def elenco() -> list[dict]:
    banco.iniciar()
    with banco.conectar() as con:
        return [dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()]


def ja_feitos() -> list[str]:
    with banco.conectar() as con:
        return [r["titulo"] for r in
                con.execute("SELECT titulo FROM episodio ORDER BY id DESC LIMIT 20").fetchall()]


def proximo_pilar() -> str:
    """Gira entre os pilares, para o canal não ficar só de um assunto."""
    with banco.conectar() as con:
        n = con.execute("SELECT COUNT(*) c FROM episodio").fetchone()["c"]
    return PILARES[n % len(PILARES)]


def proximo_horario(longo: bool) -> datetime:
    """Encaixa no calendário: Short todo dia às 8h, longo nos dias definidos.
    A lógica é a mesma do painel e da API do agente (app/servicos/agenda.py)."""
    from app.servicos import agenda
    return agenda.proximo_horario(longo)


async def _tema_do_radar(personagens: list[dict], pilar: str) -> tuple[str, str, str]:
    """Tema, pilar e origem dos virais do dia; ("", pilar, "") se o radar falhar."""
    print("  radar: procurando virais…")
    try:
        await radar.coletar(descobrir=True)
        ideias = await radar.temas_do_radar(personagens, quantos=3)
    except Exception as erro:
        print(f"  radar falhou ({str(erro)[:80]}); seguindo sem ele")
        return "", pilar, ""
    if not ideias:
        return "", pilar, ""
    ideia = ideias[0]
    print(f"  tema do radar: {ideia.get('tema', '')}")
    print(f"  inspirado em: {ideia.get('origem', '')}")
    return ideia.get("tema", ""), ideia.get("pilar", pilar), ideia.get("origem", "")


async def abrir_novelinha(args, personagens: list[dict], inicio: float) -> dict:
    """Planeja uma novelinha nova e produz o episódio 1, pelo caminho do painel.

    `--episodios` diz o tamanho da série (2 a 5); o pilar segue a rotação do
    canal (`proximo_pilar`, a mesma dos sketches). A série nasce inteira no
    banco, com a bíblia em cada pasta: os próximos episódios saem sozinhos,
    um por execução.
    """
    from app.servicos import episodios, roteirista

    pilar = args.pilar or proximo_pilar()
    tema, origem = "", ""
    if args.radar:
        tema, pilar, origem = await _tema_do_radar(personagens, pilar)
    print(f"  novelinha nova: {args.episodios} episódios · pilar {pilar}")
    try:
        criados, plano = await episodios.criar_novelinha(
            tema, episodios=args.episodios, pilar=pilar,
            elenco=[p["nome"] for p in personagens],
            origem=origem or "novelinha")
    except (roteirista.ErroRoteiro, serie.ErroSerie) as erro:
        # sem provedor de roteiro não há plano: falha dizendo o motivo, em vez
        # de cair num sketch que ninguém pediu
        raise RuntimeError(f"não deu para planejar a série: {erro}") from erro
    print(f"  série “{plano['serie']}”: {len(criados)} episódios criados")
    return await continuar_serie(args, {"episodio": criados[0], "aviso": ""}, inicio)


async def continuar_serie(args, alvo: dict, inicio: float) -> dict:
    """Produz o episódio que falta na novelinha aberta, pelo caminho do painel.

    O miolo fica em `producao.produzir_episodio` de propósito: é ele que lê a
    bíblia da série (`novelinha.json`), escreve o roteiro pagando o gancho
    anterior e fecha no gancho do próximo. Aqui o piloto só escolhe o episódio
    e reporta; quem grava e agenda é a mesma produção do painel.
    """
    from app.servicos import producao
    from app.servicos.fila import fila

    ep = alvo["episodio"]
    eid = int(ep["id"])
    print(f"  novelinha “{ep['serie']}”: episódio {ep['serie_numero']} pendente")
    if alvo["aviso"]:
        print(f"  aviso: {alvo['aviso']}")

    if not args.rascunho:
        # render final: mesmos checkpoints do painel, antes de gastar imagem
        from app.servicos import trabalhos
        await trabalhos.conferir_final(eid)

    t = fila.novo(ep["titulo"] or ep["tema"], episodio_id=eid, tipo="producao",
                  parametros={"episodio_id": eid, "rascunho": args.rascunho,
                              "longo": False, "origem": "piloto"})
    await fila.rodar(t, lambda trab: producao.produzir_episodio(
        trab, eid, rascunho=args.rascunho, longo=False))
    if t.estado != "pronto":
        # a fila já gravou o erro; o piloto precisa falhar de verdade
        raise RuntimeError(t.erro or "a produção não terminou")

    feito = t.resultado
    print(f"  pronto em {round(time.time() - inicio)}s · {feito.get('duracao')}s de vídeo")
    print(f"  pasta: {feito.get('pasta', '')}")
    print(f"  agendado: {feito.get('publicar_em', '')}")
    return feito


async def um_episodio(args, personagens: list[dict], n: int, total: int) -> dict:
    inicio = time.time()
    print(f"\n{'=' * 60}\nEPISÓDIO {n} de {total}")

    # 0. novelinha ---------------------------------------------------------
    # Uma série é uma promessa: enquanto falta episódio, o piloto continua a
    # série; sem série aberta, planeja uma nova. Sketch só a pedido.
    if not args.sketch:
        from app.servicos import episodios
        alvo = episodios.serie_em_andamento()
        if alvo:
            return await continuar_serie(args, alvo, inicio)
        return await abrir_novelinha(args, personagens, inicio)

    # 1. tema -------------------------------------------------------------
    pilar = args.pilar or proximo_pilar()
    tema, origem = args.tema or "", ""
    if args.radar and not tema:
        tema, pilar, origem = await _tema_do_radar(personagens, pilar)
    if not tema:
        print(f"  pilar da vez: {pilar} — a IA escolhe o tema")

    # 2. roteiro ----------------------------------------------------------
    print("  escrevendo o roteiro…")
    roteiro = await roteirista.escrever(
        tema, personagens, pilar=pilar,
        cenas=14 if args.longo else 5,
        tipo="longo" if args.longo else "short",
        anteriores=ja_feitos())
    rel = roteiro.pop("_revisao", {})
    print(f"  \"{roteiro['titulo']}\"")
    print(f"  {len(roteiro['cenas'])} cenas · "
          f"{rel.get('falas_personagem', 0)} falas de personagem / "
          f"{rel.get('falas_narrador', 0)} do narrador")
    for aviso in rel.get("avisos", [])[:3]:
        print(f"  aviso: {aviso}")

    # 3. personagens novos que a história inventou --------------------------
    por_nome = {p["nome"]: p for p in personagens}
    for novo in roteiro.get("novos_personagens") or []:
        if novo["nome"] in por_nome:
            continue
        agora_ts = banco.agora()
        with banco.conectar() as con:
            cur = con.execute(
                "INSERT INTO personagem (nome, papel, descricao, nunca_faz, bordoes, "
                "prompt_arte, cor, criado_em) VALUES (?,?,?,?,?,?,?,?)",
                (novo["nome"], novo["papel"], novo["descricao"], novo["nunca_faz"],
                 novo["bordoes"], novo["prompt_arte"], "#8CC8FF", agora_ts))
            linha = dict(con.execute("SELECT * FROM personagem WHERE id = ?",
                                     (cur.lastrowid,)).fetchone())
        por_nome[novo["nome"]] = linha
        personagens.append(linha)
        print(f"  personagem novo: {novo['nome']} ({novo['papel']})")
        try:
            await voz.escalar_personagem(linha)
            print("    voz criada")
        except Exception as erro:
            print(f"    voz pendente: {str(erro)[:70]}")

    # 4. arte que faltar ---------------------------------------------------
    usados = {p["nome"] for c in roteiro["cenas"] for p in c.get("personagens", [])}
    for nome in sorted(usados):
        pasta = config.PERSONAGENS / produtor.apelido(nome)
        if (pasta / "referencia.png").exists() or list(pasta.glob("*-*.png")):
            continue
        p = por_nome.get(nome)
        if not p:
            continue
        print(f"  desenhando {nome}…")
        try:
            imagem_ia.kit_personagem(p, pasta, poses=("neutro", "feliz", "panico"), bocas=("A", "D"))
        except imagem_ia.ErroImagem as erro:
            print(f"    sem IA ({str(erro)[:60]}); usando o desenho de reserva")

    # 4. produção ----------------------------------------------------------
    print("  gerando vozes, som e vídeo…")
    pasta = config.EPISODIOS / f"auto-{datetime.now():%Y%m%d-%H%M%S}"
    feito = await produtor.produzir(roteiro, pasta, por_nome, rascunho=args.rascunho)

    # 6. agenda ------------------------------------------------------------
    quando = proximo_horario(args.longo)
    agora = banco.agora()
    with banco.conectar() as con:
        con.execute(
            "INSERT INTO episodio (titulo, tema, pilar, passo, status, roteiro, elenco, "
            "origem, publicar_em, criado_em, alterado_em) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (roteiro["titulo"], tema or roteiro["titulo"], pilar, 7, "pronto",
             json.dumps(roteiro, ensure_ascii=False),
             json.dumps(sorted(usados), ensure_ascii=False), origem,
             quando.isoformat(timespec="minutes"), agora, agora))

    print(f"  pronto em {round(time.time() - inicio)}s · {feito['duracao']}s de vídeo")
    print(f"  pasta: {pasta.name}")
    print(f"  agendado: {quando:%d/%m %H:%M}")
    return feito


async def principal() -> None:
    p = argparse.ArgumentParser(description="Piloto automático do Estúdio E Se Fosse")
    p.add_argument("--quantos", type=int, default=1)
    p.add_argument("--episodios", type=int, default=serie.MAX_EPISODIOS,
                   help="episódios da novelinha nova (2 a 5)")
    p.add_argument("--radar", action="store_true")
    p.add_argument("--pilar", default="")
    p.add_argument("--tema", default="")
    p.add_argument("--longo", action="store_true")
    p.add_argument("--rascunho", action="store_true")
    p.add_argument("--sketch", action="store_true",
                   help="sketch avulso, em vez de novelinha")
    args = p.parse_args()
    # Tema fixo e longo são pedidos de sketch: abrir uma novelinha no meio deles
    # seria trocar o que você pediu por outra coisa. --sketch é a mesma escolha,
    # explícita, quando há série aberta.
    if args.longo or args.tema:
        args.sketch = True
    if not serie.MIN_EPISODIOS <= args.episodios <= serie.MAX_EPISODIOS:
        p.error(f"--episodios vai de {serie.MIN_EPISODIOS} a {serie.MAX_EPISODIOS}")

    config.garantir_pastas()
    personagens = elenco()
    if not personagens:
        print("Nenhum personagem cadastrado.")
        return

    feitos = 0
    for n in range(1, args.quantos + 1):
        try:
            await um_episodio(args, personagens, n, args.quantos)
            feitos += 1
        except Exception as erro:
            print(f"  FALHOU: {type(erro).__name__}: {str(erro)[:200]}")
        args.tema = ""  # só o primeiro usa o tema fixo

    print(f"\n{'=' * 60}\n{feitos} de {args.quantos} episódios prontos.")
    print("Veja em http://127.0.0.1:8810/#/galeria")


if __name__ == "__main__":
    asyncio.run(principal())

