"""Testes de cobertura para operação técnica com empresa no Rafael e AdaptadorSimulado."""
from __future__ import annotations

from unittest.mock import MagicMock

from src import ui_rafael
from src.adaptador_simulado import AdaptadorSimulado
from src.textos import I18N

TXT_PT = I18N["PT"]


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_adaptador_simulado_cobre_setter_falha_e_injecao_de_erros():
    asr = AdaptadorSimulado(taxa_erro=1.0)
    asr.nome = "simulado_custom"
    assert asr.nome == "simulado_custom"

    # Roda múltiplas entradas com taxa_erro=1.0 para cobrir retorno vazio, swap e reversão
    saidas = [asr.transcrever(f"audio-{i}".encode(), "wav") for i in range(40)]
    assert any(s == "" for s in saidas)
    assert any(len(s) > 5 for s in saidas)
    assert asr._injeta_erro("abc") == "abc"


def test_rafael_operacao_tecnica_exibe_empresa_kpis_e_tabela(monkeypatch):
    st_fake = MagicMock()
    st_fake.expander = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    cols = [MagicMock() for _ in range(4)]
    st_fake.columns = MagicMock(return_value=cols)
    ordens_fake = [
        {
            "chamado_id": "C01",
            "modalidade": "suporte_orientado",
            "urgencia": "alta",
            "janela_prevista": "14:00 até 14:30",
            "status": "pendente",
            "passos_selecionados": [],
            "concluida_por": None,
        },
        {
            "chamado_id": "C05",
            "modalidade": "atendimento_presencial",
            "urgencia": "media",
            "janela_prevista": "15:00 até 15:30",
            "status": "concluida",
            "passos_selecionados": ["Confirmar andar", "Testar cabo"],
            "concluida_por": "lucas",
        },
    ]
    monkeypatch.setattr(ui_rafael, "st", st_fake)
    monkeypatch.setattr(ui_rafael.repositorio, "listar_ordens_tecnicas", lambda: ordens_fake)

    ui_rafael._expander_operacao_tecnica(TXT_PT)

    cols[0].metric.assert_called_once_with(TXT_PT["rafael_tech_kpi_total"], 2)
    cols[1].metric.assert_called_once_with(TXT_PT["rafael_tech_kpi_pending"], 1)
    cols[2].metric.assert_called_once_with(TXT_PT["rafael_tech_kpi_done"], 1)
    cols[3].metric.assert_called_once_with(TXT_PT["rafael_tech_kpi_rate"], "50%")

    linhas = st_fake.table.call_args.args[0]
    assert len(linhas) == 2
    assert linhas[0][TXT_PT["rafael_tech_col_ticket"]] == "C01"
    assert linhas[0][TXT_PT["rafael_tech_col_company"]] == "Aster Comércio (fictícia)"
    assert linhas[1][TXT_PT["rafael_tech_col_ticket"]] == "C05"
    assert linhas[1][TXT_PT["rafael_tech_col_company"]] == "Boreal Serviços (fictícia)"
    assert linhas[1][TXT_PT["rafael_tech_col_steps"]] == 2
    assert linhas[1][TXT_PT["rafael_tech_col_owner"]] == "lucas"
