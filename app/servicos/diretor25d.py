"""Diretor de câmera do estilo 2,5D: transforma o roteiro cronometrado num pacote para o motor.

Entra o mesmo roteiro do 2D (cenas, falas, emoções, ações, câmera, piada) e a linha do tempo que a
produção já calculou com as vozes reais (produtor.montar_linha). Sai o pacote do motor25d/:
cenários, atores (as artes do elenco, com as bocas A/C/D), posições, rostos, dublagem pelo volume da
voz, ações, tomadas, legendas e título.

A linguagem de câmera (o que faz o vídeo prender):
- abre com um VOO pelo cenário até quem fala primeiro, com o título por cima;
- cada fala tem a câmera em quem fala, alternando o lado (plano e contraplano);
- fala longa ganha um segundo ângulo no meio (a composição muda a cada ~2,2 s);
- pânico, susto e surpresa: a câmera ORBITA em volta do personagem;
- troca de quem fala com emoção forte: CHICOTE (desfoque de movimento); senão, corte seco;
- a batida de reação entre falas vira um close rápido em quem reage;
- a última fala de uma cena "piada" leva o ZOOM DE IMPACTO;
- cena nova abre num plano dos personagens juntos; o pedido de comentário fecha recuando.
O campo "camera" do roteiro (close/medio/aberto) é respeitado como plano preferido da cena.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path
from typing import Any

import numpy as np

from .. import config
from . import ceu, encenacao, melhorias, vida

FPS = 30
EMOCAO_FORTE = {"panico", "surpresa", "bravo"}
RISO = {"feliz", "empolgado"}
CORES_FALA = ["#ffd23f", "#7cf08a", "#7fd3ff", "#ff9de2", "#ffb86b", "#c3a6ff"]
ROSTOS_POSSIVEIS = ["neutro", "falando", "feliz", "panico", "surpresa", "triste", "bravo", "empolgado"]
# posições (x, z) no cenário por número de personagens em cena
LUGARES = {1: [(0.0, 0.5)], 2: [(-0.8, 0.6), (0.85, 0.2)], 3: [(-1.45, 0.4), (0.05, 0.85), (1.45, 0.25)],
           4: [(-1.95, 0.35), (-0.65, 0.85), (0.65, 0.3), (1.95, 0.75)]}
SALA_3D = {"sala-de-aula"}
EXTERNOS = vida.EXTERNOS
# efeito do roteiro -> onomatopeia na tela (+ tremor quando é forte)
ONOMATOPEIA_DO_EFEITO = {"explosao": ("BUM!", 0.06), "choque": ("ZZZT!", 0.03), "fumaca": ("PUF!", 0.0),
                         "tonto": ("PLAFT!", 0.02), "agua": ("SPLASH!", 0.02), "brilho": ("PLIM!", 0.0),
                         "coracao": ("AWN!", 0.0), "suor": ("GLUP!", 0.0)}
MOVIMENTO_ACAO = {"pular": "pulo", "pulo": "pulo", "comemorar": "pulo", "susto": "susto", "assustar": "susto",
                  "tremer": "tremida", "choque": "tremida", "tonto": "tremida", "cair": "susto", "tropecar": "susto",
                  "andar": "andar", "correr": "andar", "entrar": "andar", "sair": "andar"}
EFEITO_ACAO = {"choque": "tremida", "tonto": "tremida", "explosao": "susto", "susto": "susto", "coracao": "pulo"}


def apelido(nome: str) -> str:
    from .produtor import apelido as _a
    return _a(nome)


# --------------------------------------------------------------------------- artes
def _pe_px(arq: Path) -> int:
    try:
        from PIL import Image
        caixa = Image.open(arq).getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
        return 1024 - caixa[3] if caixa else 49
    except Exception:
        return 49


VISTAS_ANGULO = ("tres-quartos", "perfil", "tres-quartos-costas", "costas")


def artes_do_ator(nome: str) -> dict[str, Path]:
    pasta = config.PERSONAGENS / apelido(nome)
    saida = {}
    for rosto in ROSTOS_POSSIVEIS:
        for boca in "ACD":
            arq = pasta / f"{rosto}-{boca}.png"
            if arq.exists():
                saida[f"{rosto}-{boca}"] = arq
    if saida:                                  # kit de ângulos: o motor troca a vista quando a câmera gira
        for vista in VISTAS_ANGULO:
            for suf, chave in (("", f"ang-{vista}"), ("-C", f"ang-{vista}-C"), ("-D", f"ang-{vista}-D")):
                arq = pasta / f"angulo-{vista}{suf}.png"
                if arq.exists():
                    saida[chave] = arq
    return saida


def _escala(registro: dict[str, Any]) -> float:
    try:
        from .elenco_audio import escolher_perfil
        p = escolher_perfil(registro)
    except Exception:
        return 1.0
    if p.especie != "humano":
        return 0.72
    return {"adulto": 1.12, "idoso": 1.08}.get(p.idade, 1.0)


# expressão parecida, para quando a da fala não tem a boca aberta desenhada
PARECIDA = {"empolgado": "feliz", "bravo": "falando", "triste": "neutro", "susto": "panico"}


def rosto_para(emocao: str, falando: bool, tem: set[str]) -> str:
    """O rosto que existe para a emoção. Falando, só vale rosto com boca aberta (C ou D): sem isso o
    personagem falava de boca fechada (a Mel "empolgado" só tinha a boca A)."""
    emocao = (emocao or "neutro").lower()
    abre = lambda r: f"{r}-C" in tem or f"{r}-D" in tem           # noqa: E731
    if falando:
        for r in ([] if emocao in ("neutro", "") else [emocao, PARECIDA.get(emocao, "")]) + ["falando", "neutro"]:
            if r and f"{r}-A" in tem and abre(r):
                return r
        return "falando" if "falando-A" in tem else "neutro"
    for r in (emocao, PARECIDA.get(emocao, "")):
        if r and f"{r}-A" in tem:
            return r
    return "neutro"


# --------------------------------------------------------------------------- boca
def volume_por_quadro(wav: Path) -> np.ndarray:
    """Abertura da boca 0..1 por quadro, a partir do volume da fala."""
    with wave.open(str(wav), "rb") as w:
        sr, canais, largura = w.getframerate(), w.getnchannels(), w.getsampwidth()
        bruto = w.readframes(w.getnframes())
    tipo = {1: np.int8, 2: np.int16, 4: np.int32}.get(largura, np.int16)
    onda = np.frombuffer(bruto, dtype=tipo).astype(np.float32)
    if canais > 1:
        onda = onda.reshape(-1, canais).mean(axis=1)
    onda /= float(np.iinfo(tipo).max)
    passo = max(1, sr // FPS)
    n = int(np.ceil(len(onda) / passo))
    rms = np.array([np.sqrt(np.mean(onda[i * passo:(i + 1) * passo] ** 2)) if i * passo < len(onda) else 0.0
                    for i in range(n)])
    ref = np.percentile(rms[rms > 0.005], 90) if np.any(rms > 0.005) else 1.0
    return np.clip(rms / max(ref, 1e-4) * 0.85, 0, 1)


# --------------------------------------------------------------------------- cenários
def _cor_do_chao(img_path: Path) -> str:
    try:
        from PIL import Image
        im = Image.open(img_path).convert("RGB")
        faixa = im.crop((0, int(im.height * 0.93), im.width, im.height)).resize((1, 1))
        r, g, b = faixa.getpixel((0, 0))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return "#c99a6c"


def _horizonte(img_path: Path) -> float:
    """Onde a parede encontra o chão na pintura (fração do topo): a linha com a maior troca de cor."""
    try:
        from PIL import Image
        im = np.asarray(Image.open(img_path).convert("L").resize((64, 200)), dtype=np.float32)
        linhas = im.mean(axis=1)
        dif = np.abs(np.diff(linhas))
        faixa = dif[int(200 * 0.45):int(200 * 0.8)]
        return round(float((np.argmax(faixa) + int(200 * 0.45)) / 200), 3) if len(faixa) else 0.6
    except Exception:
        return 0.6


def _imagem_cenario(id_: str, hora: str) -> Path | None:
    from . import cenarios
    for h in (hora, "dia", "tarde", "noite", "roxo"):
        for suf in ("h", "v"):
            arq = cenarios.imagem(id_, h, suf)
            if arq.exists():
                return arq
    return None


# --------------------------------------------------------------------------- legendas
def legendas_da_fala(texto: str, ini: float, fim: float, cor: str, destaque: set[str]) -> list[dict]:
    pal = texto.replace("...", "…").split()
    grupos = [" ".join(pal[i:i + 2]) for i in range(0, len(pal), 2)] or [texto]
    pesos = [len(g) + 2 for g in grupos]
    soma = sum(pesos)
    saida, t = [], ini
    for g, p in zip(grupos, pesos):
        d = (fim - ini) * p / soma
        limpo = {w.strip(",.!?…").upper() for w in g.split()}
        saida.append({"ini": round(t, 3), "fim": round(t + d, 3), "texto": g,
                      "cor": "#ff4d6d" if limpo & destaque else cor})
        t += d
    return saida


# --------------------------------------------------------------------------- o pacote
def montar_pacote(roteiro: dict[str, Any], linha: list[dict[str, Any]], personagens: dict[str, dict],
                  audio: Path, formato: tuple[int, int] = (1080, 1920)) -> tuple[dict[str, Any], dict[str, Path]]:
    arquivos: dict[str, Path] = {"mix.wav": audio}
    ligadas = melhorias.ligadas(roteiro)
    total = round(float(linha[-1]["fim"]) + 0.35, 3)
    blocos = [b for b in linha if b.get("tipo") == "cena"]
    if not blocos:
        raise ValueError("A linha do tempo não tem cenas.")

    # ------------------------------------------------ atores (quem aparece em alguma cena)
    def quem_esta(bloco: dict) -> list[str]:
        cena = bloco["cena"]
        nomes = [p.get("nome") for p in cena.get("personagens") or [] if p.get("nome")]
        for f in bloco.get("falas") or []:
            if f.get("personagem") not in nomes:
                nomes.append(f.get("personagem"))
        return [n for n in nomes if n and n != "Narrador" and artes_do_ator(n)][:4]

    atores: dict[str, Any] = {}
    tem_artes: dict[str, set[str]] = {}
    for bloco in blocos:
        for nome in quem_esta(bloco):
            aid = apelido(nome)
            if aid in atores:
                continue
            artes = artes_do_ator(nome)
            mapa = {}
            for chave, arq in artes.items():
                nome_arq = f"{aid}-{chave}.png"
                arquivos[nome_arq] = arq
                mapa[chave] = nome_arq
            atores[aid] = {"nome": nome, "escala": _escala(personagens.get(nome) or {"nome": nome}),
                           "pe_px": _pe_px(artes.get("neutro-A") or next(iter(artes.values()))), "artes": mapa}
            tem_artes[aid] = set(artes)

    # ------------------------------------------------ cenários e cenas
    cenarios: dict[str, Any] = {}
    cenas: list[dict] = []
    for i, bloco in enumerate(blocos):
        cena = bloco["cena"]
        cid = str(cena.get("cenario") or "sala-de-aula")
        hora = str(cena.get("hora") or "dia")
        chave = f"{cid}-{hora}"
        if chave not in cenarios:
            externo = vida.externo(cena)
            if cid in SALA_3D:
                lousa = [str(cena.get("palavra_chave") or roteiro.get("titulo", "E SE FOSSE?")).upper()]
                cenarios[chave] = {"tipo": "sala-de-aula", "lousa": lousa, "ambiente": "interno"}
            else:
                img = _imagem_cenario(cid, hora)
                if img is None:
                    cenarios[chave] = {"tipo": "sala-de-aula", "lousa": [roteiro.get("titulo", "").upper()],
                                       "ambiente": "interno"}
                else:
                    nome_img = f"fundo-{chave}.png"
                    arquivos[nome_img] = img
                    try:
                        from PIL import Image
                        w, h = Image.open(img).size
                    except Exception:
                        w, h = 16, 9
                    cenarios[chave] = {"tipo": "palco", "imagem": nome_img, "proporcao": round(w / h, 4),
                                       "horizonte": _horizonte(img), "chao": _cor_do_chao(img),
                                       "ambiente": "externo" if externo else "interno"}
            if ligadas:
                # vida no fundo: estrelas à noite, fumaça na cozinha (o resto o motor.js já faz)
                cenarios[chave].update(noite=hora == "noite", fumaca="cozinha" in cid)
        presentes = [apelido(n) for n in quem_esta(bloco)]
        lugares = LUGARES.get(len(presentes), LUGARES[4])
        palco = cenarios[chave]["tipo"] == "palco"
        posicoes = {aid: [x, (z - 0.9) if palco else z] for aid, (x, z) in zip(presentes, lugares)}
        ini = 0.0 if i == 0 else float(bloco["inicio"])
        fim = total + 1 if i == len(blocos) - 1 else float(bloco["fim"])
        cenas.append({"id": cena.get("id", i + 1), "ini": round(ini, 3), "fim": round(fim, 3),
                      "cenario": chave, "posicoes": posicoes, "_bloco": bloco, "_presentes": presentes,
                      "_palco": palco})

    # ------------------------------------------------ rostos, boca, ações
    rostos: dict[str, list] = {aid: [] for aid in atores}
    base: dict[str, list] = {aid: [] for aid in atores}
    boca: dict[str, list[float]] = {aid: [0.0] * (int(total * FPS) + 2) for aid in atores}
    acoes: list[dict] = []
    falas_todas: list[dict] = []
    for c in cenas:
        bloco = c["_bloco"]
        for p in bloco["cena"].get("personagens") or []:
            aid = apelido(p.get("nome", ""))
            if aid in atores:
                base[aid].append({"ini": c["ini"], "fim": c["fim"],
                                  "rosto": rosto_para(p.get("emocao", "neutro"), False, tem_artes[aid])})
        for r in bloco.get("reacoes") or []:
            aid = apelido(r.get("personagem", ""))
            if aid in atores:
                rostos[aid].append({"ini": round(r["inicio"], 3), "fim": round(r["fim"] + 0.15, 3),
                                    "rosto": rosto_para(r.get("emocao", "neutro"), False, tem_artes[aid])})
        dur_cena = max(0.1, float(bloco["fim"]) - float(bloco["inicio"]))
        for ac in bloco["cena"].get("acoes") or []:
            aid = apelido(ac.get("personagem", ""))
            tipo = MOVIMENTO_ACAO.get(str(ac.get("movimento", "")).lower())
            if aid in atores and tipo:
                a0 = float(bloco["inicio"]) + float(ac.get("inicio", 0)) * dur_cena
                a1 = float(bloco["inicio"]) + float(ac.get("fim", 0.4)) * dur_cena
                item = {"ator": aid, "tipo": tipo, "ini": round(a0, 3), "fim": round(max(a1, a0 + 0.3), 3)}
                if tipo == "andar":
                    item.update(dx=round(float(ac.get("dx", 0.25)) * 4, 3), dz=round(float(ac.get("dy", 0)) * 2, 3))
                acoes.append(item)
        for f in bloco.get("falas") or []:
            aid = apelido(f.get("personagem", ""))
            falas_todas.append({**f, "_ator": aid if aid in atores else None, "_cena": c})
            if aid not in atores:
                continue
            emo = str(f.get("emocao", "neutro")).lower()
            rostos[aid].append({"ini": round(f["inicio"] - 0.08, 3), "fim": round(f["fim"] + 0.05, 3),
                                "rosto": rosto_para(emo, True, tem_artes[aid])})
            if emo in ("panico", "surpresa"):
                acoes.append({"ator": aid, "tipo": "susto", "ini": round(f["inicio"] - 0.12, 3), "fim": round(f["inicio"] + 0.2, 3)})
            efeito = EFEITO_ACAO.get(str(f.get("efeito") or "").lower())
            if efeito:
                acoes.append({"ator": aid, "tipo": efeito, "ini": round(f["inicio"], 3), "fim": round(min(f["fim"], f["inicio"] + 0.6), 3)})
            arq = f.get("arquivo")
            if arq and Path(arq).exists():
                vol = volume_por_quadro(Path(arq))
                q0 = int(round(f["inicio"] * FPS))
                for k, v in enumerate(vol):
                    if 0 <= q0 + k < len(boca[aid]):
                        boca[aid][q0 + k] = max(boca[aid][q0 + k], round(float(v), 3))
        # quem fecha uma cena de piada com alegria pula
        ultimas = bloco.get("falas") or []
        if bloco["cena"].get("piada") and ultimas:
            fim_f = ultimas[-1]
            for aid in c["_presentes"]:
                if aid != apelido(fim_f.get("personagem", "")) and "feliz-A" in tem_artes.get(aid, set()):
                    rostos[aid].append({"ini": round(fim_f["fim"], 3), "fim": round(c["fim"], 3), "rosto": "feliz"})
    for aid in atores:                                     # o específico vale antes do rosto base da cena
        rostos[aid] = sorted(rostos[aid], key=lambda r: r["ini"]) + base[aid]

    # ------------------------------------------------ efeitos de desenho animado
    efeitos: list[dict] = []
    for c in cenas:
        bloco, cena = c["_bloco"], c["_bloco"]["cena"]
        falas_c = bloco.get("falas") or []
        if cena.get("onomatopeia") and falas_c:           # a onomatopeia estoura na fala da piada (a última)
            alvo = falas_c[-1] if cena.get("piada") else falas_c[len(falas_c) // 2]
            efeitos.append({"tipo": "onomatopeia", "texto": str(cena["onomatopeia"])[:12],
                            "ini": round(alvo["inicio"], 3), "fim": round(alvo["inicio"] + 1.1, 3)})
        for f in falas_c:
            emo = str(f.get("emocao", "")).lower()
            if emo in ("panico", "susto"):
                efeitos.append({"tipo": "tremor", "ini": round(f["inicio"] - 0.1, 3),
                                "fim": round(f["inicio"] + 0.35, 3), "forca": 0.025})
            ef = str(f.get("efeito") or "").lower()
            if ef in ONOMATOPEIA_DO_EFEITO:
                txt, forca = ONOMATOPEIA_DO_EFEITO[ef]
                efeitos.append({"tipo": "onomatopeia", "texto": txt, "ini": round(f["inicio"], 3),
                                "fim": round(f["inicio"] + 0.9, 3), "x": 0.32 if len(efeitos) % 2 else 0.68,
                                "y": 0.3, "cor": "#7fd3ff" if ef in ("agua", "choque") else "#ffd23f"})
                if forca:
                    efeitos.append({"tipo": "tremor", "ini": round(f["inicio"], 3), "fim": round(f["inicio"] + 0.4, 3),
                                    "forca": forca})
        if cena.get("piada") and falas_c and any(str(p.get("emocao", "")).lower() in RISO
                                                 for p in cena.get("personagens") or []):
            efeitos.append({"tipo": "confete", "ini": round(falas_c[-1]["fim"], 3),
                            "fim": round(min(c["fim"], falas_c[-1]["fim"] + 2.5), 3)})

    # ------------------------------------------------ tomadas (a linguagem de câmera)
    tomadas = _tomadas(cenas, falas_todas, total)

    # ------------------------------------------------ legendas e título
    destaque = {w.upper() for w in str(roteiro.get("palavra_chave") or "").split()}
    for c in cenas:
        destaque |= {w.upper() for w in str(c["_bloco"]["cena"].get("palavra_chave") or "").split()}
    cor_de = {aid: CORES_FALA[i % len(CORES_FALA)] for i, aid in enumerate(atores)}
    legendas = []
    for f in falas_todas:
        legendas += legendas_da_fala(str(f.get("texto", "")), float(f["inicio"]), float(f["fim"]),
                                     cor_de.get(f["_ator"], "#ffffff"), destaque)
    q0 = roteiro.get("quadro0") or next((b for b in linha if b.get("tipo") == "quadro0"), {})
    texto0 = str(q0.get("texto") or roteiro.get("titulo") or "").upper()
    palavras = texto0.split()
    meio = max(1, len(palavras) // 2)
    primeira_fala = min((float(f["inicio"]) for f in falas_todas), default=1.5)
    titulo = {"linhas": [" ".join(palavras[:meio]), " ".join(palavras[meio:])] if len(palavras) > 2 else [texto0],
              "ate": round(max(1.2, min(primeira_fala, 3.0)), 3)}

    # ------------------------------------------------ fecho: logo do canal flutuando
    final = None
    logo = config.DADOS / "canal" / "foto-perfil-B.png"
    if logo.exists():
        arquivos["logo-canal.png"] = logo
        novelinha = str(roteiro.get("formato") or "") == "novelinha" or bool(roteiro.get("serie"))
        final = {"logo": "logo-canal.png", "ini": round(max(0.0, total - 2.6), 3), "texto": "TÁ, E SE FOSSE!",
                 "continua": novelinha}

    # ------------------------------------------------ sons sincronizados com a imagem
    sons, arquivos_sons = _sons(tomadas, efeitos, acoes, audio.parent)
    arquivos.update(arquivos_sons)

    pacote = {
        "versao": 1, "formato": {"largura": formato[0], "altura": formato[1], "fps": FPS}, "sons": sons,
        "total": total, "audio": "mix.wav", "cenarios": cenarios, "atores": atores,
        "cenas": [{k: v for k, v in c.items() if not k.startswith("_")} for c in cenas],
        "rostos": rostos, "boca": boca, "acoes": acoes, "tomadas": tomadas,
        "legendas": legendas, "titulo": titulo, "efeitos": efeitos, "final": final,
    }
    if ligadas:
        objs = _objetos(blocos, cenarios, arquivos, audio.parent)
        for o in objs:                                   # a última cena vai até o fim do vídeo
            if o["ate"] >= float(blocos[-1]["fim"]):
                o["ate"] = round(total + 1, 3)
        pacote.update(vida="normal", ceu=_ceu(linha, blocos, total), objetos=objs)
    return pacote, arquivos


def _ceu(linha: list[dict], blocos: list[dict], total: float) -> list[dict]:
    """Um ponto por segundo com a luz do céu: o horário do relógio da tela naquela cena (anda de cena
    em cena, como no 2D). O motor.js interpola entre os pontos e tinge o cenário."""
    pontos = []
    for s in range(int(math.ceil(total)) + 1):
        bloco = next((b for b in blocos if b["inicio"] <= s < b["fim"]), blocos[0] if s < blocos[0]["inicio"]
                     else blocos[-1])
        tom = ceu.tom(ceu.minutos_do_bloco(linha, bloco), bloco["cena"].get("hora"))
        pontos.append({"t": s, "cor": ceu.cor_hex(tom), "forca": tom[3]})
    return pontos


def _objetos(blocos: list[dict], cenarios: dict[str, Any], arquivos: dict[str, Path], pasta: Path) -> list[dict]:
    """Objetos de cena com a ação de entrada. O motor.js põe cada um no chão do cenário (x e y da tela
    viram lado e fundo do palco), então o objeto fica no lugar quando a câmera corta."""
    from .vetor import objetos as biblioteca
    saida = []
    for b in blocos:
        dur = float(b["fim"]) - float(b["inicio"])
        chave = f"{b['cena'].get('cenario') or 'sala-de-aula'}-{b['cena'].get('hora') or 'dia'}"
        for item in encenacao.preparar(b["cena"])[1]:
            nome = f"objeto-{item['objeto']}.png"
            if nome not in arquivos:
                img = biblioteca.imagem(item["objeto"])
                if img is None:
                    continue
                pasta.mkdir(parents=True, exist_ok=True)
                img.save(pasta / nome)
                arquivos[nome] = pasta / nome
            saida.append({"imagem": nome, "acao": item["acao"], "cenario": chave,
                          "palco": (cenarios.get(chave) or {}).get("tipo") == "palco",
                          "ini": round(b["inicio"] + item["inicio"] * dur, 3),
                          "fim": round(b["inicio"] + item["fim"] * dur, 3), "ate": round(float(b["fim"]), 3),
                          **{k: item[k] for k in ("x", "y", "x_final", "y_final", "giro", "giro_final", "altura")}})
    return saida


# Ângulos da fala parada: o corte entre ângulos BEM diferentes dá o ritmo, não a câmera balançando.
# (fator sobre o lado de quem escuta; 0 = de frente, 1 = 3/4, 1,6 = quase perfil)
VARIACAO_ANGULO = [1.0, 0.2, 1.6, 0.6]
PLANOS_ROTACAO = ["medio", "close", "medio", "aberto"]


def _whoosh(destino: Path, dur: float = 0.35) -> Path:
    """Chicote de câmera: ruído filtrado que sobe e desce (sintetizado, licença própria)."""
    if destino.exists():
        return destino
    sr = 44100
    n = int(sr * dur)
    rng = np.random.default_rng(7)
    ruido = rng.standard_normal(n)
    env = np.sin(np.linspace(0, np.pi, n)) ** 1.6
    k = np.linspace(0.02, 0.35, n)                        # filtro passa-baixa que abre: "fuuush"
    saida, y = np.zeros(n), 0.0
    for i in range(n):
        y += k[i] * (ruido[i] - y)
        saida[i] = y
    saida = saida / (np.abs(saida).max() or 1) * env * 0.8
    destino.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(destino), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((saida * 32767).astype("<i2").tobytes())
    return destino


def _sons(tomadas: list[dict], efeitos: list[dict], acoes: list[dict], pasta: Path) -> tuple[list[dict], dict[str, Path]]:
    sons: list[dict] = []
    arquivos: dict[str, Path] = {}
    efeitos_dir = config.TRILHAS / "efeitos"

    def usar(nome: str, arq: Path) -> str | None:
        if not arq.exists():
            return None
        arquivos[nome] = arq
        return nome
    whoosh = usar("som-whoosh.wav", _whoosh(pasta / "whoosh.wav"))
    for tm in tomadas:
        if tm["tipo"] == "chicote" and whoosh:
            sons.append({"arquivo": whoosh, "t": round(tm["ini"], 3), "volume": 0.55})
        if tm["tipo"] == "impacto" and whoosh:
            sons.append({"arquivo": whoosh, "t": round(tm["ini"] + 0.05, 3), "volume": 0.45})
    pancada = usar("som-pancada.wav", efeitos_dir / "pancada.wav")
    plim = usar("som-plim.wav", efeitos_dir / "plim.wav")
    passos = usar("som-passos.wav", efeitos_dir / "passos-rapidos.wav")
    for e in efeitos:
        if e["tipo"] == "onomatopeia" and pancada:
            sons.append({"arquivo": pancada, "t": e["ini"], "volume": 0.5})
        if e["tipo"] == "confete" and plim:
            sons.append({"arquivo": plim, "t": e["ini"], "volume": 0.4})
    for a in acoes:
        if a["tipo"] == "andar" and passos:
            sons.append({"arquivo": passos, "t": a["ini"], "volume": 0.35})
    return sorted(sons, key=lambda s: s["t"])[:60], arquivos


def _tomadas(cenas: list[dict], falas: list[dict], total: float) -> list[dict]:
    tomadas: list[dict] = []
    chicotes = 0
    vez: dict[str, int] = {}                       # quantas tomadas cada um já teve (para variar o ângulo)

    def por(tm: dict) -> None:
        if tomadas and tm["ini"] < tomadas[-1]["fim"]:
            tm["ini"] = tomadas[-1]["fim"]
        if tm["fim"] - tm["ini"] >= 0.12:
            tomadas.append({k: (round(v, 3) if isinstance(v, float) else v) for k, v in tm.items()})

    for ci, c in enumerate(cenas):
        bloco = c["_bloco"]
        cena = bloco["cena"]
        plano_cena = cena.get("camera") if cena.get("camera") in ("close", "medio", "aberto") else "medio"
        minhas = [f for f in falas if f["_cena"] is c]
        com_ator = [f for f in minhas if f["_ator"]]
        primeiro = (com_ator[0]["_ator"] if com_ator else (c["_presentes"] or [None])[0])
        ini_cena = c["ini"]
        primeira_fala = float(minhas[0]["inicio"]) if minhas else c["fim"]
        # abertura da cena: voo no começo do vídeo; plano dos personagens nas cenas seguintes
        if ci == 0:
            por({"ini": 0.0, "fim": max(1.0, primeira_fala - 0.05), "tipo": "voo", "ator": primeiro,
                 "plano": plano_cena, "lado": 0.2})
        elif len(c["_presentes"]) >= 2:
            # cena nova abre nos personagens juntos (onde estamos, quem está) e só então corta em quem fala
            fim_1a = float(minhas[0]["fim"]) if minhas else c["fim"]
            por({"ini": ini_cena, "fim": min(primeira_fala + 0.7, fim_1a), "tipo": "dois", "atores": c["_presentes"][:2]})
        elif primeira_fala - ini_cena > 0.3:
            por({"ini": ini_cena, "fim": primeira_fala - 0.05, "tipo": "fala", "ator": primeiro, "plano": "aberto", "lado": 0.0, "giro": 0.0})
        anterior = None
        for k, f in enumerate(minhas):
            aid = f["_ator"]
            ini, fim = float(f["inicio"]), float(f["fim"])
            prox = minhas[k + 1] if k + 1 < len(minhas) else None
            fim_tomada = (float(prox["inicio"]) - 0.05) if prox else c["fim"] if ci == len(cenas) - 1 else min(c["fim"], fim + 0.6)
            emo = str(f.get("emocao", "neutro")).lower()
            if aid is None:                                   # narrador: geral e reações, cortando a cada ~2 s
                presentes = c["_presentes"] or [primeiro]
                pedacos = max(1, round((fim_tomada - ini) / 2.0))
                passo = (fim_tomada - (ini - 0.05)) / pedacos
                for j in range(pedacos):
                    a0, a1 = ini - 0.05 + j * passo, ini - 0.05 + (j + 1) * passo
                    if j % 2 == 0 or len(presentes) == 0:
                        por({"ini": a0, "fim": a1, "tipo": "dois", "atores": presentes[:2]})
                    else:
                        quem = presentes[(j // 2) % len(presentes)]
                        por({"ini": a0, "fim": a1, "tipo": "fala", "ator": quem, "plano": "close",
                             "lado": 0.45 if j % 4 == 1 else -0.45, "giro": 0.0})
                anterior = None
                continue
            # chicote quando muda quem fala com emoção forte (no máximo um a cada dois)
            if anterior and anterior != aid and tomadas and (emo in EMOCAO_FORTE or emo in RISO) and chicotes % 2 == 0:
                corte = ini - 0.05
                tomadas[-1]["fim"] = round(max(tomadas[-1]["ini"] + 0.15, corte - 0.28), 3)
                por({"ini": corte - 0.28, "fim": corte + 0.04, "tipo": "chicote"})
                chicotes += 1
            elif anterior and anterior != aid:
                chicotes += 1 if chicotes % 2 else 0
            # plano e contraplano de verdade: a câmera fica do lado de quem ESCUTA, olhando para quem fala
            pos = c["posicoes"]
            ouvinte = next((o for o in ([anterior] + c["_presentes"]) if o and o != aid and o in pos), None)
            base = 0.55 if (ouvinte and pos[ouvinte][0] > pos.get(aid, [0])[0]) else -0.55
            n = vez.get(aid, 0)
            vez[aid] = n + 1
            lado = base * VARIACAO_ANGULO[n % len(VARIACAO_ANGULO)]
            plano = plano_cena if n == 0 else PLANOS_ROTACAO[n % len(PLANOS_ROTACAO)]
            ultima_piada = cena.get("piada") and prox is None
            if ultima_piada:
                por({"ini": ini - 0.1, "fim": fim_tomada, "tipo": "impacto", "ator": aid, "lado": lado * 0.4})
            elif emo in EMOCAO_FORTE:
                # a única hora em que a câmera gira de verdade: volta grande em quem entrou em pânico
                # sai do ângulo atual e vai até o PERFIL (~100°): é aí que a lateral do personagem aparece
                sentido = 1 if lado >= 0 else -1
                por({"ini": ini - 0.1, "fim": fim_tomada, "tipo": "orbita", "ator": aid, "plano": "medio",
                     "lado": round(lado * 0.4, 3), "giro": round(sentido * 1.55, 3)})
            elif fim - ini > 2.6:                             # fala longa: corta para um segundo ângulo
                meio = ini + (fim - ini) * 0.5
                por({"ini": ini - 0.1, "fim": meio, "tipo": "fala", "ator": aid, "plano": plano, "lado": lado, "giro": 0.0})
                por({"ini": meio, "fim": fim_tomada, "tipo": "fala", "ator": aid,
                     "plano": "close" if plano != "close" else "aberto", "lado": -lado * 0.5, "giro": 0.0})
                vez[aid] += 1
            else:                                             # fala comum: câmera parada
                reage = (ouvinte and fim - ini > 1.8 and
                         (str(f.get("texto", "")).rstrip().endswith(("!", "?")) or emo in RISO))
                corte = fim - 0.5 if reage else fim_tomada
                por({"ini": ini - 0.1, "fim": corte, "tipo": "fala", "ator": aid, "plano": plano,
                     "lado": lado, "giro": 0.0})
                if reage:                                     # a cara de quem escuta segura a piada
                    por({"ini": corte, "fim": fim_tomada, "tipo": "fala", "ator": ouvinte, "plano": "close",
                         "lado": -base * 0.8, "giro": 0.0})
            anterior = aid
        if not minhas:
            por({"ini": ini_cena, "fim": c["fim"], "tipo": "dois" if len(c["_presentes"]) >= 2 else "fala",
                 "atores": c["_presentes"][:2], "ator": primeiro, "plano": "aberto"})
    # sem buracos: cada tomada vai até a próxima, a última até o fim
    for a, b in zip(tomadas, tomadas[1:]):
        a["fim"] = b["ini"]
    if tomadas:
        tomadas[0]["ini"] = 0.0
        tomadas[-1]["fim"] = round(total + 1, 3)
    return tomadas
