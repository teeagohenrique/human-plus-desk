"""Painel do Cliente (simulação sem login próprio), exclusivo do perfil Técnico (Lucas).

Permite acompanhar e testar na prática a experiência do cliente:
- envio de comunicado simulado sem exigir tela de login do cliente;
- resposta automática sem identificação pessoal, e-mail ou telefone;
- aviso explícito de horário comercial;
- detecção offline de dados pessoais (LGPD) com redirecionamento para o setor
  responsável quando o relato contiver dados sensíveis/pessoais;
- conversa simulada por turnos vinculada a um `chamado_id` (resposta inicial
  da Marina + orientação técnica do Lucas + mensagens mascaradas do cliente +
  confirmação de resolução), mantida apenas em `st.session_state`.

Não grava no SQLite nem na auditoria operacional das decisões da analista.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime

import streamlit as st

from src import repositorio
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


def _agora_iso() -> str:
    return datetime.now(UTC).isoformat()


def chave_turnos_chamado(chave_prefixo: str, chamado_id: str | None) -> str:
    """Chave de sessão isolada por `chamado_id` para não misturar conversas."""
    if chamado_id:
        return f"cliente_{chave_prefixo}_{chamado_id}_turnos"
    return f"cliente_{chave_prefixo}_turnos"


def chave_nao_lidas_chamado(chamado_id: str) -> str:
    """Chave de sessão isolada com a contagem de mensagens do cliente não lidas pelo técnico."""
    return f"tecnico_mensagens_nao_lidas_{chamado_id}"


def registrar_mensagem_cliente_nao_lida(chamado_id: str) -> int:
    """Incrementa a contagem de mensagens do cliente aguardando leitura na Linha Aberta."""
    chave = chave_nao_lidas_chamado(chamado_id)
    novo = int(st.session_state.get(chave, 0)) + 1
    st.session_state[chave] = novo
    return novo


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


def carregar_turnos_iniciais(
    chamado_id: str,
    turnos: list[dict],
    *,
    resposta_marina: str | None = None,
    orientacao_lucas: str | None = None,
) -> list[dict]:
    """Pré-carrega turnos da Marina e do Lucas do SQLite somente se a lista estiver vazia."""
    if turnos:
        return turnos

    resp_m = resposta_marina
    quando_m = _agora_iso()
    if resp_m is None:
        try:
            ticket = repositorio.estado().get(chamado_id)
        except sqlite3.OperationalError:
            ticket = None
        if ticket and ticket.get("resposta_final"):
            resp_m = str(ticket["resposta_final"])
            quando_m = str(ticket.get("resolvido_em") or quando_m)
    if resp_m and resp_m.strip():
        turnos.append({
            "quem": "marina",
            "texto": resp_m.strip(),
            "quando": quando_m,
            "resolucao_confirmada": False,
        })

    ori_l = orientacao_lucas
    quando_l = _agora_iso()
    if ori_l is None:
        try:
            ordens_db = repositorio.listar_ordens_tecnicas()
        except sqlite3.OperationalError:
            ordens_db = []
        for ordem in ordens_db:
            if str(ordem.get("chamado_id")) == chamado_id and ordem.get("orientacao_tecnica"):
                ori_l = str(ordem["orientacao_tecnica"])
                quando_l = str(ordem.get("concluida_em") or quando_l)
                break
    if ori_l and ori_l.strip():
        turnos.append({
            "quem": "lucas",
            "texto": ori_l.strip(),
            "quando": quando_l,
            "resolucao_confirmada": False,
        })
    return turnos


def registrar_turno_tecnico(
    chave_prefixo: str,
    chamado_id: str,
    texto: str,
    *,
    audio_wav: bytes | None = None,
) -> dict | None:
    """Adiciona uma orientação técnica do Lucas (texto e/ou áudio WAV) à conversa do chamado."""
    limpo = (texto or "").strip()
    if not limpo:
        return None
    chave = chave_turnos_chamado(chave_prefixo, chamado_id)
    turnos: list[dict] = st.session_state.setdefault(chave, [])
    if not turnos:
        carregar_turnos_iniciais(chamado_id, turnos)
    if (
        turnos
        and turnos[-1].get("quem") == "lucas"
        and turnos[-1].get("texto") == limpo
        and turnos[-1].get("audio_wav") == audio_wav
    ):
        return turnos[-1]
    novo: dict = {
        "quem": "lucas",
        "texto": limpo,
        "quando": _agora_iso(),
        "resolucao_confirmada": False,
    }
    if audio_wav:
        novo["audio_wav"] = audio_wav
    turnos.append(novo)
    return novo


def confirmar_resolucao_cliente(turnos: list[dict], texto_confirmacao: str) -> bool:
    """Marca resolução confirmada no último turno do cliente (ou registra turno de confirmação)."""
    for turno in reversed(turnos):
        if turno.get("quem") == "cliente":
            turno["resolucao_confirmada"] = True
            return True
    turnos.append({
        "quem": "cliente",
        "texto": texto_confirmacao,
        "quando": _agora_iso(),
        "resolucao_confirmada": True,
    })
    return True


def _enviar_comunicado_cb(
    chave_texto: str,
    chave_horario: str,
    chave_res: str,
    chave_vazio: str,
    chave_turnos: str,
    registrar_turno: bool,
    chave_processado: str | None = None,
    chamado_id: str | None = None,
) -> None:
    """Callback seguro para processar envio e limpar o text_area sem StreamlitAPIException."""
    if chave_processado:
        st.session_state[chave_processado] = True
    bruto = str(st.session_state.get(chave_texto) or "").strip()
    if not bruto:
        st.session_state[chave_vazio] = True
        return
    st.session_state[chave_vazio] = False
    fora_horario = bool(st.session_state.get(chave_horario, False))
    resultado = analisar_comunicado_cliente(bruto, fora_horario=fora_horario)
    st.session_state[chave_res] = resultado
    if registrar_turno:
        turnos: list[dict] = st.session_state.setdefault(chave_turnos, [])
        turnos.append({
            "quem": "cliente",
            "texto": resultado.texto_mascarado,
            "quando": _agora_iso(),
            "resolucao_confirmada": False,
        })
        if chamado_id:
            registrar_mensagem_cliente_nao_lida(chamado_id)
    st.session_state[chave_texto] = ""


def _confirmar_resolucao_cb(
    chave_turnos: str,
    texto_confirmacao: str,
    chamado_id: str | None = None,
) -> None:
    turnos: list[dict] = st.session_state.setdefault(chave_turnos, [])
    confirmar_resolucao_cliente(turnos, texto_confirmacao)
    if chamado_id:
        registrar_mensagem_cliente_nao_lida(chamado_id)


def render_painel_cliente(
    txt: dict,
    *,
    chave_prefixo: str,
    chamado_id: str | None = None,
    expandido: bool = False,
) -> None:
    """Renderiza o Painel do Cliente (sem login) dentro de um expander isolado.

    Quando `chamado_id` é informado, exibe conversa por turnos vinculada a esse
    chamado (resposta da Marina + orientação do Lucas + mensagens mascaradas do
    cliente + confirmação de resolução), tudo apenas em `st.session_state`.
    """
    escopo = f"{chave_prefixo}_{chamado_id}" if chamado_id else chave_prefixo
    chave_texto = f"cliente_{escopo}_texto"
    chave_horario = f"cliente_{escopo}_fora_horario"
    chave_btn = f"cliente_{escopo}_enviar"
    chave_res = f"cliente_{escopo}_resultado"
    chave_vazio = f"cliente_{escopo}_vazio"
    chave_processado = f"cliente_{escopo}_processado_cb"
    chave_turnos = chave_turnos_chamado(chave_prefixo, chamado_id)
    chave_btn_resolucao = f"cliente_{escopo}_btn_resolucao"

    turnos: list[dict] = st.session_state.setdefault(chave_turnos, [])
    if chamado_id:
        carregar_turnos_iniciais(chamado_id, turnos)

    titulo = (
        f"{txt['client_panel_title']} · {chamado_id}"
        if chamado_id
        else txt["client_panel_title"]
    )
    with st.expander(titulo, expanded=expandido):
        st.caption(txt["client_panel_subtitle"])

        if chamado_id and turnos:
            st.markdown(f"**{txt['client_panel_conversa_title'].format(id=chamado_id)}**")
            for turno in turnos:
                quem = turno.get("quem")
                if quem == "marina":
                    lbl = txt["client_panel_turno_marina"]
                elif quem == "lucas":
                    lbl = txt["client_panel_turno_lucas"]
                else:
                    lbl = txt["client_panel_turno_cliente"]
                st.markdown(f"**{lbl}:** {turno.get('texto', '')}")
                if turno.get("audio_wav"):
                    st.caption(txt["client_panel_audio_caption"])
                    st.audio(turno["audio_wav"], format="audio/wav")
                if turno.get("resolucao_confirmada"):
                    st.caption(f"✓ {txt['client_panel_resolucao_confirmada']}")
            st.divider()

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
                on_click=_enviar_comunicado_cb,
                args=(
                    chave_texto,
                    chave_horario,
                    chave_res,
                    chave_vazio,
                    chave_turnos,
                    bool(chamado_id),
                    chave_processado,
                    chamado_id,
                ),
            )

        if clicou and not st.session_state.pop(chave_processado, False):
            bruto = str(st.session_state.get(chave_texto) or "").strip()
            if not bruto:
                st.session_state[chave_vazio] = True
            else:
                st.session_state[chave_vazio] = False
                resultado_envio = analisar_comunicado_cliente(bruto, fora_horario=bool(fora_horario))
                st.session_state[chave_res] = resultado_envio
                if chamado_id:
                    turnos.append({
                        "quem": "cliente",
                        "texto": resultado_envio.texto_mascarado,
                        "quando": _agora_iso(),
                        "resolucao_confirmada": False,
                    })
                    registrar_mensagem_cliente_nao_lida(chamado_id)

        if st.session_state.get(chave_vazio):
            render_estado("aviso", txt["client_panel_empty_warn"])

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

        if chamado_id:
            ja_confirmou = any(
                t.get("quem") == "cliente" and t.get("resolucao_confirmada")
                for t in turnos
            )
            if not ja_confirmou:
                st.button(
                    txt["client_panel_confirm_resolucao"],
                    key=chave_btn_resolucao,
                    width="stretch",
                    on_click=_confirmar_resolucao_cb,
                    args=(chave_turnos, txt["client_panel_confirm_resolucao"], chamado_id),
                )
            else:
                render_estado("sucesso", txt["client_panel_resolucao_sucesso"])
