"""Testes unitários da conversa simulada por turnos no Painel do Cliente (src/ui_cliente.py)."""
from __future__ import annotations

from unittest.mock import MagicMock

from src import ui_cliente
from src.textos import I18N

TXT_PT = I18N["PT"]


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_isolamento_chaves_e_carregamento_inicial_por_chamado(monkeypatch):
    assert ui_cliente.chave_turnos_chamado("lucas", "S07") == "cliente_lucas_S07_turnos"
    assert ui_cliente.chave_turnos_chamado("lucas", "S09") == "cliente_lucas_S09_turnos"
    assert ui_cliente.chave_turnos_chamado("lucas", None) == "cliente_lucas_turnos"

    monkeypatch.setattr(
        ui_cliente.repositorio,
        "estado",
        lambda: {"S07": {"resposta_final": "Olá! Recebemos seu chamado.", "resolvido_em": "2026-12-03T10:00:00Z"}},
    )
    monkeypatch.setattr(
        ui_cliente.repositorio,
        "listar_ordens_tecnicas",
        lambda: [{"chamado_id": "S07", "orientacao_tecnica": "Passos validados.", "concluida_em": "2026-12-03T10:30:00Z"}],
    )

    turnos: list[dict] = []
    ui_cliente.carregar_turnos_iniciais("S07", turnos)
    assert [t["quem"] for t in turnos] == ["marina", "lucas"]
    assert turnos[0]["texto"] == "Olá! Recebemos seu chamado."
    assert turnos[1]["texto"] == "Passos validados."

    # Não sobrescreve se a lista já tiver turnos
    ui_cliente.carregar_turnos_iniciais("S07", turnos)
    assert len(turnos) == 2


def test_registrar_turno_tecnico_sem_duplicar_e_confirmacao_com_e_sem_turno_previo(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])

    assert ui_cliente.registrar_turno_tecnico("lucas", "S08", "   ") is None
    t1 = ui_cliente.registrar_turno_tecnico("lucas", "S08", "Reinicie o modem.")
    assert t1 is not None and t1["quem"] == "lucas"
    # Enviar o mesmo texto de novo não duplica o último turno
    t2 = ui_cliente.registrar_turno_tecnico("lucas", "S08", "Reinicie o modem.")
    assert t2 == t1
    chave = ui_cliente.chave_turnos_chamado("lucas", "S08")
    assert len(st_fake.session_state[chave]) == 1

    # Confirmar resolução sem turno prévio do cliente cria turno explícito confirmado
    turnos = st_fake.session_state[chave]
    ui_cliente.confirmar_resolucao_cliente(turnos, TXT_PT["client_panel_confirm_resolucao"])
    assert turnos[-1]["quem"] == "cliente"
    assert turnos[-1]["resolucao_confirmada"] is True

    # Se já existe turno do cliente, marca o último sem duplicar
    turnos2 = [{"quem": "cliente", "texto": "Deu certo!", "quando": "2026-12-03T11:00:00Z", "resolucao_confirmada": False}]
    ui_cliente.confirmar_resolucao_cliente(turnos2, TXT_PT["client_panel_confirm_resolucao"])
    assert len(turnos2) == 1
    assert turnos2[0]["resolucao_confirmada"] is True


def test_callback_envio_mascara_pii_e_limpa_campo_sem_erro(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {
        "cliente_lucas_S07_texto": "Meu CPF é 123.456.789-00 e deu certo!",
        "cliente_lucas_S07_fora_horario": True,
    }
    monkeypatch.setattr(ui_cliente, "st", st_fake)

    ui_cliente._enviar_comunicado_cb(
        "cliente_lucas_S07_texto",
        "cliente_lucas_S07_fora_horario",
        "cliente_lucas_S07_resultado",
        "cliente_lucas_S07_vazio",
        "cliente_lucas_S07_turnos",
        True,
    )
    assert st_fake.session_state["cliente_lucas_S07_texto"] == ""
    assert st_fake.session_state["cliente_lucas_S07_vazio"] is False
    turnos = st_fake.session_state["cliente_lucas_S07_turnos"]
    assert len(turnos) == 1
    assert "123.456.789-00" not in turnos[0]["texto"]
    assert "[CPF]" in turnos[0]["texto"]


def test_render_painel_cliente_com_chamado_id_renderiza_turnos_e_confirmacao(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {
        "cliente_lucas_S07_turnos": [
            {"quem": "marina", "texto": "Recebemos seu chamado.", "quando": "2026-12-03T10:00:00Z", "resolucao_confirmada": False},
            {"quem": "lucas", "texto": "Tente limpar o cache.", "quando": "2026-12-03T10:15:00Z", "resolucao_confirmada": False},
            {"quem": "cliente", "texto": "Funcionou!", "quando": "2026-12-03T10:20:00Z", "resolucao_confirmada": True},
        ],
    }
    st_fake.expander = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.columns = MagicMock(side_effect=lambda spec, **kw: [_Ctx() for _ in range(len(spec))])
    monkeypatch.setattr(ui_cliente, "st", st_fake)

    ui_cliente.render_painel_cliente(TXT_PT, chave_prefixo="lucas", chamado_id="S07", expandido=True)
    textos_md = [str(c.args[0]) for c in st_fake.markdown.call_args_list if c.args]
    assert any("Marina (Triagem)" in t for t in textos_md)
    assert any("Lucas (Suporte Técnico)" in t for t in textos_md)
    assert any("Cliente (mascarado)" in t for t in textos_md)
