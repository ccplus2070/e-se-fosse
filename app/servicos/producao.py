"""Produção de um episódio, etapa por etapa, reportando na linha do tempo."""
from __future__ import annotations

import asyncio
import json
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .. import banco, config
from . import direcao, diretor, imagem_ia, produtor, roteirista, voz
from .fila import Trabalho, fila

# Obras registradas que não podem aparecer no tema. O painel troca pelo clichê,
# que é o que a paródia pode usar sem risco de bloqueio por direitos autorais.
MARCAS = {
    "harry potter": "uma escola de magia",
    "hogwarts": "uma escola de magia",
    "roblox": "um jogo de blocos online",
    "minecraft": "um jogo de blocos",
    "fortnite": "um jogo de batalha online",
    "free fire": "um jogo de batalha online",
    "pokemon": "um jogo de monstrinhos de bolso",
    "pokémon": "um jogo de monstrinhos de bolso",
    "among us": "um jogo de impostor na nave",
    "naruto": "um anime de ninja",
    "dragon ball": "um anime de luta",
    "marvel": "um filme de super-herói",
    "vingadores": "um time de super-heróis",
    "batman": "um herói morcego",
    "homem-aranha": "um herói que escala parede",
    "star wars": "uma guerra nas estrelas",
    "jurassic park": "um parque de dinossauro",
    "stranger things": "uma cidade com um mundo ao contrário",
    "disney": "um castelo de princesa",
    "frozen": "uma rainha do gelo",
}


def _sem_acento(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def limpar_tema(tema: str) -> tuple[str, str]:
    """Troca marca registrada pelo clichê, a não ser que você tenha liberado.

    Paródia é legítima, mas o YouTube age por robô: o Content ID e as denúncias
    de marca derrubam o vídeo antes de alguém julgar se é paródia. Por isso o
    padrão é trocar pelo clichê. Em Ajustes dá para liberar e assumir o risco.
    """
    achadas = []
    base = _sem_acento(tema)
    limpo = tema
    for marca, clichê in MARCAS.items():
        if _sem_acento(marca) in base:
            achadas.append(marca)
            limpo = re.sub(re.escape(marca), clichê, limpo, flags=re.IGNORECASE)
    if not achadas:
        return tema, ""

    nomes = ", ".join(sorted(set(achadas)))
    if config.carregar()["roteiro"].get("permitir_marcas", False):
        return tema, (
            f"Mantive “{nomes}” porque você liberou marcas em Ajustes. "
            f"Risco assumido: o YouTube pode derrubar por direitos autorais ou marca, "
            f"mesmo sendo sátira. A arte e os personagens continuam sendo nossos.")
    return limpo, (
        f"Troquei “{nomes}” pelo clichê, que é o padrão. Paródia é legítima, mas o "
        f"YouTube bloqueia por robô antes de julgar. Para usar o nome mesmo assim, "
        f"ligue “permitir marcas” em Ajustes. Tema: “{limpo}”")


def _elenco() -> list[dict]:
    with banco.conectar() as con:
        return [dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()]


def _anteriores() -> list[str]:
    with banco.conectar() as con:
        return [r["titulo"] for r in con.execute(
            "SELECT titulo FROM episodio ORDER BY id DESC LIMIT 20").fetchall()]


def _proximo_horario(longo: bool) -> datetime:
    cfg = config.carregar()["canal"]
    h, m = (int(x) for x in (cfg["hora_longo"] if longo else cfg["horario_short"]).split(":"))
    with banco.conectar() as con:
        ocupados = {r["publicar_em"] for r in con.execute(
            "SELECT publicar_em FROM episodio WHERE publicar_em IS NOT NULL").fetchall()}
    dias = {"seg": 0, "ter": 1, "qua": 2, "qui": 3, "sex": 4, "sab": 5, "dom": 6}
    permitidos = {dias[d] for d in cfg["dias_longo"]} if longo else set(range(7))
    quando = datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    for _ in range(60):
        quando += timedelta(days=1)
        if quando.weekday() in permitidos and quando.isoformat(timespec="minutes") not in ocupados:
            return quando
    return quando


async def produzir_episodio(t: Trabalho, episodio_id: int, *,
                            rascunho: bool = True, longo: bool = False) -> dict[str, Any]:
    """Leva o episódio do tema até o vídeo pronto e agendado."""
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM episodio WHERE id = ?", (episodio_id,)).fetchone()
    if linha is None:
        raise RuntimeError("Episódio não encontrado.")
    ep = dict(linha)

    # ---------------------------------------------------------------- tema
    fila.comecar(t, "tema", ep["tema"] or ep["titulo"])
    tema, aviso = limpar_tema(ep["tema"] or ep["titulo"])
    if aviso:
        fila.terminar(t, "tema", aviso)
    else:
        fila.terminar(t, "tema", f"“{tema}”")

    personagens = _elenco()

    # ------------------------------------------------------------- roteiro
    # Se você já escreveu e revisou o roteiro no painel, é este que vale:
    # assim a ação que você corrigiu em cada fala chega igual no vídeo.
    roteiro = direcao.ler_roteiro(episodio_id)
    if roteiro:
        fila.comecar(t, "roteiro", "usando o roteiro revisado no painel")
        fila.terminar(t, "roteiro",
                      f"“{roteiro.get('titulo', '')}” · {len(roteiro['cenas'])} cenas "
                      f"(revisado à mão)")
    else:
        fila.comecar(t, "roteiro", "a IA está escrevendo…")
        roteiro = await roteirista.escrever(
            tema, personagens, pilar=ep["pilar"] or "Escola",
            cenas=14 if longo else 5, tipo="longo" if longo else "short",
            anteriores=_anteriores())
        rel = roteiro.pop("_revisao", {})
        fila.terminar(t, "roteiro",
                      f"“{roteiro['titulo']}” · {len(roteiro['cenas'])} cenas · "
                      f"{rel.get('falas_personagem', 0)} falas de personagem")

    # -------------------------------------------------- personagens novos
    novos = roteiro.get("novos_personagens") or []
    por_nome = {p["nome"]: p for p in personagens}
    if not novos:
        fila.pular(t, "personagens", "nenhum personagem novo")
    else:
        fila.comecar(t, "personagens", f"{len(novos)} novo(s)")
        for i, novo in enumerate(novos):
            if novo["nome"] in por_nome:
                continue
            ts = banco.agora()
            with banco.conectar() as con:
                cur = con.execute(
                    "INSERT INTO personagem (nome, papel, descricao, nunca_faz, bordoes, "
                    "prompt_arte, cor, criado_em) VALUES (?,?,?,?,?,?,?,?)",
                    (novo["nome"], novo["papel"], novo["descricao"], novo["nunca_faz"],
                     novo["bordoes"], novo["prompt_arte"], "#8CC8FF", ts))
                reg = dict(con.execute("SELECT * FROM personagem WHERE id = ?",
                                       (cur.lastrowid,)).fetchone())
            por_nome[novo["nome"]] = reg
            personagens.append(reg)
            try:
                await voz.escalar_personagem(reg)
            except Exception:
                pass
            fila.andar(t, "personagens", (i + 1) / len(novos), f"criado {novo['nome']}")
        fila.terminar(t, "personagens", ", ".join(p["nome"] for p in novos))

    # ---------------------------------------------------------------- arte
    usados = sorted({p["nome"] for c in roteiro["cenas"] for p in c.get("personagens", [])})
    faltando = []
    for nome in usados:
        pasta = config.PERSONAGENS / produtor.apelido(nome)
        if not (pasta / "referencia.png").exists() and not list(pasta.glob("*-*.png")):
            faltando.append(nome)
    if not faltando:
        fila.pular(t, "arte", f"{len(usados)} personagens já desenhados")
    else:
        fila.comecar(t, "arte", f"desenhando {len(faltando)}")
        for i, nome in enumerate(faltando):
            p = por_nome.get(nome)
            if not p:
                continue
            try:
                await asyncio.to_thread(
                    imagem_ia.kit_personagem, p,
                    config.PERSONAGENS / produtor.apelido(nome),
                    ("neutro", "feliz", "panico"), ("A", "D"))
            except imagem_ia.ErroImagem as erro:
                fila.andar(t, "arte", (i + 1) / len(faltando), f"{nome}: {str(erro)[:60]}")
                continue
            fila.andar(t, "arte", (i + 1) / len(faltando), f"desenhei {nome}")
        fila.terminar(t, "arte", ", ".join(faltando))

    # ------------------- o diretor marca a ação de cada fala e desenha
    pasta = config.EPISODIOS / f"ep{episodio_id:03d}-{produtor.apelido(roteiro['titulo'])[:40]}"
    fila.comecar(t, "momentos", "o diretor está marcando as ações")

    # As correções do painel entram aqui: outra ação, outro prompt ou
    # "não desenhe esta imagem".
    ajustes = direcao.ler_ajustes(episodio_id)
    diretor.planejar(roteiro, ajustes)
    sem_imagem = sum(1 for c in roteiro["cenas"] for f in c.get("falas", [])
                     if f.get("_sem_momento"))

    def _andou(feitos: int, total: int, nome: str) -> None:
        fila.andar(t, "momentos", feitos / max(1, total), f"{nome} ({feitos}/{total})")

    try:
        feito_mom = await asyncio.to_thread(
            produtor.gerar_momentos, roteiro, por_nome, pasta, _andou,
            episodio_id=episodio_id)
        detalhe = f"{feito_mom['gerados']} ações desenhadas"
        if feito_mom.get("pulados"):
            detalhe += f" · {feito_mom['pulados']} sem imagem (você desligou)"
        fila.terminar(t, "momentos", detalhe)
    except Exception as erro:
        fila.terminar(t, "momentos", f"sem desenhos de ação: {str(erro)[:60]}")
    if sem_imagem:
        fila.andar(t, "momentos", 1.0, f"{sem_imagem} fala(s) usando a pose")

    # ------------------------------------------- vozes, som, cenas, montagem
    n_falas = sum(len(c.get("falas", [])) for c in roteiro["cenas"])

    fila.comecar(t, "vozes", f"{n_falas} falas")
    fila.comecar(t, "som", "")
    fila.comecar(t, "cenas", "")
    fila.comecar(t, "montagem", "")

    feito = await produtor.produzir(roteiro, pasta, por_nome,
                                   rascunho=rascunho, momentos=False,
                                   episodio_id=episodio_id)

    fila.terminar(t, "vozes", f"{feito['falas']} falas geradas")
    fila.terminar(t, "som", "ambiente, trilha e efeitos")
    fila.terminar(t, "cenas", f"{len(roteiro['cenas'])} cenas")
    fila.terminar(t, "montagem", f"{feito['duracao']}s · Short e longo")
    fila.terminar(t, "capas", f"{len(feito.get('capas', []))} capas")

    # -------------------------------------------------------------- agenda
    fila.comecar(t, "agenda", "")
    quando = _proximo_horario(longo)
    ts = banco.agora()
    # o roteiro revisado já cumpriu o papel: a próxima produção escreve outro
    direcao.esquecer_roteiro(episodio_id)

    with banco.conectar() as con:
        con.execute(
            "UPDATE episodio SET titulo=?, roteiro=?, elenco=?, passo=7, status='pronto', "
            "publicar_em=?, alterado_em=? WHERE id=?",
            (roteiro["titulo"], json.dumps(roteiro, ensure_ascii=False),
             json.dumps(usados, ensure_ascii=False),
             quando.isoformat(timespec="minutes"), ts, episodio_id))
    fila.terminar(t, "agenda", f"{quando:%d/%m às %H:%M}")

    return {"pasta": pasta.name, "titulo": roteiro["titulo"],
            "duracao": feito["duracao"], "aviso": aviso,
            "publicar_em": quando.isoformat(timespec="minutes")}
