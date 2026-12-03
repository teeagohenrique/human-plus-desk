"""Testes do atendimento sequencial 1-por-vez, Camada A/B e Linha Aberta no painel do Lucas."""
from __future__ import annotations

from unittest.mock import MagicMock

from src import ui_cliente, ui_tecnico
from src.textos import I18N

TXT_PT = I18N["PT"]


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_atendimento_sequencial_respeita_urgencia_marina_e_avanca_na_fila():
    ordens = [
        {"chamado_id": "S04", "modalidade": "suporte_orientado", "urgencia": "baixa", "status": "pendente"},
        {"chamado_id": "S02", "modalidade": "suporte_orientado", "urgencia": "media", "status": "pendente"},
        {"chamado_id": "S01", "modalidade": "suporte_orientado", "urgencia": "alta", "status": "pendente"},
        {"chamado_id": "S09", "modalidade": "suporte_orientado", "urgencia": "alta", "status": "concluida"},
    ]
    ativa, pendentes, concluidas = ui_tecnico.obter_ordem_ativa_sequencial(ordens, None)
    assert ativa is not None and ativa["chamado_id"] == "S01"
    assert [p["chamado_id"] for p in pendentes] == ["S01", "S02", "S04"]
    assert [c["chamado_id"] for c in concluidas] == ["S09"]

    # Avançar para o próximo chamado na sequência
    assert ui_tecnico.avancar_proxima_ordem_sequencial(pendentes, "S01") == "S02"
    assert ui_tecnico.avancar_proxima_ordem_sequencial(pendentes, "S02") == "S04"
    assert ui_tecnico.avancar_proxima_ordem_sequencial(pendentes, "S04") == "S01"

    # Quando o chamado ativo anterior já foi concluído (S09), escolhe o primeiro pendente (S01)
    ativa2, _, _ = ui_tecnico.obter_ordem_ativa_sequencial(ordens, "S09")
    assert ativa2 is not None and ativa2["chamado_id"] == "S01"


def test_linha_aberta_incrementa_ao_cliente_enviar_isola_chamados_e_zera_ao_marcar_lida(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {
        "cliente_lucas_S07_texto": "Tentei reiniciar e funcionou!",
        "cliente_lucas_S07_fora_horario": False,
    }
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_tecnico, "st", st_fake)

    ui_cliente._enviar_comunicado_cb(
        "cliente_lucas_S07_texto",
        "cliente_lucas_S07_fora_horario",
        "cliente_lucas_S07_resultado",
        "cliente_lucas_S07_vazio",
        ui_cliente.chave_turnos_chamado("lucas", "S07"),
        True,
        chamado_id="S07",
    )
    assert st_fake.session_state[ui_cliente.chave_nao_lidas_chamado("S07")] == 1
    assert ui_cliente.chave_nao_lidas_chamado("S09") not in st_fake.session_state

    # Render da Linha Aberta exibe o banner pulsante e marca como lida ao clicar
    st_fake.button.return_value = True
    ui_tecnico._render_linha_aberta_cliente("S07", TXT_PT)
    md_html = " ".join(str(c.args[0]) for c in st_fake.markdown.call_args_list if c.args)
    assert TXT_PT["tech_linha_aberta"] in md_html
    assert "hpdLinhaPulse" in md_html
    assert st_fake.session_state[ui_cliente.chave_nao_lidas_chamado("S07")] == 0


def test_render_sequencial_exibe_apenas_um_chamado_e_recolhe_concluidos(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    st_fake.columns = MagicMock(side_effect=lambda spec, **kw: [_Ctx() for _ in range(spec if isinstance(spec, int) else len(spec))])
    st_fake.container = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.expander = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.checkbox = MagicMock(return_value=False)
    st_fake.button = MagicMock(return_value=False)
    st_fake.text_area = MagicMock(return_value="")
    monkeypatch.setattr(ui_tecnico, "st", st_fake)

    ordens = [
        {"chamado_id": "S04", "modalidade": "suporte_orientado", "urgencia": "baixa", "status": "pendente", "texto_mascarado": "B", "passos_sugeridos": ["Passo 1"]},
        {"chamado_id": "S01", "modalidade": "suporte_orientado", "urgencia": "alta", "status": "pendente", "texto_mascarado": "A", "passos_sugeridos": ["Passo A"]},
        {"chamado_id": "S09", "modalidade": "suporte_orientado", "urgencia": "alta", "status": "concluida", "texto_mascarado": "C", "orientacao_tecnica": "Feito."},
    ]
    cid_ativo = ui_tecnico._render_atendimento_sequencial_orientado(ordens, TXT_PT, agente="lucas")
    assert cid_ativo == "S01"
    assert st_fake.session_state["tecnico_atendimento_ativo_id"] == "S01"
    assert st_fake.session_state["ordem_ativa_cliente_lucas"] == "S01"
    # S04 (baixa) não foi renderizado enquanto S01 (alta) está ativo
    chaves_containers = [str(c.kwargs.get("key") or "") for c in st_fake.container.call_args_list]
    assert "ordem_tec_S01" in chaves_containers
    assert "ordem_tec_S04" not in chaves_containers
