"""Painel do Cliente (simulação sem login próprio), reutilizável em Marina e Rafael.

Permite acompanhar e testar na prática a experiência do cliente:
- envio de comunicado simulado sem exigir tela de login do cliente;
- resposta automática sem identificação pessoal, e-mail ou telefone;
- aviso explícito de horário comercial;
- detecção offline de dados pessoais (LGPD) com redirecionamento para o setor
  responsável quando o relato contiver dados sensíveis/pessoais.

Não grava no SQLite nem na auditoria operacional das decisões da analista.
"""
from __future__ import annotations

from dataclasses import dataclass

import streamlit as st

from src.mascara import PLACEHOLDER_OMITIDO, mascarar
from src.ui_comum import render_estado


@dataclass(frozen=True)
class ResultadoComunicadoCliente:
    """Resultado imutável da simulação de envio pelo Painel do Cliente."""

    texto_mascarado: str
    tipos_dados_pessoais: tuple[str, ...]
    requer_redirecionamento: bool
    fora_horario_comercial: bool
    ner_disponivel: bool = True


def analisar_comunicado_cliente(
    texto: str,
    *,
    fora_horario: bool = False,
) -> ResultadoComunicadoCliente:
    """Avalia o comunicado do cliente offline em modo fail-closed (LGPD)."""
    limpo = (texto or "").strip()
    if not limpo:
        raise ValueError("Informe um comunicado para simular o envio.")
    mascarado = mascarar(limpo)
    tipos = tuple(sorted(set(mascarado.tipos_encontrados)))
    if not mascarado.ner_disponivel:
        return ResultadoComunicadoCliente(
            texto_mascarado=PLACEHOLDER_OMITIDO,
            tipos_dados_pessoais=tipos or ("NER_INDISPONIVEL",),
            requer_redirecionamento=True,
            fora_horario_comercial=fora_horario,
            ner_disponivel=False,
        )
    return ResultadoComunicadoCliente(
        texto_mascarado=mascarado.texto,
        tipos_dados_pessoais=tipos,
        requer_redirecionamento=bool(tipos),
        fora_horario_comercial=fora_horario,
        ner_disponivel=True,
    )


def render_painel_cliente(txt: dict, *, chave_prefixo: str) -> None:
    """Renderiza o Painel do Cliente (sem login) dentro de um expander isolado."""
    chave_texto = f"cliente_{chave_prefixo}_texto"
    chave_horario = f"cliente_{chave_prefixo}_fora_horario"
    chave_btn = f"cliente_{chave_prefixo}_enviar"
    chave_res = f"cliente_{chave_prefixo}_resultado"

    with st.expander(txt["client_panel_title"], expanded=False):
        st.caption(txt["client_panel_subtitle"])
        st.text_area(
            txt["client_panel_input_label"],
            placeholder=txt["client_panel_input_placeholder"],
            key=chave_texto,
            height=110,
        )
        col_toggle, col_btn = st.columns([2, 1], vertical_alignment="bottom")
        with col_toggle:
            fora_horario = st.toggle(
                txt["client_panel_after_hours_toggle"],
                value=False,
                key=chave_horario,
            )
        with col_btn:
            clicou = st.button(
                txt["client_panel_send_btn"],
                key=chave_btn,
                type="primary",
                width="stretch",
            )

        if clicou:
            bruto = str(st.session_state.get(chave_texto) or "").strip()
            if not bruto:
                render_estado("aviso", txt["client_panel_empty_warn"])
            else:
                st.session_state[chave_res] = analisar_comunicado_cliente(
                    bruto,
                    fora_horario=fora_horario,
                )

        resultado = st.session_state.get(chave_res)
        if isinstance(resultado, ResultadoComunicadoCliente):
            st.markdown(f"**{txt['client_panel_auto_reply_title']}**")
            render_estado("sucesso", txt["client_panel_auto_reply_body"])
            if resultado.fora_horario_comercial:
                render_estado("info", txt["client_panel_after_hours_notice"])
            if resultado.requer_redirecionamento:
                tipos_fmt = ", ".join(resultado.tipos_dados_pessoais)
                render_estado(
                    "aviso",
                    txt["client_panel_pii_redirect"].format(tipos=tipos_fmt),
                )
            st.caption(f"**{txt['client_panel_preview_label']}** {resultado.texto_mascarado}")
