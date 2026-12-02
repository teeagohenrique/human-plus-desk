"""Tela do Rafael (src/ui_rafael.py) com AppTest.

Cobre os dois estados da tela (sem decisoes e com decisoes) e a regressao do
commit 8b04f59: campos extras em `detalhes` nao podem quebrar a auditoria.
"""
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.percepcao import LEITURAS
from src.textos import I18N

TXT = I18N["PT"]
SCRIPT = """
from src.ui_rafael import tela_rafael
from src.textos import I18N
tela_rafael('regras', False, I18N['PT'], pode_ver_finops=True, pode_calibrar=True)
"""


@contextmanager
def _tela(eventos, itens, eventos_db=None, estado_db=None, script=SCRIPT):
    with ExitStack() as pilha:
        pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos))
        pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value=estado_db or {}))
        pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=eventos_db or []))
        pilha.enter_context(
            patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
        )
        pilha.enter_context(patch(
            "src.ui_rafael.carregar_config",
            return_value={"ativas": list(LEITURAS), "aprovacoes": []},
        ))
        yield AppTest.from_string(script)


def test_rafael_sem_decisoes_mostra_info_e_nao_quebra(itens_regras):
    with _tela([], itens_regras) as at:
        at.run(timeout=10)

        assert not at.exception
        assert TXT["title_rafael"] in [titulo.value for titulo in at.title]
        assert TXT["no_decisions"] in [aviso.value for aviso in at.info]
        assert not at.metric


def test_rafael_com_decisoes_mostra_kpis_e_abas(eventos_regras, itens_regras):
    with _tela(eventos_regras, itens_regras) as at:
        at.run(timeout=10)

        assert not at.exception
        assert [metrica.label for metrica in at.metric[:4]] == [
            TXT["kpi_total"], TXT["kpi_adapted"], TXT["kpi_own"], TXT["kpi_recurrent"],
        ]
        assert [aba.label for aba in at.tabs] == [
            TXT["tab_overview"], TXT["tab_readings"], TXT["tab_urgency"],
        ]


def test_rafael_finops_explica_que_contagens_sao_agregadas(eventos_regras, itens_regras):
    with _tela(eventos_regras, itens_regras) as at:
        at.run(timeout=10)

        assert not at.exception
        assert TXT["finops_origem_notice"] in [legenda.value for legenda in at.caption]


def test_rafael_nao_conta_decisao_substituida_por_reabertura_do_banco(eventos_regras, itens_regras):
    reabertura = {
        "chamado_id": itens_regras[0].id,
        "acao": "reabriu",
        "agente": "Rafael",
        "criado_em": "2099-01-01T00:00:00+00:00",
        "detalhes": {"status_anterior": "concluido"},
    }
    with _tela(eventos_regras, itens_regras, eventos_db=[reabertura]) as at:
        at.run(timeout=10)
        at.toggle[0].set_value(False)  # modo real: sem depender de data/painel_log.jsonl existir
        at.run(timeout=10)

        assert not at.exception
        assert at.metric[0].value == "1"  # eram 2 decisões; a anterior à reabertura não conta


def test_rafael_auditoria_exibe_evento_com_agente_e_data(eventos_regras, itens_regras):
    chamado_id = itens_regras[0].id
    evento_db = {
        "chamado_id": chamado_id,
        "acao": "decisao",
        "agente": "Marina",
        "criado_em": "2026-11-23T10:00:00+00:00",
        "detalhes": {"resposta_anterior": "x", "origem_triagem": "regras"},
    }
    estado_db = {
        chamado_id: {
            "status": "concluido",
            "resolvido_por": "Marina",
            "resolvido_em": "2026-11-23T10:05:00+00:00",
        }
    }
    with _tela(eventos_regras, itens_regras, eventos_db=[evento_db], estado_db=estado_db) as at:
        at.run(timeout=10)

        assert not at.exception
        textos = [bloco.value for bloco in at.markdown]
        assert any(chamado_id in texto for texto in textos)
        assert any("Marina" in texto for texto in textos)


def test_rafael_exibe_kpis_finops_quando_ha_consumo_na_sessao(eventos_regras, itens_regras):
    script_finops = """
from src.finops import ResumoFinOps
from src.textos import I18N
from src.ui_rafael import tela_rafael

resumo = ResumoFinOps(
    chamadas=2,
    tokens_entrada=590,
    tokens_saida=165,
    custo_usd=0.00004375,
    hits_cache=1,
    fallbacks=0,
)
tela_rafael('bedrock', False, I18N['PT'], finops=resumo, pode_ver_finops=True)
"""
    with ExitStack() as pilha:
        pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos_regras))
        pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens_regras))
        pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
        pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
        pilha.enter_context(
            patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
        )
        pilha.enter_context(
            patch(
                "src.ui_rafael.carregar_config",
                return_value={"ativas": list(LEITURAS), "aprovacoes": []},
            )
        )
        at = AppTest.from_string(script_finops)
        at.run(timeout=10)

    assert not at.exception
    rotulos_metricas = [m.label for m in at.metric]
    assert TXT["finops_kpi_tokens"] in rotulos_metricas
    assert TXT["finops_kpi_cost"] in rotulos_metricas
    assert TXT["finops_kpi_savings"] in rotulos_metricas
    valores = {m.label: m.value for m in at.metric}
    assert valores[TXT["finops_kpi_tokens"]] == "755"
    assert valores[TXT["finops_kpi_cost"]] == "$0.000044"
    assert valores[TXT["finops_kpi_savings"]] == "1"


def test_rafael_finops_sinaliza_tarifa_desconhecida_em_vez_de_zero(eventos_regras, itens_regras):
    casos = [
        (0.0, TXT["finops_cost_unknown"]),
        (0.00004375, TXT["finops_cost_partial"].format(custo="$0.000044")),
    ]
    for custo_usd, esperado in casos:
        script_sem_tarifa = f"""
from src.finops import ResumoFinOps
from src.textos import I18N
from src.ui_rafael import tela_rafael

resumo = ResumoFinOps(
    chamadas=2,
    tokens_entrada=400,
    tokens_saida=100,
    custo_usd={custo_usd},
    chamadas_sem_tarifa=1,
)
tela_rafael('bedrock', False, I18N['PT'], finops=resumo, pode_ver_finops=True)
"""
        with ExitStack() as pilha:
            pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos_regras))
            pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens_regras))
            pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
            pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
            pilha.enter_context(
                patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
            )
            pilha.enter_context(
                patch(
                    "src.ui_rafael.carregar_config",
                    return_value={"ativas": list(LEITURAS), "aprovacoes": []},
                )
            )
            at = AppTest.from_string(script_sem_tarifa)
            at.run(timeout=10)

        assert not at.exception
        valores = {m.label: m.value for m in at.metric}
        assert valores[TXT["finops_kpi_cost"]] == esperado
        assert valores[TXT["finops_kpi_cost"]] != "$0.000000"
        avisos = [aviso.value for aviso in at.warning]
        assert TXT["finops_unpriced_warn"].format(n=1) in avisos


def test_rafael_drift_curadoria_respeita_rbac_calibrar_ia(eventos_regras, itens_regras):
    script_permitido = """
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['PT'], pode_calibrar=True)
"""
    script_bloqueado = """
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['PT'], pode_calibrar=False)
"""
    for script, esperado in ((script_permitido, True), (script_bloqueado, False)):
        with ExitStack() as pilha:
            pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos_regras))
            pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens_regras))
            pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
            pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
            pilha.enter_context(
                patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
            )
            pilha.enter_context(
                patch(
                    "src.ui_rafael.carregar_config",
                    return_value={"ativas": list(LEITURAS), "aprovacoes": []},
                )
            )
            at = AppTest.from_string(script)
            at.run(timeout=10)

        assert not at.exception
        rotulos_metricas = [m.label for m in at.metric]
        assert (TXT["drift_kpi_psi_intent"] in rotulos_metricas) is esperado
        assert (TXT["drift_kpi_disagree"] in rotulos_metricas) is esperado


def test_pode_reabrir_false_oculta_botao_de_reabertura(eventos_regras, itens_regras):
    """Regressão do PR #8: o botão só aparece quando o RBAC concede `reabrir_chamado`."""
    chamado_id = itens_regras[0].id
    estado_db = {
        chamado_id: {
            "status": "concluido",
            "resolvido_por": "Marina",
            "resolvido_em": "2026-11-23T10:05:00+00:00",
        }
    }
    for permitido, esperado in ((False, False), (True, True)):
        script = f"""
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['PT'], pode_reabrir={permitido})
"""
        with ExitStack() as pilha:
            pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos_regras))
            pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens_regras))
            pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value=estado_db))
            pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
            pilha.enter_context(
                patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
            )
            pilha.enter_context(
                patch(
                    "src.ui_rafael.carregar_config",
                    return_value={"ativas": list(LEITURAS), "aprovacoes": []},
                )
            )
            at = AppTest.from_string(script)
            at.run(timeout=10)

        assert not at.exception
        rotulos = [botao.label for botao in at.button]
        assert (TXT["db_reopen_btn"] in rotulos) is esperado


def test_rafael_organiza_indicadores_por_pergunta_operacional(eventos_regras, itens_regras):
    with _tela(eventos_regras, itens_regras) as at:
        at.run(timeout=10)
        at.toggle[0].set_value(False)  # modo real: não depender de data/painel_log.jsonl
        at.run(timeout=10)

        assert not at.exception
        titulos = [titulo.value for titulo in at.subheader]
        for chave in (
            "rafael_q_decisions",
            "rafael_q_readings",
            "rafael_q_urgency",
            "rafael_q_audit",
            "rafael_q_finops",
            "rafael_q_drift",
        ):
            assert TXT[chave] in titulos
        legendas = [legenda.value for legenda in at.caption]
        for chave in (
            "rafael_decisions_ctx",
            "rafael_overview_ctx",
            "rafael_readings_ctx",
            "rafael_audit_ctx",
            "rafael_finops_ctx",
            "rafael_drift_ctx",
        ):
            assert TXT[chave] in legendas
        # A fixture registra duas decisões, nenhuma com urgência confirmada.
        assert TXT["rafael_urgency_ctx"].format(n=0) in legendas
        assert TXT["rafael_sample_real"].format(n=2) in legendas


def test_rafael_contexto_da_amostra_distingue_simulado_de_real(eventos_regras, itens_regras):
    with _tela(eventos_regras, itens_regras) as at:
        at.run(timeout=10)
        at.toggle[0].set_value(True)
        at.run(timeout=10)

        assert not at.exception
        legendas = [legenda.value for legenda in at.caption]
        assert TXT["rafael_sample_sim"].format(n=2) in legendas
        assert TXT["rafael_sample_real"].format(n=2) not in legendas


def test_rafael_contexto_de_finops_e_drift_respeita_rbac(eventos_regras, itens_regras):
    script_permitido = """
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['PT'], pode_ver_finops=True, pode_calibrar=True)
"""
    script_bloqueado = """
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['PT'], pode_ver_finops=False, pode_calibrar=False)
"""
    for script, esperado in ((script_permitido, True), (script_bloqueado, False)):
        with ExitStack() as pilha:
            pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=eventos_regras))
            pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens_regras))
            pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
            pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
            pilha.enter_context(
                patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=[])
            )
            pilha.enter_context(
                patch(
                    "src.ui_rafael.carregar_config",
                    return_value={"ativas": list(LEITURAS), "aprovacoes": []},
                )
            )
            at = AppTest.from_string(script)
            at.run(timeout=10)

        assert not at.exception
        titulos = [titulo.value for titulo in at.subheader]
        legendas = [legenda.value for legenda in at.caption]
        assert (TXT["rafael_q_finops"] in titulos) is esperado
        assert (TXT["rafael_q_drift"] in titulos) is esperado
        assert (TXT["rafael_finops_ctx"] in legendas) is esperado
        assert (TXT["rafael_drift_ctx"] in legendas) is esperado


def test_rafael_organiza_indicadores_por_pergunta_operacional_em_ingles(
    eventos_regras, itens_regras
):
    txt_en = I18N["EN"]
    script_en = """
from src.textos import I18N
from src.ui_rafael import tela_rafael
tela_rafael('regras', False, I18N['EN'], pode_ver_finops=True, pode_calibrar=True)
"""

    with _tela(eventos_regras, itens_regras, script=script_en) as at:
        at.run(timeout=10)
        at.toggle[0].set_value(False)
        at.run(timeout=10)

        assert not at.exception
        titulos = [titulo.value for titulo in at.subheader]
        for chave in (
            "rafael_q_decisions",
            "rafael_q_readings",
            "rafael_q_urgency",
            "rafael_q_audit",
            "rafael_q_finops",
            "rafael_q_drift",
        ):
            assert txt_en[chave] in titulos
        legendas = [legenda.value for legenda in at.caption]
        for chave in (
            "rafael_decisions_ctx",
            "rafael_overview_ctx",
            "rafael_readings_ctx",
            "rafael_audit_ctx",
            "rafael_finops_ctx",
            "rafael_drift_ctx",
        ):
            assert txt_en[chave] in legendas
        assert txt_en["rafael_urgency_ctx"].format(n=0) in legendas
        assert txt_en["rafael_sample_real"].format(n=2) in legendas
