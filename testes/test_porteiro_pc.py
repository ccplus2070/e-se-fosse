import time

from app.servicos import pc_noturno


class _FilaFalsa:
    def __init__(self, itens):
        self.itens = itens

    def ativos(self):
        return self.itens


def _com_fila(monkeypatch, itens):
    from app.servicos import producao
    monkeypatch.setattr(producao, "fila", _FilaFalsa(itens))


def test_sem_trabalho_nao_precisa(monkeypatch):
    _com_fila(monkeypatch, [{"titulo": "roteiro", "tipo": "roteiro", "estado": "rodando"}])
    monkeypatch.setitem(pc_noturno._pedido, "em", 0.0)
    d = pc_noturno.demanda()
    assert d["precisa"] is False and d["rodando"] == 0


def test_producao_na_fila_precisa(monkeypatch):
    _com_fila(monkeypatch, [{"titulo": "3 olhos", "tipo": "producao", "estado": "na_fila"}])
    monkeypatch.setitem(pc_noturno._pedido, "em", 0.0)
    d = pc_noturno.demanda()
    assert d["precisa"] is True and d["na_fila"] == 1 and "3 olhos" in d["motivos"][0]


def test_pedido_avulso_vale_por_um_tempo(monkeypatch):
    _com_fila(monkeypatch, [])
    pc_noturno.pedir_pc("desenho avulso")
    assert pc_noturno.demanda()["precisa"] is True
    monkeypatch.setitem(pc_noturno._pedido, "em", time.time() - pc_noturno.PEDIDO_VALE_S - 1)
    for p in pc_noturno._pedidos.values():
        p["em"] = time.time() - pc_noturno.PEDIDO_VALE_S - 1
    assert pc_noturno.demanda()["precisa"] is False


def test_esperar_pc_sem_modo_servidor_nao_espera(monkeypatch):
    monkeypatch.delenv("ESTUDIO_ESPERAR_PC", raising=False)
    assert pc_noturno.esperar_pc("x", limite_s=0) is True


def test_esperar_pc_desiste_no_limite(monkeypatch):
    from app.servicos import comfyui
    monkeypatch.setenv("ESTUDIO_ESPERAR_PC", "1")
    monkeypatch.setattr(comfyui, "no_ar", lambda: False)
    assert pc_noturno.esperar_pc("x", limite_s=0) is False
