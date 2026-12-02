"""Testes unitários rápidos para fluxos e helpers de `src/ui_rafael.py` e `src/ui_marina.py`.

Complementam os testes de tela (`AppTest`) cobrindo ramos de borda (calibração,
reabertura, FinOps compacto, exportação vazia, retradução do Acervo e callbacks)
sem depender de renderização completa do Streamlit.
"""
from __future__ import annotations

from contextlib import nullcontext
from unittest.mock import MagicMock, patch

from src import acervo, ui_marina, ui_rafael
from src.calibracao import Proposta
from src.finops import ResumoFinOps
from src.percepcao import LEITURAS
from src.textos import I18N

TXT_PT = I18N["PT"]
TXT_EN = I18N["EN"]


def _criar_st_falso(botoes: dict[str, bool] | None = None, session_state: dict | None = None):
    botoes = botoes or {}
    st_falso = MagicMock()
    st_falso.session_state = {} if session_state is None else session_state
    st_falso.expander.side_effect = lambda *args, **kwargs: nullcontext()
    st_falso.container.side_effect = lambda *args, **kwargs: nullcontext()

    def _columns(spec, **kwargs):
        qtd = spec if isinstance(spec, int) else len(spec)
        cols = []
        for _ in range(qtd):
            col = MagicMock()
            col.__enter__.return_value = col
            col.__exit__.return_value = None
            cols.append(col)
        return cols

    st_falso.columns.side_effect = _columns
    st_falso.tabs.side_effect = lambda labels: [nullcontext() for _ in labels]
    st_falso.button.side_effect = lambda label, *args, **kwargs: botoes.get(
        kwargs.get("key") or label, False
    )
    st_falso.selectbox.side_effect = lambda label, options, *args, **kwargs: options[0]
    st_falso.toggle.return_value = True
    return st_falso


# ------------------------------------------------------------------ ui_rafael


def test_rotulos_dia_formata_pt_en_multiplos_anos_e_data_invalida():
    curtos_mesmo_ano, completos_mesmo_ano = ui_rafael._rotulos_dia(
        ["2026-11-29", "2026-11-30"], "PT"
    )
    assert curtos_mesmo_ano == ["29/11", "30/11"]
    assert completos_mesmo_ano == ["29/11/2026", "30/11/2026"]

    curtos_inv, completos_inv = ui_rafael._rotulos_dia(["2026-11-29", "invalida"], "PT")
    assert curtos_inv == ["29/11/26", "invalida"]
    assert completos_inv == ["29/11/2026", "invalida"]

    curtos_en, completos_en = ui_rafael._rotulos_dia(["2025-12-31", "2026-01-02"], "EN")
    assert curtos_en == ["25-12-31", "26-01-02"]
    assert completos_en == ["2025-12-31", "2026-01-02"]

    curtos_pt_anos, _ = ui_rafael._rotulos_dia(["2025-12-31", "2026-01-02"], "PT")
    assert curtos_pt_anos == ["31/12/25", "02/01/26"]


def test_aba_interpretacoes_cobre_ramos_de_explicacao_e_aprovacao(monkeypatch):
    base_av = {
        "respostas": 25,
        "suficiente": True,
        "faltam": 0,
        "share_livre": 0.1,
        "uso": {"pressa_prazo": 0.9, "duvida_de_uso": 0.02},
    }
    config_padrao = {"ativas": list(LEITURAS), "aprovacoes": []}

    # 1) share_livre > LIMIAR_LIVRE
    st_falso = _criar_st_falso()
    estados: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_rafael, "st", st_falso)
    monkeypatch.setattr(ui_rafael, "carregar_config", lambda _: config_padrao)
    monkeypatch.setattr(ui_rafael, "avaliar", lambda ev, ativas: {**base_av, "share_livre": 0.5})
    monkeypatch.setattr(ui_rafael, "propor_reducao", lambda ev, cfg: ([], "alto_livre"))
    monkeypatch.setattr(ui_rafael, "render_estado", lambda tipo, msg, **kw: estados.append((tipo, msg)))
    ui_rafael._aba_interpretacoes([], False, TXT_PT, False, "Rafael", True)
    assert any("50%" in msg for _, msg in estados)

    # 2) len(ativas) <= MIN_ATIVAS
    estados.clear()
    monkeypatch.setattr(
        ui_rafael, "carregar_config", lambda _: {"ativas": list(LEITURAS)[:3], "aprovacoes": []}
    )
    monkeypatch.setattr(ui_rafael, "avaliar", lambda ev, ativas: base_av)
    ui_rafael._aba_interpretacoes([], False, TXT_PT, False, "Rafael", True)
    assert estados

    # 3) sem propostas (ramo else)
    estados.clear()
    monkeypatch.setattr(ui_rafael, "carregar_config", lambda _: config_padrao)
    ui_rafael._aba_interpretacoes([], False, TXT_PT, False, "Rafael", True)
    assert any(msg == TXT_PT["cal_exp_none"] for _, msg in estados)

    # 4) com proposta em modo simulado (botão desabilitado) e em modo real (aprovar + rerun)
    proposta = Proposta(
        leitura="duvida_de_uso", uso=0.02, respostas=25, motivo="uso raro"
    )
    monkeypatch.setattr(ui_rafael, "propor_reducao", lambda ev, cfg: ([proposta], "ok"))
    ui_rafael._aba_interpretacoes([], True, TXT_PT, False, "Rafael", True)
    assert any(
        call.kwargs.get("key") == "ap_sim" and call.kwargs.get("disabled") is True
        for call in st_falso.button.call_args_list
    )

    aprovadas: list[tuple] = []
    st_aprovar = _criar_st_falso(botoes={"ap_duvida_de_uso": True})
    monkeypatch.setattr(ui_rafael, "st", st_aprovar)
    monkeypatch.setattr(
        ui_rafael, "aprovar_reducao", lambda cfg, leitura, ag, log: aprovadas.append((leitura, ag))
    )
    ui_rafael._aba_interpretacoes([], False, TXT_PT, False, "Rafael", True)
    assert aprovadas == [("duvida_de_uso", "Rafael")]
    st_aprovar.rerun.assert_called_once()


def test_aba_urgencia_vazia_renderiza_estado_vazio(monkeypatch):
    st_falso = _criar_st_falso()
    estados: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_rafael, "st", st_falso)
    monkeypatch.setattr(ui_rafael, "calibracao_triagem", lambda ev: {"n": 0})
    monkeypatch.setattr(ui_rafael, "render_estado", lambda tipo, msg, **kw: estados.append((tipo, msg)))

    ui_rafael._aba_urgencia([], TXT_PT, False)

    assert estados == [("vazio", TXT_PT["urg_cal_empty"])]


def test_expander_auditoria_vazio_e_reabertura_com_confirmacao(monkeypatch):
    st_falso = _criar_st_falso(botoes={"db_reopen_confirmar": True})
    estados: list[str] = []
    reabertos: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_rafael, "st", st_falso)
    monkeypatch.setattr(ui_rafael, "render_estado", lambda tipo, msg, **kw: estados.append(tipo))
    monkeypatch.setattr(ui_rafael.repositorio, "estado", lambda *a, **kw: {})
    monkeypatch.setattr(ui_rafael.repositorio, "eventos", lambda *a, **kw: [])

    ui_rafael._expander_auditoria(TXT_PT, "Rafael", pode_reabrir=True)
    assert estados == ["vazio"]

    monkeypatch.setattr(
        ui_rafael.repositorio,
        "estado",
        lambda *a, **kw: {
            "C01": {
                "status": "concluido",
                "resolvido_por": "Marina",
                "resolvido_em": "2026-12-01T10:00:00+00:00",
                "resposta_final": "Olá @, ajustamos seu acesso.",
            }
        },
    )
    monkeypatch.setattr(
        ui_rafael.repositorio, "reabrir", lambda cid, ag: reabertos.append((cid, ag))
    )
    ui_rafael._expander_auditoria(TXT_PT, "Rafael", pode_reabrir=True)
    assert reabertos == [("C01", "Rafael")]
    st_falso.toast.assert_called_once_with(TXT_PT["db_reopen_done"])
    st_falso.rerun.assert_called_once()


def test_expander_finops_modo_compacto_e_drift_sem_itens_exportaveis(monkeypatch):
    st_falso = _criar_st_falso()
    monkeypatch.setattr(ui_rafael, "st", st_falso)
    resumo = ResumoFinOps(
        chamadas=1, tokens_entrada=100, tokens_saida=50, custo_usd=0.0, chamadas_sem_tarifa=1
    )
    ui_rafael._expander_finops(resumo, TXT_PT, exibir_metricas=False)
    assert any(
        TXT_PT["finops_cost_unknown"] in str(call.args[0])
        for call in st_falso.caption.call_args_list
    )

    monkeypatch.setattr(ui_rafael.repositorio, "estado", lambda *a, **kw: {})
    monkeypatch.setattr(ui_rafael, "exportar_dataset_curadoria", lambda *a, **kw: ("", 0))
    ui_rafael._expander_drift_curadoria([], False, TXT_PT, exibir_metricas=False)
    assert any(
        call.args and call.args[0] == TXT_PT["drift_export_empty"]
        for call in st_falso.caption.call_args_list
    )


def test_tela_rafael_dispara_gerar_simulado_ao_clicar_botao(monkeypatch):
    st_falso = _criar_st_falso(botoes={TXT_PT["sim_btn"]: True})
    gerados: list[object] = []
    monkeypatch.setattr(ui_rafael, "st", st_falso)
    monkeypatch.setattr(ui_rafael, "fila_base", lambda *a, **kw: [])
    monkeypatch.setattr(ui_rafael, "gerar_simulado", lambda log_sim, itens: gerados.append(log_sim))
    monkeypatch.setattr(ui_rafael.auditoria, "ler", lambda _: [])
    monkeypatch.setattr(ui_rafael.repositorio, "estado", lambda *a, **kw: {})
    monkeypatch.setattr(ui_rafael.repositorio, "eventos", lambda *a, **kw: [])
    monkeypatch.setattr(
        ui_rafael.repositorio, "listar_ordens_tecnicas", lambda *a, **kw: []
    )

    ui_rafael.tela_rafael("regras", False, TXT_PT)
    assert len(gerados) == 1


# ------------------------------------------------------------------ ui_marina


def test_marina_callbacks_de_etapa_camada_leitura_livre_e_idioma(monkeypatch):
    st_falso = _criar_st_falso(
        session_state={
            "lang": "EN",
            "estado_chamados": {
                "C01": {
                    "viu_chamado": False,
                    "camada": "chamado",
                    "aba_acervo_aberta": True,
                    "leitura_livre": "",
                }
            },
            "camada_C01": "decisao",
            "livre_ui_C01": "Cliente precisa de apoio antes do fechamento.",
        }
    )
    monkeypatch.setattr(ui_marina, "st", st_falso)

    assert ui_marina._lang_code() == "EN"

    ui_marina._ao_trocar_camada("C01")
    assert st_falso.session_state["estado_chamados"]["C01"]["camada"] == "decisao"
    assert st_falso.session_state["estado_chamados"]["C01"]["aba_acervo_aberta"] is False

    ui_marina._sincronizar_leitura_livre("C01")
    assert (
        st_falso.session_state["estado_chamados"]["C01"]["leitura_livre"]
        == "Cliente precisa de apoio antes do fechamento."
    )

    ui_marina._ir_para_etapa("C01", "resposta")
    assert st_falso.session_state["estado_chamados"]["C01"]["viu_chamado"] is True
    assert st_falso.session_state["estado_chamados"]["C01"]["camada"] == "resposta"
    assert st_falso.session_state["camada_C01"] == "resposta"


def test_marina_janela_simulada_e_retraducao_respeita_edicao_humana(monkeypatch, itens_regras):
    topico = acervo.todos_topicos()[0]
    janela_pt = ui_marina._janela_simulada(topico, "PT", 0)
    janela_en = ui_marina._janela_simulada(topico, "EN", 0)
    assert "até" in janela_pt and "min)" in janela_pt
    assert "to" in janela_en and "min)" in janela_en

    solucao_padrao = ui_marina._solucao_acervo_no_idioma(topico, {}, "PT", TXT_PT)
    assert isinstance(solucao_padrao, str) and solucao_padrao

    item = itens_regras[0]
    st_falso = _criar_st_falso(session_state={"lang": "PT"})
    monkeypatch.setattr(ui_marina, "st", st_falso)

    estado = {"leitura": None, "leitura_livre": "", f"prazo_sim_{item.id}": janela_pt}
    texto_pt = ui_marina._aplicar_acervo_na_sugestao(item, estado, topico)
    assert estado["sugestao_acervo_lang"] == "PT"
    assert janela_pt in texto_pt

    # Se a analista editou a caixa, a troca de idioma não sobrescreve a edição humana
    st_falso.session_state[f"sug_ui_{item.id}_base"] = "Texto editado manualmente pela analista."
    ui_marina._retraduzir_sugestao_acervo(item, estado, TXT_EN)
    assert estado["sugestao_acervo_lang"] == "PT"
    assert st_falso.session_state[f"sug_ui_{item.id}_base"] == "Texto editado manualmente pela analista."

    # Sem edição humana, retraduz automaticamente para EN preservando o prazo simulado
    st_falso.session_state[f"sug_ui_{item.id}_base"] = texto_pt
    with patch("src.ui_marina.acervo.obter_topico", return_value=topico):
        ui_marina._retraduzir_sugestao_acervo(item, estado, TXT_EN)
    assert estado["sugestao_acervo_lang"] == "EN"
    assert st_falso.session_state[f"sug_ui_{item.id}_base"] == estado["sugestao_acervo"]


def test_marina_limita_cache_rascunhos_em_ordem_fifo():
    cache = {f"k{i}": i for i in range(5)}
    ui_marina._limitar_cache_rascunhos(cache, limite=3)
    assert list(cache.keys()) == ["k2", "k3", "k4"]


def test_tema_carrega_fontes_por_link_preconnect_sem_at_import():
    from markdown_it import MarkdownIt

    from src import tema

    md = MarkdownIt("commonmark", {"html": True})
    for modo in (False, True):
        with patch.object(tema.st, "markdown") as mock_md:
            tema.render_tema(dark_mode=modo)
            bloco = mock_md.call_args[0][0]
        assert "@import" not in bloco
        assert '<link rel="preconnect" href="https://fonts.googleapis.com">' in bloco
        assert '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter' in bloco
        renderizado = md.render(bloco)
        assert "<p>" not in renderizado
        assert "<pre>" not in renderizado
        assert "<style>" in renderizado and "</style>" in renderizado
