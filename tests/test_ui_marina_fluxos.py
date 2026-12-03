"""Testes unitários direcionados aos fluxos e helpers de src/ui_marina.py.

Cobre as evoluções recentes da tela da analista sem depender do servidor Streamlit:
- cascata em etapas (oars -> ctx -> solucao -> horario -> concluido);
- montagem coesa de complementos (PT/EN), remoção de 'Resumindo:' e frase de
  horário adaptada à modalidade (suporte orientado vs. presencial);
- criação de simulação / reset completo de estado e BancoHorarios;
- registro de urgência integrado ao FIFO de horários e marcação de KPI visto.
"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from src import ui_marina
from src.redator import PEND_PRAZO, PEND_PRAZO_EN, PEND_PROVISORIA
from src.textos import I18N

TXT_PT = I18N["PT"]
TXT_EN = I18N["EN"]


def _st_mock(session_state: dict) -> MagicMock:
    m = MagicMock()
    m.session_state = session_state
    return m


def test_fluxo_completo_cascata_etapa_3_um_passo_por_vez(monkeypatch):
    estado = {"resposta": "", "passo_cascata": "oars"}
    ss = {
        "estado_chamados": {"S01": estado},
        "sug_ui_S01_base": (
            "Olá!\nResumindo: entendi que se trata de uma falha.\n"
            f"Vou retornar {PEND_PRAZO}. {PEND_PROVISORIA}"
        ),
        "resp_ui_S01": "",
    }
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))

    # 1. OARS -> ctx (limpa Resumindo:)
    ui_marina._usar_sugestao("sug_ui_S01_base", "resp_ui_S01", "S01")
    assert estado["passo_cascata"] == "ctx"
    assert "Resumindo:" not in ss["resp_ui_S01"]

    # 2. ctx -> solucao
    ui_marina._definir_passo_cascata("S01", "solucao")
    assert estado["passo_cascata"] == "solucao"

    # 3. solucao -> horario (substitui PEND_PROVISORIA; passos vivem no painel do Lucas)
    comp_sol = ui_marina._montar_complemento_solucao("usar o portal alternativo")
    ui_marina._incorporar_trecho_na_resposta("resp_ui_S01", comp_sol, "S01", "solucao", "horario")
    assert estado["passo_cascata"] == "horario"
    assert PEND_PROVISORIA not in ss["resp_ui_S01"]
    assert "Como medida provisória" in ss["resp_ui_S01"]

    # 4. horario (presencial) -> concluido (substitui PEND_PRAZO sem colchetes)
    ui_marina._incorporar_prazo_na_resposta(
        "resp_ui_S01", "14:00 até 14:30", "S01", modalidade="atendimento_presencial", lang="PT"
    )
    assert estado["passo_cascata"] == "concluido"
    assert PEND_PRAZO not in ss["resp_ui_S01"]
    assert "chegada do técnico até você" in ss["resp_ui_S01"]
    assert "14:00 até 14:30" in ss["resp_ui_S01"]


def test_dispensar_etapas_da_cascata_avanca_e_preserva_estado(monkeypatch):
    estado = {"resposta": "", "passo_cascata": "oars"}
    ss = {"estado_chamados": {"S02": estado}}
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))

    ui_marina._dispensar_sugestao("S02")
    assert estado["decidiu_sugestao_oars"] == "dispensar"
    assert estado["passo_cascata"] == "ctx"

    ui_marina._dispensar_etapa_acervo("S02", "solucao", "horario")
    assert estado["etapas_acervo_status"]["solucao"] == "dispensar"
    assert estado["passo_cascata"] == "horario"

    ui_marina._dispensar_etapa_acervo("S02", "prazo", "concluido")
    assert estado["passo_cascata"] == "concluido"


def test_complementos_em_ingles_e_prevencao_de_duplicacao():
    sol_en = ui_marina._montar_complemento_solucao("use the web portal", lang="EN")
    assert sol_en.startswith("As a temporary workaround")
    assert ui_marina._montar_complemento_solucao("   ", lang="EN") == ""

    h_rem = ui_marina._montar_complemento_horario("10:00 to 10:30", "suporte_orientado", lang="EN")
    h_pres = ui_marina._montar_complemento_horario("10:00 to 10:30", "atendimento_presencial", lang="EN")
    assert "estimated resolution window" in h_rem
    assert "technician's estimated arrival window" in h_pres

    base_en = f"Hello! We will reply {PEND_PRAZO_EN}."
    atualizado = ui_marina._aplicar_complemento_na_resposta(base_en, h_rem, tipo="prazo")
    assert PEND_PRAZO_EN not in atualizado
    assert "Hello! The estimated resolution window" in atualizado
    # Aplicar de novo não duplica
    assert ui_marina._aplicar_complemento_na_resposta(atualizado, h_rem, tipo="prazo") == atualizado


def test_criar_simulacao_e_resetar_reinicia_fila_vistos_e_horarios(monkeypatch):
    ss = {
        "chamados_vistos": {"C01", "C02"},
        "modalidades_auditadas": {"C01": "atendimento_presencial"},
        "auditoria_itens_revisados": {"C01"},
        "auditoria_modalidade_ativa": "suporte_orientado",
        "cache_rascunhos": {("C01", "", "regras", ""): ("x", "regras")},
        "visao_marina": "fila",
        "estado_chamados": {"C01": {"camada": "resposta"}},
    }
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))
    chamados_fake = [
        {"id": "S01", "texto": "Sem acesso ao ERP.", "empresa": "Aster Comércio (fictícia)"},
        {"id": "S02", "texto": "Impressora com erro físico.", "empresa": "Boreal Serviços (fictícia)"},
    ]
    monkeypatch.setattr(ui_marina, "gerar_chamados_simulados", lambda quantidade=12, semente=None: chamados_fake)
    reset_db = MagicMock()
    monkeypatch.setattr(ui_marina.repositorio, "resetar_simulacao", reset_db)

    qtd = ui_marina._criar_simulacao_e_resetar("regras", TXT_PT)
    assert qtd == 2
    reset_db.assert_called_once()
    assert ss["chamados_vistos"] == set()
    assert ss["modalidades_auditadas"] == {}
    assert ss["auditoria_itens_revisados"] == set()
    assert ss["auditoria_modalidade_ativa"] is None
    assert ss["cache_rascunhos"] == {}
    assert ss["visao_marina"] is None
    assert len(ss["fila_simulada_dinamica"]) == 2


def test_registrar_urgencia_ui_e_selecionar_indicador_e_modalidade(monkeypatch):
    ss = {
        "urg_ui_S01": "alta",
        "_pendentes_fila_atual": 4,
        "modalidades_auditadas": {"S01": "atendimento_presencial"},
    }
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))
    reg_mock = MagicMock()
    monkeypatch.setattr(ui_marina.repositorio, "registrar_urgencia", reg_mock)

    ui_marina._registrar_urgencia_ui("S01", "Marina")
    reg_mock.assert_called_once_with("S01", "alta", "Marina")

    slot = ui_marina._banco_horarios().obter_slot("S01", "alta", pendentes_totais=4)
    assert slot.posicao_na_cor == 1

    ui_marina._selecionar_indicador("fila", 4)
    assert ss["visao_marina"] == "fila"
    assert ss["kpi_vistos"]["fila"] == 4
    ui_marina._selecionar_indicador("fila", 4)
    assert ss["visao_marina"] is None

    item_fake = SimpleNamespace(id="S01")
    assert ui_marina._modalidade_efetiva(item_fake) == "atendimento_presencial"
    assert ui_marina._rotulo_modalidade("atendimento_presencial", TXT_PT) == TXT_PT["modalidade_presencial"]
    assert ui_marina._rotulo_modalidade("suporte_orientado", TXT_EN) == TXT_EN["modalidade_orientado"]


def test_presencial_remove_perguntas_remotas_e_assinatura_nao_duplica():
    sug = (
        "Olá!\n"
        "Agradeço por ter nos avisado.\n"
        "O equipamento exibe algum sinal luminoso?\n"
        "Vou enviar o técnico no horário previsto."
    )
    orientado = ui_marina._limpar_sugestao_para_resposta(sug, modalidade="suporte_orientado")
    presencial = ui_marina._limpar_sugestao_para_resposta(sug, modalidade="atendimento_presencial")
    assert "sinal luminoso?" in orientado
    assert "sinal luminoso?" not in presencial
    assert "Agradeço por ter nos avisado." in presencial

    assinada_pt = ui_marina._anexar_assinatura_final("Previsão confirmada.", "marina", lang="PT")
    assert "Atenciosamente,\nMarina — Analista de Suporte | Human + Desk" in assinada_pt
    assert ui_marina._anexar_assinatura_final(assinada_pt, "marina", lang="PT") == assinada_pt

    assinada_en = ui_marina._anexar_assinatura_final("Confirmed window.", "marina", lang="EN")
    assert "Best regards,\nMarina — Support Analyst | Human + Desk" in assinada_en


def test_ordenar_fila_por_urgencia_agrupa_vermelho_amarelo_verde():
    itens = [
        SimpleNamespace(id="S04", urg="baixa"),
        SimpleNamespace(id="S12", urg="media"),
        SimpleNamespace(id="S07", urg="alta"),
        SimpleNamespace(id="S02", urg="media"),
        SimpleNamespace(id="S01", urg="alta"),
        SimpleNamespace(id="S10", urg="baixa"),
    ]
    ordenados = ui_marina.ordenar_fila_por_urgencia(itens, lambda i: i.urg)
    assert [i.id for i in ordenados] == ["S01", "S07", "S02", "S12", "S04", "S10"]

