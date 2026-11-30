"""Boneco montado com as peças da arte original vetorizada (arte.py), nos ossos do esqueleto comum.

Quando o personagem tem as peças (cabeças, braço + manga, roupa e, se houver, pernas), o render
vetorial usa este boneco em vez do desenho simplificado: mesmo traço do canal, mesmos movimentos
(movimentos.py). Camadas, de trás para a frente:

    quadril → pernas → pescoço → roupa → braço + manga → cabeça

Ossos → peças: raiz = o corpo todo (gira no quadril), tronco = roupa + braços + cabeça,
cabeca = cabeça (gira no pescoço), braco_*_sup = braço + manga (gira no ombro), perna_* = perna
(gira no quadril). A peça do braço é uma só: o antebraço (braco_*_inf) entra em parte no braço
inteiro, para não perder o aceno.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from . import arte, boca_arte, movimentos, olhos as olhos_arte

ALTURA_ESQUELETO = 575       # altura do personagem no esqueleto simplificado (unidades dos movimentos)
# mesmo lugar na área de desenho que o boneco simplificado (a montagem posiciona pela imagem inteira):
# a figura ocupa 70% da altura e os pés ficam a 98%
FOLGA = 1 / 0.70
PES = 0.98
PARTE_DO_ANTEBRACO = 0.35
# a cabeça do canal é grande: braço acima de 100° some atrás dela; acima disso sobe devagar
BRACO_ALTO, BRACO_MAX_DENTRO = 100.0, 25.0     # e para dentro, cruzaria o peito (peça única, sem antebraço)
PERNA = 0.45                 # de frente, perna girando muito cruza em X
# expressão pedida → cabeça que existe (a arte tem neutro, falando, feliz, surpresa, pânico)
PARECIDA = {"empolgado": "feliz", "bravo": "neutro", "triste": "neutro", "surpresa": "panico",
            "panico": "surpresa", "feliz": "neutro"}
BOCA_ABERTA = {"A", "E", "O"}

_cache: dict[str, tuple[tuple, dict[str, Any] | None]] = {}


def _miolo(svg: str) -> str:
    return re.sub(r"^<svg[^>]*>|</svg>\s*$", "", svg.strip())


def _assinatura(pasta: Path) -> tuple:
    arqs = [pasta / n for n in ("cabecas.json", "bracos.json", "roupa.json", "pernas.json")]
    return tuple(a.stat().st_mtime_ns if a.exists() else 0 for a in arqs)


def carregar(slug: str) -> dict[str, Any] | None:
    """Peças do boneco (com o SVG de cada uma), ou None se falta alguma peça obrigatória."""
    if not arte.SLUG_OK.match(slug or ""):
        return None
    pasta = arte.pasta_arte(slug)
    assin = _assinatura(pasta)
    if slug in _cache and _cache[slug][0] == assin:
        return _cache[slug][1]
    boneco = _montar(slug, pasta) if all(assin[:3]) else None
    _cache[slug] = (assin, boneco)
    return boneco


def _montar(slug: str, pasta: Path) -> dict[str, Any] | None:
    try:
        cab = json.loads((pasta / "cabecas.json").read_text("utf-8"))
        bra = json.loads((pasta / "bracos.json").read_text("utf-8"))
        rou = json.loads((pasta / "roupa.json").read_text("utf-8"))
        per = json.loads((pasta / "pernas.json").read_text("utf-8")) if (pasta / "pernas.json").exists() else None
        cabecas = {k: {**it, "svg": _miolo((pasta / "cabecas" / f"{k}.svg").read_text("utf-8"))}
                   for k, it in cab["itens"].items()}
        # Cada expressão conserva o desenho original e recebe camadas de olhos e boca.
        for c in cabecas.values():
            fonte = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {c["w"]} {c["h"]}">{c["svg"]}</svg>'
            c["olhos"] = olhos_arte.achar(fonte, float(c["w"]), float(c["h"]))
            c["boca"] = boca_arte.achar(fonte, float(c["w"]), float(c["h"]), c["olhos"])
        bracos = {l: {**d, "svg": _miolo((pasta / "bracos" / f"braco_{l}.svg").read_text("utf-8"))}
                  for l, d in bra["lados"].items()}
        pernas = None
        if per:
            pernas = {**per, "lados": {l: {**d, "svg": _miolo((pasta / "pernas" / f"perna_{l}.svg").read_text("utf-8"))}
                                       for l, d in per["lados"].items()}}
        roupa = {**rou, "svg": _miolo((pasta / "roupa.svg").read_text("utf-8"))}
    except (OSError, ValueError, KeyError):
        return None
    if not cabecas or set(bracos) != {"e", "d"} or not cab.get("expressoes", {}).get("neutro"):
        return None
    topo = min(c["y"] for c in cabecas.values())
    pes = max([roupa["y"] + roupa["h"]] + [d["y"] + d["h"] for d in (pernas or {}).get("lados", {}).values()])
    cx = float(roupa["pescoco"][0])
    quadril_y = float(pernas["barra"]) if pernas else float(roupa["y"] + 0.62 * roupa["h"])
    altura = pes - topo
    lado = altura * FOLGA
    falas = sorted(k for k in cabecas if k.startswith("falando"))
    neutra = cabecas.get(cab["expressoes"]["neutro"]) or next(iter(cabecas.values()))
    pescoco = cab.get("pescoco") or roupa["pescoco"]
    # onde cada efeito nasce (unidades da arte) e a mão direita (da tela), que segura o objeto
    ancoras = {"cabeca": [neutra["x"] + neutra["w"] / 2, neutra["y"] + neutra["h"] * 0.45],
               "acima": [neutra["x"] + neutra["w"] / 2, topo - 0.06 * altura],
               "corpo": [cx, (float(pescoco[1]) + quadril_y) / 2],
               "pes": [cx, float(pes) - 0.02 * altura]}
    bd = bracos["d"]
    mao_d = [bd["x"] + bd["w"] / 2, bd["y"] + bd["h"] * 0.92]
    return {"slug": slug, "cabecas": cabecas, "expressoes": cab["expressoes"], "falas": falas,
            "altura": float(altura), "ancoras": ancoras, "mao_d": mao_d, "pes": float(pes),
            "pescoco": cab.get("pescoco") or roupa["pescoco"], "bracos": bracos, "roupa": roupa,
            "pernas": pernas, "quadril": (cx, quadril_y), "escala": altura / ALTURA_ESQUELETO,
            # sombra no chão: pés no fim da perna, largura do corpo, altura no quadril
            "chao": {"x": cx, "y": float(pes), "raio": 0.30 * float(altura),
                     "perna": float(pes) - quadril_y, "escala": altura / ALTURA_ESQUELETO},
            # mesma folga do esqueleto simplificado: pés a ~92% da altura, centrado no pescoço
            "viewbox": (cx - lado / 2, pes + (1 - PES) * lado - lado, lado, lado)}


def angulo_braco(lado: str, r: float) -> float:
    """Giro do braço + manga: limita para dentro e amacia acima da cabeça. "e": + é para fora."""
    fora = r if lado == "e" else -r
    if fora < -BRACO_MAX_DENTRO:
        fora = -BRACO_MAX_DENTRO
    elif fora > BRACO_ALTO:
        fora = BRACO_ALTO + (fora - BRACO_ALTO) * 0.4
    return fora if lado == "e" else -fora


def cabeca_para(boneco: dict[str, Any], expressao: str, boca: str | None) -> str:
    """Preserva a expressão quando a cabeça tem uma boca separada."""
    exp = boneco["expressoes"]
    chave = next(iter(boneco["cabecas"]))
    for nome in (expressao, PARECIDA.get(expressao or ""), "neutro"):
        if nome and nome in exp and exp[nome] in boneco["cabecas"]:
            chave = exp[nome]
            break
    if not boneco["cabecas"][chave].get("boca") and boca in BOCA_ABERTA and boneco["falas"]:
        return boneco["falas"][sorted(BOCA_ABERTA).index(boca) % len(boneco["falas"])]
    return chave


def _giro(p: dict[str, float], px: float, py: float, k: float) -> str:
    """Transformação de um osso em volta do pivô (px, py); deslocamentos na escala do boneco."""
    return (f'translate({px + p.get("x", 0) * k:.2f},{py + p.get("y", 0) * k:.2f}) rotate({p.get("r", 0):.2f}) '
            f'scale({p.get("sx", 1):.4f},{p.get("sy", 1):.4f}) translate({-px:.2f},{-py:.2f})')


EXPRESSOES_PAINEL = ("neutro", "feliz", "panico", "surpresa", "bravo", "triste")


def encaixar_braco(original: dict, variante: dict) -> str:
    px, py = original["junta"]
    ox, oy = variante["ombro"]
    escala = (original["y"] + original["h"] - py) / max(1, variante["h"] - oy)
    return (f'<g transform="translate({px},{py}) scale({escala:.4f}) translate({-ox},{-oy})">'
            f'{variante["svg"]}</g>')


def info(boneco: dict[str, Any]) -> dict[str, Any]:
    """O que a prévia animada do painel usa: o boneco montado uma vez (um <g data-osso> por osso,
    pivôs e regras de giro) + as cabeças. O navegador só troca as transformações, com a mesma conta
    do vídeo (svg())."""
    def peca(d: dict[str, Any]) -> str:
        return f'<g transform="translate({d["x"]},{d["y"]})">{d["svg"]}</g>'

    pivos: dict[str, list[float]] = {"raiz": list(boneco["quadril"]), "tronco": list(boneco["quadril"]),
                                     "cabeca": list(boneco["pescoco"])}
    pernas = ""
    if boneco["pernas"]:
        q = boneco["pernas"].get("quadril")
        if q:
            pts = " ".join(f"{x},{y}" for x, y in q["pontos"])
            pernas += (f'<polygon points="{pts}" fill="{q["cor"]}" stroke="#000" '
                       f'stroke-width="{q.get("contorno", arte.ESPESSURA)}" stroke-linejoin="round"/>')
        for lado in ("e", "d"):
            d = boneco["pernas"]["lados"][lado]
            pivos[f"perna_{lado}"] = d["junta"]
            pernas += f'<g data-osso="perna_{lado}">{peca(d)}</g>'
    r = boneco["roupa"]
    nx, ny = r["pescoco"]
    tronco = f'<ellipse cx="{nx}" cy="{ny - 14}" rx="42" ry="34" fill="rgb{tuple(r["pele"])}"/>' + peca(r)
    for lado in ("e", "d"):
        d = boneco["bracos"][lado]
        pivos[f"braco_{lado}_sup"] = d["junta"]
        tronco += f'<g data-osso="braco_{lado}_sup">{peca(d)}</g>'
    tronco += '<g data-osso="cabeca"><g data-cabeca></g></g>'
    corpo = f'<g data-osso="raiz">{pernas}<g data-osso="tronco">{tronco}</g></g>'
    cabecas = {k: f'<g transform="translate({c["x"]},{c["y"] - c.get("dy", 0)})">{c["svg"]}'
                  f'<g data-piscar=""></g><g data-olhos-arte=""></g><g data-boca-arte=""></g></g>'
               for k, c in boneco["cabecas"].items()}
    cabeca_por = {f"{e}|{b}": cabeca_para(boneco, e, b if b != "X" else None)
                  for e in EXPRESSOES_PAINEL for b in ("A", "E", "O", "M", "X")}
    bocas = {f"{e}|{b}": boca_arte.desenhar(boneco["cabecas"][cabeca_por[f"{e}|{b}"]].get("boca"), b, e)
             for e in EXPRESSOES_PAINEL for b in ("A", "E", "O", "M", "X")}
    return {"corpo": corpo, "pivos": pivos, "escala": boneco["escala"], "viewbox": list(boneco["viewbox"]),
            "cabecas": cabecas, "cabeca_por": cabeca_por, "bocas": bocas, "chao": boneco["chao"],
            "olhos": {k: c.get("olhos") for k, c in boneco["cabecas"].items()},
            # olho fechado pronto por cabeça: o painel só troca qual mostrar
            "piscar": {k: piscar_na_cabeca(c, _pele(boneco)) for k, c in boneco["cabecas"].items()},
            "regras": {"antebraco": PARTE_DO_ANTEBRACO, "braco_alto": BRACO_ALTO,
                       "braco_max_dentro": BRACO_MAX_DENTRO, "perna": PERNA}}


def olhar_na_cabeca(cabeca: dict[str, Any], olhar) -> str:
    """Pupila nova por cima da cabeça da arte, quando o olhar sai do centro.

    A arte é um desenho só: para a pupila andar, a antiga é coberta com a cor do
    branco do olho e a nova é desenhada deslocada. A cobertura usa o raio medido
    em `olhos.achar` (para no contorno) e o deslocamento é preso dentro do branco,
    então nem a tampa nem a pupila nova passam do olho. Sem olhos achados, não
    desenha nada — a cabeça fica exatamente como saiu da vetorização.
    """
    achados = cabeca.get("olhos")
    if not achados or not any(abs(float(v)) > 0.2 for v in olhar):
        return ""
    partes = []
    for o in achados:
        r, pr = float(o["r"]), float(o["pr"])
        dx = (float(olhar[0]) / movimentos.OLHAR_X) * 0.45 * r
        dy = (float(olhar[1]) / movimentos.OLHAR_Y) * 0.45 * r
        # a pupila nova nunca escapa do branco do olho: o centro dela, contado do
        # meio do olho, não passa de r - pr (vale também para pupila já deslocada)
        hx, hy = float(o["px"]) - float(o["x"]), float(o["py"]) - float(o["y"])
        partida = math.hypot(hx, hy)
        # pupila que já nasceu fora do meio (arte desigual) fica onde está: o limite
        # só impede que o olhar a leve mais para fora, sem puxão no primeiro quadro
        limite = max(max(0.0, r - pr) * 0.95, partida)
        cx, cy = hx + dx, hy + dy
        longe = math.hypot(cx, cy)
        if longe > limite and longe > 0:
            cx, cy = cx * limite / longe, cy * limite / longe
        dx, dy = cx - hx, cy - hy
        tampa = float(o.get("tampa", pr * 1.05))
        partes.append(f'<circle cx="{o["px"]:.1f}" cy="{o["py"]:.1f}" '
                      f'r="{tampa:.1f}" fill="{o["branco"]}"/>')
        partes.append(f'<circle cx="{o["px"] + dx:.1f}" cy="{o["py"] + dy:.1f}" '
                      f'r="{pr:.1f}" fill="{o["pupila"]}"/>')
    return "".join(partes)


def _pele(boneco: dict[str, Any]) -> str:
    """Cor da pele do personagem, para fechar o olho sem sujar o traço."""
    return f"rgb{tuple(boneco['roupa']['pele'])}"


def piscar_na_cabeca(cabeca: dict[str, Any], pele: str) -> str:
    """Olho fechado por cima da arte: cobre o branco com a cor da pele (até o
    contorno) e desenha a pálpebra como um arco escuro.

    É o mesmo truque da pupila — a arte é um desenho só, então o olho fechado é
    pintado por cima. Sem olhos achados não desenha nada, e a cabeça fica como
    saiu da vetorização. O painel refaz a mesma conta.
    """
    achados = cabeca.get("olhos")
    if not achados:
        return ""
    partes = []
    for o in achados:
        if o.get("palpebra"):
            partes.append(o["palpebra"])
            continue
        r, x, y = float(o["r"]), float(o["x"]), float(o["y"])
        raio = max(0.0, r - 0.3)                 # para antes do traço do contorno
        larg = max(1.0, 0.30 * r)
        partes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{raio:.1f}" fill="{pele}"/>')
        partes.append(f'<path d="M{x - 0.92 * r:.1f} {y:.1f} Q {x:.1f} {y + 0.5 * r:.1f} '
                      f'{x + 0.92 * r:.1f} {y:.1f}" fill="none" stroke="{o["pupila"]}" '
                      f'stroke-width="{larg:.1f}" stroke-linecap="round"/>')
    return "".join(partes)


def svg(boneco: dict[str, Any], pose: dict[str, dict[str, float]], expressao: str = "neutro",
        boca: str | None = None, objeto: dict[str, Any] | None = None,
        efeito: tuple[str, float] | None = None,
        soltura: tuple[dict, float] | None = None,
        braco_alternativo: dict | None = None, piscando: bool = False) -> str:
    """O quadro do boneco. `objeto` (objetos.carregar) vai na mão direita da tela e gira com o
    braço; `efeito` = (nome, p) de efeitos.py, desenhado por cima, na âncora do efeito."""
    k = boneco["escala"]
    hx, hy = boneco["quadril"]

    def g(osso: str, px: float, py: float, dentro: str) -> str:
        return f'<g transform="{_giro(pose.get(osso, {}), px, py, k)}">{dentro}</g>'

    def peca(d: dict[str, Any]) -> str:
        return f'<g transform="translate({d["x"]},{d["y"]})">{d["svg"]}</g>'

    pernas = ""
    if boneco["pernas"]:
        q = boneco["pernas"].get("quadril")
        if q:
            pts = " ".join(f"{x},{y}" for x, y in q["pontos"])
            pernas += (f'<polygon points="{pts}" fill="{q["cor"]}" stroke="#000" '
                       f'stroke-width="{q.get("contorno", arte.ESPESSURA)}" stroke-linejoin="round"/>')
        for lado in ("e", "d"):
            d = boneco["pernas"]["lados"][lado]
            p = pose.get(f"perna_{lado}", {})
            giro_p = {**p, "r": p.get("r", 0) * PERNA}
            pernas += f'<g transform="{_giro(giro_p, d["junta"][0], d["junta"][1], k)}">{peca(d)}</g>'
    r = boneco["roupa"]
    nx, ny = r["pescoco"]
    tronco = (f'<ellipse cx="{nx}" cy="{ny - 14}" rx="42" ry="34" fill="rgb{tuple(r["pele"])}"/>'   # pescoço
              + peca(r))
    def giro_braco(lado: str, quadro: dict) -> dict:
        sup = quadro.get(f"braco_{lado}_sup", {})
        inf = quadro.get(f"braco_{lado}_inf", {})
        return {**sup, "r": angulo_braco(lado, sup.get("r", 0) + PARTE_DO_ANTEBRACO * inf.get("r", 0))}

    objeto_caindo = ""
    for lado in ("e", "d"):
        d = boneco["bracos"][lado]
        giro = giro_braco(lado, pose)
        na_mao = ""
        if objeto and lado == "d":
            mx, my = boneco["mao_d"]
            s = objeto["tamanho"] * boneco["altura"] / max(objeto["w"], objeto["h"])
            na_mao = (f'<g transform="translate({mx:.1f},{my:.1f}) scale({s:.4f}) '
                      f'translate({-objeto["w"] / 2:.1f},{-objeto["h"] / 2:.1f})">{objeto["svg"]}</g>')
        if na_mao and soltura:
            quadro, progresso = soltura
            px, py = d["junta"]
            pose_solta = giro_braco(lado, quadro)
            ang = math.radians(pose_solta["r"])
            centro_y = py + pose_solta.get("y", 0) * k + (mx - px) * math.sin(ang) + (my - py) * math.cos(ang)
            raio = s * math.hypot(objeto["w"], objeto["h"]) / 2
            queda = max(0.0, boneco["pes"] - centro_y - raio) * progresso ** 2
            objeto_caindo = (f'<g transform="translate(0,{queda:.2f})"><g transform="'
                             f'{_giro(pose_solta, px, py, k)}">{na_mao}</g></g>')
            na_mao = ""
        px, py = d["junta"]
        desenho = peca(d)
        if braco_alternativo is not None and lado == "d" and not objeto:
            desenho = encaixar_braco(d, braco_alternativo)
        tronco += f'<g transform="{_giro(giro, px, py, k)}">{desenho}{na_mao}</g>'
    tronco += objeto_caindo
    c = boneco["cabecas"][cabeca_para(boneco, expressao, boca)]
    px, py = boneco["pescoco"]
    olhar = movimentos.rosto(pose)["olhar"]
    camada_olhos = (piscar_na_cabeca(c, _pele(boneco)) if piscando
                    else olhar_na_cabeca(c, olhar))
    labio = boca_arte.desenhar(c.get("boca"), boca, expressao)
    tronco += g("cabeca", px, py, f'<g transform="translate({c["x"]},{c["y"] - c.get("dy", 0)})">'
                                  f'{c["svg"]}{camada_olhos}{labio}</g>')
    camada_efeito = ""
    if efeito:
        from . import efeitos
        nome_ef, p_ef = efeito
        if nome_ef in efeitos.EFEITOS:
            ax, ay = boneco["ancoras"][efeitos.EFEITOS[nome_ef]["ancora"]]
            camada_efeito = efeitos.desenhar(nome_ef, p_ef, ax, ay, boneco["altura"])
    # deitado (cair): o quadril desce só até o corpo encostar no chão — a cabeça do canal é
    # grande e, com o deslocamento do esqueleto simplificado, o boneco saía pela borda de baixo
    raiz = dict(pose.get("raiz", {}))
    giro_raiz = abs(math.sin(math.radians(raiz.get("r", 0))))
    if giro_raiz > 0.3 and raiz.get("y", 0) > 0:
        chao = boneco["pes"] - hy - 0.30 * boneco["altura"] * giro_raiz
        raiz["y"] = min(raiz["y"], max(0.0, chao) / k)
    corpo = (f'<g transform="{_giro(raiz, hx, hy, k)}">'
             f'{pernas}{g("tronco", hx, hy, tronco)}{camada_efeito}</g>')
    sm = movimentos.sombra(pose, boneco["chao"])
    sombra = (f'<ellipse cx="{sm["cx"]:.1f}" cy="{sm["cy"]:.1f}" rx="{sm["rx"]:.1f}" '
              f'ry="{sm["ry"]:.1f}" fill="#000" opacity="{sm["opacidade"]:.2f}"/>')
    x, y, w, h = boneco["viewbox"]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x:.1f} {y:.1f} {w:.1f} {h:.1f}" '
            f'width="{w:.0f}" height="{h:.0f}">{sombra}{corpo}</svg>')
