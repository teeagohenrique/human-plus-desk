"""Painel Simulado da Equipe Técnica (sem login próprio).

Recebe os chamados encaminhados pela Marina já ordenados pela prioridade
validada (`alta` -> `media` -> `baixa`) e janela prevista. Separa:
- `1. Suporte técnico orientado`: passos orientativos sugeridos pelo Acervo
  para o técnico marcar o que faz sentido e montar a orientação ao cliente;
- `2. Atendimento técnico presencial`: checklist operacional de campo e
  registro do desfecho da visita.

Separação de dados: `encaminhamento_interno` e checklist técnico vivem aqui e
nunca são misturados à mensagem inicial da Marina ao cliente.
"""
from __future__ import annotations

import streamlit as st

from src.ui_cliente import render_painel_cliente
from src.ui_comum import render_estado, rotulo_urgencia

_ORDEM_URG = {"alta": 0, "media": 1, "baixa": 2}


def ordenar_ordens_tecnicas(ordens: list[dict]) -> list[dict]:
    """Ordena pendentes primeiro, depois por urgência confirmada por Marina e ID."""
    return sorted(
        ordens,
        key=lambda o: (
            0 if o.get("status") != "concluido" else 1,
            _ORDEM_URG.get(str(o.get("urgencia") or "baixa"), 2),
            str(o.get("chamado_id") or ""),
        ),
    )


def enfileirar_ordem_tecnica(fila: list[dict], ordem: dict) -> list[dict]:
    """Insere ou atualiza a ordem técnica pelo `chamado_id` sem duplicar."""
    cid = str(ordem.get("chamado_id") or "")
    filtrada = [o for o in fila if str(o.get("chamado_id") or "") != cid]
    filtrada.append(dict(ordem))
    return ordenar_ordens_tecnicas(filtrada)


def montar_orientacao_tecnica(
    passos: list[str],
    *,
    modalidade: str = "suporte_orientado",
    lang: str = "PT",
) -> str:
    """Constrói rascunho técnico a partir apenas dos passos marcados pela equipe."""
    itens = [p.strip() for p in passos if p and p.strip()]
    if not itens:
        return ""
    if modalidade == "atendimento_presencial":
        cab = (
            "Field checklist verified during visit:"
            if lang.upper() == "EN"
            else "Checklist de campo verificado no atendimento presencial:"
        )
    else:
        cab = (
            "Guided technical steps validated for your case:"
            if lang.upper() == "EN"
            else "Passos de orientação técnica validados para o seu caso:"
        )
        assinatura = (
            "\n\nBest regards,\nLucas — Guided Technical Support | Human + Desk"
            if lang.upper() == "EN"
            else "\n\nAtenciosamente,\nLucas — Suporte Técnico Orientado | Human + Desk"
        )
        return cab + "\n" + "\n".join(f"- {p}" for p in itens) + assinatura
    return cab + "\n" + "\n".join(f"- {p}" for p in itens)


def _render_lista_modalidade(
    ordens: list[dict],
    modalidade: str,
    txt: dict,
    agente: str = "Lucas",
) -> None:
    lang = str(txt.get("lang_code", "PT"))
    filtradas = [o for o in ordenar_ordens_tecnicas(ordens) if o.get("modalidade") == modalidade]
    if not filtradas:
        st.caption(txt["tech_panel_empty"])
        return

    for ordem in filtradas:
        cid = str(ordem["chamado_id"])
        urg = str(ordem.get("urgencia") or "baixa")
        janela = str(ordem.get("janela_prevista") or "—")
        concluida = ordem.get("status") == "concluido"
        status_lbl = txt["tech_status_done"] if concluida else txt["tech_status_pending"]

        with st.container(border=True, key=f"ordem_tec_{cid}"):
            st.markdown(
                f"**`{cid}`** · {rotulo_urgencia(urg, txt)} · `{janela}` · *{status_lbl}*"
            )
            st.markdown(f"> {ordem.get('texto_mascarado') or '—'}")
            nota = str(ordem.get("nota_interna") or "").strip()
            if nota:
                st.caption(f"**{txt['internal_note_lbl']}:** {nota}")

            passos = list(ordem.get("passos_sugeridos") or [])
            selecionados: list[str] = []
            if passos:
                st.markdown(f"**{txt['tech_steps_title']}**")
                for idx, passo in enumerate(passos):
                    marcado = st.checkbox(
                        passo,
                        value=bool(passo in (ordem.get("passos_selecionados") or [])),
                        key=f"tec_passo_{cid}_{idx}",
                    )
                    if marcado:
                        selecionados.append(passo)
                ordem["passos_selecionados"] = selecionados

                if st.button(
                    txt["tech_build_guidance_btn"],
                    key=f"tec_montar_{cid}",
                    width="stretch",
                ):
                    rascunho_tec = montar_orientacao_tecnica(
                        selecionados or passos,
                        modalidade=modalidade,
                        lang=lang,
                    )
                    st.session_state[f"tec_resp_{cid}"] = rascunho_tec
                    ordem["orientacao_tecnica"] = rascunho_tec

            chave_resp = f"tec_resp_{cid}"
            st.session_state.setdefault(chave_resp, str(ordem.get("orientacao_tecnica") or ""))
            texto_tec = st.text_area(
                txt["tech_reply_lbl"],
                key=chave_resp,
                height=120,
            )
            ordem["orientacao_tecnica"] = texto_tec

            if st.button(
                txt["tech_outcome_btn"],
                key=f"tec_concluir_{cid}",
                type="primary",
                width="stretch",
                disabled=not texto_tec.strip(),
            ):
                ordem["status"] = "concluido"
                ordem["concluido_por"] = agente
                render_estado("sucesso", txt["tech_outcome_done"].format(id=cid))


def render_painel_tecnico(txt: dict, agente: str = "Lucas") -> None:
    """Renderiza o Painel Simulado da Equipe Técnica em um expander isolado."""
    ordens: list[dict] = st.session_state.setdefault("fila_equipe_tecnica", [])
    pendentes = sum(1 for o in ordens if o.get("status") != "concluido")
    titulo = f"{txt['tech_panel_title']} ({pendentes})" if pendentes else txt["tech_panel_title"]
    with st.expander(titulo, expanded=False):
        st.caption(txt["tech_panel_subtitle"])
        if not ordens:
            st.caption(txt["tech_panel_empty"])
            return
        aba_or, aba_pr = st.tabs([txt["tech_tab_orientado"], txt["tech_tab_presencial"]])
        with aba_or:
            _render_lista_modalidade(ordens, "suporte_orientado", txt, agente=agente)
        with aba_pr:
            _render_lista_modalidade(ordens, "atendimento_presencial", txt, agente=agente)


def tela_tecnico(txt: dict, agente: str = "Lucas") -> None:
    """Tela dedicada do Suporte Técnico Orientado (papel `tecnico` — Lucas).

    Reúne os KPIs da fila técnica, os chamados encaminhados pela Marina ordenados
    por prioridade validada (`Alta` -> `Média` -> `Baixa`), os Passos orientativos
    do Acervo e o Painel do Cliente (exclusivo deste perfil).
    """
    st.markdown(f'<span class="hpd-eyebrow">{txt["eyebrow_tecnico"]}</span>', unsafe_allow_html=True)
    st.title(txt["title_tecnico"])
    st.caption(txt["tech_panel_subtitle"])

    ordens: list[dict] = st.session_state.setdefault("fila_equipe_tecnica", [])
    pendentes = [o for o in ordens if o.get("status") != "concluido"]
    criticos = [o for o in pendentes if o.get("urgencia") == "alta"]
    concluidos = [o for o in ordens if o.get("status") == "concluido"]

    c1, c2, c3 = st.columns(3, gap="medium")
    with c1, st.container(border=True):
        st.metric(txt["kpi_pending"], len(pendentes))
    with c2, st.container(border=True):
        st.metric(txt["kpi_high"], len(criticos))
    with c3, st.container(border=True):
        st.metric(txt["kpi_done"], len(concluidos))

    st.divider()
    if not ordens:
        render_estado("vazio", txt["tech_panel_empty"], titulo=txt["title_tecnico"])
    else:
        aba_or, aba_pr = st.tabs([txt["tech_tab_orientado"], txt["tech_tab_presencial"]])
        with aba_or:
            _render_lista_modalidade(ordens, "suporte_orientado", txt, agente=agente)
        with aba_pr:
            _render_lista_modalidade(ordens, "atendimento_presencial", txt, agente=agente)

    st.divider()
    render_painel_cliente(txt, chave_prefixo="lucas")
