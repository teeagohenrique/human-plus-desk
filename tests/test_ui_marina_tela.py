"""Tela da Marina (src/ui_marina.py) com AppTest.

As dependencias de arquivo, banco e auditoria entram controladas; a fila vem da
fixture `itens_regras` (pipeline real, offline, sem chamada de API).
"""
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.percepcao import LEITURAS
from src.textos import I18N
from src.ui_marina import LEITURA_PROPRIA

TXT = I18N["PT"]
SCRIPT = """
from src.ui_marina import tela_marina
from src.textos import I18N
tela_marina('regras', I18N['PT'])
"""


@contextmanager
def _tela(itens, *, triagem_concluida: bool = True):
    with ExitStack() as pilha:
        pilha.enter_context(patch("src.ui_marina.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_marina.repositorio.estado", return_value={}))
        pilha.enter_context(patch("src.ui_marina.repositorio.ids_concluidos", return_value=set()))
        pilha.enter_context(patch("src.ui_marina.repositorio.registrar_urgencia"))
        pilha.enter_context(patch("src.ui_marina.auditoria.ler", return_value=[]))
        pilha.enter_context(patch(
            "src.ui_marina.carregar_config",
            return_value={"ativas": list(LEITURAS), "aprovacoes": []},
        ))
        at = AppTest.from_string(SCRIPT)
        if triagem_concluida:
            at.session_state["auditoria_itens_revisados"] = {i.id for i in itens}
        yield at


def test_marina_mostra_fila_e_origem_por_item(itens_regras):
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        # Sem indicador escolhido a tela mostra a welcome (ui_marina.py:471-474).
        at.button(key="btn_kpi_fila").click().run()

        assert not at.exception
        assert TXT["title_marina"] in [titulo.value for titulo in at.title]
        origem = TXT["origens"][itens_regras[0].origem_triagem]
        assert any(origem in legenda.value for legenda in at.caption)
        assert len(at.radio) >= 1


def _escolher_interpretacao_e_avancar(at, chamado_id: str, urgencia: str | None = None) -> None:
    opcoes = at.pills(key=f"leit_ui_{chamado_id}").options
    at.pills(key=f"leit_ui_{chamado_id}").set_value(opcoes[0]).run()
    if urgencia is not None:
        at.pills(key=f"urg_ui_{chamado_id}").set_value(urgencia).run()
    at.button(key=f"go3_{chamado_id}").click().run()


def test_marina_mostra_limitacoes_de_fallback_e_ner_na_sugestao(itens_regras):
    item = itens_regras[0].model_copy(update={
        "origem_triagem": "fallback",
        "origem_rascunho": "fallback",
        "ner_disponivel": False,
    })
    with _tela([item]) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{item.id}").click().run()
        _escolher_interpretacao_e_avancar(at, item.id)

        assert not at.exception
        legendas = [legenda.value for legenda in at.caption]
        assert any(TXT["origens"]["fallback"] in legenda for legenda in legendas)
        assert any(TXT["ia_fallback_notice"] in legenda for legenda in legendas)
        assert any(TXT["ia_ner_notice"] in legenda for legenda in legendas)


def test_marina_sinaliza_quando_sugestao_veio_do_cache(itens_regras):
    item = itens_regras[0]
    with _tela([item]) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{item.id}").click().run()
        _escolher_interpretacao_e_avancar(at, item.id)

        assert not at.exception
        legendas = [legenda.value for legenda in at.caption]
        assert TXT["ia_cache_notice"] not in legendas
        assert any(TXT["origens"][item.origem_rascunho] in legenda for legenda in legendas)

        # O cache da tela já foi preenchido na renderização anterior.
        at.run(timeout=10)

        assert not at.exception
        legendas = [legenda.value for legenda in at.caption]
        assert any(TXT["ia_cache_notice"] in legenda for legenda in legendas)
        assert any(TXT["origens"][item.origem_rascunho] in legenda for legenda in legendas)


def test_marina_origem_desconhecida_nao_exibe_identificador_interno(itens_regras):
    item = itens_regras[0].model_copy(update={
        "origem_triagem": "identificador_interno",
        "origem_rascunho": "identificador_interno",
    })
    with _tela([item]) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{item.id}").click().run()

        assert not at.exception
        legendas = [legenda.value for legenda in at.caption]
        assert any(TXT["origem_desconhecida"] in legenda for legenda in legendas)
        assert all("identificador_interno" not in legenda for legenda in legendas)


def test_marina_urgencia_sem_preselecao(itens_regras):
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()

        assert not at.exception
        assert at.session_state.get(f"urg_ui_{chamado_id}") is None
        assert at.pills(key=f"urg_ui_{chamado_id}").value is None
        assert any(TXT["urg_hint"] in aviso.value for aviso in at.info)


def test_marina_trava_registro_com_placeholder(itens_regras):
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        # Sem interpretação escolhida, avançar para Etapa 3 fica travado.
        assert at.button(key=f"go3_{chamado_id}").disabled is True
        _escolher_interpretacao_e_avancar(at, chamado_id, urgencia="media")

        # A caixa de resposta comeca vazia; incorporar a sugestao traz os colchetes.
        at.button(key=f"usar_{chamado_id}").click().run()

        assert not at.exception
        assert at.button(key=f"ok_{chamado_id}").disabled is True
        assert any(TXT["need_brack"] in aviso.value for aviso in at.warning)

        at.text_area(key=f"resp_ui_{chamado_id}").set_value("Resposta sem colchetes.").run()

        assert not at.exception
        assert at.button(key=f"ok_{chamado_id}").disabled is False
        assert TXT["ready_banner"] in [aviso.value for aviso in at.success]


def test_marina_prioridade_critica_seleciona_primeiro_chamado_automaticamente(itens_regras):
    # Mesmo quando o chamado ativo anterior era de baixa urgencia (fora da lista critica),
    # abrir Prioridade Critica deve selecionar automaticamente o primeiro chamado critico.
    id_critico = next(i.id for i in itens_regras if i.triagem.urgencia == "alta")
    id_baixo = next(i.id for i in itens_regras if i.triagem.urgencia != "alta")
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.radio(key="chamado_ativo_fila").set_value(id_baixo).run()
        assert at.session_state["chamado_ativo_fila"] == id_baixo

        at.button(key="btn_kpi_critica").click().run()
        assert not at.exception
        assert at.session_state["chamado_ativo_fila"] == id_critico
        assert at.radio(key="chamado_ativo_fila").value == id_critico


def test_marina_fluxo_progressivo_oars_analise_contextual_e_acervo_inline(itens_regras):
    from src.redator import PEND_PRAZO

    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        _escolher_interpretacao_e_avancar(at, chamado_id, urgencia="alta")

        # Antes de decidir sobre a sugestão OARS, a Análise Contextual ainda não abriu
        assert not [b for b in at.button if b.key == f"abrir_acervo_3_{chamado_id}"]

        # Incorpora sugestão OARS -> recolhe passo 1 e abre somente a Análise Contextual
        at.button(key=f"usar_{chamado_id}").click().run()
        assert not at.exception
        assert at.session_state["estado_chamados"][chamado_id]["usou_sugestao"] is True
        assert at.session_state["estado_chamados"][chamado_id]["passo_cascata"] == "ctx"
        assert not [b for b in at.button if b.key == f"usar_{chamado_id}"]
        assert [b for b in at.button if b.key == f"abrir_acervo_3_{chamado_id}"]

        # Clica na opção da Análise Contextual -> recolhe passo 2 e abre somente Solução provisória
        at.button(key=f"abrir_acervo_3_{chamado_id}").click().run()
        assert not at.exception
        assert at.session_state["estado_chamados"][chamado_id]["passo_cascata"] == "solucao"

        # Incorpora solução provisória -> libera prazo diretamente (passos foram para a Equipe Técnica)
        at.button(key=f"inc_sol_{chamado_id}").click().run()
        at.button(key=f"inc_prazo_{chamado_id}").click().run()
        assert not at.exception
        texto_final = at.text_area(key=f"resp_ui_{chamado_id}").value
        assert PEND_PRAZO not in texto_final


def test_marina_dispensar_sugestao_e_etapas_acervo_mantem_resposta_sob_controle(itens_regras):
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        _escolher_interpretacao_e_avancar(at, chamado_id, urgencia="alta")

        at.button(key=f"dispensar_{chamado_id}").click().run()
        assert not at.exception
        assert at.session_state["estado_chamados"][chamado_id]["decidiu_sugestao_oars"] == "dispensar"
        assert at.text_area(key=f"resp_ui_{chamado_id}").value == ""

        at.button(key=f"abrir_acervo_3_{chamado_id}").click().run()
        at.button(key=f"disp_sol_{chamado_id}").click().run()
        at.button(key=f"disp_prazo_{chamado_id}").click().run()
        assert not at.exception
        status = at.session_state["estado_chamados"][chamado_id]["etapas_acervo_status"]
        assert status == {"solucao": "dispensar", "prazo": "dispensar"}


def test_marina_leitura_livre_sobrevive_avanco_sem_enter(itens_regras):
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        at.pills(key=f"leit_ui_{chamado_id}").set_value(LEITURA_PROPRIA).run()

        at.text_input(key=f"livre_ui_{chamado_id}").set_value("leitura livre da analista").run()
        at.button(key=f"go3_{chamado_id}").click().run()

        assert not at.exception
        estado = at.session_state["estado_chamados"][chamado_id]
        assert estado["leitura_livre"] == "leitura livre da analista"
        assert estado["camada"] == "resposta"


def test_marina_confirma_leitura_livre_registrada(itens_regras):
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        at.pills(key=f"leit_ui_{chamado_id}").set_value(LEITURA_PROPRIA).run()
        at.text_input(key=f"livre_ui_{chamado_id}").set_value("leitura livre da analista").run()

        assert not at.exception
        assert any(TXT["free_reading_saved"] in cap.value for cap in at.caption)


def test_marina_estados_vazios_de_fila_critica_e_finalizados():
    with _tela([]) as at:
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()

        assert not at.exception
        assert TXT["queue_done"] in [sucesso.value for sucesso in at.success]

        at.button(key="btn_kpi_critica").click().run()
        assert not at.exception
        assert TXT["empty_filter"] in [info.value for info in at.info]

        at.button(key="btn_kpi_finalizados").click().run()
        assert not at.exception
        assert TXT["fin_empty"] in [info.value for info in at.info]


def test_marina_trava_e_destrava_filas_apos_triagem_inicial(itens_regras):
    with _tela(itens_regras, triagem_concluida=False) as at:
        at.run(timeout=10)
        assert not at.exception
        assert at.button(key="btn_kpi_fila").disabled is True
        assert at.button(key="btn_kpi_critica").disabled is True
        assert at.button(key="btn_kpi_finalizados").disabled is False

        # Ao concluir a triagem de todos os itens, as filas destravam automaticamente
        at.session_state["auditoria_itens_revisados"] = {i.id for i in itens_regras}
        at.run(timeout=10)
        assert not at.exception
        assert at.button(key="btn_kpi_fila").disabled is False
        assert at.button(key="btn_kpi_critica").disabled is False


def test_marina_respeita_guardas_decidir_chamado_e_consultar_acervo(itens_regras):
    script_restrito = """
from src.ui_marina import tela_marina
from src.textos import I18N
tela_marina('regras', I18N['PT'], pode_decidir=False, pode_acervo=False)
"""
    chamado_id = itens_regras[0].id
    with _tela(itens_regras) as _:
        at = AppTest.from_string(script_restrito)
        at.session_state["auditoria_itens_revisados"] = {i.id for i in itens_regras}
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        _escolher_interpretacao_e_avancar(at, chamado_id, urgencia="alta")
        at.button(key=f"usar_{chamado_id}").click().run()

        # Sem consultar_acervo, o botão de abrir Acervo na Análise Contextual não aparece
        assert not [b for b in at.button if b.key == f"abrir_acervo_3_{chamado_id}"]

        # Mesmo com resposta limpa (sem colchetes), sem decidir_chamado o botão ok_ fica travado
        at.text_area(key=f"resp_ui_{chamado_id}").set_value("Resposta completa e pronta.").run()
        assert not at.exception
        assert at.button(key=f"ok_{chamado_id}").disabled is True
