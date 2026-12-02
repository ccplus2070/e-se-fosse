"""Ateliê do elenco: melhora os personagens sozinho quando o estúdio está ocioso.

O que ele faz (sempre como PROPOSTA; nada entra em uso sem o Julio, a não ser que ele ligue o
"aprovar automático" acima de uma nota):
- ângulos que faltam para o 2,5D (3/4, perfil, 3/4 de costas, costas);
- bocas C e D das expressões que só têm a boca A (o personagem não fala de boca fechada);
- sequências de ação com mais quadros (cair, pular, correr, comemorar, susto);
- refazer o que o fiscal de consistência reprovar (pele, cabelo, roupa e proporção iguais à arte de frente).

Onde roda: o .24 organiza a fila; o desenho sai do ComfyUI do PC (o porteiro liga). Ocioso = nenhuma
produção ou desenho na fila há `ocioso_min` minutos, dentro do horário e do limite do dia.

Arquivos: dados/atelie/estado.json (fila, propostas, contagem do dia), dados/atelie/propostas/*.png,
dados/atelie/backup/ (a arte antiga, guardada quando uma proposta é aprovada).
"""
from __future__ import annotations

import asyncio
import json
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .. import config

PADRAO = {"ligado": True, "ocioso_min": 15, "horario": "00:00-23:59", "limite_dia": 24,
          "auto_aprovar": False, "nota_auto": 8.0, "tentativas": 3}
VISTAS = ("tres-quartos", "perfil", "tres-quartos-costas", "costas")
ROSTOS = ("neutro", "falando", "feliz", "panico", "surpresa", "empolgado", "bravo", "triste")
ACOES = {
    "cair": ["losing balance, arms flailing, leaning back", "falling backwards in the air, legs up",
             "hitting the floor on the back, eyes closed", "sitting on the floor, dizzy, little stars",
             "getting up, one hand on the floor"],
    "pular": ["crouching down ready to jump", "jumping up, arms raised", "at the top of the jump, happy",
              "coming down, knees bent", "landing, arms open"],
    "correr": ["running, left leg forward, arms swinging", "running, both feet off the ground",
               "running, right leg forward, arms swinging", "running fast, leaning forward",
               "stopping, sliding, arms out"],
    "comemorar": ["fists up celebrating", "jumping with joy", "dancing, one arm up", "thumbs up, big smile",
                  "arms wide open, shouting with joy"],
    "susto": ["jumping back scared, hands up", "hair standing up, eyes wide", "shaking with fear",
              "hiding face behind hands", "relieved, hand on chest"],
}
BOCA_TXT = {"C": "mouth half open, talking", "D": "mouth wide open, talking loudly"}
EMOCAO_TXT = {"neutro": "calm neutral face", "falando": "talking, friendly face", "feliz": "happy smiling face",
              "panico": "panicked face, sweating", "surpresa": "surprised face, eyebrows raised",
              "empolgado": "very excited face", "bravo": "angry face, frowning", "triste": "sad face"}

_estado: dict[str, Any] = {"trabalhando": None, "ultima_ocupacao": time.time()}


# --------------------------------------------------------------------------- estado em disco
def pasta() -> Path:
    return config.DADOS / "atelie"


def _arq() -> Path:
    return pasta() / "estado.json"


def ler() -> dict[str, Any]:
    try:
        d = json.loads(_arq().read_text("utf-8"))
    except (OSError, ValueError):
        d = {}
    d.setdefault("fila", [])
    d.setdefault("propostas", [])
    d.setdefault("feitos_dia", {})
    d.setdefault("historico", [])
    return d


def gravar(d: dict[str, Any]) -> None:
    pasta().mkdir(parents=True, exist_ok=True)
    tmp = _arq().with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(_arq())


def ajustes() -> dict[str, Any]:
    return {**PADRAO, **(config.carregar().get("atelie") or {})}


def hoje() -> str:
    return datetime.now().strftime("%Y-%m-%d")


# --------------------------------------------------------------------------- inventário
def _apelido(nome: str) -> str:
    from .produtor import apelido
    return apelido(nome)


def pasta_personagem(nome: str) -> Path:
    return config.PERSONAGENS / _apelido(nome)


def inventario(personagem: dict[str, Any]) -> dict[str, Any]:
    """O que o personagem tem e o que falta (expressões, bocas, ângulos, ações)."""
    p = pasta_personagem(personagem["nome"])
    tem = {f.stem for f in p.glob("*.png")} if p.exists() else set()
    rostos = {r: [b for b in "ACD" if f"{r}-{b}" in tem] for r in ROSTOS if f"{r}-A" in tem}
    faltas = []
    for r, bocas in rostos.items():
        for b in ("C", "D"):
            if b not in bocas:
                faltas.append({"tipo": "boca", "alvo": f"{r}-{b}", "rotulo": f"boca {b} de “{r}”"})
    angulos = [v for v in VISTAS if f"angulo-{v}" in tem]
    for v in VISTAS:
        if v not in angulos:
            faltas.append({"tipo": "angulo", "alvo": v, "rotulo": f"ângulo {v.replace('-', ' ')}"})
    bocas_lado = [f"{v}-{b}" for v in ("tres-quartos", "perfil") for b in ("C", "D") if f"angulo-{v}-{b}" in tem]
    for v in ("tres-quartos", "perfil"):
        if v in angulos:
            for b in ("C", "D"):
                if f"{v}-{b}" not in bocas_lado:
                    faltas.append({"tipo": "boca", "alvo": f"angulo-{v}-{b}",
                                   "rotulo": f"boca {b} de lado ({v.replace('-', ' ')})"})
    acoes = {a: sorted(int(x.rsplit("-", 1)[1]) for x in tem if x.startswith(f"seq-{a}-") and x.rsplit("-", 1)[1].isdigit())
             for a in ACOES}
    for a, quadros in acoes.items():
        if len(quadros) < len(ACOES[a]):
            faltas.append({"tipo": "sequencia", "alvo": a, "rotulo": f"ação “{a}” ({len(quadros)}/{len(ACOES[a])} quadros)"})
    total = len(rostos) * 3 + len(VISTAS) + 4 + sum(len(v) for v in ACOES.values())
    feito = (sum(len(b) for b in rostos.values()) + len(angulos) + len(bocas_lado)
             + sum(min(len(q), len(ACOES[a])) for a, q in acoes.items()))
    return {"nome": personagem["nome"], "id": personagem.get("id"), "tem_frente": "neutro-A" in tem,
            "rostos": rostos, "angulos": angulos, "bocas_lado": bocas_lado, "acoes": acoes, "faltas": faltas,
            "completo": round(feito / max(1, total), 3)}


# --------------------------------------------------------------------------- fiscal de consistência
def _paleta(img: Image.Image) -> np.ndarray:
    """Histograma de cor (só os pixels do personagem), 6x6x6, normalizado."""
    rgba = np.asarray(img.convert("RGBA").resize((256, 256)))
    px = rgba[rgba[..., 3] > 128][:, :3] // 43
    if not len(px):
        return np.zeros(216)
    idx = px[:, 0] * 36 + px[:, 1] * 6 + px[:, 2]
    h = np.bincount(idx, minlength=216).astype(float)
    return h / h.sum()


def nota_consistencia(img: Image.Image, frente: Image.Image) -> dict[str, Any]:
    """0..10: mesmas cores da arte de frente (pele, cabelo, roupa) e proporção parecida."""
    a, b = _paleta(img), _paleta(frente)
    cores = float(np.minimum(a, b).sum())                           # interseção dos histogramas (0..1)
    ca = img.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    cb = frente.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    if not ca or not cb:
        return {"nota": 0.0, "cores": 0.0, "proporcao": 0.0, "motivo": "imagem vazia"}
    ra = (ca[2] - ca[0]) / max(1, ca[3] - ca[1])
    rb = (cb[2] - cb[0]) / max(1, cb[3] - cb[1])
    prop = max(0.0, 1 - abs(ra - rb) / max(rb, 0.2))
    nota = round(min(10.0, (cores * 0.8 + prop * 0.2) * 12.5), 1)  # 0,8 de interseção já é nota 10
    motivo = "" if nota >= 7 else ("cores diferentes da arte de frente" if cores < 0.6 else "proporção diferente")
    return {"nota": nota, "cores": round(cores, 3), "proporcao": round(prop, 3), "motivo": motivo}


# --------------------------------------------------------------------------- fila
def pedir(personagem: str, tipo: str, alvo: str, origem: str = "painel", nota: str = "") -> dict[str, Any]:
    if tipo not in ("angulo", "boca", "sequencia", "refazer"):
        raise ValueError("tipo deve ser angulo, boca, sequencia ou refazer")
    d = ler()
    for i, t in enumerate(d["fila"]):
        if (t["personagem"], t["tipo"], t["alvo"]) == (personagem, tipo, alvo):
            if origem != "automatico":                       # pedido de gente: sobe para a frente
                d["fila"].insert(0, d["fila"].pop(i))
                t.update(origem=origem, nota=(nota or t.get("nota", ""))[:300])
                gravar(d)
            return t
    t = {"id": uuid.uuid4().hex[:10], "personagem": personagem, "tipo": tipo, "alvo": alvo, "origem": origem,
         "nota": nota[:300], "criado_em": datetime.now().astimezone().isoformat(timespec="seconds")}
    # pedido de gente (painel/IA) passa na frente do automático
    if origem == "automatico":
        d["fila"].append(t)
    else:
        d["fila"].insert(0, t)
    gravar(d)
    return t


def planejar(elenco: list[dict[str, Any]], maximo: int = 30) -> int:
    """Põe na fila o que falta no elenco (prioridade: bocas, ângulos, ações)."""
    d = ler()
    ja = {(t["personagem"], t["tipo"], t["alvo"]) for t in d["fila"]}
    ja |= {(p["personagem"], p["tipo"], p["alvo"]) for p in d["propostas"] if p["estado"] == "proposta"}
    ordem = {"boca": 0, "angulo": 1, "sequencia": 2}
    novas = []
    for p in elenco:
        inv = inventario(p)
        if not inv["tem_frente"] or p["nome"].lower() == "narrador":
            continue
        for f in inv["faltas"]:
            if (p["nome"], f["tipo"], f["alvo"]) not in ja:
                novas.append((ordem[f["tipo"]], p["nome"], f))
    novas.sort(key=lambda x: (x[0], x[1]))
    for _, nome, f in novas[:maximo]:
        pedir(nome, f["tipo"], f["alvo"], origem="automatico")
    return len(novas[:maximo])


# --------------------------------------------------------------------------- execução de um item
def _prompt_base(personagem: dict[str, Any]) -> str:
    from . import imagem_ia
    desc = imagem_ia.limpar_prompt_arte(personagem.get("prompt_arte") or personagem.get("descricao", ""),
                                        [personagem["nome"]], proprio=personagem["nome"]) or "a cartoon character"
    return (f"The SAME cartoon character from the reference image: {desc}. Same flat colors, same skin tone, "
            "same hair, same clothes and accessories (glasses, cap), same thick black outlines, same proportions. "
            "Full body, plain pure white background, no shadow, no text, character centered and fully visible. ")


def _gerar_um(personagem: dict[str, Any], tarefa: dict[str, Any], tentativas: int) -> list[dict[str, Any]]:
    """Desenha o item (várias tentativas) e devolve as propostas com a nota do fiscal."""
    from . import angulos as ang, comfyui, imagem_ia
    p = pasta_personagem(personagem["nome"])
    frente = Image.open(p / "neutro-A.png").convert("RGBA")
    ref_arq = p / "referencia.png"
    base = _prompt_base(personagem)
    tipo, alvo = tarefa["tipo"], tarefa["alvo"]
    if tipo == "angulo":
        pedidos = [(f"angulo-{alvo}", base + ang.VISTAS[alvo], Image.open(ref_arq if ref_arq.exists() else p / "neutro-A.png"))]
    elif tipo == "boca":
        rosto, boca = alvo.rsplit("-", 1)
        if rosto.startswith("angulo-"):                              # boca de lado: parte da própria vista
            vista = rosto[len("angulo-"):]
            pedidos = [(alvo, base + ang.VISTAS[vista] + " Same pose and same angle as the reference, eyes and "
                        f"mouth drawn in this angle, {BOCA_TXT[boca]}.", Image.open(p / f"{rosto}.png"))]
        else:
            pedidos = [(alvo, base + f"Same pose and same expression as the reference: {EMOCAO_TXT.get(rosto, rosto)}, "
                        f"but with the {BOCA_TXT[boca]}.", Image.open(p / f"{rosto}-A.png"))]
    elif tipo == "sequencia":
        tem = {int(x.stem.rsplit("-", 1)[1]) for x in p.glob(f"seq-{alvo}-*.png") if x.stem.rsplit("-", 1)[1].isdigit()}
        pedidos = [(f"seq-{alvo}-{i + 1}", base + f"Action pose, frame {i + 1} of {len(ACOES[alvo])}: {txt}.",
                    Image.open(ref_arq if ref_arq.exists() else p / "neutro-A.png"))
                   for i, txt in enumerate(ACOES[alvo]) if (i + 1) not in tem]
    else:                                                            # refazer um arquivo existente
        pedidos = [(alvo, base + (tarefa.get("nota") or "Redraw this pose with the same look."),
                    Image.open(p / f"{alvo}.png"))]
    saida = []
    for destino, prompt, ref in pedidos:
        melhor = None
        for n in range(tentativas):
            img = comfyui.gerar(prompt, referencia=ref.convert("RGB"), largura=1024, altura=1024, final=True,
                                semente=int(time.time()) % 100000 + n * 131)
            img = imagem_ia.tirar_fundo(img.convert("RGB"))
            try:
                img = ang._alinhar(img, frente)
            except ValueError:
                continue
            fiscal = nota_consistencia(img, frente)
            if melhor is None or fiscal["nota"] > melhor[1]["nota"]:
                melhor = (img, fiscal)
            if fiscal["nota"] >= 8.5:
                break
        if melhor is None:
            continue
        pid = uuid.uuid4().hex[:10]
        (pasta() / "propostas").mkdir(parents=True, exist_ok=True)
        arq = pasta() / "propostas" / f"{pid}.png"
        melhor[0].save(arq)
        saida.append({"id": pid, "personagem": personagem["nome"], "tipo": tipo, "alvo": tarefa["alvo"],
                      "destino": f"{destino}.png", "arquivo": arq.name, "estado": "proposta",
                      "nota": melhor[1]["nota"], "fiscal": melhor[1], "tarefa": tarefa["id"],
                      "criado_em": datetime.now().astimezone().isoformat(timespec="seconds")})
    return saida


def trabalhar_um(elenco: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """Tira o próximo item da fila, desenha e grava as propostas. Síncrono (chame numa thread)."""
    d = ler()
    if not d["fila"]:
        return None
    tarefa = d["fila"].pop(0)
    gravar(d)
    pers = elenco.get(tarefa["personagem"])
    if not pers:
        return {"tarefa": tarefa, "erro": "personagem não existe mais"}
    _estado["trabalhando"] = tarefa
    try:
        propostas = _gerar_um(pers, tarefa, int(ajustes()["tentativas"]))
    except Exception as erro:
        d = ler()
        d["historico"].insert(0, {**tarefa, "erro": str(erro)[:200], "em": datetime.now().astimezone().isoformat(timespec="seconds")})
        d["historico"] = d["historico"][:100]
        gravar(d)
        return {"tarefa": tarefa, "erro": str(erro)[:200]}
    finally:
        _estado["trabalhando"] = None
    d = ler()
    d["feitos_dia"][hoje()] = d["feitos_dia"].get(hoje(), 0) + len(propostas)
    d["feitos_dia"] = dict(sorted(d["feitos_dia"].items())[-14:])
    a = ajustes()
    for p in propostas:
        d["propostas"].insert(0, p)
    d["historico"].insert(0, {**tarefa, "propostas": [p["id"] for p in propostas],
                              "em": datetime.now().astimezone().isoformat(timespec="seconds")})
    d["historico"] = d["historico"][:100]
    gravar(d)
    if a["auto_aprovar"]:
        for p in propostas:
            if p["nota"] >= float(a["nota_auto"]):
                decidir(p["id"], "aprovar", "automatico")
    return {"tarefa": tarefa, "propostas": propostas}


# --------------------------------------------------------------------------- decisão
def decidir(pid: str, acao: str, por: str = "painel") -> dict[str, Any]:
    d = ler()
    p = next((x for x in d["propostas"] if x["id"] == pid), None)
    if p is None:
        raise KeyError(pid)
    if p["estado"] != "proposta":
        return p
    if acao == "aprovar":
        alvo = pasta_personagem(p["personagem"]) / p["destino"]
        if alvo.exists():                                            # a arte antiga fica guardada
            bk = pasta() / "backup" / _apelido(p["personagem"])
            bk.mkdir(parents=True, exist_ok=True)
            shutil.copy2(alvo, bk / f"{datetime.now():%Y%m%d-%H%M%S}-{p['destino']}")
        shutil.copy2(pasta() / "propostas" / p["arquivo"], alvo)
        p["estado"] = "aprovada"
    elif acao == "descartar":
        p["estado"] = "descartada"
    elif acao == "refazer":
        p["estado"] = "descartada"
    else:
        raise ValueError("acao deve ser aprovar, descartar ou refazer")
    p["decidido_por"], p["decidido_em"] = por, datetime.now().astimezone().isoformat(timespec="seconds")
    gravar(d)
    if acao == "refazer":                                    # grava a decisão ANTES de pôr de volta na fila
        pedir(p["personagem"], p["tipo"], p["alvo"], origem=por)
    return p


# --------------------------------------------------------------------------- ocioso
def _no_horario(faixa: str) -> bool:
    try:
        a, b = faixa.split("-")
        agora = datetime.now().strftime("%H:%M")
        return a <= agora <= b if a <= b else (agora >= a or agora <= b)
    except ValueError:
        return True


def motivo_parado() -> str:
    """Por que o Ateliê não está trabalhando agora ("" = pode trabalhar)."""
    from .producao import fila
    a = ajustes()
    if not a["ligado"]:
        return "desligado em Ateliê › Ajustes"
    if fila.ativos():
        _estado["ultima_ocupacao"] = time.time()
        return "tem produção ou desenho na fila"
    ocioso = (time.time() - _estado["ultima_ocupacao"]) / 60
    if ocioso < float(a["ocioso_min"]):
        return f"esperando {float(a['ocioso_min']) - ocioso:.0f} min de estúdio parado"
    if not _no_horario(str(a["horario"])):
        return f"fora do horário ({a['horario']})"
    if ler()["feitos_dia"].get(hoje(), 0) >= int(a["limite_dia"]):
        return f"limite do dia atingido ({a['limite_dia']} desenhos)"
    from . import pc_noturno
    c = pc_noturno.controle()
    if c["modo"] == "desligado":
        return "Docker do PC desligado em Ajustes"
    if not c["atelie_pode_ligar"] and pc_noturno.ativo() and not pc_noturno.online():
        return "esperando o PC estar ligado (o Ateliê não liga o PC sozinho: Ajustes › Docker do PC)"
    return ""


def resumo() -> dict[str, Any]:
    d = ler()
    return {"ajustes": ajustes(), "fila": d["fila"][:50], "propostas": [p for p in d["propostas"] if p["estado"] == "proposta"][:60],
            "decididas": [p for p in d["propostas"] if p["estado"] != "proposta"][:30],
            "historico": d["historico"][:30], "feitos_hoje": d["feitos_dia"].get(hoje(), 0),
            "trabalhando": _estado["trabalhando"], "parado": motivo_parado()}


def elenco_do_banco() -> dict[str, dict[str, Any]]:
    from .. import banco
    with banco.conectar() as con:
        return {r["nome"]: dict(r) for r in con.execute("SELECT * FROM personagem").fetchall()}


async def laco(intervalo_s: int = 60) -> None:
    """A cada minuto: com o estúdio ocioso, planeja o que falta e desenha um item (no PC)."""
    while True:
        try:
            if not motivo_parado():
                elenco = await asyncio.to_thread(elenco_do_banco)
                if not ler()["fila"]:
                    planejar(list(elenco.values()))
                if ler()["fila"]:
                    from . import pc_noturno
                    pc_noturno.pedir_pc("ateliê do elenco", ("comfyui",))
                    await asyncio.to_thread(trabalhar_um, elenco)
        except Exception as erro:                                    # o ateliê nunca derruba o estúdio
            print(f"    ateliê: {str(erro)[:160]}")
        await asyncio.sleep(intervalo_s)
