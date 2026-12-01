"""Consultoria do estúdio: Gerente de Qualidade e Gerente de Estúdio.

A cada `intervalo_horas` (padrão 48 h) o Gemini lê o retrato do painel — métricas
das redes, conferência dos vídeos, o que está sendo produzido, falhas, custos,
pedidos do público e pilares — junto com as regras do canal (docs/ANALISES.md e
a seção 2 do PROMPT-AGENTES.md) e, se ligado, pesquisa na internet (busca do
Google embutida no Gemini). Cada gerente devolve um resumo e até 5 propostas.

Nada acontece sozinho: toda proposta nasce "pendente" e só vale quando o Julio
aprova no painel. Aprovar:
  novo_pilar -> o pilar entra na lista (pilares.adicionar) e no roteirista
  tema       -> vira episódio (episodios.criar)
  acao/ajuste-> fica "aprovada" (a fazer) até o Julio marcar "feita"

O Grok (API do agente) lê o contexto e os relatórios, cria propostas próprias e
pode pedir uma análise; aprovar é só no painel.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .. import banco, config
from ..erros import ErroEstudio
from . import eventos

PAPEIS = {
    "qualidade": {
        "nome": "Gerente de Qualidade",
        "foco": ("a qualidade de cada vídeo: conferência automática (trocas de imagem a cada 10 s, close, "
                 "tela parada, buracos de som, volume, falas), retenção (continuaram assistindo, duração "
                 "média, o degrau da curva e o que estava na tela), falhas do roteirista e da produção, e se "
                 "os roteiros seguem as regras do canal"),
    },
    "estudio": {
        "nome": "Gerente de Estúdio",
        "foco": ("a estratégia do canal: cadência de postagem, desempenho por pilar e tema, outliers que "
                 "merecem variações, pedidos do público, custo de IA, comparação entre YouTube, TikTok e "
                 "Instagram, os MOLDES DOS VIRAIS (estrutura de roteiro dos outliers do radar) que viram temas nossos, e "
                 "PILARES NOVOS que valem testar (com nome curto, a orientação para o roteirista e as buscas que o "
                 "público faria, para validar no YouTube)"),
    },
}
TIPOS = ("acao", "ajuste", "tema", "novo_pilar")
PRIORIDADES = ("alta", "media", "baixa")
INTERVALO_PADRAO_H = 48

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS consultoria_relatorio (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    papel      TEXT NOT NULL,
    autor      TEXT NOT NULL,
    resumo     TEXT NOT NULL,
    fontes     TEXT NOT NULL DEFAULT '[]',
    criado_em  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS consultoria_proposta (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    relatorio_id INTEGER,
    papel        TEXT NOT NULL,
    autor        TEXT NOT NULL,
    tipo         TEXT NOT NULL,
    titulo       TEXT NOT NULL,
    detalhe      TEXT NOT NULL DEFAULT '',
    motivo       TEXT NOT NULL DEFAULT '',
    prioridade   TEXT NOT NULL DEFAULT 'media',
    dados        TEXT NOT NULL DEFAULT '{}',
    status       TEXT NOT NULL DEFAULT 'pendente',
    nota         TEXT NOT NULL DEFAULT '',
    criado_em    TEXT NOT NULL,
    decidido_em  TEXT
);
"""
_prontos: set[str] = set()


def garantir() -> None:
    chave = str(config.BANCO)
    if chave not in _prontos:
        with banco.conectar() as con:
            con.executescript(_ESQUEMA)
        _prontos.add(chave)


def ajustes() -> dict[str, Any]:
    c = config.carregar().get("consultoria") or {}
    return {"ligada": c.get("ligada", True), "intervalo_horas": int(c.get("intervalo_horas") or INTERVALO_PADRAO_H),
            "busca_web": c.get("busca_web", True), "ver_cortes": c.get("ver_cortes", True),
            "moldes": c.get("moldes", True),
            "modelo": c.get("modelo") or ""}


# --------------------------------------------------------------------------- #
# Retrato do painel (o que os gerentes e o Grok leem)
# --------------------------------------------------------------------------- #

def _seguro(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as erro:
        return {"indisponivel": str(erro)[:160]}


def contexto() -> dict[str, Any]:
    from . import analises, conferencia_video, pedidos_publico, pilares
    painel = _seguro(analises.painel)
    if isinstance(painel, dict) and "videos" in painel:
        painel = {**painel, "videos": [{k: v for k, v in vid.items() if k not in ("experimento",)}
                                       for vid in painel["videos"][:20]]}
    with banco.conectar() as con:
        eps = banco.dics(con.execute(
            "SELECT id, titulo, pilar, status, youtube_id, publicar_em, alterado_em FROM episodio "
            "ORDER BY alterado_em DESC LIMIT 25").fetchall())
        falhas = banco.dics(con.execute(
            "SELECT em, tipo, texto FROM evento WHERE nivel IN ('erro','aviso') AND em >= ? ORDER BY em DESC LIMIT 25",
            ((datetime.now() - timedelta(days=3)).isoformat(timespec="seconds"),)).fetchall())
    conferencias = []
    for ep in eps[:8]:
        for pasta in sorted(config.EPISODIOS.glob(f"ep{ep['id']:03d}-*")):
            laudo = conferencia_video.ler(pasta / "saida")
            if laudo:
                conferencias.append({"episodio": ep["titulo"], "ritmo": laudo.get("ritmo"),
                                     "avisos": [i["nome"] + ": " + str(i["valor"]) for i in laudo.get("itens", [])
                                                if i.get("status") == "aviso"]})
                break
    tiktok = None
    try:
        from . import tiktok as tt
        if tt.estado().get("conectado"):
            d = tt.estatisticas()
            tiktok = {"perfil": d["perfil"], "normal_views": d["normal_views"],
                      "videos": [{k: v.get(k) for k in ("title", "view_count", "like_count", "comment_count",
                                                        "share_count", "multiplicador")} for v in d["videos"][:15]]}
    except Exception as erro:
        tiktok = {"indisponivel": str(erro)[:120]}
    from . import gastos
    gasto = _seguro(gastos.resumo)
    pedidos = _seguro(pedidos_publico.grupos)
    if isinstance(pedidos, dict) and "ideias" in pedidos:
        pedidos = {"ideias": [{k: g[k] for k in ("ideia", "pedidos", "curtidas")} for g in pedidos["ideias"][:8]],
                   "votos": pedidos.get("votos", [])[:5]}
    return {"gerado_em": datetime.now().isoformat(timespec="minutes"),
            "youtube": painel, "tiktok": tiktok, "episodios_recentes": eps, "conferencias": conferencias,
            "falhas_3_dias": falhas, "gastos_7_dias": gasto, "pedidos_do_publico": pedidos,
            "pilares": list(pilares.todos()),
            "moldes_dos_virais": _seguro(_moldes),
            "propostas_recentes": [{k: p[k] for k in ("papel", "tipo", "titulo", "status")} for p in propostas(limite=20)]}


def _moldes() -> list[dict[str, Any]]:
    from . import moldes
    return moldes.para_o_contexto(6)


def _referencias() -> str:
    """Regras do canal e metas do estúdio que os gerentes devem respeitar (documentos do próprio projeto)."""
    raiz = Path(__file__).resolve().parents[2]
    partes = []
    analises_md = raiz / "docs" / "ANALISES.md"
    if analises_md.exists():
        partes.append(analises_md.read_text("utf-8")[:9000])
    regras = raiz / "docs" / "PROMPT-AGENTES.md"
    if regras.exists():
        txt = regras.read_text("utf-8")
        ini = txt.find("## 2.")
        if ini >= 0:
            fim = txt.find("\n## 3.", ini)
            partes.append(txt[ini:fim if fim > 0 else ini + 5000])
    return "\n\n".join(partes)


def montar_prompt(papel: str, ctx: dict[str, Any], busca_web: bool) -> str:
    p = PAPEIS[papel]
    web = ("Use a busca do Google para trazer 1 ou 2 práticas ATUAIS de Shorts/Reels/TikTok de animação que se "
           "apliquem aos números abaixo, e cite a fonte no campo \"fonte\" da proposta.\n" if busca_web else "")
    return (
        f"Você é o {p['nome']} do canal de desenho animado \"Tá, E Se Fosse!\" (Shorts de 40–55 s, público 10–16 "
        f"anos, YouTube, TikTok e Instagram). Seu foco: {p['foco']}.\n\n"
        "Regras que você NÃO pode propor mudar (são do canal): nada de 'feito para crianças', marca registrada, "
        "incentivo a compra, inscreva-se no meio; nada é publicado sem aprovação do Julio. Proponha só o que os "
        "números ou as regras abaixo justificam; se faltam dados (canal novo, sem vídeo público), diga isso e "
        "proponha o que destrava os dados.\n"
        "Em \"moldes_dos_virais\" está a estrutura de roteiro dos vídeos que estouraram em outros canais: use o "
        "MOLDE (nunca o conteúdo) para propor temas, e cite de qual vídeo veio.\n"
        f"{web}\n"
        "REGRAS E METAS DO ESTÚDIO:\n" + _referencias() + "\n\n"
        "RETRATO ATUAL DO PAINEL (JSON):\n" + json.dumps(ctx, ensure_ascii=False, default=str)[:30000] + "\n\n"
        "Responda SOMENTE com um JSON, sem texto fora dele:\n"
        '{"resumo": "3 a 6 frases em português sobre a situação, citando números",\n'
        ' "propostas": [{"tipo": "acao|ajuste|tema|novo_pilar", "titulo": "curto", "detalhe": "o que fazer, '
        'passo a passo", "motivo": "o número ou a regra que justifica", "prioridade": "alta|media|baixa", '
        '"fonte": "url (opcional)", "pilar": {"nome": "só para novo_pilar, ex.: Sátira > Novelas", '
        '"descricao": "orientação para o roteirista", "termos": ["2 ou 3 buscas que o público digitaria no YouTube"]}, "tema": "só para tema: E se …?"}]}\n'
        "No máximo 5 propostas, da mais importante para a menos.")


def _extrair_json(texto: str) -> dict[str, Any]:
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        raise ErroEstudio(502, "CONSULTORIA_RESPOSTA", "O Gemini não devolveu JSON.", "Tente de novo.")
    return json.loads(m.group(0))


def _modelo() -> str:
    from . import roteirista
    return ajustes()["modelo"] or roteirista.MODELO_PADRAO["gemini"]


# --------------------------------------------------------------------------- #
# Folha de cortes: o Gerente de Qualidade "vê" o vídeo sem gastar com o vídeo inteiro
# --------------------------------------------------------------------------- #

MAX_CORTES = 12
MAX_VIDEOS_POR_RODADA = 3
LARGURA_CORTE = 270            # quadro pequeno (9:16 -> 270x480)

_ESQUEMA_VISTOS = """
CREATE TABLE IF NOT EXISTS consultoria_visto (
    video      TEXT PRIMARY KEY,   -- caminho do short.mp4
    assinatura TEXT NOT NULL,      -- tamanho + data do arquivo: render novo = assinatura nova
    visto_em   TEXT NOT NULL
);
"""


def _assinatura(mp4: Path) -> str:
    st = mp4.stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


def momentos_de_corte(linha: list[dict[str, Any]], conferencia: dict[str, Any] | None = None,
                      degrau_s: float | None = None) -> list[tuple[float, str]]:
    """Os segundos que importam, com o motivo: 1º quadro, cenas, degrau, tela parada e o fim."""
    if not linha:
        return []
    fim = float(linha[-1]["fim"])
    pontos: list[tuple[float, str]] = [(0.2, "1º quadro (capa no feed)")]
    for b in linha:
        if b.get("tipo") == "cena":
            ini, f = float(b["inicio"]), float(b["fim"])
            pontos.append((ini + 0.35, f"cena {b.get('cena', '')}: começo"))
            if f - ini > 6:
                pontos.append(((ini + f) / 2, f"cena {b.get('cena', '')}: meio"))
        elif b.get("tipo") == "final":
            pontos.append((float(b["inicio"]) + 1.2, "fim: pedido de comentário"))
    if degrau_s is not None:
        pontos.append((float(degrau_s) + 1.0, "degrau da retenção (gente saindo)"))
    for p in ((conferencia or {}).get("video") or {}).get("parados", [])[:2]:
        pontos.append((float(p["inicio"]) + 0.3, "tela parada (conferência)"))
    pontos.append((max(0.0, fim - 0.5), "último quadro (emenda do loop)"))
    vistos, saida = set(), []
    for t, motivo in sorted(pontos, key=lambda x: x[0]):
        t = round(min(max(0.0, t), max(0.0, fim - 0.05)), 1)
        if any(abs(t - v) < 0.6 for v in vistos):
            continue
        vistos.add(t)
        saida.append((t, motivo))
    if len(saida) > MAX_CORTES:
        # os essenciais nunca saem (capa, fim, loop, degrau, tela parada, começo de cena);
        # o que sobra de vaga vai para os "meios" de cena, espaçados
        def essencial(motivo: str) -> bool:
            return not motivo.endswith(": meio")
        essenciais = [s for s in saida if essencial(s[1])]
        meios = [s for s in saida if not essencial(s[1])]
        vagas = max(0, MAX_CORTES - len(essenciais))
        if vagas and meios:
            passo = len(meios) / vagas
            meios = [meios[int(i * passo)] for i in range(min(vagas, len(meios)))]
        else:
            meios = []
        saida = sorted(essenciais + meios)
        if len(saida) > MAX_CORTES:                  # muitas cenas: fica com as pontas e espaça o meio
            fixos = [s for s in saida if "quadro" in s[1] or "fim" in s[1] or "degrau" in s[1]]
            outros = [s for s in saida if s not in fixos]
            vagas = max(0, MAX_CORTES - len(fixos))
            passo = len(outros) / vagas if vagas else 1
            saida = sorted(fixos + [outros[int(i * passo)] for i in range(min(vagas, len(outros)))])
    return saida


def folha_de_cortes(mp4: Path, momentos: list[tuple[float, str]]) -> bytes:
    """Uma única imagem JPEG com os quadros pequenos e a legenda de cada um."""
    import io
    import subprocess
    from PIL import Image, ImageDraw
    from . import montagem
    quadros = []
    for t, motivo in momentos:
        r = subprocess.run([montagem.ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(mp4),
                            "-frames:v", "1", "-vf", f"scale={LARGURA_CORTE}:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                           capture_output=True, timeout=60)
        if r.returncode == 0 and r.stdout:
            quadros.append((Image.open(io.BytesIO(r.stdout)).convert("RGB"), f"{t:.1f}s · {motivo}"))
    if not quadros:
        raise ErroEstudio(500, "CORTES_FALHARAM", f"Não consegui tirar quadros de {mp4.name}.", "Confira o ffmpeg.")
    w, h = quadros[0][0].size
    colunas = 4
    linhas = (len(quadros) + colunas - 1) // colunas
    faixa = 34
    folha = Image.new("RGB", (colunas * w, linhas * (h + faixa)), (20, 20, 20))
    d = ImageDraw.Draw(folha)
    from .montagem import _fonte
    fonte = _fonte(14, negrito=True)
    for i, (img, rotulo) in enumerate(quadros):
        x, y = (i % colunas) * w, (i // colunas) * (h + faixa)
        folha.paste(img, (x, y + faixa))
        d.text((x + 6, y + 8), rotulo[:38], font=fonte, fill=(255, 212, 59))
    saida = io.BytesIO()
    folha.save(saida, "JPEG", quality=70, optimize=True)
    return saida.getvalue()


def videos_para_ver() -> list[dict[str, Any]]:
    """Renders que ainda não foram vistos (ou mudaram), com aviso da conferência primeiro. No máximo 3."""
    from . import analises, conferencia_video
    with banco.conectar() as con:
        con.executescript(_ESQUEMA_VISTOS)
        vistos = {r["video"]: r["assinatura"] for r in con.execute("SELECT * FROM consultoria_visto").fetchall()}
        eps = banco.dics(con.execute("SELECT id, titulo FROM episodio ORDER BY alterado_em DESC LIMIT 15").fetchall())
    candidatos = []
    for ep in eps:
        for pasta in sorted(config.EPISODIOS.glob(f"ep{ep['id']:03d}-*")):
            mp4 = pasta / "saida" / "short.mp4"
            if not mp4.exists() or vistos.get(str(mp4)) == _assinatura(mp4):
                continue
            laudo = conferencia_video.ler(pasta / "saida") or {}
            linha = analises._linha_do_episodio(ep["id"])
            candidatos.append({"episodio_id": ep["id"], "titulo": ep["titulo"], "mp4": mp4, "linha": linha,
                               "conferencia": laudo, "avisos": laudo.get("avisos", 0)})
            break
    candidatos.sort(key=lambda c: -c["avisos"])       # quem a conferência marcou vem primeiro
    return candidatos[:MAX_VIDEOS_POR_RODADA]


def marcar_visto(mp4: Path) -> None:
    with banco.conectar() as con:
        con.executescript(_ESQUEMA_VISTOS)
        con.execute("INSERT INTO consultoria_visto (video, assinatura, visto_em) VALUES (?,?,?) "
                    "ON CONFLICT(video) DO UPDATE SET assinatura=excluded.assinatura, visto_em=excluded.visto_em",
                    (str(mp4), _assinatura(mp4), datetime.now().isoformat(timespec="seconds")))


def _cortes_da_rodada() -> tuple[list[bytes], str, list[Path]]:
    """Folhas dos vídeos novos + o texto que explica cada uma para o Gerente de Qualidade."""
    imagens, textos, vistos = [], [], []
    for c in videos_para_ver():
        if not c["linha"]:
            continue
        try:
            folha = folha_de_cortes(c["mp4"], momentos_de_corte(c["linha"], c["conferencia"]))
        except Exception:
            continue
        imagens.append(folha)
        vistos.append(c["mp4"])
        textos.append(f"Imagem {len(imagens)}: episódio {c['episodio_id']} \"{c['titulo']}\" "
                      f"(cada quadro tem o segundo e o motivo escrito em cima).")
    if not imagens:
        return [], "", []
    return imagens, ("FOLHAS DE CORTES (quadros-chave dos vídeos novos, em vez do vídeo inteiro):\n" + "\n".join(textos)
                     + "\nOlhe os quadros e aponte o que os números não pegam: legenda ilegível ou em cima do rosto, "
                       "personagem cortado ou deformado, cena confusa, 1º quadro sem rosto grande ou sem título, "
                       "fim sem o pedido de comentário. Cite a imagem e o segundo.\n"), vistos


async def _gemini(prompt: str, busca_web: bool, imagens: list[bytes] | None = None
                  ) -> tuple[dict[str, Any], list[dict[str, str]]]:
    chave = config.segredo("gemini")
    if not chave:
        raise ErroEstudio(409, "CONSULTORIA_SEM_CHAVE", "Falta a chave do Gemini.", "Ajustes › Chaves.")
    from google import genai
    from google.genai import types
    cliente = genai.Client(api_key=chave)
    cfg = types.GenerateContentConfig(temperature=0.6, max_output_tokens=4096,
                                      tools=[types.Tool(google_search=types.GoogleSearch())] if busca_web else None)
    conteudo: Any = prompt
    if imagens:
        conteudo = [prompt, *[types.Part.from_bytes(data=img, mime_type="image/jpeg") for img in imagens]]
    r = await asyncio.to_thread(cliente.models.generate_content, model=_modelo(), contents=conteudo, config=cfg)
    fontes: list[dict[str, str]] = []
    try:
        meta = r.candidates[0].grounding_metadata
        for ch in (meta.grounding_chunks or []) if meta else []:
            if ch.web and ch.web.uri:
                fontes.append({"titulo": ch.web.title or ch.web.uri, "url": ch.web.uri})
    except Exception:
        pass
    try:
        from . import gastos
        uso = r.usage_metadata
        custo = ((uso.prompt_token_count or 0) * 0.30 + (uso.candidates_token_count or 0) * 2.50) / 1_000_000
        gastos.registrar_gasto("gemini-texto", _modelo(), custo, detalhe="consultoria")
    except Exception:
        pass
    return _extrair_json(r.text or ""), fontes[:8]


def _gravar(papel: str, autor: str, resumo: str, props: list[dict[str, Any]],
            fontes: list[dict[str, str]] | None = None) -> dict[str, Any]:
    garantir()
    agora = datetime.now().isoformat(timespec="seconds")
    with banco.conectar() as con:
        rid = con.execute("INSERT INTO consultoria_relatorio (papel, autor, resumo, fontes, criado_em) VALUES (?,?,?,?,?)",
                          (papel, autor, str(resumo)[:3000], json.dumps(fontes or [], ensure_ascii=False), agora)).lastrowid
    ids = [criar_proposta(papel, autor, p, relatorio_id=rid) ["id"] for p in props[:5]]
    return {"relatorio_id": rid, "propostas": ids}


def criar_proposta(papel: str, autor: str, p: dict[str, Any], relatorio_id: int | None = None) -> dict[str, Any]:
    garantir()
    if papel not in PAPEIS:
        raise ErroEstudio(400, "PAPEL_INVALIDO", f"Papel '{papel}' não existe.", "Use qualidade ou estudio.")
    tipo = p.get("tipo") if p.get("tipo") in TIPOS else "acao"
    titulo = " ".join(str(p.get("titulo") or "").split())[:140]
    if not titulo:
        raise ErroEstudio(400, "PROPOSTA_SEM_TITULO", "A proposta não tem título.", "Mande um título curto.")
    dados = {k: p[k] for k in ("pilar", "tema", "fonte") if p.get(k)}
    if tipo == "novo_pilar" and not (dados.get("pilar") or {}).get("nome"):
        raise ErroEstudio(400, "PILAR_SEM_NOME", "Proposta de pilar novo sem o nome do pilar.",
                          "Mande pilar.nome e pilar.descricao.")
    with banco.conectar() as con:
        pid = con.execute(
            "INSERT INTO consultoria_proposta (relatorio_id, papel, autor, tipo, titulo, detalhe, motivo, prioridade, "
            "dados, criado_em) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (relatorio_id, papel, autor, tipo, titulo, str(p.get("detalhe") or "")[:2000],
             str(p.get("motivo") or "")[:600], p.get("prioridade") if p.get("prioridade") in PRIORIDADES else "media",
             json.dumps(dados, ensure_ascii=False), datetime.now().isoformat(timespec="seconds"))).lastrowid
    eventos.publicar("consultoria.proposta", f"{PAPEIS[papel]['nome']} ({autor}): {titulo}", dados={"id": pid})
    return {"id": pid, "tipo": tipo, "titulo": titulo}


async def rodar(papeis: tuple[str, ...] = ("qualidade", "estudio"), autor: str = "gemini") -> dict[str, Any]:
    """Uma rodada dos gerentes (Gemini). Devolve os relatórios gravados."""
    aj = ajustes()
    saida: dict[str, Any] = {}
    if "estudio" in papeis and aj.get("moldes", True):
        try:                                     # até 2 virais novos viram molde (centavos de Gemini)
            from . import moldes
            m = await moldes.quebrar_varios(2)
            saida["moldes_novos"] = m["com_estrutura"]
        except Exception:
            pass
    ctx = contexto()
    for papel in papeis:
        prompt = montar_prompt(papel, ctx, aj["busca_web"])
        imagens: list[bytes] = []
        vistos: list[Path] = []
        if papel == "qualidade" and aj.get("ver_cortes", True):
            imagens, texto_cortes, vistos = await asyncio.to_thread(_cortes_da_rodada)
            prompt += "\n" + texto_cortes
        resposta, fontes = (await _gemini(prompt, aj["busca_web"], imagens) if imagens
                            else await _gemini(prompt, aj["busca_web"]))
        saida[papel] = _gravar(papel, autor, resposta.get("resumo", ""), resposta.get("propostas") or [], fontes)
        for pid in saida[papel]["propostas"]:    # pilar novo já chega com a nota do YouTube
            if _proposta(pid).get("tipo") == "novo_pilar":
                try:
                    await asyncio.to_thread(validar_proposta, pid)
                except Exception:
                    pass
        for mp4 in vistos:                       # cada render é visto uma vez só
            marcar_visto(mp4)
        if imagens:
            saida[papel]["videos_vistos"] = len(vistos)
    eventos.publicar("consultoria.rodou", "Gerentes analisaram o painel: propostas novas para você decidir.", "info")
    return saida


# --------------------------------------------------------------------------- #
# Leitura e decisão
# --------------------------------------------------------------------------- #

def propostas(status: str = "", limite: int = 100) -> list[dict[str, Any]]:
    garantir()
    sql = "SELECT * FROM consultoria_proposta"
    args: list[Any] = []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    with banco.conectar() as con:
        linhas = banco.dics(con.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limite)).fetchall())
    for l in linhas:
        l["dados"] = json.loads(l["dados"] or "{}")
    return linhas


def _proposta(pid: int) -> dict[str, Any]:
    garantir()
    with banco.conectar() as con:
        p = con.execute("SELECT * FROM consultoria_proposta WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ErroEstudio(404, "PROPOSTA_NAO_EXISTE", f"Proposta {pid} não existe.", "Atualize a lista.")
    p = dict(p)
    p["dados"] = json.loads(p["dados"] or "{}")
    return p


def validar_proposta(pid: int) -> dict[str, Any]:
    """Pilar novo: busca no YouTube e grava a nota (demanda, abertura, curto) dentro da proposta."""
    from . import nicho
    p = _proposta(pid)
    pilar = p["dados"].get("pilar") or {}
    if p["tipo"] != "novo_pilar" or not pilar.get("nome"):
        raise ErroEstudio(400, "NAO_E_PILAR", "Só proposta de pilar novo é validada.", "Escolha uma de 'Pilar novo'.")
    v = nicho.validar(pilar["nome"], pilar.get("descricao", ""), pilar.get("termos"))
    dados = {**p["dados"], "validacao": v}
    with banco.conectar() as con:
        con.execute("UPDATE consultoria_proposta SET dados=? WHERE id=?", (json.dumps(dados, ensure_ascii=False), pid))
    return {"id": pid, "validacao": v}


def relatorios(limite: int = 6) -> list[dict[str, Any]]:
    garantir()
    with banco.conectar() as con:
        linhas = banco.dics(con.execute("SELECT * FROM consultoria_relatorio ORDER BY id DESC LIMIT ?", (limite,)).fetchall())
    for l in linhas:
        l["fontes"] = json.loads(l["fontes"] or "[]")
    return linhas


def ultima_rodada() -> str | None:
    garantir()
    with banco.conectar() as con:
        r = con.execute("SELECT MAX(criado_em) FROM consultoria_relatorio WHERE autor='gemini'").fetchone()
    return r[0] if r and r[0] else None


def proxima_rodada() -> str | None:
    aj = ajustes()
    if not aj["ligada"]:
        return None
    ult = ultima_rodada()
    if not ult:
        return datetime.now().isoformat(timespec="minutes")
    return (datetime.fromisoformat(ult) + timedelta(hours=aj["intervalo_horas"])).isoformat(timespec="minutes")


def painel() -> dict[str, Any]:
    return {"ajustes": ajustes(), "ultima_rodada": ultima_rodada(), "proxima_rodada": proxima_rodada(),
            "relatorios": relatorios(), "pendentes": propostas("pendente"), "a_fazer": propostas("aprovada"),
            "todas": propostas(limite=40),
            "papeis": {k: v["nome"] for k, v in PAPEIS.items()}}


def decidir(pid: int, decisao: str, nota: str = "") -> dict[str, Any]:
    """Só o painel (Julio) chama isto. aprovar | recusar | feita."""
    garantir()
    with banco.conectar() as con:
        p = con.execute("SELECT * FROM consultoria_proposta WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ErroEstudio(404, "PROPOSTA_NAO_EXISTE", f"Proposta {pid} não existe.", "Atualize a lista.")
    p = dict(p)
    dados = json.loads(p["dados"] or "{}")
    resultado: dict[str, Any] = {}
    if decisao == "aprovar":
        if p["status"] != "pendente":
            raise ErroEstudio(409, "PROPOSTA_JA_DECIDIDA", "Essa proposta já foi decidida.", "Atualize a lista.")
        novo = "aprovada"
        if p["tipo"] == "novo_pilar":
            from . import pilares
            resultado["pilar"] = pilares.adicionar(dados["pilar"]["nome"], dados["pilar"].get("descricao", ""), pid)
            novo = "feita"
        elif p["tipo"] == "tema" and dados.get("tema"):
            from . import episodios
            ep, _ = episodios.criar(dados["tema"], "Escola", origem=f"gerente:{p['papel']}")
            resultado["episodio"] = ep
            novo = "feita"
    elif decisao == "recusar":
        novo = "recusada"
    elif decisao == "feita":
        novo = "feita"
    else:
        raise ErroEstudio(400, "DECISAO_INVALIDA", f"Decisão '{decisao}' não existe.", "Use aprovar, recusar ou feita.")
    with banco.conectar() as con:
        con.execute("UPDATE consultoria_proposta SET status=?, nota=?, decidido_em=? WHERE id=?",
                    (novo, str(nota)[:500], datetime.now().isoformat(timespec="seconds"), pid))
    return {"id": pid, "status": novo, **resultado}


# --------------------------------------------------------------------------- #
# Rodada automática (a cada intervalo_horas)
# --------------------------------------------------------------------------- #

async def laco(espera_inicial: float = 600, verificar_a_cada: float = 3600) -> None:
    """Roda os gerentes quando passar do intervalo. Começa 10 min depois de ligar o painel."""
    await asyncio.sleep(espera_inicial)
    while True:
        try:
            aj = ajustes()
            prox = proxima_rodada()
            if aj["ligada"] and config.segredo("gemini") and prox and datetime.fromisoformat(prox) <= datetime.now():
                await rodar()
        except Exception as erro:
            eventos.publicar("consultoria.falhou", f"Gerentes não rodaram: {str(erro)[:200]}", "aviso")
        await asyncio.sleep(verificar_a_cada)
