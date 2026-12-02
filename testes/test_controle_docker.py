import time
from datetime import datetime, timedelta

from app.servicos import pc_noturno


class _Fila:
    def __init__(self, itens):
        self.itens = itens

    def ativos(self):
        return self.itens


def _prep(monkeypatch, itens=(), controle=None):
    from app.servicos import producao
    monkeypatch.setattr(producao, "fila", _Fila(list(itens)))
    cfg = {"pc_docker": controle or {}}
    monkeypatch.setattr(pc_noturno, "_pedidos", {})
    monkeypatch.setattr("app.config.carregar", lambda: cfg)
    monkeypatch.setattr("app.config.salvar", lambda c: cfg.update(c))
    return cfg


def test_desenho_avulso_liga_so_o_comfyui(monkeypatch):
    _prep(monkeypatch)
    pc_noturno.pedir_pc("desenho avulso", ("comfyui",))
    d = pc_noturno.demanda()
    assert d["precisa"] and d["servicos"] == ["comfyui"] and not d["desligar_agora"]


def test_producao_2d_e_25d_pedem_servicos_diferentes(monkeypatch):
    _prep(monkeypatch, [{"titulo": "A", "tipo": "producao", "estado": "rodando", "parametros": {"estilo": "2d"}},
                        {"titulo": "B", "tipo": "desenhista", "estado": "na_fila", "parametros": {}}])
    assert pc_noturno.demanda()["servicos"] == ["comfyui", "ouvido", "voz"]
    _prep(monkeypatch, [{"titulo": "C", "tipo": "producao", "estado": "rodando", "parametros": {"estilo": "2-5d"}}])
    assert "motor25d" in pc_noturno.demanda()["servicos"]


def test_pedido_vence(monkeypatch):
    _prep(monkeypatch)
    pc_noturno.pedir_pc("voz", ("voz",))
    pc_noturno._pedidos["voz"]["em"] = time.time() - pc_noturno.PEDIDO_VALE_S - 1
    assert pc_noturno.demanda()["precisa"] is False


def test_desligado_manda_desligar_e_ignora_pedidos(monkeypatch):
    _prep(monkeypatch, [{"titulo": "A", "tipo": "producao", "estado": "na_fila", "parametros": {}}],
          {"modo": "desligado"})
    pc_noturno.pedir_pc("desenho", ("comfyui",))
    d = pc_noturno.demanda()
    assert d["precisa"] is False and d["servicos"] == [] and d["desligar_agora"] is True


def test_ligado_por_uma_hora_e_depois_volta_ao_automatico(monkeypatch):
    futuro = (datetime.now().astimezone() + timedelta(hours=1)).isoformat()
    _prep(monkeypatch, controle={"modo": "ligado", "ligado_ate": futuro})
    assert pc_noturno.demanda()["servicos"] == sorted(pc_noturno.SERVICOS)
    passado = (datetime.now().astimezone() - timedelta(minutes=1)).isoformat()
    cfg = _prep(monkeypatch, controle={"modo": "ligado", "ligado_ate": passado})
    assert pc_noturno.demanda()["precisa"] is False and cfg["pc_docker"]["modo"] == "automatico"


def test_atelie_nao_liga_o_pc_sem_permissao(monkeypatch):
    from app.servicos import atelie
    _prep(monkeypatch, controle={"atelie_pode_ligar": False})
    monkeypatch.setattr(atelie, "ajustes", lambda: {**atelie.PADRAO, "ocioso_min": 0})
    monkeypatch.setattr(atelie, "ler", lambda: {"feitos_dia": {}, "fila": [], "propostas": [], "historico": []})
    monkeypatch.setattr(pc_noturno, "ativo", lambda: True)
    monkeypatch.setattr(pc_noturno, "online", lambda: False)
    atelie._estado["ultima_ocupacao"] = 0
    assert "não liga o PC" in atelie.motivo_parado()
    monkeypatch.setattr(pc_noturno, "online", lambda: True)
    assert atelie.motivo_parado() == ""
