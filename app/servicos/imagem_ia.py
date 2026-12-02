"""Geração de arte pela IA, mantendo o personagem igual em todas as cenas.

Fluxo (é o que garante a consistência):
  1. folha de referência: o personagem de frente, uma vez só;
  2. kit: poses, expressões e bocas geradas A PARTIR da folha, não do zero;
  3. cenários: gerados sem personagem, para reaproveitar entre episódios.

Tudo com fundo branco liso, que o estúdio recorta para PNG transparente.
"""
from __future__ import annotations

import contextvars
import io
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterable

from PIL import Image

from .. import config
from . import comfyui, gastos, marcas

# O render final só aceita checkpoint local de licença comercial. Quem produz
# marca aqui se é rascunho; asyncio.to_thread leva o valor para a thread.
# O padrão é o mais rígido (final), para nada escapar sem querer.
RENDER_FINAL: contextvars.ContextVar[bool] = contextvars.ContextVar("render_final", default=True)

# De onde veio a última imagem desta thread (o Desenhista anota no laudo).
_ultima = threading.local()

TAMANHOS = {"1:1": (1024, 1024), "16:9": (1344, 768), "9:16": (768, 1344)}


def ultima_origem() -> dict[str, Any]:
    return dict(getattr(_ultima, "origem", {}) or {})

MODELO_PADRAO = "gemini-3-pro-image"

# O estilo do canal. Não cita criador real nenhum, de propósito.
# O traço do canal: doodle simples e meio tosco de propósito, mas com linha
# limpa. NÃO é desenho de estúdio: quanto mais caseiro, mais o canal se destaca
# dos concorrentes, que são todos vetoriais polidos.
ESTILO = (
    "Flat digital vector doodle cartoon in a naive hand-drawn look. "
    "Thick black outline of even weight, clean and steady lines without wobble. "
    "Flat solid colors, absolutely no shading, no gradient, no highlight. "
    "Very simple shapes: round head, thin stick-like arms and legs, minimal detail. "
    "Huge round white eyes with small black pupils, goofy exaggerated expression. "
    "Crude charming proportions, slightly awkward on purpose, amateur doodle charm. "
    "Not polished, not professional, not a studio cartoon, not Disney, not Pixar, not anime. "
    "Clean digital artwork: no paper texture, no canvas, no grain, no photograph of a drawing, "
    "no drop shadow, no frame. Original character design. "
    "IMPORTANT: every part of the character is fully filled with its own solid color. "
    "The skin (face, ears, neck, arms, hands, legs, feet) is filled with a warm beige skin tone, "
    "NEVER left white, blank or uncolored. Shoes, hair and clothes are filled too. "
    "The only white parts allowed are the eyeballs and the background."
)
# Objeto (prop) no traço do canal. O ESTILO descreve PERSONAGEM (cabeça redonda, olhos grandes)
# e o FLUX transformava a maçã num personagem-maçã; aqui só o traço, e nada de rosto nem corpo.
# Cenário NÃO pode herdar o ESTILO dos personagens: "round head, stick arms, huge eyes"
# fazia o modelo local desenhar um boneco no meio do fundo (praça do ep 12, 02/12/2026).
# E o FLUX klein ignora negativo: listar "no person, no kid, no face" só sugere gente.
ESTILO_CENARIO = (
    "Flat digital vector doodle cartoon background in a naive hand-drawn look. "
    "Thick black outline of even weight, clean and steady lines without wobble. "
    "Flat solid colors, absolutely no shading, no gradient, no highlight. "
    "Very simple shapes, minimal detail, amateur doodle charm. "
    "Clean digital artwork: no paper texture, no grain, no frame."
)

ESTILO_OBJETO = (
    "Flat digital vector doodle cartoon in a naive hand-drawn look. "
    "Thick black outline of even weight, clean and steady lines without wobble. "
    "Flat solid colors, absolutely no shading, no gradient, no highlight, every part filled with color. "
    "Very simple shapes, minimal detail, slightly awkward on purpose, amateur doodle charm. "
    "Clean digital artwork: no paper texture, no grain, no drop shadow, no frame. "
    "It is an INANIMATE OBJECT: no face, no eyes, no mouth, no arms, no legs, no hands, "
    "not a character, not a mascot, no person, no animal."
)
FUNDO_OBJETO = ("Isolated on a plain pure white background (#FFFFFF), the whole object visible and "
                "centered, no shadow, no text, no letters anywhere in the image.")
FUNDO_LIMPO = (
    "Isolated on a plain pure white background (#FFFFFF), full body, centered, no shadow. "
    "Absolutely no text, no letters, no words, no speech bubbles, no captions anywhere in the image."
)


class ErroImagem(RuntimeError):
    pass


class ErroLicencaImagem(ErroImagem):
    """Checkpoint sem licença comercial no render final. Não tem reserva:
    quem chama deve parar e mostrar a mensagem (ela diz o que instalar)."""


def gasto_total() -> dict[str, Any]:
    """Quanto já foi gasto em imagem paga, no formato que o painel usa.

    Fonte única: gastos.py (em US$, com teto). O contador antigo da v3
    (dados/gasto_imagens.json, por quantidade) é migrado uma vez.
    """
    from datetime import date

    gastos.migrar_contador_antigo()
    hoje = date.today().isoformat()
    imagens = [l for l in gastos.lancamentos() if str(l.get("servico", "")).startswith("gemini")]
    total = sum(int(l.get("quantidade", 1)) for l in imagens)
    hoje_n = sum(int(l.get("quantidade", 1)) for l in imagens
                 if str(l.get("quando", "")).startswith(hoje))
    usd = round(sum(float(l.get("custo_usd", 0)) for l in imagens), 2)
    return {"imagens": total, "hoje": hoje_n, "usd": usd,
            "hoje_usd": gastos.total_do_dia(), "teto_usd": gastos.teto_do_dia(),
            "detalhe": f"{total} imagens · ~US$ {usd:.2f} · {hoje_n} hoje"}


def _cliente():
    chave = config.segredo("gemini")
    if not chave:
        raise ErroImagem("Sem chave do Gemini. Ajustes › Chaves.")
    try:
        from google import genai
    except ImportError as erro:
        raise ErroImagem("Falta a biblioteca: pip install google-genai") from erro
    return genai.Client(api_key=chave)


def _conferir_limite() -> None:
    """Trava o Gemini (pago) quando passa do limite diário de Ajustes.

    Com a trava, a fala usa a pose do kit em vez de um desenho novo: o vídeo
    sai do mesmo jeito, só sem a ação desenhada.
    """
    limite = int(config.carregar()["imagem"].get("limite_diario_gemini") or 0)
    if limite and gasto_total()["hoje"] >= limite:
        raise ErroImagem(f"limite diário de {limite} imagens pagas atingido "
                         f"(mude em Ajustes → Produção)")


def limpar_prompt_arte(texto: str, nomes: Iterable[str] = (), proprio: str = "") -> str:
    """Tira do prompt de imagem os nomes do elenco e as marcas registradas.

    Por quê: nome próprio no prompt faz o modelo "lembrar" de alguém famoso
    com o mesmo nome (ou escrever o nome na imagem), e o traço deixa de ser
    o nosso. Marca no prompt traz logo e arte oficial. O personagem é
    descrito pela aparência, nunca pelo nome.
    """
    saida = marcas.trocar(texto or "", por="a generic")
    for nome in sorted({n for n in nomes if n} | ({proprio} if proprio else set()),
                       key=len, reverse=True):
        troca = "the character" if nome == proprio else "another character"
        saida = re.sub(rf"(?<![\wÀ-ÿ]){re.escape(nome)}(?![\wÀ-ÿ])", troca,
                       saida, flags=re.IGNORECASE)
    return " ".join(saida.split())


def _gerar(partes: list[Any], proporcao: str = "1:1", modelo: str | None = None,
           tentativas: int = 3, episodio_id: int | None = None,
           detalhe: str = "", semente: int | None = None) -> Image.Image:
    """Gera uma imagem: ComfyUI local primeiro (grátis), Gemini só de reserva.

    A reserva paga passa SEMPRE pelo teto diário e pelo registrar_gasto. Erro
    de LICENÇA não cai no Gemini: é instalação errada, e pagar cada imagem
    esconderia o problema.
    """
    cfg = config.carregar()["imagem"]
    falha_local = ""
    if cfg.get("provedor", "comfyui") == "comfyui":
        referencia = next((p for p in partes if isinstance(p, Image.Image)), None)
        texto = " ".join(p for p in partes if isinstance(p, str))
        largura, altura = TAMANHOS.get(proporcao, TAMANHOS["1:1"])
        try:
            img = comfyui.gerar(texto, referencia=referencia, largura=largura, altura=altura,
                                final=RENDER_FINAL.get(), semente=semente)
            _ultima.origem = {"provedor": "comfyui", "custo_usd": 0.0}
            return img.convert("RGBA")
        except comfyui.ErroLicenca as erro:
            raise ErroLicencaImagem(str(erro)) from erro
        except comfyui.ErroComfy as erro:
            falha_local = str(erro)
            if not cfg.get("gemini_reserva", cfg.get("cair_para_gemini", True)):
                raise ErroImagem(f"ComfyUI falhou e a reserva paga (Gemini) está desligada "
                                 f"em Ajustes › Produção: {erro}") from erro
            print(f"    aviso: ComfyUI falhou ({falha_local[:70]}); "
                  f"usando o Gemini (pago) como reserva")
    img = _gerar_gemini(partes, proporcao, modelo, tentativas, episodio_id, detalhe)
    _ultima.origem = {"provedor": "gemini", "custo_usd": gastos.custo_estimado(
        modelo or cfg.get("modelo", MODELO_PADRAO)),
        "aviso": f"ComfyUI falhou, usei o Gemini pago: {falha_local[:120]}" if falha_local else ""}
    return img


def _gerar_gemini(partes: list[Any], proporcao: str = "1:1", modelo: str | None = None,
                  tentativas: int = 3, episodio_id: int | None = None,
                  detalhe: str = "") -> Image.Image:
    """Gera uma imagem paga. Passa SEMPRE pelo teto e pelo registrar_gasto."""
    from google.genai import types

    _conferir_limite()
    cliente = _cliente()
    modelo = modelo or config.carregar()["imagem"].get("modelo", MODELO_PADRAO)
    custo = gastos.custo_estimado(modelo)
    gastos.conferir_teto(custo)
    ultimo = ""
    for n in range(tentativas):
        try:
            r = cliente.models.generate_content(
                model=modelo, contents=partes,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE"],
                    image_config=types.ImageConfig(aspect_ratio=proporcao)))
            if not r.candidates:
                motivo = getattr(r, "prompt_feedback", None)
                ultimo = f"o modelo não respondeu nada ({motivo})"
                time.sleep(3)
                continue
            for p in (r.candidates[0].content.parts or []):
                if p.inline_data:
                    gastos.registrar_gasto("gemini-imagem", modelo, custo,
                                           episodio_id=episodio_id, detalhe=detalhe)
                    return Image.open(io.BytesIO(p.inline_data.data)).convert("RGBA")
            ultimo = "o modelo não devolveu imagem"
        except Exception as erro:
            ultimo = str(erro)[:200]
            if "RESOURCE_EXHAUSTED" in ultimo or "429" in ultimo:
                time.sleep(8 * (n + 1))
            else:
                time.sleep(3)
    raise ErroImagem(f"Falhou depois de {tentativas} tentativas: {ultimo}")


def tirar_fundo(img: Image.Image, tolerancia: int = 28) -> Image.Image:
    """Deixa transparente o branco das bordas, preservando branco de dentro
    (olhos, dentes), com preenchimento a partir das quatro bordas."""
    img = img.convert("RGBA")
    larg, alt = img.size
    pix = img.load()
    visitados = bytearray(larg * alt)
    fila: list[tuple[int, int]] = []

    def claro(x: int, y: int) -> bool:
        r, g, b, _ = pix[x, y]
        return r > 255 - tolerancia and g > 255 - tolerancia and b > 255 - tolerancia

    for x in range(larg):
        for y in (0, alt - 1):
            if claro(x, y):
                fila.append((x, y))
    for y in range(alt):
        for x in (0, larg - 1):
            if claro(x, y):
                fila.append((x, y))

    while fila:
        x, y = fila.pop()
        i = y * larg + x
        if visitados[i]:
            continue
        visitados[i] = 1
        if not claro(x, y):
            continue
        pix[x, y] = (255, 255, 255, 0)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < larg and 0 <= ny < alt and not visitados[ny * larg + nx]:
                fila.append((nx, ny))
    return img


# O estúdio corta o desenho em peças (cabeça, braço + manga, roupa, pernas) para animar no
# traço do canal: o corte acha a axila pelo vão entre o braço e o corpo.
BRACOS_SOLTOS = ("Arms hanging down relaxed at the sides, slightly away from the body, with a small "
                 "clear gap between each arm and the torso; legs slightly apart.")
# Kit de quem vai virar vetor: a cabeça de cada expressão é recortada sobre o MESMO corpo,
# então o corpo fica parado (mão no rosto estraga o recorte). O corpo mexe pelo esqueleto.
KIT_VETOR = {
    "neutro": f"standing still, front view, calm friendly face. {BRACOS_SOLTOS}",
    "falando": f"standing still, front view, talking, mouth open mid-word. {BRACOS_SOLTOS}",
    "feliz": f"standing still, front view, huge happy open smile. {BRACOS_SOLTOS}",
    "panico": f"standing still, front view, panicking face, mouth wide open, sweat drops. {BRACOS_SOLTOS}",
    "surpresa": f"standing still, front view, surprised face, eyes wide, eyebrows up. {BRACOS_SOLTOS}",
    "triste": f"standing still, front view, sad face, mouth curved down, teary eyes. {BRACOS_SOLTOS}",
    "bravo": f"standing still, front view, angry face, frowning hard, gritted teeth. {BRACOS_SOLTOS}",
    "empolgado": f"standing still, front view, super excited face, sparkling eyes, huge grin. {BRACOS_SOLTOS}",
}


def folha_referencia(personagem: dict[str, Any], destino: Path,
                     forcar: bool = False) -> Path:
    """Gera a folha do personagem: é a referência de todas as outras imagens."""
    if destino.exists() and not forcar:
        return destino
    descricao = limpar_prompt_arte(
        personagem.get("prompt_arte") or personagem.get("descricao", ""),
        proprio=str(personagem.get("nome", "")))
    prompt = (f"{ESTILO} Character: {descricao}. "
              f"Standing straight, full body, front view facing the viewer, neutral friendly "
              f"expression. {BRACOS_SOLTOS} {FUNDO_LIMPO}")
    img = _gerar([prompt], detalhe=f"folha {personagem.get('nome', '')}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


MESMO = ("Use the attached image as the exact character reference. Keep the identical face, "
         "hair, proportions, colors, clothing and line style. Do not redesign the character. "
         "Keep the skin filled with the same warm beige skin tone as the reference: "
         "never leave face, hands, arms, legs or shoes white or uncolored. ")

# Os dois pés no chão em todas as poses: personagem no ar dentro da sala
# parecia que estava voando. Pulo só na sequência "pular", quando a cena pede.
NO_CHAO = "Both feet firmly on the ground, standing upright, not jumping, not floating."

POSES = {
    "neutro": f"standing relaxed, front view, calm friendly face. {BRACOS_SOLTOS} {NO_CHAO}",
    "feliz": f"both arms raised in celebration, huge open smile. {NO_CHAO}",
    "panico": f"panicking, hands on the cheeks, mouth wide open, sweat drops. {NO_CHAO}",
    "surpresa": f"surprised, leaning back a little, eyes wide, eyebrows up. {NO_CHAO}",
    "triste": f"sad and slumped, shoulders down, mouth curved down. {NO_CHAO}",
    "bravo": f"angry, frowning hard, fists closed, leaning forward. {NO_CHAO}",
    "empolgado": f"excited, leaning forward, one arm pointing up, big grin. {NO_CHAO}",
    "falando": f"talking and explaining, one hand raised, mouth open mid-word. {NO_CHAO}",
    "lado": "side view, walking to the right, one foot touching the ground.",
}

BOCAS_PROMPT = {
    "A": "mouth closed, lips together",
    "C": "mouth half open in a small oval",
    "D": "mouth wide open in a large oval, as if shouting",
    "F": "mouth rounded into a small circle, as if whistling",
}

# O kit usa o modelo rápido (mais barato); a folha de referência usa o melhor.
MODELO_KIT = "gemini-3.1-flash-image"


def kit_personagem(personagem: dict[str, Any], pasta: Path,
                   poses=("neutro", "feliz", "panico", "surpresa", "falando"),
                   bocas=("A", "C", "D"), forcar: bool = False,
                   textos: dict[str, str] | None = None) -> dict[str, Any]:
    """Gera a folha e as variações, todas a partir da folha. `textos` troca o texto de uma pose."""
    pasta.mkdir(parents=True, exist_ok=True)
    ref = folha_referencia(personagem, pasta / "referencia.png", forcar)
    base = Image.open(ref)
    feitos: list[str] = []
    erros: list[str] = []

    for pose in poses:
        for boca in bocas:
            alvo = pasta / f"{pose}-{boca}.png"
            if alvo.exists() and not forcar:
                continue
            texto_pose = (textos or {}).get(pose) or POSES.get(pose, POSES["neutro"])
            prompt = (f"{MESMO}New pose: {texto_pose}, "
                      f"{BOCAS_PROMPT.get(boca, BOCAS_PROMPT['A'])}. {FUNDO_LIMPO}")
            try:
                img = tirar_fundo(_desenhar([base, prompt], referencia=base))
                img.save(alvo)
                feitos.append(alvo.name)
            except ErroImagem as erro:
                erros.append(f"{pose}-{boca}: {erro}")
    return {"referencia": str(ref), "gerados": feitos, "erros": erros,
            "total": len(poses) * len(bocas)}


# --------------------------------------------------------------------------- #
# Sequências de movimento
# --------------------------------------------------------------------------- #
# Cada sequência é uma ação em 3 quadros. O estúdio toca os quadros em vaivém
# (1-2-3-2), o que dá movimento de verdade em vez de troca seca de imagem.

SEQUENCIAS: dict[str, list[str]] = {
    "erguer-braco": [
        "arms hanging down relaxed at the sides",
        "both arms halfway up, elbows bent, hands at chest height",
        "both arms raised high above the head, hands open",
    ],
    "virar": [
        "front view, facing the viewer",
        "three-quarter view, body turned slightly to the right",
        "full side view, facing right",
    ],
    "andar": [
        "walking: right leg forward, left arm forward, body leaning ahead",
        "mid-step: legs almost together, arms at the sides",
        "walking: left leg forward, right arm forward, body leaning ahead",
    ],
    "pular": [
        "crouching low, knees bent, arms back, about to jump",
        "in mid-air, both legs tucked up, arms raised, big open smile",
        "landing, knees bent, arms out for balance",
    ],
    "levar-susto": [
        "standing normally, calm face",
        "leaning back, eyes going wide, shoulders rising",
        "jumping backwards in shock, arms up, mouth wide open, sweat drops",
    ],
    "apontar": [
        "arms down, looking ahead",
        "one arm starting to rise, finger beginning to point",
        "one arm fully extended, pointing straight ahead with the index finger",
    ],
}


def sequencia_personagem(personagem: dict[str, Any], pasta: Path, nome_seq: str,
                         forcar: bool = False) -> dict[str, Any]:
    """Gera os 3 quadros de uma ação, todos a partir da folha de referência."""
    passos = SEQUENCIAS.get(nome_seq)
    if not passos:
        raise ErroImagem(f"Sequência desconhecida: {nome_seq}")
    pasta.mkdir(parents=True, exist_ok=True)
    ref = folha_referencia(personagem, pasta / "referencia.png")
    base = Image.open(ref)
    feitos, erros = [], []
    for i, passo in enumerate(passos, 1):
        alvo = pasta / f"seq-{nome_seq}-{i}.png"
        if alvo.exists() and not forcar:
            continue
        prompt = (f"{MESMO}The character is in the middle of one action, frame {i} of "
                  f"{len(passos)}: {passo}. Keep the camera, the size and the position "
                  f"of the body identical between frames, change only the limbs and the "
                  f"pose described. {FUNDO_LIMPO}")
        try:
            tirar_fundo(_desenhar([base, prompt], referencia=base)).save(alvo)
            feitos.append(alvo.name)
        except ErroImagem as erro:
            erros.append(f"{nome_seq}-{i}: {erro}")
    return {"sequencia": nome_seq, "gerados": feitos, "erros": erros}


def _desenhar(partes: list[Any], referencia: Image.Image | None = None,
              proporcao: str = "1:1") -> Image.Image:
    """Desenha pelo provedor escolhido (nome antigo, mantido para quem chama).

    O _gerar já faz tudo: ComfyUI primeiro, Gemini só de reserva (se ligada
    em Ajustes), com teto em US$ e limite de imagens por dia.
    """
    partes = list(partes)
    if referencia is not None and not any(isinstance(p, Image.Image) for p in partes):
        partes.insert(0, referencia)
    return _gerar(partes, proporcao=proporcao, modelo=MODELO_KIT)


def momento_da_cena(personagem: dict[str, Any], pasta: Path, chave: str,
                    acao: str, forcar: bool = False, *, nomes: Iterable[str] = (),
                    objetos: Iterable[str] = (),
                    episodio_id: int | None = None) -> Path | None:
    """Desenha o personagem fazendo EXATAMENTE o que a cena diz.

    É isso que faz a imagem bater com a fala: se o roteiro diz "encantei essa
    caneta", o personagem aparece segurando uma caneta, não numa pose genérica.

    objetos: o que pode aparecer, nomeado. Com instrução vaga ("mostre os
    objetos citados") o Gemini inventa adereços; com a lista fechada, não.
    """
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = pasta / f"momento-{chave}.png"
    if alvo.exists() and not forcar:
        return alvo
    ref = pasta / "referencia.png"
    if not ref.exists():
        try:
            ref = folha_referencia(personagem, ref)
        except ErroImagem:
            return None
    acao = limpar_prompt_arte(acao, nomes, proprio=str(personagem.get("nome", "")))
    lista = [limpar_prompt_arte(o, nomes) for o in objetos if str(o).strip()][:6]
    if lista:
        quais = (f"Only these objects may appear, and nothing else: {', '.join(lista)}. "
                 f"No other props.")
    else:
        quais = "No props or objects unless the action names them explicitly. "
    prompt = (
        f"{MESMO}"
        f"Redraw this exact character doing the following, and follow it to the letter: "
        f"{acao}\n"
        f"- If the description gives the character extra body parts or things growing "
        f"from the body, DRAW THEM. Three arms means three arms.\n"
        f"- {quais}\n"
        f"- ONLY this one character. Do not add any other person, child, adult or "
        f"animal to the image.\n"
        f"{NO_CHAO} {FUNDO_LIMPO}")
    base = Image.open(ref)
    try:
        tirar_fundo(_gerar([base, prompt], modelo=MODELO_KIT,
                           episodio_id=episodio_id, detalhe=f"momento {chave}")).save(alvo)
    except ErroImagem:
        return None
    return alvo


CENARIOS = {
    "sala-de-aula": "a classroom with a big green chalkboard full of chalk writing, rows of wooden "
                    "desks, a wall clock, colorful posters, a window showing a blue sky",
    "corredor-escola": "a school hallway with rows of colorful lockers, a notice board full of papers, "
                       "a water fountain, checkered floor",
    "recreio": "a school playground with a basketball hoop, benches, trees, a snack kiosk, kids' "
               "drawings on the wall",
    "rua": "a cheerful neighborhood street with small colorful shops, a bakery sign, trees, "
           "street lamps, a paved road",
    "casa": "a cozy living room with a sofa, a TV, a rug, a bookshelf, a window and a lamp",
    "quarto": "a kid's bedroom with a bed, posters, a desk with a computer, toys on the floor",
    "praca": "a town square with benches, trees, a fountain, an ice cream cart",
}
HORAS = {"dia": "bright sunny daylight, blue sky",
         "tarde": "warm late afternoon light, orange sky",
         "roxo": "stylized purple sky, vivid colors",
         "noite": "night, dark blue sky with stars"}


def _descricao_cenario(tipo: str) -> str:
    """De fábrica ou criado por uma história (biblioteca em cenarios.py)."""
    from . import cenarios
    return cenarios.descricao(tipo)


def cenario(tipo: str, hora: str, destino: Path, proporcao: str = "16:9",
            forcar: bool = False) -> Path:
    """Cenário sem personagem, cheio de detalhes, para reaproveitar."""
    if destino.exists() and not forcar:
        return destino
    prompt = (
        f"{ESTILO_CENARIO} An empty stage set, deserted, before anyone arrives: "
        f"{_descricao_cenario(tipo)}. {HORAS.get(hora, HORAS['dia'])}.\n"
        "COMPOSITION (must follow):\n"
        "- The artwork fills the ENTIRE frame, edge to edge. Full bleed, no border, no frame.\n"
        "- NO white areas, NO blank space: every wall, ceiling, sky and floor is filled with a "
        "flat color. A plain colored wall is fine; a WHITE wall is not.\n"
        "- KEEP IT SIMPLE. This is a quick hand sketch, not an illustration: only 3 to 5 big "
        "simple objects in the whole scene, drawn with a few lines each. Walls stay mostly plain.\n"
        "- NO tiny details, no textures, no patterns, no crowds of little props, no clutter, "
        "no realistic perspective, no fine linework. Big flat shapes only.\n"
        "- Keep the lower middle area empty, so characters can stand there.\n"
        f"BRAZIL: any sign or written word is in BRAZILIAN PORTUGUESE (PADARIA, SORVETE, "
        f"MERCADO, LANCHES, ESCOLA, FLORES), never in English. Few words, prefer drawings.\n"
        "FINAL RULE: only buildings, furniture and plants. The place is deserted.")
    img = _gerar([prompt], proporcao=proporcao)
    for _ in range(2):                       # o modelo ainda pôs alguém? desenha de novo
        if not _tem_gente(img):
            break
        print(f"    aviso: o cenário {tipo}/{hora} saiu com alguém no fundo; desenhando de novo")
        img = _gerar([prompt], proporcao=proporcao)
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(destino, quality=94)
    return destino


def _tem_gente(img: Image.Image) -> bool:
    """Pergunta ao Claude (visão, centavos) se o fundo tem pessoa, personagem ou bicho.
    Sem chave ou sem resposta, não trava o cenário: devolve False."""
    chave = config.segredo("anthropic")
    if not chave:
        return False
    try:
        import base64
        import io

        from anthropic import Anthropic
        miniatura = img.convert("RGB")
        miniatura.thumbnail((512, 512))
        buf = io.BytesIO()
        miniatura.save(buf, "JPEG", quality=80)
        r = Anthropic(api_key=chave, timeout=40).messages.create(
            model="claude-haiku-5-5", max_tokens=5,
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.b64encode(buf.getvalue()).decode()}},
                {"type": "text", "text": "Is there any person, character, face, figure or animal in this "
                                         "background drawing? Answer only SIM or NAO."}]}])
        resposta = "".join(b.text for b in r.content if getattr(b, "text", None)).strip().upper()
        return resposta.startswith("SIM")
    except Exception as erro:
        print(f"    aviso: não consegui conferir o cenário ({str(erro)[:80]})")
        return False


DENSIDADE_MULTIDAO = {"pouca": "a small scattered group of 6 to 8 people",
                      "cheia": "a packed crowd of 15 to 20 people, shoulder to shoulder"}


def desenhar_multidao(cenario: str, hora: str, densidade: str, destino: Path) -> Path:
    """Camada de gente ao fundo (sem o lugar), com fundo transparente.

    É o inverso do cenário: só as pessoas, pequenas, de costas e de lado, no
    traço do canal. O branco das bordas sai (tirar_fundo). ComfyUI primeiro; o
    Gemini de reserva passa pelo teto diário dentro do _gerar."""
    prompt = (
        f"{ESTILO} ONLY PEOPLE, no place, no objects, no floor: "
        f"{DENSIDADE_MULTIDAO.get(densidade, DENSIDADE_MULTIDAO['cheia'])} standing in a "
        f"horizontal band, seen from behind and from the side, as background extras at "
        f"{_descricao_cenario(cenario)}. {HORAS.get(hora, HORAS['dia'])} lighting.\n"
        "- Plain PURE WHITE background, nothing else behind them.\n"
        "- Muted, soft colors; simple faces with no detail; nobody looks at the camera.\n"
        "- Everybody's feet on the same line near the bottom; nobody is cut by the bottom edge.\n"
        "- Ordinary Brazilian people of different ages, sizes and skin tones; plain clothes,"
        " no logos, no text.")
    img = tirar_fundo(_gerar([prompt], proporcao="16:9"))
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino)
    return destino


def testar(gerar_imagem: bool = False) -> dict[str, Any]:
    """Diz se a geração de imagem está liberada.

    Por padrão não gera imagem nenhuma: só confere a chave e lista os modelos,
    que é de graça. Gerar a cada abertura da tela custaria dinheiro à toa.
    """
    try:
        cliente = _cliente()
    except ErroImagem as erro:
        return {"ok": False, "detalhe": str(erro)}

    modelo = config.carregar()["imagem"].get("modelo", MODELO_PADRAO)
    try:
        disponiveis = [m.name.split("/")[-1] for m in cliente.models.list()]
    except Exception as erro:
        return {"ok": False, "detalhe": f"a chave não respondeu: {str(erro)[:120]}"}

    if modelo not in disponiveis:
        de_imagem = [m for m in disponiveis if "image" in m][:3]
        return {"ok": False,
                "detalhe": f"o modelo {modelo} não aparece nesta chave. "
                           f"Disponíveis: {', '.join(de_imagem) or 'nenhum de imagem'}"}

    if not gerar_imagem:
        feitas = len(list(config.PERSONAGENS.glob("*/referencia.png"))) \
            if config.PERSONAGENS.exists() else 0
        return {"ok": True,
                "detalhe": f"chave ok · modelo {modelo} · {feitas} folhas já geradas"}

    try:
        _gerar(["a small red circle, flat cartoon style, white background"], tentativas=1)
        return {"ok": True, "detalhe": f"gerou uma imagem de teste com {modelo}"}
    except ErroImagem as erro:
        detalhe = str(erro)
        if "RESOURCE_EXHAUSTED" in detalhe or "429" in detalhe:
            detalhe = "sem cota: ative a cobrança no projeto da chave (AI Studio)"
        return {"ok": False, "detalhe": detalhe[:200]}
