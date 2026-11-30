"""Piloto automÃ¡tico: do nada ao vÃ­deo pronto, sem intervenÃ§Ã£o.

    python piloto.py                    1 episÃ³dio: tema novo -> vÃ­deo
    python piloto.py --quantos 3        3 episÃ³dios seguidos
    python piloto.py --radar            pega o tema dos virais do dia
    python piloto.py --pilar SÃ¡tira     forÃ§a o pilar
    python piloto.py --longo            vÃ­deo longo de 5 a 6 min
    python piloto.py --tema "E se ..."  tema fixo
    python piloto.py --rascunho         resoluÃ§Ã£o menor, mais rÃ¡pido

O que ele faz sozinho, em ordem:
  1. escolhe o tema (radar, pilar da vez ou o que vocÃª mandou);
  2. escreve o roteiro e confere contra as regras do canal;
  3. escala a voz de cada personagem;
  4. desenha o que faltar de arte;
  5. gera falas, som, cenas e monta Short e longo;
  6. gera as trÃªs capas e agenda no calendÃ¡rio.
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
from app.servicos import imagem_ia, produtor, radar, roteirista, voz

PILARES = ["Escola", "Jogo", "FamÃ­lia", "SÃ¡tira", "Brasil"]


def elenco() -> list[dict]:
    banco.iniciar()
    with banco.conectar() as con:
        return [dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()]


def ja_feitos() -> list[str]:
    with banco.conectar() as con:
        return [r["titulo"] for r in
                con.execute("SELECT titulo FROM episodio ORDER BY id DESC LIMIT 20").fetchall()]


def proximo_pilar() -> str:
    """Gira entre os pilares, para o canal nÃ£o ficar sÃ³ de um assunto."""
    with banco.conectar() as con:
        n = con.execute("SELECT COUNT(*) c FROM episodio").fetchone()["c"]
    return PILARES[n % len(PILARES)]


def proximo_horario(longo: bool) -> datetime:
    """Encaixa no calendÃ¡rio: Short todo dia Ã s 8h, longo nos dias definidos."""
    cfg = config.carregar()["canal"]
    hora_txt = cfg["hora_longo"] if longo else cfg["horario_short"]
    h, m = (int(x) for x in hora_txt.split(":"))
    with banco.conectar() as con:
        ocupados = {r["publicar_em"] for r in
                    con.execute("SELECT publicar_em FROM episodio "
                                "WHERE publicar_em IS NOT NULL").fetchall()}
    dias_semana = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}
    permitidos = {dias_semana[d] for d in cfg["dias_longo"]} if longo else set(range(7))
    quando = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    for _ in range(60):
        quando += timedelta(days=1)
        if quando.weekday() in permitidos and quando.isoformat(timespec="minutes") not in ocupados:
            return quando
    return quando


async def um_episodio(args, personagens: list[dict], n: int, total: int) -> dict:
    inicio = time.time()
    print(f"\n{'=' * 60}\nEPISÃ“DIO {n} de {total}")

    # 1. tema -------------------------------------------------------------
    pilar = args.pilar or proximo_pilar()
    tema, origem = args.tema or "", ""
    if args.radar and not tema:
        print("  radar: procurando viraisâ€¦")
        try:
            await radar.coletar(descobrir=True)
            ideias = await radar.temas_do_radar(personagens, quantos=3)
            if ideias:
                tema = ideias[0].get("tema", "")
                pilar = ideias[0].get("pilar", pilar)
                origem = ideias[0].get("origem", "")
                print(f"  tema do radar: {tema}")
                print(f"  inspirado em: {origem}")
        except Exception as erro:
            print(f"  radar falhou ({str(erro)[:80]}); seguindo sem ele")
    if not tema:
        print(f"  pilar da vez: {pilar} â€” a IA escolhe o tema")

    # 2. roteiro ----------------------------------------------------------
    print("  escrevendo o roteiroâ€¦")
    roteiro = await roteirista.escrever(
        tema, personagens, pilar=pilar,
        cenas=14 if args.longo else 5,
        tipo="longo" if args.longo else "short",
        anteriores=ja_feitos())
    rel = roteiro.pop("_revisao", {})
    print(f"  \"{roteiro['titulo']}\"")
    print(f"  {len(roteiro['cenas'])} cenas Â· "
          f"{rel.get('falas_personagem', 0)} falas de personagem / "
          f"{rel.get('falas_narrador', 0)} do narrador")
    for aviso in rel.get("avisos", [])[:3]:
        print(f"  aviso: {aviso}")

    # 3. personagens novos que a histÃ³ria inventou --------------------------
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
        print(f"  desenhando {nome}â€¦")
        try:
            imagem_ia.kit_personagem(p, pasta, poses=("neutro", "feliz", "panico"), bocas=("A", "D"))
        except imagem_ia.ErroImagem as erro:
            print(f"    sem IA ({str(erro)[:60]}); usando o desenho de reserva")

    # 4. produÃ§Ã£o ----------------------------------------------------------
    print("  gerando vozes, som e vÃ­deoâ€¦")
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

    print(f"  pronto em {round(time.time() - inicio)}s Â· {feito['duracao']}s de vÃ­deo")
    print(f"  pasta: {pasta.name}")
    print(f"  agendado: {quando:%d/%m %H:%M}")
    return feito


async def principal() -> None:
    p = argparse.ArgumentParser(description="Piloto automÃ¡tico do EstÃºdio E Se Fosse")
    p.add_argument("--quantos", type=int, default=1)
    p.add_argument("--radar", action="store_true")
    p.add_argument("--pilar", default="")
    p.add_argument("--tema", default="")
    p.add_argument("--longo", action="store_true")
    p.add_argument("--rascunho", action="store_true")
    args = p.parse_args()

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
        args.tema = ""  # sÃ³ o primeiro usa o tema fixo

    print(f"\n{'=' * 60}\n{feitos} de {args.quantos} episÃ³dios prontos.")
    print("Veja em http://127.0.0.1:8810/#/galeria")


if __name__ == "__main__":
    asyncio.run(principal())

