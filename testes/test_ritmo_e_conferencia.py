"""Ritmo de corte, CTA de comentário, loop e conferência automática (aulas Criadores IA)."""
from __future__ import annotations

import wave

import numpy as np
from PIL import Image

from app.servicos import camera, conferencia_video, montagem, produtor


def _falas(*duracoes, inicio=0.25, quem=("Léo", "Mel")):
    t, out = inicio, []
    for i, d in enumerate(duracoes):
        out.append({"personagem": quem[i % len(quem)], "texto": "uma fala qualquer aqui", "inicio": t,
                    "fim": t + d})
        t += d + 0.28
    return out


def test_tomadas_cortam_a_cada_segundo_e_fecham_em_quem_fala():
    falas = _falas(2.4, 2.0, 1.1)
    fim = falas[-1]["fim"] + 0.3
    tms = camera.tomadas_da_cena({"camera": "medio"}, 0.0, fim, falas, False, 2)
    duracoes = [tm.fim - tm.inicio for tm in tms]
    assert min(duracoes) >= camera.TROCA_MIN - 1e-6
    assert max(duracoes) <= 1.5
    assert any(tm.tipo == "fala" and tm.foco in ("Léo", "Mel") for tm in tms)
    # cobre a cena inteira, sem buraco
    assert tms[0].inicio == 0.0 and abs(tms[-1].fim - fim) < 1e-6
    for a, b in zip(tms, tms[1:]):
        assert abs(a.fim - b.inicio) < 1e-6


def test_cena_encenada_alterna_rosto_e_acao():
    falas = _falas(3.0)
    tms = camera.tomadas_da_cena({}, 0.0, 4.0, falas, True, 2)
    assert any(tm.foco == "Léo" for tm in tms)
    assert any(tm.tipo == "aberto" for tm in tms)
    assert len(tms) >= 3


def test_um_personagem_so_tem_close_sem_filtrar():
    tms = camera.tomadas_da_cena({}, 0.0, 3.0, _falas(2.5), False, 1)
    assert any(tm.tipo == "fala" for tm in tms)
    assert all(tm.foco is None for tm in tms)


def test_palavra_do_comentario():
    assert produtor.palavra_do_comentario("Comenta BANANA") == "BANANA"
    assert produtor.palavra_do_comentario("Comenta aqui: pastel") == "PASTEL"
    assert produtor.palavra_do_comentario("") == ""


def test_painel_comentario_desenha_sem_erro():
    f = montagem.RASCUNHO_SHORT
    base = Image.new("RGB", (f.largura, f.altura), (40, 40, 80))
    meio = montagem.painel_comentario(base, f, "MÃE", 1.0)
    assert meio.size == base.size
    assert meio.getpixel((f.largura // 2, int(f.altura * 0.49))) != (40, 40, 80)


def test_clarao_no_estalo():
    cena = {"onomatopeia": "PUF!", "falas": []}
    bloco = {"inicio": 0.0, "fim": 4.0, "falas": []}
    assert produtor._clarao(cena, bloco, 2.02) > 0.5
    assert produtor._clarao(cena, bloco, 1.0) == 0.0


def _linha():
    cena = {"id": 1, "camera": "medio", "personagens": [{"nome": "Léo"}, {"nome": "Mel"}], "falas": []}
    falas = _falas(2.0, 2.0, 2.0, 2.0, inicio=1.15)
    for fa in falas:
        fa["arquivo"] = None
    # o fim do vídeo é o pedido de comentário falado, e não mais um bloco mudo
    inicio_final = falas[-1]["fim"] + 0.3
    fala_cta = {"cena": 0, "personagem": "Narrador", "texto": "Comenta X",
                "arquivo": None, "duracao": 1.6, "emocao": "feliz",
                "movimento": "fala", "final": True,
                "inicio": inicio_final + 0.12, "fim": inicio_final + 1.72}
    return [{"tipo": "quadro0", "inicio": 0.0, "fim": 0.9},
            {"tipo": "cena", "cena": cena, "inicio": 0.9, "fim": inicio_final, "falas": falas, "pausa": 0},
            {"tipo": "final", "inicio": inicio_final, "fim": fala_cta["fim"] + 0.35,
             "cta": "Comenta X", "falas": [fala_cta], "pausa": 0}]


def test_ritmo_da_linha_mede_trocas_e_close():
    r = conferencia_video.ritmo_da_linha(_linha())
    assert r["trocas_por_10s"] >= 8
    assert 0.2 < r["pct_close"] < 0.8
    assert r["maior_sem_troca_s"] <= 1.6


def test_buraco_de_som(tmp_path):
    linha = _linha()
    dur = linha[-1]["fim"] + 0.5
    onda = np.zeros(int(montagem.TAXA * dur))
    for fa in linha[1]["falas"]:
        a, b = int(fa["inicio"] * montagem.TAXA), int(fa["fim"] * montagem.TAXA)
        onda[a:b] = 0.3 * np.sin(np.arange(b - a) / 8)
    caminho = tmp_path / "mix.wav"
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(montagem.TAXA)
        w.writeframes((onda * 32767).astype(np.int16).tobytes())
    a = conferencia_video.medir_audio(caminho, linha)
    assert a["buracos"], "silêncio total entre falas tem de aparecer como buraco"

def test_historico_do_roteirista_inclui_desfecho_e_exclui_o_proprio_episodio():
    from app import banco
    from app.servicos import episodios, producao

    banco.iniciar()
    anterior, _ = episodios.criar("Campainha")
    atual, _ = episodios.criar("Relógio")
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET roteiro=? WHERE id=?",
                    ('{"cenas":[{"descricao":"Mel responde por Léo."}]}', anterior["id"]))
    historico = producao._anteriores(atual["id"])
    assert any("Mel responde por Léo." in item for item in historico)
    assert all("Relógio" not in item for item in historico)
