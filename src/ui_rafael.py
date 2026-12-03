"""Gestão e Qualidade (gestor): indicadores, calibração e trilha de auditoria.

Somente leitura sobre as decisões da analista; as únicas ações são aprovar a
redução de interpretações (calibração) e reabrir um chamado, ambas registradas.
"""
import html
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from src import auditoria, repositorio
from src.calibracao import (
    LIMIAR_LIVRE,
    LIMIAR_RARA,
    MIN_ATIVAS,
    MIN_DECISOES,
    aprovar_reducao,
    avaliar,
    carregar_config,
    propor_reducao,
)
from src.drift_curadoria import (
    MINIMO_AMOSTRA_DRIFT,
    avaliar_drift,
    exportar_dataset_curadoria,
)
from src.finops import TABELA_PRECOS_USD_POR_1M, ResumoFinOps
from src.llm import modelo_padrao_provider, obter_resumo_finops
from src.painel import calibracao_triagem, gerar_simulado, marcador_reabertura, metricas
from src.prompt_config import (
    FORMATOS_VALIDOS,
    TONS_VALIDOS,
    ConfigPrompt,
    carregar_prompt_config,
    salvar_prompt_config,
)
from src.tema import obter_tokens_tema, render_card_cascata
from src.ui_comum import (
    CONFIG,
    LOG,
    LOG_SIM,
    dados_simulados_supervisao,
    estilizar_grafico,
    fila_base,
    formatar_data_hora,
    render_estado,
    resolver_arroba_rafael,
    rotulo_urgencia,
    traduzir_leitura,
)
from src.ui_tecnico import ordenar_ordens_tecnicas


def _rotulos_dia(dias_iso: list[str], lang: str) -> tuple[list[str], list[str]]:
    """Formata datas ISO YYYY-MM-DD para eixo horizontal e tooltip."""
    anos = {d[:4] for d in dias_iso if len(d) >= 4}
    incluir_ano = len(anos) > 1
    curtos, completos = [], []
    for d in dias_iso:
        try:
            dt = date.fromisoformat(d)
        except ValueError:
            curtos.append(d)
            completos.append(d)
            continue
        if lang == "EN":
            curtos.append(dt.strftime("%y-%m-%d") if incluir_ano else dt.strftime("%m-%d"))
            completos.append(dt.strftime("%Y-%m-%d"))
        else:
            curtos.append(dt.strftime("%d/%m/%y") if incluir_ano else dt.strftime("%d/%m"))
            completos.append(dt.strftime("%d/%m/%Y"))
    return curtos, completos


def _aba_visao_geral(m: dict, txt: dict, escuro: bool) -> None:
    niveis, decisoes = txt["niveis"], txt["decisoes"]
    lang = txt.get("lang_code", "PT")
    st.caption(txt["rafael_overview_ctx"])
    ordem_decisao = [decisoes["aprovou"], decisoes["editou"], decisoes["rejeitou"]]
    ordem_nivel = [niveis["alta"], niveis["media"], niveis["baixa"]]
    g = obter_tokens_tema(dark_mode=escuro).grafico
    escala = alt.Scale(
        domain=ordem_decisao,
        range=[g.decisao_aprovou, g.decisao_editou, g.decisao_rejeitou],
    )

    esq, dir_ = st.columns(2, gap="large")
    with esq, st.container(border=True):
        st.markdown(f"#### {txt['chart_decisions']}")
        df = pd.DataFrame([{"decisao": decisoes[k], "chamados": v} for k, v in m["decisoes"].items()])
        grafico = (
            alt.Chart(df).mark_bar(cornerRadiusEnd=4)
            .encode(
                x=alt.X("chamados:Q", axis=alt.Axis(tickMinStep=1), title=txt["col_tickets"]),
                y=alt.Y("decisao:N", sort=ordem_decisao, title=None),
                color=alt.Color("decisao:N", scale=escala, legend=None),
                tooltip=[
                    alt.Tooltip("decisao:N", title=txt["col_decision"]),
                    alt.Tooltip("chamados:Q", title=txt["col_tickets"]),
                ],
            )
            .properties(height=190)
        )
        st.altair_chart(
            estilizar_grafico(grafico, escuro), width="stretch", alt=txt["chart_decisions"]
        )
    with dir_, st.container(border=True):
        st.markdown(f"#### {txt['chart_by_urgency']}")
        linhas = [
            {"urgencia": niveis[u], "decisao": decisoes[d], "chamados": qtd}
            for u in ("alta", "media", "baixa")
            for d, qtd in m["por_urgencia"][u].items()
        ]
        grafico = (
            alt.Chart(pd.DataFrame(linhas)).mark_bar(cornerRadiusEnd=3)
            .encode(
                x=alt.X("chamados:Q", axis=alt.Axis(tickMinStep=1), title=txt["col_tickets"]),
                y=alt.Y("urgencia:N", sort=ordem_nivel, title=None),
                color=alt.Color(
                    "decisao:N",
                    scale=escala,
                    legend=alt.Legend(
                        orient="bottom", title=None, labelLimit=240, labelOverlap="greedy"
                    ),
                ),
                tooltip=[
                    alt.Tooltip("urgencia:N", title=txt["col_urgency"]),
                    alt.Tooltip("decisao:N", title=txt["col_decision"]),
                    alt.Tooltip("chamados:Q", title=txt["col_tickets"]),
                ],
            )
            .properties(height=190)
        )
        st.altair_chart(
            estilizar_grafico(grafico, escuro), width="stretch", alt=txt["chart_by_urgency"]
        )

    esq, dir_ = st.columns(2, gap="large")
    with esq, st.container(border=True):
        st.markdown(f"#### {txt['chart_per_day']}")
        dias_iso = list(m["por_dia"].keys())
        curtos, completos = _rotulos_dia(dias_iso, lang)
        df = pd.DataFrame([
            {"dia_curto": curto, "dia_completo": completo, "atendimentos": m["por_dia"][iso]}
            for iso, curto, completo in zip(dias_iso, curtos, completos)
        ])
        grafico = (
            alt.Chart(df).mark_line(point=True, color=g.destaque_secundario, strokeWidth=2.5)
            .encode(
                x=alt.X(
                    "dia_curto:N",
                    sort=curtos,
                    axis=alt.Axis(labelAngle=0, labelOverlap="greedy", labelPadding=6),
                    title=None,
                ),
                y=alt.Y("atendimentos:Q", axis=alt.Axis(tickMinStep=1), title=txt["col_handled"]),
                tooltip=[
                    alt.Tooltip("dia_completo:N", title=txt["col_day"]),
                    alt.Tooltip("atendimentos:Q", title=txt["col_handled"]),
                ],
            )
            .properties(height=210)
        )
        st.altair_chart(
            estilizar_grafico(grafico, escuro), width="stretch", alt=txt["chart_per_day"]
        )
    with dir_, st.container(border=True):
        st.markdown(f"#### {txt['chart_readings']}")
        if m["leituras"]:
            df = pd.DataFrame([
                {"interpretacao": traduzir_leitura(k, txt), "vezes": v}
                for k, v in m["leituras"].items()
            ])
            grafico = (
                alt.Chart(df).mark_bar(cornerRadiusEnd=4, color=g.destaque_primario)
                .encode(
                    x=alt.X("vezes:Q", axis=alt.Axis(tickMinStep=1), title=txt["col_times"]),
                    y=alt.Y("interpretacao:N", sort="-x", title=None, axis=alt.Axis(labelLimit=240)),
                    tooltip=[
                        alt.Tooltip("interpretacao:N", title=txt["col_reading"]),
                        alt.Tooltip("vezes:Q", title=txt["col_times"]),
                    ],
                )
                .properties(height=210)
            )
            st.altair_chart(
                estilizar_grafico(grafico, escuro), width="stretch", alt=txt["chart_readings"]
            )
            st.caption(txt["readings_custom_count"].format(n=m["leituras_livres"]))
        else:
            st.caption(txt["readings_none_yet"])
    st.caption(txt["overview_caution"])


def _aba_interpretacoes(
    eventos: list, usar_sim: bool, txt: dict, escuro: bool, agente: str, pode_calibrar: bool
) -> None:
    config = carregar_config(CONFIG)
    a = avaliar(eventos, config["ativas"])
    st.subheader(txt["rafael_q_readings"])
    st.caption(txt["rafael_readings_ctx"])
    st.progress(
        min(1.0, a["respostas"] / MIN_DECISOES),
        text=txt["cal_progress"].format(respostas=a["respostas"], minimo=MIN_DECISOES),
    )
    if a["respostas"]:
        g = obter_tokens_tema(dark_mode=escuro).grafico
        df = pd.DataFrame([
            {"interpretacao": traduzir_leitura(k, txt), "uso": v}
            for k, v in a["uso"].items()
        ])
        grafico = (
            alt.Chart(df).mark_bar(cornerRadiusEnd=4, color=g.destaque_primario)
            .encode(
                x=alt.X("uso:Q", axis=alt.Axis(format="%"), title=txt["cal_share_axis"]),
                y=alt.Y("interpretacao:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
                tooltip=[
                    alt.Tooltip("interpretacao:N", title=txt["col_reading"]),
                    alt.Tooltip("uso:Q", format=".1%", title=txt["col_share"]),
                ],
            )
            .properties(height=220)
        )
        st.altair_chart(
            estilizar_grafico(grafico, escuro), width="stretch", alt=txt["rafael_q_readings"]
        )
        st.caption(
            txt["cal_caption"].format(
                livre=f"{a['share_livre']:.0%}",
                lim_livre=f"{LIMIAR_LIVRE:.0%}",
                lim_rara=f"{LIMIAR_RARA:.0%}",
            )
        )
    propostas, _ = propor_reducao(eventos, config)
    if not a["suficiente"]:
        explicacao_ui = txt["cal_exp_insufficient"].format(
            respostas=a["respostas"], minimo=MIN_DECISOES, faltam=a["faltam"],
        )
    elif a["share_livre"] > LIMIAR_LIVRE:
        explicacao_ui = txt["cal_exp_high_custom"].format(
            share=f"{a['share_livre']:.0%}", lim_livre=f"{LIMIAR_LIVRE:.0%}",
        )
    elif len(config["ativas"]) <= MIN_ATIVAS:
        explicacao_ui = txt["cal_exp_min_active"].format(min_ativas=MIN_ATIVAS)
    elif propostas:
        explicacao_ui = txt["cal_exp_candidate"]
    else:
        explicacao_ui = txt["cal_exp_none"]
    render_estado("info", explicacao_ui)
    for p in propostas:
        motivo_ui = txt["cal_prop_reason"].format(
            uso=f"{a['uso'].get(p.leitura, 0.0):.0%}",
            respostas=a["respostas"],
            lim_rara=f"{LIMIAR_RARA:.0%}",
        )
        st.markdown(txt["cal_proposal_line"].format(leitura=traduzir_leitura(p.leitura, txt), motivo=motivo_ui))
        if usar_sim:
            st.button(txt["cal_approve_sim"], disabled=True, width="stretch", key="ap_sim")
        elif pode_calibrar and st.button(
            txt["cal_approve_btn"], key=f"ap_{p.leitura}", type="primary", width="stretch"
        ):
            aprovar_reducao(CONFIG, p.leitura, agente, LOG)
            st.rerun()
    st.caption(txt["cal_active_today"] + ", ".join(traduzir_leitura(k, txt) for k in config["ativas"]))


def _aba_urgencia(eventos: list, txt: dict, escuro: bool) -> None:
    niveis = txt["niveis"]
    ct = calibracao_triagem(eventos)
    st.subheader(txt["rafael_q_urgency"])
    st.caption(txt["rafael_urgency_ctx"].format(n=ct["n"]))
    if ct["n"] == 0:
        render_estado("vazio", txt["urg_cal_empty"], titulo=txt["tab_urgency"])
        return
    k = st.columns(3)
    k[0].metric(txt["urg_cal_agree"], f"{ct['concordancia']:.0%}")
    k[1].metric(txt["urg_cal_higher"], ct["subiu"], help=txt["urg_cal_higher_help"])
    k[2].metric(txt["urg_cal_lower"], ct["desceu"])
    if ct["n"] < MIN_DECISOES:
        render_estado("info", txt["urg_cal_insufficient"].format(n=ct["n"], minimo=MIN_DECISOES))

    esq, dir_ = st.columns(2, gap="large")
    with esq, st.container(border=True):
        st.markdown(f"#### {txt['urg_cal_by_conf']}")
        linhas = [
            {
                "confianca": niveis[n],
                "respostas": ct["por_confianca"][n]["n"],
                "concordou": ct["por_confianca"][n]["concordou"],
                "taxa": ct["por_confianca"][n]["taxa"],
            }
            for n in ("baixa", "media", "alta") if n in ct["por_confianca"]
        ]
        df = pd.DataFrame(linhas)
        if not df.empty:
            g = obter_tokens_tema(dark_mode=escuro).grafico
            grafico = (
                alt.Chart(df).mark_bar(cornerRadiusEnd=4, color=g.destaque_secundario)
                .encode(
                    x=alt.X(
                        "taxa:Q",
                        scale=alt.Scale(domain=[0, 1]),
                        axis=alt.Axis(format="%"),
                        title=txt["urg_cal_axis"],
                    ),
                    y=alt.Y(
                        "confianca:N",
                        sort=[niveis["alta"], niveis["media"], niveis["baixa"]],
                        title=None,
                    ),
                    tooltip=[
                        alt.Tooltip("confianca:N", title=txt["confidence"]),
                        alt.Tooltip("respostas:Q", title=txt["col_responses"]),
                        alt.Tooltip("concordou:Q", title=txt["col_agreed"]),
                        alt.Tooltip("taxa:Q", format=".1%", title=txt["urg_cal_axis"]),
                    ],
                )
                .properties(height=190)
            )
            st.altair_chart(
                estilizar_grafico(grafico, escuro), width="stretch", alt=txt["urg_cal_by_conf"]
            )
            tabela = pd.DataFrame([
                {
                    txt["confidence"]: r["confianca"],
                    txt["col_responses"]: r["respostas"],
                    txt["col_agreed"]: r["concordou"],
                    txt["col_rate"]: f"{r['taxa']:.1%}",
                }
                for r in linhas
            ])
            st.table(tabela, hide_index=True, width="stretch", alt=txt["urg_cal_by_conf"])
    with dir_, st.container(border=True):
        st.markdown(f"#### {txt['urg_cal_matrix_title']}")
        matriz = pd.DataFrame(ct["matriz"]).T
        matriz.index = [niveis[i] for i in matriz.index]
        matriz.columns = [niveis[c] for c in matriz.columns]
        matriz.index.name = txt["urg_cal_matrix_index"]
        st.table(matriz, width="stretch", alt=txt["urg_cal_matrix_title"])
        st.caption(txt["urg_cal_caption"])


def _expander_auditoria(txt: dict, agente: str, pode_reabrir: bool = False) -> None:
    lang = txt.get("lang_code", "PT")
    acoes = txt.get("acoes", {})
    with st.expander(txt["db_title"], expanded=False):
        st.caption(txt["db_caption"])
        st.subheader(txt["rafael_q_audit"])
        st.caption(txt["rafael_audit_ctx"])
        finalizados = {
            cid: tk for cid, tk in repositorio.estado(repositorio.DATASET_FILA).items()
            if tk["status"] == "concluido"
        }
        if not finalizados:
            render_estado("vazio", txt["db_empty"], titulo=txt["db_title"])
        else:
            rotulos = {
                cid: f"{cid} · {tk['resolvido_por']} · {formatar_data_hora(tk.get('resolvido_em'), lang=lang)}"
                for cid, tk in finalizados.items()
            }
            alvo = st.selectbox(
                txt["db_reopen_select"],
                list(rotulos),
                format_func=lambda cid: rotulos[cid],
                key="db_reopen_alvo",
                filter_mode=None,
            )
            ident = dados_simulados_supervisao(alvo)
            st.caption(
                f"**{txt['rafael_ident_title']}** "
                f"{ident['nome']} · {ident['empresa']} · "
                f"CNPJ {ident.get('cnpj', '—')} · {ident.get('telefone', '—')} · "
                f"{ident.get('email', '—')} · {ident['funcao']} · {ident['matricula']}"
            )
            texto_rafael = resolver_arroba_rafael(alvo, finalizados[alvo].get("resposta_final"))
            if texto_rafael:
                st.caption(f"**{txt['rafael_msg_title']}**")
                st.markdown(f'<div class="msg-sent-box">{html.escape(texto_rafael)}</div>', unsafe_allow_html=True)
            if pode_reabrir and st.button(
                txt["db_reopen_btn"], key="db_reopen_confirmar", width="stretch"
            ):
                repositorio.reabrir(alvo, agente)
                st.toast(txt["db_reopen_done"])
                st.rerun()
        eventos_db = repositorio.eventos()
        if eventos_db:
            itens_ev_db = [
                {
                    "titulo": f"{ev['chamado_id']} · {acoes.get(ev['acao'], ev['acao'])}",
                    "badge": ev["agente"],
                    "detalhe": formatar_data_hora(ev["criado_em"], lang=lang),
                }
                for ev in reversed(eventos_db[-10:])
            ]
            render_card_cascata(
                txt["db_events"],
                itens_ev_db,
                chave_unica="rafael_auditoria_eventos",
                envolver_card=False,
            )


def _marcadores_reabertura() -> list[dict]:
    """Reaberturas do SQLite no formato de evento analítico do painel.

    O Rafael registra a reabertura só no banco; o JSONL fica com as duas
    decisões. Os marcadores delimitam qual decisão é a vigente sem apagar
    nada da trilha e sem exigir migração dos dados já registrados.
    """
    return [
        marcador_reabertura(ev["chamado_id"], ev["criado_em"])
        for ev in repositorio.eventos()
        if ev["acao"] == "reabriu"
    ]


_MODELOS_REFERENCIA_FINOPS = (
    "regras-deterministicas-v2",
    "amazon.nova-micro-v1:0",
    "amazon.nova-lite-v1:0",
    "anthropic.claude-3-haiku-20240307-v1:0",
    "gemini-2.5-flash-lite",
    "gemini-2.5-flash",
)


def _expander_finops(finops: ResumoFinOps, txt: dict, exibir_metricas: bool = True) -> None:
    """Painel FinOps da sessão: consumo de tokens, custo estimado em USD e tarifas."""
    total_tokens = finops.tokens_entrada + finops.tokens_saida
    economias = finops.hits_cache + finops.fallbacks
    if finops.chamadas_sem_tarifa > 0:
        valor_custo = (
            txt["finops_cost_unknown"]
            if finops.custo_usd == 0.0
            else txt["finops_cost_partial"].format(custo=f"${finops.custo_usd:.6f}")
        )
    else:
        valor_custo = f"${finops.custo_usd:.6f}"

    with st.expander(txt["finops_title"], expanded=False):
        st.caption(txt["finops_caption"])
        st.caption(txt["finops_origem_notice"])
        st.subheader(txt["rafael_q_finops"])
        st.caption(txt["rafael_finops_ctx"])
        if finops.chamadas_sem_tarifa > 0:
            render_estado("aviso", txt["finops_unpriced_warn"].format(n=finops.chamadas_sem_tarifa))
        if exibir_metricas:
            cols = st.columns(4)
            cols[0].metric(
                txt["finops_kpi_tokens"],
                f"{total_tokens:,}",
                help=txt["finops_tokens_detail"].format(
                    entrada=finops.tokens_entrada, saida=finops.tokens_saida
                ),
            )
            cols[1].metric(txt["finops_kpi_cost"], valor_custo)
            cols[2].metric(
                txt["finops_kpi_savings"],
                economias,
                help=txt["finops_savings_detail"].format(
                    hits=finops.hits_cache, fallbacks=finops.fallbacks
                ),
            )
            cols[3].metric(txt["finops_kpi_calls"], finops.chamadas)
        else:
            st.caption(
                f"{txt['finops_kpi_tokens']}: {total_tokens:,} · "
                f"{txt['finops_kpi_cost']}: {valor_custo} · "
                f"{txt['finops_kpi_calls']}: {finops.chamadas}"
            )

        st.markdown(f"**{txt['finops_rates_title']}**")
        tabela_tarifas = pd.DataFrame([
            {
                txt["finops_col_model"]: modelo,
                txt["finops_col_in"]: f"${TABELA_PRECOS_USD_POR_1M[modelo]['entrada']:.3f}",
                txt["finops_col_out"]: f"${TABELA_PRECOS_USD_POR_1M[modelo]['saida']:.3f}",
            }
            for modelo in _MODELOS_REFERENCIA_FINOPS
            if modelo in TABELA_PRECOS_USD_POR_1M
        ])
        st.table(tabela_tarifas, hide_index=True, width="stretch", alt=txt["finops_rates_title"])


def _expander_drift_curadoria(
    eventos: list[dict],
    usar_sim: bool,
    txt: dict,
    exibir_metricas: bool = True,
) -> None:
    """Detector de Drift (PSI) e exportação JSONL mascarada para Curadoria Ativa."""
    relatorio = avaliar_drift(eventos)
    rotulos_status = {
        "estavel": txt["drift_status_estavel"],
        "moderado": txt["drift_status_moderado"],
        "critico": txt["drift_status_critico"],
    }
    with st.expander(txt["drift_title"], expanded=False):
        st.caption(txt["drift_caption"])
        st.subheader(txt["rafael_q_drift"])
        st.caption(txt["rafael_drift_ctx"])
        if relatorio.amostra_insuficiente:
            render_estado(
                "info",
                txt["drift_insufficient"].format(
                    total=relatorio.total_decisoes,
                    minimo=MINIMO_AMOSTRA_DRIFT,
                ),
            )
        if exibir_metricas:
            cols = st.columns(4)
            cols[0].metric(
                txt["drift_kpi_psi_intent"],
                f"{relatorio.psi_intencao:.3f}",
                help=rotulos_status[relatorio.status_intencao],
            )
            cols[1].metric(
                txt["drift_kpi_psi_urgency"],
                f"{relatorio.psi_urgencia:.3f}",
                help=rotulos_status[relatorio.status_urgencia],
            )
            cols[2].metric(
                txt["drift_kpi_disagree"],
                f"{relatorio.taxa_discordancia_urgencia:.0%}",
            )
            cols[3].metric(
                txt["drift_kpi_intervention"],
                f"{relatorio.taxa_intervencao_resposta:.0%}",
            )

        textos_por_chamado = {
            cid: str(tk.get("texto_mascarado") or "")
            for cid, tk in repositorio.estado(repositorio.DATASET_FILA).items()
        }
        jsonl_dados, qtd = exportar_dataset_curadoria(
            eventos,
            textos_por_chamado=textos_por_chamado,
            incluir_simulados=usar_sim,
        )
        if qtd > 0:
            st.download_button(
                txt["drift_export_btn"].format(n=qtd),
                data=jsonl_dados,
                file_name="curadoria_human_desk.jsonl",
                mime="application/x-ndjson",
                key="btn_download_curadoria",
                width="stretch",
            )
        else:
            st.caption(txt["drift_export_empty"])


def _expander_prompt_engineer(txt: dict) -> None:
    """Painel de Engenharia de Prompt: ajusta tom, formato/estilo e regras de resposta."""
    cfg = carregar_prompt_config()
    with st.expander(txt["prompt_eng_title"], expanded=False):
        st.caption(txt["prompt_eng_caption"])
        col_tom, col_fmt = st.columns(2, gap="medium")
        with col_tom:
            tom = st.selectbox(
                txt["prompt_eng_tone"],
                options=list(TONS_VALIDOS),
                index=TONS_VALIDOS.index(cfg.tom),
                format_func=lambda k: txt["prompt_tones"][k],
                key="prompt_eng_tom_ui",
                filter_mode=None,
            )
        with col_fmt:
            formato = st.selectbox(
                txt["prompt_eng_format"],
                options=list(FORMATOS_VALIDOS),
                index=FORMATOS_VALIDOS.index(cfg.formato),
                format_func=lambda k: txt["prompt_formats"][k],
                key="prompt_eng_fmt_ui",
                filter_mode=None,
            )
        regras = st.text_area(
            txt["prompt_eng_rules"],
            value=cfg.regras,
            height=90,
            key="prompt_eng_regras_ui",
        )
        if st.button(
            txt["prompt_eng_save"],
            key="prompt_eng_salvar_btn",
            type="primary",
            width="stretch",
        ):
            salvar_prompt_config(ConfigPrompt(tom=tom, formato=formato, regras=regras.strip() or cfg.regras))
            st.session_state["cache_rascunhos"] = {}
            st.toast(txt["prompt_eng_saved"])


def resumo_operacao_tecnica(ordens: list[dict]) -> dict:
    """Agrega indicadores da fila técnica do Lucas para acompanhamento gerencial."""
    ordenadas = ordenar_ordens_tecnicas(ordens)
    total = len(ordenadas)
    concluidas = sum(1 for o in ordenadas if o.get("status") == "concluida")
    pendentes = total - concluidas
    criticas_pendentes = sum(
        1 for o in ordenadas if o.get("status") != "concluida" and o.get("urgencia") == "alta"
    )
    orientadas = sum(1 for o in ordenadas if o.get("modalidade") == "suporte_orientado")
    presenciais = sum(1 for o in ordenadas if o.get("modalidade") == "atendimento_presencial")
    taxa_conclusao = (concluidas / total) if total else 0.0
    return {
        "total": total,
        "pendentes": pendentes,
        "concluidas": concluidas,
        "criticas_pendentes": criticas_pendentes,
        "orientadas": orientadas,
        "presenciais": presenciais,
        "taxa_conclusao": taxa_conclusao,
        "ordens": ordenadas,
    }


def _expander_operacao_tecnica(txt: dict) -> None:
    """Acompanhamento gerencial das ordens encaminhadas à Equipe Técnica (Lucas)."""
    ordens: list[dict] = repositorio.listar_ordens_tecnicas()
    resumo = resumo_operacao_tecnica(ordens)
    titulo = (
        f"{txt['rafael_tech_title']} ({resumo['pendentes']})"
        if resumo["pendentes"]
        else txt["rafael_tech_title"]
    )
    with st.expander(titulo, expanded=bool(resumo["total"])):
        st.caption(txt["rafael_tech_caption"])
        if resumo["total"] == 0:
            render_estado("vazio", txt["rafael_tech_empty"], titulo=txt["rafael_tech_title"])
            return

        c1, c2, c3, c4 = st.columns(4)
        c1.metric(txt["rafael_tech_kpi_total"], resumo["total"])
        c2.metric(txt["rafael_tech_kpi_pending"], resumo["pendentes"])
        c3.metric(txt["rafael_tech_kpi_done"], resumo["concluidas"])
        c4.metric(txt["rafael_tech_kpi_rate"], f"{resumo['taxa_conclusao']:.0%}")

        st.caption(
            f"{txt['tech_tab_orientado']}: **{resumo['orientadas']}** · "
            f"{txt['tech_tab_presencial']}: **{resumo['presenciais']}**"
        )

        linhas = []
        for ordem in resumo["ordens"]:
            mod = str(ordem.get("modalidade") or "suporte_orientado")
            mod_lbl = (
                txt["tech_tab_presencial"]
                if mod == "atendimento_presencial"
                else txt["tech_tab_orientado"]
            )
            concluida = ordem.get("status") == "concluida"
            passos_sel = ordem.get("passos_selecionados") or []
            cid = str(ordem.get("chamado_id") or "—")
            ident = dados_simulados_supervisao(cid)
            linhas.append({
                txt["rafael_tech_col_ticket"]: cid,
                txt["rafael_tech_col_company"]: str(ident.get("empresa") or "—"),
                txt["rafael_tech_col_mod"]: mod_lbl,
                txt["rafael_tech_col_urg"]: rotulo_urgencia(str(ordem.get("urgencia") or "baixa"), txt),
                txt["rafael_tech_col_window"]: str(ordem.get("janela_prevista") or "—"),
                txt["rafael_tech_col_status"]: (
                    txt["tech_status_done"] if concluida else txt["tech_status_pending"]
                ),
                txt["rafael_tech_col_steps"]: len(passos_sel),
                txt["rafael_tech_col_owner"]: str(ordem.get("concluida_por") or "Lucas").strip().title(),
            })
        st.table(linhas, hide_index=True, width="stretch", alt=txt["rafael_tech_title"])


def tela_rafael(
    provider: str,
    escuro: bool,
    txt: dict,
    agente: str = "Rafael",
    finops: ResumoFinOps | None = None,
    # Fail-closed: o chamador precisa conceder cada área explicitamente.
    pode_ver_finops: bool = False,
    pode_calibrar: bool = False,
    pode_reabrir: bool = False,
) -> None:
    st.markdown(f'<span class="hpd-eyebrow">{txt["eyebrow_rafael"]}</span>', unsafe_allow_html=True)
    st.title(txt["title_rafael"])
    st.caption(txt["sub_rafael"])

    col_toggle, col_botao = st.columns([2, 1])
    with col_toggle:
        usar_sim = st.toggle(txt["sim_toggle"], value=not LOG.exists(), key="sim_toggle_ui")
    with col_botao:
        if usar_sim and st.button(txt["sim_btn"], width="stretch"):
            gerar_simulado(LOG_SIM, fila_base(provider, modelo_padrao_provider(provider), txt=txt))

    if usar_sim:
        render_estado("aviso", txt["sim_warn"])
    eventos = auditoria.ler(LOG_SIM if usar_sim else LOG)
    if not usar_sim:
        eventos = eventos + _marcadores_reabertura()

    m = metricas(eventos)
    st.subheader(txt["rafael_q_decisions"])
    st.caption(txt["rafael_decisions_ctx"])
    amostra = txt["rafael_sample_sim"] if usar_sim else txt["rafael_sample_real"]
    st.caption(amostra.format(n=m["total"]))
    if m["total"] == 0:
        render_estado("vazio", txt["no_decisions"], titulo=txt["title_rafael"])
    else:
        k = st.columns(4)
        k[0].metric(txt["kpi_total"], m["total"])
        k[1].metric(txt["kpi_adapted"], f"{m['taxa_edicao']:.0%}")
        k[2].metric(txt["kpi_own"], f"{m['taxa_rejeicao']:.0%}")
        k[3].metric(txt["kpi_recurrent"], m["recorrentes"])

        aba_geral, aba_interpretacoes, aba_urgencia = st.tabs(
            [txt["tab_overview"], txt["tab_readings"], txt["tab_urgency"]]
        )
        with aba_geral:
            _aba_visao_geral(m, txt, escuro)
        with aba_interpretacoes:
            _aba_interpretacoes(eventos, usar_sim, txt, escuro, agente, pode_calibrar)
        with aba_urgencia:
            _aba_urgencia(eventos, txt, escuro)

    st.divider()
    _expander_auditoria(txt, agente, pode_reabrir)

    st.divider()
    _expander_operacao_tecnica(txt)

    if pode_ver_finops:
        st.divider()
        resumo_finops = finops if finops is not None else obter_resumo_finops()
        _expander_finops(resumo_finops, txt, exibir_metricas=(m["total"] > 0 or resumo_finops.chamadas > 0))

    if pode_calibrar:
        st.divider()
        _expander_drift_curadoria(eventos, usar_sim, txt, exibir_metricas=(m["total"] > 0))
        st.divider()
        _expander_prompt_engineer(txt)

    st.divider()
    with st.expander(txt["autonomy_title"]):
        render_estado("info", txt["autonomy_info"], titulo=txt["autonomy_title"])
