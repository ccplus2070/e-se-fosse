"""O painel diz POR QUE a produção não começou (03/12/2026: o porteiro tinha parado e ninguém sabia)."""
import time

from app.servicos import pc_noturno


def _cenario(monkeypatch, *, visto, modo="automatico", ligou_ha=600):
    monkeypatch.setenv("ESTUDIO_ESPERAR_PC", "1")
    monkeypatch.setitem(pc_noturno._estado, "online", False)
    monkeypatch.setitem(pc_noturno._porteiro, "visto", visto)
    monkeypatch.setattr(pc_noturno, "_INICIO", time.time() - ligou_ha)
    monkeypatch.setattr(pc_noturno, "controle", lambda: {**pc_noturno.CONTROLE_PADRAO, "modo": modo})


def test_porteiro_vivo_diz_que_esta_ligando(monkeypatch):
    _cenario(monkeypatch, visto=time.time() - 30)
    e = pc_noturno.estado()
    assert e["porteiro"]["vivo"] is True
    assert "ligando o Docker" in e["motivo_espera"]


def test_porteiro_sumido_diz_o_que_fazer(monkeypatch):
    _cenario(monkeypatch, visto=time.time() - 3600)
    e = pc_noturno.estado()
    assert e["porteiro"]["vivo"] is False
    assert "não responde" in e["motivo_espera"] and "porteiro" in e["motivo_espera"]


def test_porteiro_nunca_visto_logo_depois_de_ligar_o_servidor_e_so_conferindo(monkeypatch):
    _cenario(monkeypatch, visto=None, ligou_ha=30)
    assert "conferindo" in pc_noturno.estado()["motivo_espera"]


def test_docker_desligado_em_ajustes(monkeypatch):
    _cenario(monkeypatch, visto=time.time() - 30, modo="desligado")
    assert "Ajustes" in pc_noturno.estado()["motivo_espera"]


def test_pc_online_nao_tem_espera(monkeypatch):
    _cenario(monkeypatch, visto=time.time() - 30)
    monkeypatch.setitem(pc_noturno._estado, "online", True)
    assert pc_noturno.estado()["motivo_espera"] == ""


def test_so_a_chamada_do_porteiro_marca_contato(monkeypatch):
    from app import agente_api
    monkeypatch.setitem(pc_noturno._porteiro, "visto", None)
    pc_noturno.demanda()                       # o painel também lê a demanda: não conta
    assert pc_noturno._porteiro["visto"] is None
    agente_api.pc_demanda()
    assert pc_noturno._porteiro["visto"] is not None


def test_tarefa_do_porteiro_se_religa_e_nao_duplica():
    texto = open("porteiro-docker.ps1", encoding="utf-8-sig").read()
    assert "RepetitionInterval" in texto and "IgnoreNew" in texto
    assert "Mutex" in texto
