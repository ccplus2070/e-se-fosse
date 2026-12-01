"""Portal de análises: o que as aulas da Criadores IA mandam olhar depois de postar.

Tudo aqui é leitura e conta; quem coleta é `metricas.registrar` (views, likes…),
`registrar_extra` (campos novos do Studio) e `registrar_curva` (retenção
segundo a segundo). Cada número vem de uma regra das aulas:

  continuaram assistindo  % de quem viu no feed e NÃO deslizou. Meta 80% (os hits
                          ficaram entre 78% e 82%; abaixo de 70% o vídeo trava)
  duração média %         duração média ÷ duração do vídeo (o loop ajuda: 97%)
  degrau                  o segundo exato em que a curva despenca, e o que estava
                          na tela nesse segundo (o estúdio sabe: saida/linha.json)
  normal do canal         mediana das views dos últimos Shorts; multiplicador =
                          views ÷ normal. Acima de 3x é "outlier": faça variações
  prisão                  3 a 5 Shorts seguidos na mesma faixa (1 mil, 10 mil,
                          30 mil): mude o VÍDEO, não a quantidade
  diagnóstico de 48 h     começo fraco / queda no meio / falta motivo para agir
  experimento             UMA coisa testada por vídeo, escrita ANTES de postar
  cadência                1 Short por dia, sempre agendado; mais de 1 por dia
                          só com formato vencedor (canibalização)
  bônus de Shorts         Shorts PÚBLICOS no mês; aceitar o bônus até o dia 15

As tabelas novas ficam aqui (criadas na primeira chamada) para não mexer no
esquema principal enquanto outros módulos evoluem.
"""
from __future__ import annotations

import json
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .. import banco, config
from ..erros import ErroEstudio
from . import eventos

META_CONTINUARAM = 0.80
LIMITE_CONTINUARAM = 0.70
META_DURACAO_PCT = 0.80
OUTLIER = 3.0
FAIXAS = [(0, 1_000, "até 1 mil"), (1_000, 10_000, "1 mil–10 mil"),
          (10_000, 30_000, "10 mil–30 mil"), (30_000, 10**12, "acima de 30 mil")]
# "formato" entrou junto com a novelinha: sketch, novelinha e completo são
# públicos diferentes, e comparar os três é o teste que diz se vale continuar.
VARIAVEIS = ("tema", "gancho", "primeiro_quadro", "titulo", "capa", "ritmo", "final_cta",
             "duracao", "horario", "voz", "personagem", "formato", "outra")
EXTRA = ("continuaram_pct", "duracao_media_s", "duracao_media_pct", "impressoes", "compartilhamentos",
         "views_engajadas", "trafego_feed_pct", "trafego_busca_pct", "inscritos_video")

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS metrica_extra (
    video_id          TEXT NOT NULL,
    data              TEXT NOT NULL,
    continuaram_pct   REAL,
    duracao_media_s   REAL,
    duracao_media_pct REAL,
    impressoes        INTEGER,
    compartilhamentos INTEGER,
    views_engajadas   INTEGER,
    trafego_feed_pct  REAL,
    trafego_busca_pct REAL,
    inscritos_video   INTEGER,
    fonte             TEXT NOT NULL DEFAULT 'manual',
    coletado_em       TEXT NOT NULL,
    PRIMARY KEY (video_id, data)
);
CREATE TABLE IF NOT EXISTS curva_retencao (
    video_id    TEXT PRIMARY KEY,
    pontos      TEXT NOT NULL,
    fonte       TEXT NOT NULL DEFAULT 'manual',
    coletado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experimento (
    episodio_id   INTEGER PRIMARY KEY,
    variavel      TEXT NOT NULL,
    hipotese      TEXT NOT NULL,
    metrica_alvo  TEXT NOT NULL DEFAULT 'continuaram_pct',
    resultado_d2  TEXT NOT NULL DEFAULT '',
    resultado_d7  TEXT NOT NULL DEFAULT '',
    proximo_teste TEXT NOT NULL DEFAULT '',
    criado_em     TEXT NOT NULL,
    alterado_em   TEXT NOT NULL
);
"""
_pronto: set[str] = set()


def garantir() -> None:
    """Cria as tabelas do portal uma vez por arquivo de banco."""
    chave = str(config.BANCO)
    if chave in _pronto and Path(chave).exists():
        return
    with banco.conectar() as con:
        con.executescript(_ESQUEMA)
    _pronto.add(chave)


def _fracao(v: Any, campo: str) -> float | None:
    if v is None or v == "":
        return None
    x = float(v)
    if x > 1.5:            # aceita 82 ou 0.82 (até 1.5 é fração: Short em loop passa de 100%)
        x /= 100.0
    if not 0 <= x <= 1.5:  # curva pode passar de 100% (quem revê)
        raise ErroEstudio(400, "METRICA_INVALIDA", f"{campo} fora da faixa: {v}",
                          "Mande fração (0.82) ou porcentagem (82).")
    return x


# --------------------------------------------------------------------------- #
# Escrita
# --------------------------------------------------------------------------- #

def registrar_extra(itens: list[dict[str, Any]], fonte: str = "manual") -> int:
    """Campos que a tabela antiga não tinha. Um item por vídeo e data."""
    garantir()
    gravados = 0
    with banco.conectar() as con:
        for it in itens:
            vid, data = str(it.get("video_id") or ""), str(it.get("data") or "")[:10]
            if not vid or len(data) != 10:
                raise ErroEstudio(400, "METRICA_INVALIDA", f"Item sem video_id ou data: {it}",
                                  "Cada item precisa de video_id e data (AAAA-MM-DD).")
            valores = dict(it)
            for c in ("continuaram_pct", "duracao_media_pct", "trafego_feed_pct", "trafego_busca_pct"):
                valores[c] = _fracao(it.get(c), c)
            campos = [c for c in EXTRA if valores.get(c) is not None]
            if not campos:
                continue
            con.execute(
                f"INSERT INTO metrica_extra (video_id, data, {', '.join(campos)}, fonte, coletado_em) "
                f"VALUES (?,?,{','.join('?' * len(campos))},?,?) ON CONFLICT(video_id, data) DO UPDATE SET "
                + ", ".join(f"{c}=excluded.{c}" for c in campos)
                + ", fonte=excluded.fonte, coletado_em=excluded.coletado_em",
                (vid, data, *[valores[c] for c in campos], fonte, eventos.agora_iso()))
            gravados += 1
    return gravados


def registrar_curva(video_id: str, pontos: list[Any], fonte: str = "manual") -> int:
    """Curva de retenção: lista de [fração_do_vídeo 0..1, retenção] (retenção 0..1.5 ou %)."""
    garantir()
    limpos = []
    for p in pontos:
        x, y = (p.get("x"), p.get("y")) if isinstance(p, dict) else (p[0], p[1])
        x, y = float(x), float(y)
        if y > 1.5:
            y /= 100.0
        if not 0 <= x <= 1:
            raise ErroEstudio(400, "CURVA_INVALIDA", f"Posição fora de 0..1: {x}",
                              "x é a fração do vídeo (0 = início, 1 = fim).")
        limpos.append([round(x, 4), round(y, 4)])
    if len(limpos) < 5:
        raise ErroEstudio(400, "CURVA_INVALIDA", "A curva precisa de pelo menos 5 pontos.",
                          "Mande a curva inteira do Studio ou da API.")
    limpos.sort()
    with banco.conectar() as con:
        con.execute("INSERT INTO curva_retencao (video_id, pontos, fonte, coletado_em) VALUES (?,?,?,?) "
                    "ON CONFLICT(video_id) DO UPDATE SET pontos=excluded.pontos, fonte=excluded.fonte, "
                    "coletado_em=excluded.coletado_em",
                    (str(video_id), json.dumps(limpos), fonte, eventos.agora_iso()))
    return len(limpos)


def gravar_experimento(episodio_id: int, dados: dict[str, Any]) -> dict[str, Any]:
    """A ficha do experimento: o que testo (UMA coisa), resultado em D+2 e D+7, próximo teste."""
    garantir()
    variavel = str(dados.get("variavel") or "").strip()
    hipotese = str(dados.get("hipotese") or "").strip()
    with banco.conectar() as con:
        atual = con.execute("SELECT * FROM experimento WHERE episodio_id=?", (episodio_id,)).fetchone()
        atual = dict(atual) if atual else {}
        variavel = variavel or atual.get("variavel", "")
        hipotese = hipotese or atual.get("hipotese", "")
        if variavel not in VARIAVEIS:
            raise ErroEstudio(400, "EXPERIMENTO_INVALIDO", f"Variável '{variavel}' não existe.",
                              "Escolha UMA: " + ", ".join(VARIAVEIS))
        if not hipotese:
            raise ErroEstudio(400, "EXPERIMENTO_INVALIDO", "Falta a hipótese.",
                              "Escreva o que você espera: \"abrir com a mãe no 1º quadro sobe o continuaram para 80%\".")
        agora = eventos.agora_iso()
        campos = {"variavel": variavel, "hipotese": hipotese,
                  "metrica_alvo": str(dados.get("metrica_alvo") or atual.get("metrica_alvo") or "continuaram_pct"),
                  "resultado_d2": str(dados.get("resultado_d2", atual.get("resultado_d2", ""))),
                  "resultado_d7": str(dados.get("resultado_d7", atual.get("resultado_d7", ""))),
                  "proximo_teste": str(dados.get("proximo_teste", atual.get("proximo_teste", "")))}
        con.execute(
            "INSERT INTO experimento (episodio_id, variavel, hipotese, metrica_alvo, resultado_d2, resultado_d7, "
            "proximo_teste, criado_em, alterado_em) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(episodio_id) DO UPDATE SET "
            "variavel=excluded.variavel, hipotese=excluded.hipotese, metrica_alvo=excluded.metrica_alvo, "
            "resultado_d2=excluded.resultado_d2, resultado_d7=excluded.resultado_d7, "
            "proximo_teste=excluded.proximo_teste, alterado_em=excluded.alterado_em",
            (episodio_id, *campos.values(), atual.get("criado_em", agora), agora))
    return {"episodio_id": episodio_id, **campos}


def experimento(episodio_id: int) -> dict[str, Any] | None:
    garantir()
    with banco.conectar() as con:
        r = con.execute("SELECT * FROM experimento WHERE episodio_id=?", (episodio_id,)).fetchone()
    return dict(r) if r else None


# --------------------------------------------------------------------------- #
# Contas
# --------------------------------------------------------------------------- #

def faixa(views: int | float | None) -> str:
    v = views or 0
    return next(nome for ini, fim, nome in FAIXAS if ini <= v < fim)


def degrau(pontos: list[list[float]], duracao_s: float | None, janela_s: float = 2.0) -> dict[str, Any] | None:
    """A maior queda da curva numa janela de ~2 s (o "degrau" das aulas)."""
    if not pontos or len(pontos) < 5:
        return None
    dur = duracao_s or 50.0
    janela = max(0.02, janela_s / dur)
    melhor = None
    for i, (x0, y0) in enumerate(pontos):
        if x0 < 0.03 or x0 > 0.97:        # o começo sempre cai um pouco; o fim é o loop
            continue
        fim = [p for p in pontos[i + 1:] if p[0] - x0 <= janela]
        if not fim:
            continue
        y1 = min(p[1] for p in fim)
        queda = y0 - y1
        if melhor is None or queda > melhor["queda"]:
            melhor = {"x": x0, "segundo": round(x0 * dur, 1), "de": round(y0, 3), "para": round(y1, 3),
                      "queda": round(queda, 3)}
    if melhor and melhor["queda"] >= 0.08:
        return melhor
    return None


def _linha_do_episodio(episodio_id: int | None) -> list[dict[str, Any]]:
    """Linha do tempo gravada na produção (saida/linha.json): o que estava na tela em cada segundo."""
    if not episodio_id:
        return []
    for pasta in sorted(config.EPISODIOS.glob(f"ep{episodio_id:03d}-*")):
        alvo = pasta / "saida" / "linha.json"
        if alvo.exists():
            try:
                return json.loads(alvo.read_text("utf-8"))
            except (OSError, ValueError):
                return []
    return []


def o_que_estava_na_tela(linha: list[dict[str, Any]], segundo: float) -> dict[str, Any] | None:
    for b in linha:
        if b.get("inicio", 0) <= segundo < b.get("fim", 0):
            fala = next((f for f in b.get("falas", []) if f["inicio"] - 0.3 <= segundo < f["fim"] + 0.3), None)
            return {"bloco": b.get("tipo"), "cena": b.get("cena"), "descricao": b.get("descricao", ""),
                    "fala": fala}
    return None


def diagnostico(v: dict[str, Any]) -> dict[str, str]:
    """O diagnóstico de 48 h da aula 12, com um próximo passo."""
    idade = v.get("idade_h")
    if idade is not None and idade < 48:
        return {"tipo": "aguardar", "texto": "Menos de 48 h no ar: os números ainda mudam.",
                "acao": "Não troque nada no meio do teste. Volte em D+2."}
    cont = v.get("continuaram_pct")
    dur = v.get("duracao_media_pct")
    if cont is not None and cont < LIMITE_CONTINUARAM:
        return {"tipo": "comeco", "texto": f"Começo fraco: só {cont * 100:.0f}% continuaram assistindo.",
                "acao": "Teste o 1º quadro (rosto grande reagindo) e a pergunta lida na 1ª frase. "
                        "Uma coisa por vez."}
    if dur is not None and dur < 0.70:
        deg = v.get("degrau")
        onde = (f" O degrau está em {deg['segundo']} s" + (f" (\"{deg['na_tela']}\")" if deg.get("na_tela") else "")
                + ".") if deg else ""
        return {"tipo": "meio", "texto": f"Quem fica sai no meio: duração média de {dur * 100:.0f}%.{onde}",
                "acao": "Corte ou acelere o trecho do degrau. Pedido de inscrição ou aviso de fim derrubam a curva."}
    acoes = v.get("comentarios_por_mil")
    if cont is not None and cont >= META_CONTINUARAM - 0.02 and (acoes is not None and acoes < 1.0):
        return {"tipo": "acao", "texto": "Retém bem, mas ninguém faz nada: poucos comentários.",
                "acao": "Final com pedido de comentário de UMA palavra (o painel digitando)."}
    if cont is not None and cont >= META_CONTINUARAM:
        return {"tipo": "bom", "texto": f"Passou no teste do feed: {cont * 100:.0f}% continuaram.",
                "acao": "Se o multiplicador passou de 3x, faça 5 variações deste tema."}
    if cont is None:
        return {"tipo": "falta", "texto": "Falta o \"continuaram assistindo\" (Studio › Shorts › Engajamento).",
                "acao": "Digite o número no portal: é o sinal nº 1 das aulas."}
    return {"tipo": "quase", "texto": f"Quase: {cont * 100:.0f}% continuaram (meta 80%).",
            "acao": "Compare com o vizinho que foi melhor: o que mudou no começo?"}


def _idade_h(publicado: str | None) -> float | None:
    if not publicado:
        return None
    try:
        quando = datetime.fromisoformat(str(publicado).replace("Z", "+00:00"))
    except ValueError:
        return None
    if quando.tzinfo is None:
        quando = quando.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - quando).total_seconds() / 3600


def painel(hoje: date | None = None) -> dict[str, Any]:
    """Tudo o que o portal mostra: vídeos, canal, alertas e temas."""
    garantir()
    hoje = hoje or date.today()
    with banco.conectar() as con:
        eps = banco.dics(con.execute(
            "SELECT id, titulo, pilar, youtube_id, publicar_em, status, formato, serie, serie_id, "
            "serie_numero FROM episodio WHERE youtube_id != '' "
            "ORDER BY COALESCE(publicar_em, criado_em)").fetchall())
        base = banco.dics(con.execute(
            "SELECT video_id, SUM(views) views, SUM(likes) likes, SUM(comentarios) comentarios, "
            "SUM(inscritos_ganhos) inscritos, MAX(ctr) ctr, MAX(retencao_media) retencao, MIN(data) primeiro_dia "
            "FROM metrica GROUP BY video_id").fetchall())
        linhas_extra = banco.dics(con.execute(
            "SELECT * FROM metrica_extra ORDER BY video_id, data").fetchall())
        curvas = {r["video_id"]: json.loads(r["pontos"]) for r in con.execute(
            "SELECT video_id, pontos FROM curva_retencao").fetchall()}
        exps = {r["episodio_id"]: dict(r) for r in con.execute("SELECT * FROM experimento").fetchall()}
    por_base = {b["video_id"]: b for b in base}
    # cada campo extra é um retrato: vale o valor mais recente que existir
    por_extra: dict[str, dict[str, Any]] = {}
    for e in linhas_extra:
        alvo = por_extra.setdefault(e["video_id"], {})
        for c in EXTRA:
            if e.get(c) is not None:
                alvo[c] = e[c]
    videos = []
    for ep in eps:
        vid = ep["youtube_id"]
        b, x = por_base.get(vid, {}), por_extra.get(vid, {})
        views = b.get("views") or 0
        linha = _linha_do_episodio(ep["id"])
        duracao = (linha[-1]["fim"] if linha else None)
        dur_pct = x.get("duracao_media_pct")
        if dur_pct is None and x.get("duracao_media_s") and duracao:
            dur_pct = min(1.5, x["duracao_media_s"] / duracao)
        v = {"episodio_id": ep["id"], "titulo": ep["titulo"], "pilar": ep["pilar"], "video_id": vid,
             # o formato e a série vêm da tabela: é o que permite comparar sketch
             # com novelinha e episódio com episódio da mesma história
             "formato": ep.get("formato") or "sketch", "serie": ep.get("serie") or "",
             "serie_id": ep.get("serie_id") or "",
             "serie_numero": ep.get("serie_numero") or 0,
             "publicado_em": ep.get("publicar_em") or b.get("primeiro_dia"),
             "views": views, "likes": b.get("likes"), "comentarios": b.get("comentarios"),
             "inscritos": x.get("inscritos_video") if x.get("inscritos_video") is not None else b.get("inscritos"),
             "ctr": b.get("ctr"), "continuaram_pct": x.get("continuaram_pct"),
             "duracao_media_pct": dur_pct, "impressoes": x.get("impressoes"),
             "compartilhamentos": x.get("compartilhamentos"), "views_engajadas": x.get("views_engajadas"),
             "trafego_feed_pct": x.get("trafego_feed_pct"), "duracao_s": duracao,
             "experimento": exps.get(ep["id"]), "tem_curva": vid in curvas}
        v["idade_h"] = _idade_h(v["publicado_em"])
        mil = views / 1000 if views else None
        v["comentarios_por_mil"] = round(v["comentarios"] / mil, 2) if mil and v["comentarios"] is not None else None
        v["inscritos_por_mil"] = round(v["inscritos"] / mil, 2) if mil and v["inscritos"] is not None else None
        v["compartilhamentos_por_mil"] = (round(v["compartilhamentos"] / mil, 2)
                                          if mil and v["compartilhamentos"] is not None else None)
        deg = degrau(curvas.get(vid, []), duracao)
        if deg:
            # o que estava na tela no meio da queda (a janela é de ~2 s)
            tela = o_que_estava_na_tela(linha, deg["segundo"] + 1.0)
            if tela and tela.get("fala"):
                deg["na_tela"] = f"{tela['fala'].get('personagem')}: {tela['fala'].get('texto')}"
            elif tela:
                deg["na_tela"] = {"final": "final (pedido de comentário)", "quadro0": "primeiro quadro"}.get(
                    tela["bloco"], tela.get("descricao") or "")
        v["degrau"] = deg
        v["faixa"] = faixa(views)
        videos.append(v)

    maduros = [v for v in videos if v["idade_h"] is None or v["idade_h"] >= 48]
    vistos = [v["views"] for v in maduros[-30:] if v["views"]]
    normal = statistics.median(vistos) if vistos else None
    for v in videos:
        v["multiplicador"] = round(v["views"] / normal, 2) if normal and v["views"] else None
        v["diagnostico"] = diagnostico(v)

    alertas = _alertas(videos, maduros, hoje)
    conts = [v["continuaram_pct"] for v in maduros if v["continuaram_pct"] is not None]
    canal = {"normal_views": normal, "videos": len(videos),
             "mediana_continuaram": round(statistics.median(conts), 3) if conts else None,
             "meta_continuaram": META_CONTINUARAM,
             "cadencia": cadencia(videos, hoje), "bonus": bonus(videos, hoje)}
    return {"canal": canal, "videos": list(reversed(videos)), "alertas": alertas,
            "temas": por_tema(maduros), "formatos": por_formato(maduros),
            "series": por_serie(maduros), "variaveis": list(VARIAVEIS)}


def _alertas(videos: list[dict], maduros: list[dict], hoje: date) -> list[dict[str, str]]:
    a: list[dict[str, str]] = []
    ultimos = maduros[-5:]
    if len(ultimos) >= 3:
        faixas = [v["faixa"] for v in ultimos[-3:]]
        if len(set(faixas)) == 1:
            a.append({"nivel": "alto", "titulo": f"Prisão de views: os 3 últimos ficaram em {faixas[0]}",
                      "texto": "O YouTube testou e não ampliou. Mude o vídeo (tema, começo ou formato), "
                               "não a quantidade de postagens."})
    for v in ultimos:
        if v["continuaram_pct"] is not None and v["continuaram_pct"] < LIMITE_CONTINUARAM:
            a.append({"nivel": "medio", "titulo": f"\"{v['titulo']}\": {v['continuaram_pct'] * 100:.0f}% continuaram",
                      "texto": "Abaixo de 70% o feed para de mostrar. Veja o 1º quadro e a 1ª frase."})
    outliers = [v for v in maduros if (v["multiplicador"] or 0) >= OUTLIER]
    for v in outliers[-3:]:
        a.append({"nivel": "bom", "titulo": f"Outlier: \"{v['titulo']}\" fez {v['multiplicador']}x o normal",
                  "texto": "Faça 5 variações deste tema (outra pessoa da família, outro lugar) nos próximos dias."})
    sem_exp = [v for v in videos[-5:] if not v["experimento"]]
    if sem_exp:
        a.append({"nivel": "medio", "titulo": f"{len(sem_exp)} vídeo(s) recente(s) sem ficha do experimento",
                  "texto": "Escreva ANTES de postar o que está testando (uma coisa só)."})
    cad = cadencia(videos, hoje)
    if cad["dias_com_mais_de_um"] >= 2:
        a.append({"nivel": "medio", "titulo": "Mais de 1 Short por dia em vários dias",
                  "texto": "Sem formato vencedor, os Shorts competem pelo mesmo público. Volte para 1 por dia."})
    if hoje.day <= 15:
        a.append({"nivel": "info", "titulo": f"Bônus de Shorts: aceite até o dia 15 ({15 - hoje.day} dia(s))",
                  "texto": "Studio › Monetização › Bônus ativos. Depois do dia 15, só conta o mês seguinte."})
    return a


def cadencia(videos: list[dict], hoje: date) -> dict[str, Any]:
    dias: dict[str, int] = {}
    for v in videos:
        d = str(v.get("publicado_em") or "")[:10]
        if d and (hoje - date.fromisoformat(d)).days <= 30:
            dias[d] = dias.get(d, 0) + 1
    return {"ultimos_30_dias": sum(dias.values()), "dias_com_postagem": len(dias),
            "dias_com_mais_de_um": sum(1 for n in dias.values() if n > 1)}


def bonus(videos: list[dict], hoje: date) -> dict[str, Any]:
    mes = hoje.isoformat()[:7]
    publicos = sum(1 for v in videos if str(v.get("publicado_em") or "")[:7] == mes)
    return {"mes": mes, "shorts_publicos": publicos,
            "lembrete": "A meta do mês aparece no card \"Bônus ativos\" do Studio (varia por canal)."}


def _mediana(lista: list[dict], campo: str) -> float | None:
    """Mediana, não média: um outlier de 30 mil views não pode esconder os outros quatro."""
    x = [v[campo] for v in lista if v.get(campo) is not None]
    return round(statistics.median(x), 3) if x else None


def _resumo(lista: list[dict]) -> dict[str, float | None]:
    """As três colunas que as tabelas do portal mostram, sempre do mesmo jeito."""
    return {"mediana_views": _mediana(lista, "views"),
            "mediana_continuaram": _mediana(lista, "continuaram_pct"),
            "inscritos_por_mil": _mediana(lista, "inscritos_por_mil")}


def por_tema(maduros: list[dict]) -> list[dict[str, Any]]:
    grupos: dict[str, list[dict]] = {}
    for v in maduros:
        grupos.setdefault(v.get("pilar") or "sem pilar", []).append(v)
    return sorted(({"tema": k, "videos": len(g), **_resumo(g)} for k, g in grupos.items()),
                  key=lambda t: -(t["mediana_views"] or 0))


def por_formato(maduros: list[dict]) -> list[dict[str, Any]]:
    """Sketch × novelinha lado a lado: é este número que decide se vale continuar a série.

    Ordem fixa, sketch primeiro: ele é o normal do canal, e a novelinha só se paga
    se passar dele. Ordem alfabética poria a novelinha primeiro e inverteria a
    leitura da tabela.
    """
    grupos: dict[str, list[dict]] = {}
    for v in maduros:
        grupos.setdefault(v.get("formato") or "sketch", []).append(v)
    ordem = {f: i for i, f in enumerate(("sketch", "novelinha"))}
    return sorted(({"formato": k, "episodios": len(g), **_resumo(g)} for k, g in grupos.items()),
                  key=lambda f: ordem.get(f["formato"], 99))


def por_serie(maduros: list[dict]) -> list[dict[str, Any]]:
    """Cada novelinha, episódio por episódio: a série só se paga se o gancho trouxer de volta.

    A retenção do episódio 1 diz se o formato abre bem; a dos seguintes, se quem viu
    o anterior voltou E ficou. Série que só cai é gancho prometendo o que o episódio
    seguinte não entrega — aí o problema é o roteiro, não a quantidade.
    """
    grupos: dict[str, list[dict]] = {}
    for v in maduros:
        if v.get("serie"):
            # agrupa pela id: renomear a série não parte o gráfico em dois
            grupos.setdefault(str(v.get("serie_id") or v["serie"]), []).append(v)
    saida = []
    for chave, eps in grupos.items():
        eps.sort(key=lambda v: v.get("serie_numero") or 0)
        nome = eps[0].get("serie") or chave
        saida.append({
            "serie": nome, "serie_id": eps[0].get("serie_id") or "", "episodios": len(eps),
            "mediana_views": _mediana(eps, "views"),
            "mediana_continuaram": _mediana(eps, "continuaram_pct"),
            "por_episodio": [{"numero": v.get("serie_numero") or 0, "titulo": v["titulo"],
                              "views": v.get("views"),
                              "continuaram_pct": v.get("continuaram_pct"),
                              "multiplicador": v.get("multiplicador")} for v in eps],
        })
    return sorted(saida, key=lambda s: -(s["mediana_views"] or 0))


def vizinhos(a: int, b: int) -> dict[str, Any]:
    """Dois vídeos lado a lado (aula 14): o que um tem e o outro não."""
    todos = {v["episodio_id"]: v for v in painel()["videos"]}
    if a not in todos or b not in todos:
        raise ErroEstudio(404, "VIDEO_SEM_DADOS", "Um dos episódios não tem vídeo publicado com métricas.",
                          "Escolha dois episódios com youtube_id.")
    campos = ("views", "multiplicador", "continuaram_pct", "duracao_media_pct", "comentarios_por_mil",
              "inscritos_por_mil", "publicado_em", "pilar", "titulo")
    return {"a": {c: todos[a].get(c) for c in campos}, "b": {c: todos[b].get(c) for c in campos}}


def gravar_linha(pasta_saida: Path, linha: list[dict[str, Any]]) -> Path:
    """Resumo da linha do tempo para cruzar com a curva de retenção depois."""
    resumo = []
    for b in linha:
        item = {"tipo": b["tipo"], "inicio": round(b["inicio"], 2), "fim": round(b["fim"], 2)}
        if b["tipo"] == "cena":
            item["cena"] = b["cena"].get("id")
            item["descricao"] = b["cena"].get("descricao_visual", "")
            item["falas"] = [{"personagem": f.get("personagem"), "texto": f.get("texto"),
                              "inicio": round(f["inicio"], 2), "fim": round(f["fim"], 2)}
                             for f in b.get("falas", [])]
        resumo.append(item)
    destino = pasta_saida / "linha.json"
    destino.write_text(json.dumps(resumo, ensure_ascii=False, indent=1), "utf-8")
    return destino


def proximo_horario(hora: str = "18:00", hoje: datetime | None = None) -> str:
    """Próximo horário fixo de postagem (aulas: sempre agendado, mesmo horário todo dia)."""
    agora = hoje or datetime.now()
    h, m = (int(x) for x in hora.split(":"))
    alvo = agora.replace(hour=h, minute=m, second=0, microsecond=0)
    if alvo <= agora + timedelta(minutes=30):
        alvo += timedelta(days=1)
    return alvo.isoformat(timespec="minutes")
