import json
import time

import pytest

from app import config
from app.servicos import gastos, trava


def test_registrar_e_somar_o_dia():
    gastos.registrar_gasto("gemini-imagem", "gemini-3.1-flash-image", 0.04, episodio_id=7)
    gastos.registrar_gasto("gemini-imagem", "gemini-3.1-flash-image", 0.04, episodio_id=7)
    r = gastos.resumo()
    assert r["hoje_usd"] == pytest.approx(0.08)
    assert r["por_episodio"]["7"] == pytest.approx(0.08)


def test_teto_recusa_antes_de_gastar(ajustes):
    ajustes(imagem={"teto_usd_dia": 0.1})
    gastos.registrar_gasto("gemini-imagem", "x", 0.09)
    with pytest.raises(gastos.TetoDeGastoAtingido, match="ComfyUI"):
        gastos.conferir_teto(0.04)


def test_teto_zero_e_sem_limite(ajustes):
    ajustes(imagem={"teto_usd_dia": 0})
    gastos.registrar_gasto("gemini-imagem", "x", 999)
    gastos.conferir_teto(1)


def test_trava_reentrante_e_limpa_no_fim():
    with trava.trabalho_pesado("a"):
        with trava.trabalho_pesado("b"):
            assert trava.quem_esta_usando()["descricao"] == "a"
    assert trava.quem_esta_usando() is None


def _lock(**dados):
    alvo = config.DADOS / ".trabalho-pesado.lock"
    alvo.write_text(json.dumps(dados), "utf-8")
    return alvo


def test_trava_recusa_outro_processo_vivo():
    import os
    # o processo pai do pytest está vivo: simula o produzir.py no terminal
    _lock(pid=os.getppid(), descricao="produzir.py ep01", boot_id="outro",
          maquina=trava._maquina(), desde="2026-12-01 10:00:00")
    with pytest.raises(trava.OcupadoErro, match="produzir.py ep01") as erro:
        with trava.trabalho_pesado("painel"):
            pass
    assert "apague" in str(erro.value)          # outro processo VIVO: aí pode pedir


def test_trava_de_processo_morto_nao_bloqueia():
    alvo = _lock(pid=999999, descricao="produzir.py ep01")
    with trava.trabalho_pesado("painel"):
        assert trava.quem_esta_usando()["descricao"] == "painel"
    assert not alvo.exists()


def test_trava_grava_boot_id_e_dono():
    from app.servicos import eventos
    with trava.trabalho_pesado("painel"):
        dados = json.loads((config.DADOS / ".trabalho-pesado.lock").read_text("utf-8"))
    assert dados["boot_id"] == eventos.BOOT_ID
    assert dados["descricao"] == "painel" and dados["pid"] and dados["desde"]
    assert "inicio_processo" in dados and "maquina" in dados


def test_trava_do_boot_anterior_com_o_mesmo_pid_e_obsoleta(monkeypatch):
    # Docker: o servidor é o processo 1 antes e depois do reinício
    monkeypatch.setattr(trava, "_meu_pid", lambda: 1)
    alvo = _lock(pid=1, descricao="episódio 8 (painel)", desde="2026-12-01 02:28:59",
                 boot_id="bootvelho")
    assert trava.quem_esta_usando() is None
    with trava.trabalho_pesado("episódio 8 (painel)"):
        pass
    assert not alvo.exists()


def test_trava_deste_boot_sem_ninguem_segurando_e_obsoleta():
    from app.servicos import eventos
    _lock(pid=trava._meu_pid(), descricao="sobrou", boot_id=eventos.BOOT_ID)
    assert trava.quem_esta_usando() is None
    with trava.trabalho_pesado("painel"):
        pass


def test_recuperar_libera_trava_de_outro_boot_e_deixa_entrar(monkeypatch):
    from app.servicos import fila as fila_mod
    monkeypatch.setattr(trava, "_meu_pid", lambda: 1)
    alvo = _lock(pid=1, descricao="episódio 8 (painel)", desde="2026-12-01 02:28:59",
                 boot_id="bootvelho")
    fila_mod.Fila().recuperar()
    assert not alvo.exists()
    with trava.trabalho_pesado("episódio 8 (painel)"):
        pass


def test_recuperar_nao_mexe_na_trava_de_outro_processo_vivo():
    import os
    from app.servicos import fila as fila_mod
    alvo = _lock(pid=os.getppid(), descricao="produzir.py", boot_id="outro",
                 maquina=trava._maquina())
    fila_mod.Fila().recuperar()
    assert alvo.exists()


def test_conferir_trava_nao_trata_boot_anterior_como_dono(monkeypatch):
    from app.servicos import trabalhos
    monkeypatch.setattr(trava, "_meu_pid", lambda: 1)
    alvo = _lock(pid=1, descricao="episódio 8 (painel)", boot_id="bootvelho")
    trabalhos.conferir_trava()            # não recusa...
    assert not alvo.exists()              # ...porque a trava era obsoleta, não "nossa"
    with trava.trabalho_pesado("painel"):
        pass


def test_conferir_trava_recusa_outro_processo_vivo():
    import os
    from app.erros import ErroEstudio
    from app.servicos import trabalhos
    _lock(pid=os.getppid(), descricao="produzir.py", boot_id="outro", maquina=trava._maquina())
    with pytest.raises(ErroEstudio) as erro:
        trabalhos.conferir_trava()
    assert erro.value.status == 423


def test_trava_de_outra_maquina_e_respeitada():
    _lock(pid=4321, descricao="render no PC", boot_id="outro", maquina="outra-maquina-xyz")
    with pytest.raises(trava.OcupadoErro, match="outra-maquina-xyz"):
        with trava.trabalho_pesado("painel"):
            pass


def test_cancelar_dentro_de_to_thread_solta_a_trava_quando_a_thread_acaba():
    import asyncio
    import threading
    from app.servicos import fila as fila_mod

    alvo = config.DADOS / ".trabalho-pesado.lock"
    entrou, soltar = threading.Event(), threading.Event()

    def desenhista_falso():
        with trava.trabalho_pesado("Desenhista"):      # reentrante, na thread
            entrou.set()
            soltar.wait(10)

    async def producao_falsa(t):
        with trava.trabalho_pesado("episódio 8 (painel)"):
            await asyncio.to_thread(desenhista_falso)
        return {}

    async def segunda(t):
        with trava.trabalho_pesado("episódio 8 de novo"):
            return {"ok": True}

    async def cenario():
        f = fila_mod.Fila()
        t1 = f.novo("primeiro", etapas=[("tema", "Tema")])
        f.enfileirar(t1, producao_falsa)
        while not entrou.is_set():
            await asyncio.sleep(0.01)
        assert f.cancelar(t1.id)
        await asyncio.sleep(0.1)
        assert t1.estado == "cancelado"
        assert alvo.exists()                  # a thread ainda trabalha: a trava é dela
        t2 = f.novo("segundo", etapas=[("tema", "Tema")])
        f.enfileirar(t2, segunda)
        await asyncio.sleep(0.3)
        assert t2.estado == "na_fila"         # espera a sobra, não falha com "ocupado"
        soltar.set()
        for _ in range(100):
            if t2.estado != "na_fila":
                break
            await asyncio.sleep(0.05)
        return t2

    t2 = asyncio.run(cenario())
    assert t2.estado == "pronto", t2.erro
    assert not alvo.exists()                  # sem esperar 6 h
    assert trava.quem_esta_usando() is None


def test_trabalho_novo_com_sobra_recebe_ocupado_acionavel():
    import asyncio
    import threading
    entrou, soltar = threading.Event(), threading.Event()

    def segura():
        with trava.trabalho_pesado("sobra"):
            entrou.set()
            soltar.wait(10)

    th = threading.Thread(target=segura)
    th.start()
    try:
        entrou.wait(5)
        with pytest.raises(trava.OcupadoErro, match="reinicie o estúdio") as erro:
            with trava.trabalho_pesado("novo"):
                pass
        assert "apague" not in str(erro.value)   # é deste processo: não manda apagar
        with pytest.raises(trava.OcupadoErro):
            asyncio.run(trava.esperar_sobra(prazo_s=0.1, passo_s=0.02))
    finally:
        soltar.set()
        th.join(5)
    assert trava.quem_esta_usando() is None


def test_trava_velha_e_ignorada():
    import os
    alvo = config.DADOS / ".trabalho-pesado.lock"
    alvo.write_text("{}", "utf-8")
    velho = time.time() - trava.VELHA_DEPOIS_DE_S - 10
    os.utime(alvo, (velho, velho))
    with trava.trabalho_pesado("painel"):
        pass


def test_cancelar_durante_ffmpeg_nao_solta_a_trava_antes_da_thread_acabar():
    """Parte em segundo plano SEM trava própria (ffmpeg da montagem): com
    trava.em_thread a thread segura a trava até terminar, e o próximo trabalho
    pesado espera em vez de renderizar junto."""
    import asyncio
    import threading
    from app.servicos import fila as fila_mod

    alvo = config.DADOS / ".trabalho-pesado.lock"
    entrou, soltar = threading.Event(), threading.Event()
    juntos = []

    def ffmpeg_falso():
        entrou.set()
        soltar.wait(10)

    async def producao_falsa(t):
        with trava.trabalho_pesado("episódio 8 (painel)"):
            await trava.em_thread(ffmpeg_falso)
        return {}

    async def segunda(t):
        juntos.append(not soltar.is_set())     # começou com o ffmpeg ainda rodando?
        with trava.trabalho_pesado("episódio 8 de novo"):
            return {"ok": True}

    async def cenario():
        f = fila_mod.Fila()
        t1 = f.novo("primeiro", etapas=[("tema", "Tema")])
        f.enfileirar(t1, producao_falsa)
        while not entrou.is_set():
            await asyncio.sleep(0.01)
        f.comecar(t1, "tema")
        assert f.cancelar(t1.id)
        await asyncio.sleep(0.1)
        assert alvo.exists()                  # o ffmpeg ainda roda: a trava fica
        t2 = f.novo("segundo", etapas=[("tema", "Tema")])
        f.enfileirar(t2, segunda)
        await asyncio.sleep(0.3)
        assert t2.estado == "na_fila"
        soltar.set()
        for _ in range(100):
            if t2.estado == "pronto":
                break
            await asyncio.sleep(0.05)
        return t1, t2

    t1, t2 = asyncio.run(cenario())
    assert t1.estado == "cancelado"
    assert t2.estado == "pronto", t2.erro
    assert juntos == [False]
    assert not alvo.exists()


def test_em_thread_fora_da_trava_e_so_to_thread():
    import asyncio
    alvo = config.DADOS / ".trabalho-pesado.lock"

    def olhar():
        return alvo.exists()

    assert asyncio.run(trava.em_thread(olhar)) is False
    assert not alvo.exists()
