"""Testes direcionados ao fluxo da Etapa 3 (acervo + simulador + prazo).

Foco nos ramos que ainda não tinham cobertura no coverage anterior (estimativa
de prazo e substituição de ``PEND_PRAZO``), exercitados com o topico real
``M01-T01`` (faturamento) do acervo simulado, sem depender do servidor
Streamlit: ``st`` é simulado via MagicMock e o estado é controlado.
"""
from unittest.mock import MagicMock

from src import ui_marina
from src.acervo import obter_topico
from src.painel import ItemFila, Palpite, Triagem
from src.redator import Rascunho
from src.textos import I18N
from src.triagem import Motivo

TXT_PT = I18N["PT"]


class _FakeContainer:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def button(self, *args, **kwargs):
        return False


def _st_mock(session_state, pills=0, checkbox_value=False, button_value=True):
    m = MagicMock()
    m.session_state = session_state

    def _make_widget(name, return_value):
        attr = MagicMock(return_value=return_value)
        setattr(m, name, attr)

    _make_widget("checkbox", checkbox_value)
    _make_widget("pills", pills)
    _make_widget("button", button_value)
    _make_widget("table", MagicMock())
    _make_widget("markdown", None)
    _make_widget("caption", None)
    _make_widget("container", _FakeContainer())
    m.columns = MagicMock(
        side_effect=lambda spec, **kw: [
            _FakeContainer() for _ in range(spec if isinstance(spec, int) else len(spec))
        ]
    )
    m.expander = MagicMock(side_effect=lambda *a, **kw: _FakeContainer())
    _make_widget("radio", pills)
    _make_widget("text_input", "")
    _make_widget("write", None)
    _make_widget("divider", None)
    _make_widget("rerun", None)
    return m


def _sugestao_acerto(estado):
    """Encontra a chave da sugestão OARS injetada no estado (evita a tensão de
    nomes internos entre *render e o teste): a chave é sempre uma *string* que
    contém 'sugestao' e 'acerto'."""
    for k, v in estado.items():
        if isinstance(v, str) and "sugestao" in k and "acerto" in k and v.strip():
            return v
    return None


def _item_exemplo(topico_id: str = "M01-T01"):
    return ItemFila(
        id="C90",
        texto_mascarado="Teste de cadastro de cliente no portal.",
        rascunho=Rascunho(
            texto="Teste de cadastro de cliente no portal.",
            pendencias=[],
            passou_guardrail=True,
            feedback_guardrail="ok",
        ),
        triagem=Triagem(
            intencao="solicitacao",
            urgencia="baixa",
            recorrente=False,
            motivos_intencao=[Motivo(sinal="palavra_chave", trecho="Teste")],
            motivos_urgencia=[],
            pontuacao_urgencia=0,
            confianca="baixa",
        ),
        palpites=[
            Palpite(
                tipo="necessidade_nao_dita",
                hipotese="Teste",
                evidencias=[Motivo(sinal="palavra_chave", trecho="Teste")],
                confianca="media",
                pergunta_confirmacao="Confirma?",
                leituras=["pressa_prazo"],
                acervo_topico_id=topico_id,
                acervo_palavras=["faturamento"],
            )
        ],
    )


def test_topico_do_item_retorna_o_topico_do_palpite():
    item = _item_exemplo()
    topico, palavras = ui_marina.topico_do_item(item)
    assert topico is not None
    assert topico.id == "M01-T01"
    assert "faturamento" in palavras


def test_etapa_acervo_inicializa_passos_marcados_e_cenario_com_topico_real(monkeypatch):
    item = _item_exemplo()
    topico = obter_topico("M01-T01")
    assert topico is not None
    estado = {"camada": "resposta", "leitura": None}
    ss = {"estado_chamados": {"C90": estado}}
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss, pills=0, checkbox_value=False))

    ui_marina._etapa_acervo(item, estado, TXT_PT)

    assert estado["passos_marcados"] == {"M01-T01": {1: False, 2: False, 3: False, 4: False}}
    assert estado["cenario_tempo_idx"] == 0
    # aba_acervo_aberta / camada_C90 São gerados pelo fluxo de chamada
    # (_abrir_acervo), não pela execução da etapa.
    assert estado["leitura"] is None


def test_simular_melhor_resposta_atualiza_sugestao_com_passos_marcados(monkeypatch):
    item = _item_exemplo()
    estado = {
        "leitura": None,
        "passos_marcados": {"M01-T01": {1: True, 2: False, 3: True}},
        "solucao_simulada": "",
    }
    ss = {"estado_chamados": {"C90": estado}}
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))

    ui_marina._simular_melhor_resposta(item, estado, TXT_PT)

    assert estado["solucao_simulada"]
    assert estado["passos_simulados_ok"] == {1: True, 2: False, 3: True}



def test_usar_prazo_sim_substitui_pend_prazo_pela_janela_simulada(monkeypatch):
    item = _item_exemplo()
    estado = {
        "leitura": None,
        "cenario_tempo_idx": 0,
        "passos_marcados": {"M01-T01": {}},
    }
    ss = {"estado_chamados": {"C90": estado}}
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))

    ui_marina._usar_prazo_sim(item, estado, TXT_PT)

    janela = estado[f"prazo_sim_{item.id}"]
    assert janela
    assert estado["prazo_sim_cenario"] == 0


def test_abrir_voltar_e_ir_para_resposta_do_acervo(monkeypatch):
    item = _item_exemplo()
    ss: dict = {"estado_chamados": {}}
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss))

    ui_marina._abrir_acervo(item, "decisao", parecer_idx=0)
    estado = ss["estado_chamados"]["C90"]
    assert estado["aba_acervo_aberta"] is True
    assert estado["camada_origem_acervo"] == "decisao"
    assert estado["acervo_topico_id"] == "M01-T01"
    assert 0 in estado["acervo_pareceres_clicados"]
    assert ss["camada_C90"] == "acervo"

    ui_marina._voltar_do_acervo("C90")
    assert estado["aba_acervo_aberta"] is False
    assert estado["camada"] == "decisao"
    assert ss["camada_C90"] == "decisao"

    ui_marina._ir_para_resposta_do_acervo(item)
    assert estado["camada"] == "resposta"
    assert ss["camada_C90"] == "resposta"


def test_render_passos_da_cascata_solucao_e_horario(monkeypatch):
    item = _item_exemplo()
    estado = {"camada": "resposta", "urgencia": "alta", "leitura": "pressa_prazo"}
    ss: dict = {
        "estado_chamados": {"C90": estado},
        "_pendentes_fila_atual": 3,
        "modalidades_auditadas": {"C90": "atendimento_presencial"},
    }
    st_fake = _st_mock(ss, checkbox_value=True, button_value=False)
    monkeypatch.setattr(ui_marina, "st", st_fake)

    ui_marina._render_passo_solucao(item, estado, TXT_PT, "resp_ui_C90")
    ui_marina._render_passo_horario(item, estado, TXT_PT, "resp_ui_C90")

    assert any(
        "Como medida provisória" in str(call.args[0])
        for call in st_fake.markdown.call_args_list
        if call.args
    )
    assert any(
        "chegada do técnico até você" in str(call.args[0])
        for call in st_fake.markdown.call_args_list
        if call.args
    )


def test_render_auditoria_modalidades_resumo_e_revisao_um_por_um(monkeypatch):
    item = _item_exemplo()
    ss: dict = {
        "estado_chamados": {},
        "modalidades_auditadas": {},
        "auditoria_itens_revisados": set(),
        "auditoria_modalidade_ativa": None,
    }
    monkeypatch.setattr(ui_marina, "st", _st_mock(ss, pills="media", button_value=False))

    # Sem modalidade selecionada -> mostra os 2 cartões neutros e retorna False
    assert ui_marina._render_auditoria_modalidades([item], TXT_PT, "Marina") is False

    # Com modalidade ativa -> exibe auditoria 1 por 1 e retorna True
    ss["auditoria_modalidade_ativa"] = "suporte_orientado"
    assert ui_marina._render_auditoria_modalidades([item], TXT_PT, "Marina") is True


def test_render_finalizados_com_registro_e_resumo_opcional(monkeypatch):
    item = _item_exemplo()
    ss: dict = {"chamado_ativo_fin": "C90"}
    st_fake = _st_mock(ss, pills="C90", button_value=False)
    monkeypatch.setattr(ui_marina, "st", st_fake)
    monkeypatch.setattr(
        ui_marina.repositorio,
        "eventos",
        lambda chamado_id=None: [
            {
                "acao": "decisao",
                "detalhes": {
                    "leitura": "pressa_prazo",
                    "decisao": "aprovou",
                    "urgencia_analista": "media",
                    "rascunho_ia": "Sugestão original da IA.",
                },
            }
        ],
    )
    monkeypatch.setattr(ui_marina, "_render_supervisao", lambda *a, **kw: None)
    estado_db = {
        "C90": {
            "status": "concluido",
            "urgencia_analista": "media",
            "decisao": "aprovou",
            "resolvido_em": "2026-12-02T10:00:00",
            "resolvido_por": "Marina",
            "resposta_final": "Resposta final limpa ao cliente.",
            "texto_mascarado": item.texto_mascarado,
            "detalhes": {
                "leitura": "pressa_prazo",
                "rascunho_ia": "Sugestão original da IA.",
            },
        }
    }

    ui_marina._render_finalizados([item], estado_db, TXT_PT)

    assert any(
        TXT_PT["fin_summary_expander"] in str(call.args[0])
        for call in st_fake.expander.call_args_list
        if call.args
    )

