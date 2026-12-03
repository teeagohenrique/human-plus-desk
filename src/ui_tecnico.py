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

import html

import streamlit as st

from src import repositorio
from src.adaptador_simulado import AdaptadorSimulado
from src.adaptador_transcricao import AdaptadorTranscricao, validar_arquivo_audio
from src.adaptador_tts import AdaptadorTTS, AdaptadorTTSSimulado
from src.mascara import PLACEHOLDER_OMITIDO, mascarar
from src.ui_cliente import (
    chave_nao_lidas_chamado,
    chave_turnos_chamado,
    registrar_turno_tecnico,
    render_painel_cliente,
)
from src.ui_comum import render_estado, rotulo_urgencia

_ORDEM_URG = {"alta": 0, "media": 1, "baixa": 2}
_STATUS_CONCLUIDA = "concluida"


def ordenar_ordens_tecnicas(ordens: list[dict]) -> list[dict]:
    """Ordena pendentes primeiro, depois por urgência confirmada por Marina e ID."""
    return sorted(
        ordens,
        key=lambda o: (
            0 if o.get("status") != _STATUS_CONCLUIDA else 1,
            _ORDEM_URG.get(str(o.get("urgencia") or "baixa"), 2),
            str(o.get("chamado_id") or ""),
        ),
    )


def montar_orientacao_tecnica(
    passos: list[str],
    *,
    modalidade: str = "suporte_orientado",
    lang: str = "PT",
    agente: str = "Lucas",
) -> str:
    """Constrói rascunho técnico a partir apenas dos passos marcados pela equipe."""
    itens = [p.strip() for p in passos if p and p.strip()]
    if not itens:
        return ""
    nome = (agente or "Lucas").strip().title()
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
            f"\n\nBest regards,\n{nome} — Guided Technical Support | Human + Desk"
            if lang.upper() == "EN"
            else f"\n\nAtenciosamente,\n{nome} — Suporte Técnico Orientado | Human + Desk"
        )
        return cab + "\n" + "\n".join(f"- {p}" for p in itens) + assinatura
    return cab + "\n" + "\n".join(f"- {p}" for p in itens)


def _mascarar_texto_tecnico_fail_closed(texto: str) -> tuple[str, bool]:
    """Mascara 100% do corpo (fail-closed LGPD) preservando a assinatura institucional."""
    encontrado = repositorio._RE_ASSINATURA_INSTITUCIONAL.search(texto)
    if not encontrado:
        mascarado = mascarar(texto)
        return (
            mascarado.texto if mascarado.ner_disponivel else PLACEHOLDER_OMITIDO,
            mascarado.ner_disponivel,
        )
    corpo = texto[: encontrado.start()].rstrip()
    assinatura = encontrado.group(1)
    if not corpo:
        return assinatura.lstrip(), True
    mascarado = mascarar(corpo)
    if not mascarado.ner_disponivel:
        return PLACEHOLDER_OMITIDO, False
    return f"{mascarado.texto.rstrip()}{assinatura}", True


def enviar_audio_simulado_ao_cliente(
    chave_prefixo: str,
    chamado_id: str,
    texto: str,
    *,
    adaptador: AdaptadorTTS | None = None,
) -> tuple[bytes, bool]:
    """Mascara o texto (fail-closed LGPD), sintetiza WAV simulado e registra turno na conversa."""
    limpo = (texto or "").strip()
    if not limpo:
        raise ValueError("Informe uma orientação antes de enviar o áudio.")
    texto_seguro, ner_disponivel = _mascarar_texto_tecnico_fail_closed(limpo)
    tts = adaptador if adaptador is not None else AdaptadorTTSSimulado()
    audio_wav = tts.sintetizar(texto_seguro, formato="wav")
    registrar_turno_tecnico(chave_prefixo, chamado_id, texto_seguro, audio_wav=audio_wav)
    st.session_state[chave_nao_lidas_chamado(chamado_id)] = 0
    return audio_wav, ner_disponivel


def processar_transcricao_aprovada(
    chave_prefixo: str,
    chamado_id: str,
    texto_revisado: str,
) -> tuple[str, bool]:
    """Mascara o texto revisado pelo técnico (fail-closed LGPD) e registra turno na conversa.

    Retorna `(texto_seguro, ner_disponivel)`. Nunca armazena binário nem infere emoção.
    """
    limpo = (texto_revisado or "").strip()
    if not limpo:
        raise ValueError("Informe o texto revisado antes de enviar.")
    texto_seguro, ner_disponivel = _mascarar_texto_tecnico_fail_closed(limpo)
    registrar_turno_tecnico(chave_prefixo, chamado_id, texto_seguro)
    return texto_seguro, ner_disponivel


def _render_bloco_audio_suporte(
    cid: str,
    txt: dict,
    *,
    adaptador: AdaptadorTranscricao | None = None,
) -> None:
    """Upload simulado de áudio com validação, revisão humana obrigatória e LGPD fail-closed."""
    with st.expander(txt["tech_audio_upload_label"], expanded=False):
        arquivo = st.file_uploader(
            txt["tech_audio_upload_label"],
            type=["wav", "mp3"],
            key=f"tec_audio_upload_{cid}",
            label_visibility="collapsed",
        )
        if arquivo is None:
            return
        conteudo = arquivo.getvalue() if hasattr(arquivo, "getvalue") else arquivo.read()
        valido, formato = validar_arquivo_audio(str(getattr(arquivo, "name", "")), conteudo)
        if not valido:
            render_estado("erro", txt["tech_audio_invalido"])
            return

        asr = adaptador if adaptador is not None else AdaptadorSimulado()
        texto_bruto = asr.transcrever(conteudo, formato)
        if not texto_bruto.strip():
            render_estado("aviso", txt["tech_audio_vazio_warn"])

        st.markdown(f"**{txt['tech_audio_transcricao_title']}**")
        chave_rev = f"tec_audio_revisao_{cid}"
        texto_revisado = st.text_area(
            txt["tech_audio_revisar_label"],
            value=texto_bruto,
            key=chave_rev,
            height=90,
        )
        if st.button(
            txt["tech_audio_aprovar_btn"],
            key=f"tec_audio_aprovar_{cid}",
            width="stretch",
            disabled=not str(texto_revisado).strip(),
        ):
            _, ner_ok = processar_transcricao_aprovada("lucas", cid, str(texto_revisado))
            st.session_state["ordem_ativa_cliente_lucas"] = cid
            if not ner_ok:
                render_estado("aviso", txt["tech_audio_ner_indisponivel"])
            render_estado("sucesso", txt["tech_audio_enviado"].format(id=cid))


def obter_ordem_ativa_sequencial(
    ordens: list[dict],
    ativo_id: str | None,
) -> tuple[dict | None, list[dict], list[dict]]:
    """Separa pendentes e concluídas de `suporte_orientado` e escolhe 1 ordem ativa por vez."""
    orientadas = [o for o in ordenar_ordens_tecnicas(ordens) if o.get("modalidade") == "suporte_orientado"]
    pendentes = [o for o in orientadas if o.get("status") != _STATUS_CONCLUIDA]
    concluidas = [o for o in orientadas if o.get("status") == _STATUS_CONCLUIDA]
    if not pendentes:
        return None, pendentes, concluidas
    if ativo_id:
        for ordem in pendentes:
            if str(ordem.get("chamado_id")) == ativo_id:
                return ordem, pendentes, concluidas
    return pendentes[0], pendentes, concluidas


def avancar_proxima_ordem_sequencial(pendentes: list[dict], atual_id: str) -> str | None:
    """Retorna o ID da próxima ordem pendente na sequência (ciclo ordenado por urgência)."""
    ids = [str(o.get("chamado_id")) for o in pendentes]
    if len(ids) <= 1:
        return ids[0] if ids else None
    try:
        idx = ids.index(atual_id)
    except ValueError:
        return ids[0]
    return ids[(idx + 1) % len(ids)]


def _render_linha_aberta_cliente(cid: str, txt: dict) -> None:
    """Sinalizador visual pulsante (Linha Aberta) quando o cliente envia nova mensagem."""
    chave_nl = chave_nao_lidas_chamado(cid)
    nao_lidas = int(st.session_state.get(chave_nl, 0) or 0)
    if nao_lidas <= 0:
        return
    turnos: list[dict] = st.session_state.get(chave_turnos_chamado("lucas", cid)) or []
    ultima_cli = next(
        (str(t.get("texto") or "") for t in reversed(turnos) if t.get("quem") == "cliente"),
        "",
    )
    previa = f"<div style='margin-top:4px;opacity:0.9;'>&ldquo;{html.escape(ultima_cli)}&rdquo;</div>" if ultima_cli else ""
    st.markdown(
        "<style>@keyframes hpdLinhaPulse{0%,100%{box-shadow:0 0 0 0 rgba(220,38,38,0.45);}"
        "50%{box-shadow:0 0 0 8px rgba(220,38,38,0);}}</style>"
        f'<div style="padding:10px 12px;border-radius:8px;margin:6px 0 10px 0;'
        f'background:rgba(220,38,38,0.12);border:1px solid rgba(220,38,38,0.45);'
        f'animation:hpdLinhaPulse 1.6s infinite;">'
        f'<strong>● {html.escape(txt["tech_linha_aberta"])}</strong> — '
        f'{html.escape(txt["tech_linha_aberta_msg"].format(n=nao_lidas))}'
        f'{previa}</div>',
        unsafe_allow_html=True,
    )
    if st.button(
        txt["tech_linha_aberta_marcar_lida"],
        key=f"tec_lida_{cid}",
        width="stretch",
    ):
        st.session_state[chave_nl] = 0


def _render_cartao_ordem(
    ordem: dict,
    modalidade: str,
    txt: dict,
    agente: str = "Lucas",
) -> None:
    lang = str(txt.get("lang_code", "PT"))
    cid = str(ordem["chamado_id"])
    urg = str(ordem.get("urgencia") or "baixa")
    janela = str(ordem.get("janela_prevista") or "—")
    concluida = ordem.get("status") == _STATUS_CONCLUIDA
    status_lbl = txt["tech_status_done"] if concluida else txt["tech_status_pending"]

    with st.container(border=True, key=f"ordem_tec_{cid}"):
        st.markdown(
            f"**`{cid}`** · {rotulo_urgencia(urg, txt)} · `{janela}` · *{status_lbl}*"
        )
        st.markdown(f"> {ordem.get('texto_mascarado') or '—'}")
        nota = str(ordem.get("nota_interna") or "").strip()
        if nota:
            st.caption(f"**{txt['internal_note_lbl']}:** {nota}")

        if modalidade == "suporte_orientado" and not concluida:
            _render_linha_aberta_cliente(cid, txt)

        passos = list(ordem.get("passos_sugeridos") or [])
        if concluida:
            orientacao = str(ordem.get("orientacao_tecnica") or "").strip()
            if orientacao:
                st.markdown(f"**{txt['tech_reply_lbl']}**")
                st.markdown(orientacao)
            st.caption(
                f"{txt['tech_status_done']}: {ordem.get('concluida_por') or '—'}"
                f" · {ordem.get('concluida_em') or '—'}"
            )
            return

        # --- Camada A: Execução técnica (interna, apenas equipe) ---
        confirmados = set(ordem.get("passos_selecionados") or [])
        selecionados: list[str] = []
        if passos:
            if modalidade == "suporte_orientado":
                st.markdown(f"**{txt['tech_layer_internal_title']}**")
            else:
                st.markdown(f"**{txt['tech_steps_title']}**")
            for idx, passo in enumerate(passos):
                if modalidade == "suporte_orientado":
                    c_chk, c_obs = st.columns([3.0, 2.0], gap="small")
                    with c_chk:
                        marcado = st.checkbox(
                            passo,
                            value=passo in confirmados,
                            key=f"tec_passo_{cid}_{idx}",
                        )
                    with c_obs:
                        st.text_input(
                            txt["tech_observacao_passo"],
                            key=f"tec_obs_{cid}_{idx}",
                            placeholder=txt["tech_observacao_placeholder"],
                            label_visibility="collapsed",
                        )
                else:
                    marcado = st.checkbox(
                        passo,
                        value=passo in confirmados,
                        key=f"tec_passo_{cid}_{idx}",
                    )
                if marcado:
                    selecionados.append(passo)

            if st.button(
                txt["tech_build_guidance_btn"],
                key=f"tec_montar_{cid}",
                width="stretch",
            ):
                rascunho_tec = montar_orientacao_tecnica(
                    selecionados or passos,
                    modalidade=modalidade,
                    lang=lang,
                    agente=agente,
                )
                st.session_state[f"tec_resp_{cid}"] = rascunho_tec

        # --- Camada B: Orientação ao cliente (comunicação externa) ---
        if modalidade == "suporte_orientado":
            st.markdown(f"**{txt['tech_layer_external_title']}**")
        chave_resp = f"tec_resp_{cid}"
        st.session_state.setdefault(chave_resp, str(ordem.get("orientacao_tecnica") or ""))
        texto_tec = st.text_area(
            txt["tech_reply_lbl"],
            key=chave_resp,
            height=120,
        )

        if modalidade == "suporte_orientado":
            col_env, col_audio = st.columns(2, gap="small")
            with col_env:
                if st.button(
                    txt["tech_send_client_btn"],
                    key=f"tec_enviar_cli_{cid}",
                    width="stretch",
                    disabled=not str(texto_tec).strip(),
                ):
                    texto_seguro, ner_ok = _mascarar_texto_tecnico_fail_closed(str(texto_tec).strip())
                    registrar_turno_tecnico("lucas", cid, texto_seguro)
                    st.session_state["ordem_ativa_cliente_lucas"] = cid
                    st.session_state[chave_nao_lidas_chamado(cid)] = 0
                    if not ner_ok:
                        render_estado("aviso", txt["tech_audio_ner_indisponivel"])
                    render_estado("sucesso", txt["tech_send_client_done"].format(id=cid))
            with col_audio:
                if st.button(
                    txt["tech_send_audio_btn"],
                    key=f"tec_enviar_audio_{cid}",
                    width="stretch",
                    disabled=not str(texto_tec).strip(),
                ):
                    _, ner_ok = enviar_audio_simulado_ao_cliente("lucas", cid, str(texto_tec))
                    st.session_state["ordem_ativa_cliente_lucas"] = cid
                    if not ner_ok:
                        render_estado("aviso", txt["tech_audio_ner_indisponivel"])
                    render_estado("sucesso", txt["tech_send_audio_done"].format(id=cid))
            _render_bloco_audio_suporte(cid, txt)

        if st.button(
            txt["tech_outcome_btn"],
            key=f"tec_concluir_{cid}",
            type="primary",
            width="stretch",
            disabled=not texto_tec.strip(),
        ):
            repositorio.registrar_conclusao_tecnica(
                cid,
                agente,
                str(texto_tec),
                passos_selecionados=selecionados,
            )
            st.session_state[chave_nao_lidas_chamado(cid)] = 0
            if modalidade == "suporte_orientado":
                st.session_state["tecnico_atendimento_ativo_id"] = None
            st.rerun()


def _render_atendimento_sequencial_orientado(
    ordens: list[dict],
    txt: dict,
    agente: str = "Lucas",
) -> str | None:
    """Exibe apenas UM chamado por vez na aba `suporte_orientado`, seguindo a ordem de Marina."""
    ativo_atual = st.session_state.get("tecnico_atendimento_ativo_id")
    ordem_ativa, pendentes, concluidas = obter_ordem_ativa_sequencial(ordens, ativo_atual)

    if not pendentes and not concluidas:
        st.caption(txt.get("tech_tab_empty", txt["tech_panel_empty"]))
        return None

    cid_ativo: str | None = None
    if ordem_ativa is None:
        render_estado("sucesso", txt["tech_all_done_orientado"])
    else:
        cid_ativo = str(ordem_ativa["chamado_id"])
        st.session_state["tecnico_atendimento_ativo_id"] = cid_ativo
        st.session_state["ordem_ativa_cliente_lucas"] = cid_ativo
        pos = next(
            (i + 1 for i, o in enumerate(pendentes) if str(o.get("chamado_id")) == cid_ativo),
            1,
        )
        col_prog, col_prox = st.columns([3.0, 1.4], vertical_alignment="center")
        with col_prog:
            st.caption(txt["tech_queue_progress"].format(atual=pos, total=len(pendentes)))
        with col_prox:
            if len(pendentes) > 1 and st.button(
                txt["tech_next_ticket_btn"],
                key=f"tec_prox_{cid_ativo}",
                width="stretch",
            ):
                prox_id = avancar_proxima_ordem_sequencial(pendentes, cid_ativo)
                st.session_state["tecnico_atendimento_ativo_id"] = prox_id
                st.session_state["ordem_ativa_cliente_lucas"] = prox_id
                st.rerun()
        _render_cartao_ordem(ordem_ativa, "suporte_orientado", txt, agente=agente)

    if concluidas:
        with st.expander(txt["tech_done_expander"].format(n=len(concluidas)), expanded=False):
            for ordem in concluidas:
                _render_cartao_ordem(ordem, "suporte_orientado", txt, agente=agente)
    return cid_ativo


def _render_lista_modalidade(
    ordens: list[dict],
    modalidade: str,
    txt: dict,
    agente: str = "Lucas",
) -> None:
    filtradas = [o for o in ordenar_ordens_tecnicas(ordens) if o.get("modalidade") == modalidade]
    if not filtradas:
        st.caption(txt.get("tech_tab_empty", txt["tech_panel_empty"]))
        return
    for ordem in filtradas:
        _render_cartao_ordem(ordem, modalidade, txt, agente=agente)


def tela_tecnico(txt: dict, agente: str = "Lucas") -> None:
    """Tela dedicada do Suporte Técnico Orientado (papel `tecnico` — Lucas).

    Reúne os KPIs da fila técnica, os chamados encaminhados pela Marina ordenados
    por prioridade validada (`Alta` -> `Média` -> `Baixa`), os Passos orientativos
    do Acervo e o Painel do Cliente (exclusivo deste perfil).
    """
    st.markdown(f'<span class="hpd-eyebrow">{txt["eyebrow_tecnico"]}</span>', unsafe_allow_html=True)
    st.title(txt["title_tecnico"])
    st.caption(txt["tech_panel_subtitle"])

    ordens: list[dict] = repositorio.listar_ordens_tecnicas()
    pendentes = [o for o in ordens if o.get("status") != _STATUS_CONCLUIDA]
    criticos = [o for o in pendentes if o.get("urgencia") == "alta"]
    concluidos = [o for o in ordens if o.get("status") == _STATUS_CONCLUIDA]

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
        qtd_or = sum(1 for o in ordens if o.get("modalidade") == "suporte_orientado")
        qtd_pr = sum(1 for o in ordens if o.get("modalidade") == "atendimento_presencial")
        aba_or, aba_pr = st.tabs([
            f"{txt['tech_tab_orientado']} ({qtd_or})",
            f"{txt['tech_tab_presencial']} ({qtd_pr})",
        ])
        with aba_or:
            _render_atendimento_sequencial_orientado(ordens, txt, agente=agente)
        with aba_pr:
            _render_lista_modalidade(ordens, "atendimento_presencial", txt, agente=agente)

    st.divider()
    ids_orientado = [
        str(o.get("chamado_id"))
        for o in ordenar_ordens_tecnicas(ordens)
        if o.get("modalidade") == "suporte_orientado"
    ]
    ordem_ativa = st.session_state.get("ordem_ativa_cliente_lucas")
    if ordem_ativa not in ids_orientado:
        ordem_ativa = ids_orientado[0] if ids_orientado else None
    if ordem_ativa:
        render_painel_cliente(
            txt,
            chave_prefixo="lucas",
            chamado_id=ordem_ativa,
            expandido=bool(st.session_state.get("ordem_ativa_cliente_lucas") == ordem_ativa),
        )
    else:
        render_painel_cliente(txt, chave_prefixo="lucas")
