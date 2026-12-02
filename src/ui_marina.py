"""Central de Atendimento (analista): fila, análise, decisão e resposta ao cliente.

Fluxo em três etapas por chamado:
  1. Análise  - texto mascarado, trechos-chave e Análise Contextual (hipóteses de apoio);
  2. Decisão  - interpretação do caso (com os trechos que a sustentam) e urgência real;
  3. Resposta - sugestão OARS (referência), registro de supervisão (somente leitura)
                e a resposta ao cliente, escrita pela analista.

A IA só sugere. Nada é enviado: a decisão e a resposta ficam registradas na auditoria.
"""
import html
import re

import streamlit as st

from src import acervo, auditoria, repositorio
from src.calibracao import carregar_config
from src.horarios import BancoHorarios, formatar_slot_horario
from src.llm import modelo_padrao_provider
from src.painel import (
    MODALIDADES,
    classificar_resposta,
    detalhes_supervisao,
    leituras_do_item,
    montar_fila,
    payload_decisao,
    rascunho_adaptado,
    sugerir_modalidade,
)
from src.percepcao import trechos_da_leitura
from src.redator import (
    _PLACEHOLDER,
    PEND_PRAZO,
    PEND_PRAZO_EN,
    PEND_PROVISORIA,
    formatar_sugestao_acervo,
    pendencias_abertas,
)
from src.simulador import gerar_chamados_simulados
from src.tema import render_card_cascata
from src.textos import I18N
from src.ui_comum import (
    CONFIG,
    LOG,
    avisos_limitacao_ia,
    fila_base,
    formatar_data_hora,
    linha_acervo,
    nome_sinal,
    render_estado,
    rotulo_origem_ia,
    rotulo_urgencia,
    topico_do_item,
    traduzir_hipotese_salva,
    traduzir_leitura,
    traduzir_palpite,
)
from src.ui_tecnico import enfileirar_ordem_tecnica

LEITURA_PROPRIA = "__propria__"
VISOES = ("fila", "critica", "finalizados")
MAX_CACHE_RASCUNHOS = 128


def _limitar_cache_rascunhos(cache: dict, limite: int = MAX_CACHE_RASCUNHOS) -> None:
    """Remove entradas mais antigas (FIFO) para evitar crescimento ilimitado em sessões longas."""
    while len(cache) > limite:
        cache.pop(next(iter(cache)))


# ---------------------------------------------------------------- estado e callbacks

def _ir_para_etapa(item_id: str, destino: str) -> None:
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id]["viu_chamado"] = True
        estados[item_id]["camada"] = destino
        estados[item_id]["aba_acervo_aberta"] = False
    st.session_state[f"camada_{item_id}"] = destino


def _ao_trocar_camada(item_id: str) -> None:
    estados = st.session_state.setdefault("estado_chamados", {})
    nova = st.session_state.get(f"camada_{item_id}")
    if item_id in estados and nova != "acervo":
        estados[item_id]["aba_acervo_aberta"] = False
        if nova in ("chamado", "decisao", "resposta"):
            estados[item_id]["camada"] = nova


def _sincronizar_leitura_livre(item_id: str) -> None:
    """Grava a interpretação livre no estado mesmo quando o botão Avançar
    dispara a rerun antes da etapa de decisão voltar a executar."""
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id]["leitura_livre"] = st.session_state.get(f"livre_ui_{item_id}", "")


def _lang_code() -> str:
    """Fonte única do idioma: o mesmo `lang_code` do dicionário entregue como `txt`."""
    lang = str(st.session_state.get("lang", "PT"))
    return str(I18N.get(lang, I18N["PT"]).get("lang_code", "PT"))


def _janela_simulada(topico, lang: str, cenario: int) -> str:
    """Janela formatada no idioma corrente para a simulação de prazo do Acervo."""
    est = acervo.estimar(topico, cenario)
    de_str = formatar_data_hora(est.previsto_de.isoformat(), lang=lang)
    ate_str = formatar_data_hora(est.previsto_ate.isoformat(), lang=lang)
    if lang.upper() == "EN":
        return f"{de_str} to {ate_str} ({est.minutos_min} to {est.minutos_max} min)"
    return f"{de_str} até {ate_str} ({est.minutos_min} a {est.minutos_max} min)"


def _solucao_acervo_no_idioma(topico, estado: dict, lang: str, txt: dict | None) -> str:
    """Reconstrói a solução gerada no idioma corrente sem perder os passos marcados."""
    marcacoes = estado.get("passos_simulados_ok")
    if marcacoes:
        passos = acervo.texto_topico(topico, "passos", lang)
        return gerar_texto_com_passos_marcados(topico, passos, marcacoes, idioma=lang, txt=txt)
    return str(acervo.texto_topico(topico, "solucao_provisoria", lang))


def _retraduzir_sugestao_acervo(item, estado: dict, txt: dict) -> None:
    """Atualiza a sugestão automática na troca de idioma; nunca sobrescreve edição humana."""
    lang = str(txt.get("lang_code", "PT"))
    gerada = estado.get("sugestao_acervo")
    if not gerada or estado.get("sugestao_acervo_lang") == lang:
        return
    topico_id = estado.get("acervo_topico_id")
    topico = acervo.obter_topico(topico_id) if topico_id else None
    if topico is None:
        return
    leitura_reg, _ = _leitura_para_registro(estado)
    chaves = {f"sug_ui_{item.id}_{sufixo}" for sufixo in {leitura_reg or "base", "base"}}
    if any(st.session_state.get(chave) not in (None, gerada) for chave in chaves):
        return  # a analista editou a caixa: a edição é soberana

    solucao = _solucao_acervo_no_idioma(topico, estado, lang, txt)
    texto = str(
        formatar_sugestao_acervo(
            item.triagem, solucao, idioma=lang, chamado_mascarado=item.texto_mascarado
        )
    )
    if estado.get(f"prazo_sim_{item.id}"):
        janela = _janela_simulada(topico, lang, int(estado.get("cenario_tempo_idx", 0)))
        texto = texto.replace(PEND_PRAZO, f"[{janela}]").replace(PEND_PRAZO_EN, f"[{janela}]")
    estado["sugestao_acervo"] = texto
    estado["sugestao_acervo_lang"] = lang
    for chave in chaves:
        st.session_state[chave] = texto


def _aplicar_acervo_na_sugestao(
    item,
    estado: dict,
    topico: acervo.Topico,
    solucao_override: str | None = None,
    prazo_override: str | None = None,
) -> str:
    """Injeta a solução provisória (e o prazo simulado, se clicado) na sugestão OARS."""
    idioma = _lang_code()
    solucao = (
        solucao_override
        if solucao_override is not None
        else (estado.get("solucao_simulada") or acervo.texto_topico(topico, "solucao_provisoria", idioma))
    )
    texto_estruturado = str(
        formatar_sugestao_acervo(
            item.triagem, solucao, idioma=idioma, chamado_mascarado=item.texto_mascarado
        )
    )
    prazo_efetivo = prazo_override if prazo_override is not None else estado.get(f"prazo_sim_{item.id}")
    if prazo_efetivo:
        texto_estruturado = texto_estruturado.replace(PEND_PRAZO, f"[{prazo_efetivo}]").replace(
            PEND_PRAZO_EN, f"[{prazo_efetivo}]"
        )
    estado["acervo_topico_id"] = topico.id
    estado["sugestao_acervo"] = texto_estruturado
    estado["sugestao_acervo_lang"] = idioma
    leitura_reg, _ = _leitura_para_registro(estado)
    for sufixo in {leitura_reg or "base", "base"}:
        st.session_state[f"sug_ui_{item.id}_{sufixo}"] = texto_estruturado
    return texto_estruturado


def _abrir_acervo(item, origem: str, parecer_idx: int | None = None) -> None:
    """Abre a aba do Acervo a partir da Análise Contextual ou do Registro e atualiza a sugestão OARS."""
    estado = _estado_item(item)
    topico, _ = topico_do_item(item)
    origem_valida = origem if origem in ("chamado", "decisao", "resposta") else estado.get("camada", "chamado")
    if origem_valida not in ("chamado", "decisao", "resposta"):
        origem_valida = "chamado"
    estado["viu_chamado"] = True
    estado["camada_origem_acervo"] = origem_valida
    estado["aba_acervo_aberta"] = True
    if parecer_idx is not None:
        clicados = set(estado.get("acervo_pareceres_clicados") or ())
        clicados.add(parecer_idx)
        estado["acervo_pareceres_clicados"] = clicados
    st.session_state[f"camada_{item.id}"] = "acervo"
    if topico is not None:
        _aplicar_acervo_na_sugestao(item, estado, topico)


def _voltar_do_acervo(item_id: str) -> None:
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        origem = estados[item_id].get("camada_origem_acervo") or "chamado"
        if origem not in ("chamado", "decisao", "resposta"):
            origem = "chamado"
        estados[item_id]["aba_acervo_aberta"] = False
        estados[item_id]["camada"] = origem
        st.session_state[f"camada_{item_id}"] = origem


def _ir_para_resposta_do_acervo(item) -> None:
    estado = _estado_item(item)
    topico, _ = topico_do_item(item)
    if topico is not None:
        _aplicar_acervo_na_sugestao(item, estado, topico)
    _ir_para_etapa(item.id, "resposta")


def _banco_horarios() -> BancoHorarios:
    banco = st.session_state.get("banco_horarios")
    if not isinstance(banco, BancoHorarios):
        banco = BancoHorarios()
        st.session_state["banco_horarios"] = banco
    return banco


def _criar_simulacao_e_resetar(provider: str, txt: dict) -> int:
    """Gera novas solicitações automáticas e reinicia toda a simulação (fila cheia)."""
    novos = gerar_chamados_simulados(quantidade=12)
    repositorio.resetar_simulacao(novos)
    modelo = modelo_padrao_provider(provider)
    # Sem histórico pessoal do cliente: a IA aprende apenas com padrões de frases.
    nova_fila = montar_fila(novos, {}, provider=provider, model=modelo)
    st.session_state["fila_simulada_dinamica"] = nova_fila
    st.session_state["estado_chamados"] = {}
    st.session_state["modalidades_auditadas"] = {}
    st.session_state["auditoria_itens_revisados"] = set()
    st.session_state["auditoria_modalidade_ativa"] = None
    st.session_state["chamados_vistos"] = set()
    st.session_state["fila_equipe_tecnica"] = []
    st.session_state["cache_rascunhos"] = {}
    st.session_state["visao_marina"] = None
    _banco_horarios().resetar()
    return len(nova_fila)


def _registrar_urgencia_ui(item_id: str, agente: str) -> None:
    """Grava a urgência escolhida, com agente e horário, e posiciona na fila FIFO de horários."""
    urgencia = st.session_state.get(f"urg_ui_{item_id}")
    if urgencia:
        repositorio.registrar_urgencia(item_id, urgencia, agente)
        pendentes = int(st.session_state.get("_pendentes_fila_atual", 1))
        _banco_horarios().registrar_classificacao(item_id, str(urgencia), pendentes_totais=max(1, pendentes))


def _selecionar_indicador(visao: str, quantidade: int) -> None:
    """Abre/fecha a visão do indicador e marca como visto (interrompe o pulso)."""
    st.session_state.setdefault("kpi_vistos", {})[visao] = quantidade
    st.session_state["visao_marina"] = None if st.session_state.get("visao_marina") == visao else visao


_RE_RESUMO_LINHA = re.compile(
    r"(?:^|\n|\s)(?:Resumindo|In summary)\s*:[^\n.!?]*(?:[.!?]|$)",
    re.IGNORECASE,
)
_RE_FRASE_PRAZO_PT = re.compile(
    r"(?P<esp>[ \t]*)[^\n.!?]*" + re.escape(PEND_PRAZO) + r"[^\n.!?]*\.?",
)
_RE_FRASE_PRAZO_EN = re.compile(
    r"(?P<esp>[ \t]*)[^\n.!?]*" + re.escape(PEND_PRAZO_EN) + r"[^\n.!?]*\.?",
)
_PASSOS_CASCATA_ORDEM = ("oars", "ctx", "solucao", "passos", "horario", "concluido")


def _limpar_sugestao_para_resposta(texto: str, *, modalidade: str = "suporte_orientado") -> str:
    """Remove o bloco 'Resumindo:' da sugestão inicial para manter a resposta ao cliente coesa.

    Quando a modalidade for `atendimento_presencial`, também remove perguntas de
    diagnóstico remoto (frases terminadas em '?'), mantendo acolhimento objetivo.
    O resumo estruturado continua disponível na aba Finalizados como opção expansível.
    """
    limpo = _RE_RESUMO_LINHA.sub("\n", texto or "")
    linhas = [re.sub(r"\s{2,}", " ", ln).strip() for ln in limpo.splitlines()]
    if modalidade == "atendimento_presencial":
        linhas = [ln for ln in linhas if ln and not ln.endswith("?")]
    return "\n\n".join(ln for ln in linhas if ln).strip()


def _anexar_assinatura_final(texto: str, agente: str, lang: str = "PT") -> str:
    """Anexa a assinatura padronizada uma única vez no momento do registro/envio."""
    corpo = (texto or "").strip()
    if not corpo:
        return corpo
    if "Human + Desk" in corpo:
        return corpo
    nome = (agente or "Marina").strip().title()
    if lang.upper() == "EN":
        rodape = (
            "Please let us know if you need any further assistance.\n\n"
            f"Best regards,\n{nome} — Support Analyst | Human + Desk"
        )
    else:
        rodape = (
            "Fico à disposição caso precise de qualquer apoio adicional.\n\n"
            f"Atenciosamente,\n{nome} — Analista de Suporte | Human + Desk"
        )
    return f"{corpo}\n\n{rodape}"


def _montar_complemento_solucao(solucao: str, lang: str = "PT") -> str:
    corpo = (solucao or "").strip().rstrip(".")
    if not corpo:
        return ""
    if lang.upper() == "EN":
        return f"As a temporary workaround while we work on the permanent fix: {corpo}."
    return f"Como medida provisória enquanto atuamos na solução definitiva: {corpo}."


def _montar_complemento_passos(passos: list[str], lang: str = "PT") -> str:
    itens = [p.strip() for p in passos if p and p.strip()]
    if not itens:
        return ""
    cabecalho = (
        "To help move forward smoothly, please follow these steps:"
        if lang.upper() == "EN"
        else "Para facilitar os próximos passos, orientamos:"
    )
    return cabecalho + "\n" + "\n".join(f"- {p}" for p in itens)


def _montar_complemento_horario(janela: str, modalidade: str, lang: str = "PT") -> str:
    """Formata a frase de previsão de horário conforme a modalidade do serviço."""
    if modalidade == "atendimento_presencial":
        if lang.upper() == "EN":
            return f"The technician's estimated arrival window at your location is {janela}."
        return f"A previsão de chegada do técnico até você está estimada para {janela}."
    if lang.upper() == "EN":
        return f"The estimated resolution window for your case is {janela}."
    return f"A previsão de solução do seu caso está estimada para {janela}."


def _aplicar_complemento_na_resposta(atual: str, trecho: str, *, tipo: str) -> str:
    """Insere ou substitui um complemento na resposta da analista sem bagunça nem duplicidade."""
    base = (atual or "").strip()
    bloco = (trecho or "").strip()
    if not bloco:
        return base
    if tipo == "solucao":
        if PEND_PROVISORIA in base:
            return base.replace(PEND_PROVISORIA, bloco).strip()
        if bloco in base:
            return base
        return f"{base}\n\n{bloco}".strip() if base else bloco
    if tipo == "prazo":
        if PEND_PRAZO in base:
            return _RE_FRASE_PRAZO_PT.sub(lambda m: f"{m.group('esp')}{bloco}", base).strip()
        if PEND_PRAZO_EN in base:
            return _RE_FRASE_PRAZO_EN.sub(lambda m: f"{m.group('esp')}{bloco}", base).strip()
        if bloco in base:
            return base
        return f"{base}\n\n{bloco}".strip() if base else bloco
    if bloco in base:
        return base
    return f"{base}\n\n{bloco}".strip() if base else bloco


def _definir_passo_cascata(item_id: str, destino: str) -> None:
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados and destino in _PASSOS_CASCATA_ORDEM:
        estados[item_id]["passo_cascata"] = destino


def _usar_sugestao(chave_sugestao: str, chave_resposta: str, item_id: str | None = None) -> None:
    """Leva a sugestão OARS limpa (sem 'Resumindo:') para a resposta e avança à Análise Contextual."""
    sugestao = _limpar_sugestao_para_resposta(str(st.session_state.get(chave_sugestao) or ""))
    atual = str(st.session_state.get(chave_resposta) or "").strip()
    estados = st.session_state.setdefault("estado_chamados", {})
    if sugestao and sugestao not in atual:
        novo = f"{atual}\n\n{sugestao}".strip() if atual else sugestao
    else:
        novo = atual or sugestao
    st.session_state[chave_resposta] = novo
    if item_id and item_id in estados:
        estados[item_id]["usou_sugestao"] = True
        estados[item_id]["decidiu_sugestao_oars"] = "incorporar"
        estados[item_id]["passo_cascata"] = "ctx"
        estados[item_id]["resposta"] = novo


def _dispensar_sugestao(item_id: str) -> None:
    """Dispensa a sugestão OARS inicial e avança à Análise Contextual."""
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id]["usou_sugestao"] = False
        estados[item_id]["decidiu_sugestao_oars"] = "dispensar"
        estados[item_id]["passo_cascata"] = "ctx"


def _incorporar_trecho_na_resposta(
    chave_resposta: str,
    trecho: str,
    item_id: str,
    etapa_key: str,
    proximo_passo: str | None = None,
) -> None:
    atual = str(st.session_state.get(chave_resposta) or "")
    novo = _aplicar_complemento_na_resposta(atual, trecho, tipo=etapa_key)
    st.session_state[chave_resposta] = novo
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id]["resposta"] = novo
        estados[item_id].setdefault("etapas_acervo_status", {})[etapa_key] = "incorporar"
        if proximo_passo in _PASSOS_CASCATA_ORDEM:
            estados[item_id]["passo_cascata"] = proximo_passo


def _incorporar_prazo_na_resposta(
    chave_resposta: str,
    janela: str,
    item_id: str,
    *,
    modalidade: str = "suporte_orientado",
    lang: str = "PT",
) -> None:
    atual = str(st.session_state.get(chave_resposta) or "")
    frase = _montar_complemento_horario(janela, modalidade, lang=lang)
    novo = _aplicar_complemento_na_resposta(atual, frase, tipo="prazo")
    st.session_state[chave_resposta] = novo
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id]["resposta"] = novo
        estados[item_id][f"prazo_sim_{item_id}"] = janela
        estados[item_id].setdefault("etapas_acervo_status", {})["prazo"] = "incorporar"
        estados[item_id]["passo_cascata"] = "concluido"


def _dispensar_etapa_acervo(
    item_id: str, etapa_key: str, proximo_passo: str | None = None
) -> None:
    estados = st.session_state.setdefault("estado_chamados", {})
    if item_id in estados:
        estados[item_id].setdefault("etapas_acervo_status", {})[etapa_key] = "dispensar"
        if proximo_passo in _PASSOS_CASCATA_ORDEM:
            estados[item_id]["passo_cascata"] = proximo_passo


def _rotulo_modalidade(chave: str, txt: dict) -> str:
    return (
        str(txt["modalidade_presencial"])
        if chave == "atendimento_presencial"
        else str(txt["modalidade_orientado"])
    )


def _modalidade_efetiva(item) -> str:
    auditadas = st.session_state.get("modalidades_auditadas", {})
    return str(auditadas.get(item.id) or sugerir_modalidade(item))


def _estado_item(item) -> dict:
    estados: dict = st.session_state.setdefault("estado_chamados", {})
    if item.id not in estados:
        estados[item.id] = {
            "camada": "chamado",
            "viu_chamado": False,
            "leitura": None,
            "leitura_livre": "",
            "urgencia": None,
            "resposta": "",
            "aba_acervo_aberta": False,
            "camada_origem_acervo": "chamado",
            "acervo_topico_id": None,
            "sugestao_acervo": None,
            "sugestao_acervo_lang": None,
            "usou_sugestao": False,
            "cenario_tempo_idx": 0,
        }
        st.session_state.setdefault(f"camada_{item.id}", "chamado")
    estado: dict = estados[item.id]
    return estado


def _leitura_para_registro(estado: dict) -> tuple[str | None, str | None]:
    """(interpretação padronizada, interpretação livre) como serão gravadas."""
    if estado["leitura"] == LEITURA_PROPRIA:
        return None, estado["leitura_livre"] or None
    return estado["leitura"], None


# ---------------------------------------------------------------- indicadores

def _render_indicadores(
    txt: dict,
    total: int,
    qtd_fila: int,
    qtd_critica: int,
    qtd_final: int,
    *,
    bloquear_filas: bool = False,
) -> str | None:
    """Três blocos clicáveis; o que tem novidade pulsa suavemente até ser aberto.

    Quando `bloquear_filas=True` (triagem inicial pendente), trava os botões de
    `Na fila` e `Prioridade crítica` para garantir o passo a passo, mantendo
    `Finalizados` sempre acessível para consulta.
    """
    visao = st.session_state.get("visao_marina")
    if visao not in VISOES:
        visao = None
    if bloquear_filas and visao in ("fila", "critica"):
        visao = None
        st.session_state["visao_marina"] = None
    vistos = st.session_state.setdefault("kpi_vistos", {})
    pct = round(qtd_final / total * 100) if total else 0

    blocos = (
        ("fila", txt["kpi_pending"], qtd_fila, str(qtd_fila),
         txt["kpi_of_queue"].format(n=total), "btn_open_queue", "btn_hide_queue"),
        ("critica", txt["kpi_high"], qtd_critica, str(qtd_critica),
         txt["kpi_priority"], "btn_open_critical", "btn_hide_critical"),
        ("finalizados", txt["kpi_done"], qtd_final, f"{pct}%",
         txt["kpi_registered"].format(n=qtd_final), "btn_open_resolved", "btn_hide_resolved"),
    )

    coluna_titulo, *colunas = st.columns([2.0, 1.05, 1.05, 1.05], gap="medium")
    with coluna_titulo:
        st.markdown(f'<span class="hpd-eyebrow">{txt["eyebrow_marina"]}</span>', unsafe_allow_html=True)
        st.title(txt["title_marina"])

    for coluna, (chave, rotulo, qtd, valor, sub, abrir, ocultar) in zip(colunas, blocos):
        bloqueado = bloquear_filas and chave in ("fila", "critica")
        pulsa = not bloqueado and qtd > 0 and vistos.get(chave) != qtd
        classes = "bento-kpi" + (" pulse-alert" if pulsa else "") + (" kpi-selected" if visao == chave else "")
        ponto = '<span class="kpi-dot-new"></span>' if pulsa else ""
        with coluna:
            st.markdown(
                f'<div class="{classes}"><div class="bento-kpi-label">{rotulo}{ponto}</div>'
                f'<div class="bento-kpi-val">{valor}</div>'
                f'<div class="bento-kpi-sub">{sub}</div></div>',
                unsafe_allow_html=True,
            )
            st.button(
                txt[ocultar] if visao == chave else txt[abrir],
                key=f"btn_kpi_{chave}", width="stretch",
                disabled=bloqueado,
                help=txt["triage_lock_hint"] if bloqueado else None,
                on_click=_selecionar_indicador, args=(chave, qtd),
            )
    return visao


# ---------------------------------------------------------------- blocos reutilizáveis

def _render_supervisao(
    txt: dict,
    d: dict,
    chave_unica: str,
    subtitulo: str | None = None,
    item=None,
    camada_origem: str = "resposta",
) -> None:
    """Registro de supervisão (somente leitura) com exibição em cascata.

    Recebe o mesmo pacote gravado por `detalhes_supervisao`; campos ausentes em
    registros antigos são tratados sem erro.
    """
    niveis = txt["niveis"]
    ia = niveis.get(d.get("urgencia_ia"), "—")
    humano = d.get("urgencia_analista")
    if d.get("leitura"):
        leitura_desc = traduzir_leitura(d["leitura"], txt)
    elif d.get("leitura_livre"):
        leitura_desc = f"✎ {d['leitura_livre']}"
    else:
        leitura_desc = txt["sup_reading_none"]

    titulo_urg = (
        txt["sup_urg_set"].format(ia=ia, humano=niveis.get(humano, humano))
        if humano
        else txt["sup_urg_pending"].format(ia=ia)
    )
    itens_sup = [
        {
            "titulo": titulo_urg,
            "badge": txt["triage"],
            "detalhe": f"{txt['sup_reading']}: {leitura_desc}",
        }
    ]
    hipoteses = d.get("hipoteses") or []
    topico_ac = topico_do_item(item)[0] if item is not None else None
    clicados = set(_estado_item(item).get("acervo_pareceres_clicados") or ()) if item is not None else set()

    for indice, h in enumerate(hipoteses):
        ev_texto = " | ".join(
            f"{nome_sinal(e['sinal'], txt)}: “{e['trecho']}”"
            for e in h.get("evidencias", [])
        )
        extra = linha_acervo(h.get("acervo_topico_id"), h.get("acervo_palavras"), txt)
        if extra:
            ev_texto = f"{ev_texto} | {extra}" if ev_texto else extra
        bloco_hip: dict = {
            "titulo": traduzir_hipotese_salva(h["hipotese"], len(h.get("evidencias", [])), txt),
            "badge": niveis.get(h["confianca"], h["confianca"]),
            "detalhe": ev_texto,
        }
        if item is not None and topico_ac is not None:
            chave_btn = f"abrir_acervo_3_{item.id}" if indice == 0 else f"abrir_acervo_3_{item.id}_{indice}"
            bloco_hip["button"] = {
                "label": txt["acervo_open_btn_sup"],
                "key": chave_btn,
                "active": indice in clicados,
                "on_click": _abrir_acervo,
                "args": (item, camada_origem, indice),
            }
        itens_sup.append(bloco_hip)
    if item is not None and topico_ac is not None and not hipoteses:
        itens_sup[0]["button"] = {
            "label": txt["acervo_open_btn_sup"],
            "key": f"abrir_acervo_3_{item.id}",
            "active": 0 in clicados,
            "on_click": _abrir_acervo,
            "args": (item, camada_origem, 0),
        }

    render_card_cascata(
        txt["box_supervision"],
        itens_sup,
        chave_unica=chave_unica,
        vazio=txt["sup_no_hyp"],
        subtitulo=subtitulo,
    )


# ---------------------------------------------------------------- finalizados

def _render_finalizados(itens: list, estado_db: dict, txt: dict) -> None:
    """Chamados finalizados: como a mensagem chegou ao cliente, com data, hora e supervisão."""
    intencoes, decisoes = txt["intencoes"], txt["decisoes"]
    por_id = {i.id: i for i in itens}
    ids = [
        cid for cid, tk in sorted(estado_db.items(), key=lambda par: par[1].get("resolvido_em") or "", reverse=True)
        if tk.get("status") == "concluido"
    ]
    if not ids:
        render_estado("vazio", txt["fin_empty"], titulo=txt["kpi_done"])
        return

    esquerda, direita = st.columns([1.0, 2.1], gap="large")
    with esquerda, st.container(border=True, key="fila_bento_card"):
        st.markdown(f"##### {txt['kpi_done']} ({len(ids)})")
        ativo = st.session_state.get("chamado_concluido_ativo")
        if ativo not in ids:
            ativo = ids[0]
        # Reatribuição explícita força set_value=True no frontend (bolinha sempre marcada).
        st.session_state["chamado_concluido_ativo"] = ativo
        rotulos = {}
        for cid in ids:
            ref = por_id.get(cid)
            categoria = intencoes.get(ref.triagem.intencao, ref.triagem.intencao) if ref else "—"
            rotulos[cid] = f"✓ {cid} · {categoria}"
        escolhido = st.radio(
            txt["kpi_done"], ids, format_func=rotulos.get,
            label_visibility="collapsed", key="chamado_concluido_ativo",
        )

    tk = estado_db.get(escolhido, {})
    ref = por_id.get(escolhido)
    decisao_evento = next(
        (e for e in reversed(repositorio.eventos(chamado_id=escolhido)) if e["acao"] == "decisao"), None
    )
    d = (decisao_evento or {}).get("detalhes", {})
    quando = formatar_data_hora(tk.get("resolvido_em"), lang=txt.get("lang_code", "PT"))
    urgencia = tk.get("urgencia_confirmada") or d.get("urgencia_analista") or (ref.triagem.urgencia if ref else "baixa")
    decisao = decisoes.get(d.get("decisao"), "—")
    categoria = intencoes.get(ref.triagem.intencao, ref.triagem.intencao) if ref else "—"

    with direita:
        st.markdown(f"#### `{escolhido}` · {categoria} &nbsp;·&nbsp; ✓ **{txt['kpi_done']}**")
        st.caption(txt["fin_meta"].format(
            quando=quando, analista=tk.get("resolvido_por") or "—",
            urgencia=rotulo_urgencia(urgencia, txt), decisao=decisao,
        ))

        with st.container(border=True, key="caixa_resposta"):
            st.markdown(f"**{txt['fin_delivered']}**")
            st.caption(f"{txt['fin_logged']}: **{quando}**")
            resposta_exibida = tk.get("resposta_final") or d.get("resposta_anterior")
            if resposta_exibida:
                st.markdown(f'<div class="msg-sent-box">{html.escape(resposta_exibida)}</div>', unsafe_allow_html=True)
            else:
                render_estado("info", txt["fin_no_reply"])

        with st.container(border=True):
            st.markdown(f'<span class="hpd-eyebrow">{txt["lgpd_badge"]}</span>', unsafe_allow_html=True)
            st.markdown(f"**{txt['fin_customer_msg']}**")
            st.markdown(f"> {tk.get('texto_mascarado') or '—'}")

        if d:
            with st.expander(txt["fin_summary_expander"], expanded=False):
                leitura_salva = d.get("leitura") or "—"
                if leitura_salva != "—":
                    leitura_salva = traduzir_leitura(str(leitura_salva), txt)
                st.markdown(
                    f"- **{txt['col_decision']}:** {decisao}\n"
                    f"- **{txt['col_urgency']}:** {rotulo_urgencia(urgencia, txt)}\n"
                    f"- **{txt['col_reading']}:** {leitura_salva}"
                )
            _render_supervisao(txt, d, chave_unica=f"sup_fin_{escolhido}")
            if d.get("rascunho_ia"):
                with st.expander(txt["fin_suggestion_ia"]):
                    st.write(d["rascunho_ia"])


# ---------------------------------------------------------------- fila

def _render_fila(base: list, visao: str, txt: dict, urgencia_efetiva):
    """Coluna da fila. Devolve o chamado selecionado, ou None se não houver itens."""
    intencoes = txt["intencoes"]
    with st.container(border=True, key="fila_bento_card"):
        titulo = txt["kpi_high"] if visao == "critica" else txt["kpi_pending"]
        with st.container(horizontal_alignment="center"):
            st.markdown(f"##### {txt['queue']} · {titulo}")
        fila = base
        if visao == "fila":
            filtro = st.pills(
                txt["filter_label"], options=["todas", "alta", "media", "baixa"], default="todas",
                format_func=lambda k: txt["all"] if k == "todas" else rotulo_urgencia(k, txt),
                label_visibility="collapsed", key="filtro_urgencia",
            )
            if filtro not in (None, "todas"):
                fila = [i for i in base if urgencia_efetiva(i) == filtro]
        if not fila:
            render_estado("vazio", txt["empty_filter"], titulo=txt["queue"])
            return None
        ids_fila = [i.id for i in fila]
        chamados_vistos: set[str] = st.session_state.setdefault("chamados_vistos", set())
        ativo = st.session_state.get("chamado_ativo_fila")
        if ativo not in ids_fila:
            ativo = ids_fila[0]
        # Reatribuição explícita força set_value=True no frontend (bolinha sempre marcada)
        # e mantém o rótulo estável (a seta → é desenhada pelo CSS no item selecionado).
        st.session_state["chamado_ativo_fila"] = ativo
        chamados_vistos.add(str(ativo))
        rotulos = {
            i.id: (
                f"{':violet[●] ' if i.id not in chamados_vistos else ''}"
                f"{rotulo_urgencia(urgencia_efetiva(i), txt)} {i.id} · "
                f"{intencoes.get(i.triagem.intencao, i.triagem.intencao)}"
            )
            for i in fila
        }
        escolhido = st.radio(
            txt["queue"], list(rotulos), format_func=rotulos.get,
            label_visibility="collapsed", key="chamado_ativo_fila",
        )
        chamados_vistos.add(escolhido)
    return next(i for i in fila if i.id == escolhido)


# ---------------------------------------------------------------- etapas

def _render_auditoria_modalidades(fila_completa: list, txt: dict, agente: str) -> bool:
    """Etapa 1 inicial: caixa única neutra de triagem humana (sem ordenação pela IA).

    Enquanto houver chamados pendentes de triagem, todos ficam em uma única caixa
    em ordem neutra (por ID). Somente após Marina confirmar urgência e modalidade
    é que os chamados aparecem agrupados nas duas modalidades.
    """
    niveis = txt["niveis"]
    modalidade_ativa = st.session_state.get("auditoria_modalidade_ativa")
    auditadas: dict[str, str] = st.session_state.setdefault("modalidades_auditadas", {})
    revisados: set[str] = st.session_state.setdefault("auditoria_itens_revisados", set())

    # Ordem neutra (por ID): evita que o palpite da IA defina o que Marina vê primeiro.
    ordenados_neutro = sorted(fila_completa, key=lambda x: x.id)
    pendentes_triagem = [i for i in ordenados_neutro if i.id not in revisados]

    if modalidade_ativa not in (*MODALIDADES, "__triagem_unica__"):
        if pendentes_triagem:
            st.markdown(f"#### {txt['triage_inbox_title']}")
            st.caption(txt["triage_inbox_desc"])
            with st.container(border=True):
                st.markdown(f"**{txt['triage_inbox_pending'].format(n=len(pendentes_triagem))}**")
                if st.button(
                    txt["triage_inbox_btn"],
                    key="abrir_triagem_unica",
                    type="primary",
                    width="stretch",
                ):
                    st.session_state["auditoria_modalidade_ativa"] = "__triagem_unica__"
                    st.rerun()
            return False

        # Todos triados: agora sim mostra os grupos validados por Marina.
        render_estado("sucesso", txt["triage_done_banner"])
        c1, c2 = st.columns(2, gap="medium")
        for col, mod_key, desc_key in (
            (c1, "suporte_orientado", "modalidade_orientado_desc"),
            (c2, "atendimento_presencial", "modalidade_presencial_desc"),
        ):
            qtd = sum(1 for i in fila_completa if _modalidade_efetiva(i) == mod_key)
            with col, st.container(border=True, height="stretch"):
                st.markdown(f"**{_rotulo_modalidade(mod_key, txt)}**")
                st.caption(txt[desc_key])
                st.caption(txt["modalidade_count_label"].format(n=qtd))
                if st.button(
                    txt["modalidade_open_btn"],
                    key=f"abrir_mod_{mod_key}",
                    width="stretch",
                ):
                    st.session_state["auditoria_modalidade_ativa"] = mod_key
                    st.rerun()
        return False

    if modalidade_ativa == "__triagem_unica__":
        itens_mod = ordenados_neutro
        pendentes_mod = pendentes_triagem
        titulo_auditoria = txt["triage_inbox_title"]
    else:
        itens_mod = [i for i in ordenados_neutro if _modalidade_efetiva(i) == modalidade_ativa]
        pendentes_mod = [i for i in itens_mod if i.id not in revisados]
        titulo_auditoria = _rotulo_modalidade(str(modalidade_ativa), txt)

    if st.button(txt["modalidade_back_boxes"], key="voltar_modalidades"):
        st.session_state["auditoria_modalidade_ativa"] = None
        st.rerun()

    st.markdown(f"#### {titulo_auditoria}")
    if not pendentes_mod:
        render_estado("sucesso", txt["modalidade_done"])
        return True

    total = len(itens_mod)
    atual_pos = total - len(pendentes_mod) + 1
    item = pendentes_mod[0]
    estado = _estado_item(item)
    t = item.triagem
    sug_mod = sugerir_modalidade(item)

    st.caption(txt["modalidade_audit_progress"].format(atual=atual_pos, total=total))
    with st.container(border=True):
        st.markdown(f'<span class="hpd-eyebrow">{txt["lgpd_badge"]}</span>', unsafe_allow_html=True)
        st.markdown(f"> {item.texto_mascarado}")

        col_urg, col_mod = st.columns([0.9, 1.4], gap="medium")
        with col_urg:
            # Sem ancoragem: mostra o rótulo neutro primeiro; só revela a sugestão da IA após a escolha.
            lbl_urg = (
                txt["urg_lbl"].format(sug=niveis[t.urgencia])
                if estado["urgencia"] is not None
                else txt["col_urgency"]
            )
            urg_escolhida = st.pills(
                lbl_urg,
                options=["alta", "media", "baixa"],
                default=estado["urgencia"],
                format_func=lambda k: rotulo_urgencia(k, txt),
                key=f"urg_ui_{item.id}",
                wrap=True,
            )
            estado["urgencia"] = urg_escolhida
        with col_mod:
            mod_salva = auditadas.get(item.id)
            lbl_mod = (
                txt["modalidade_lbl"].format(sug=_rotulo_modalidade(sug_mod, txt))
                if mod_salva is not None
                else txt["modalidade_section_title"]
            )
            mod_escolhida = st.pills(
                lbl_mod,
                options=list(MODALIDADES),
                default=mod_salva,
                format_func=lambda k: _rotulo_modalidade(k, txt),
                key=f"mod_ui_{item.id}",
                wrap=True,
            )

        if urg_escolhida is None:
            render_estado("info", txt["modalidade_need_urg"])

        if st.button(
            txt["modalidade_save_next"],
            type="primary",
            width="stretch",
            key=f"salvar_mod_{item.id}",
            disabled=(urg_escolhida is None or mod_escolhida is None),
        ):
            repositorio.registrar_urgencia(item.id, str(urg_escolhida), agente)
            estado["urgencia_confirmada_etapa1"] = True
            _banco_horarios().registrar_classificacao(
                item.id, str(urg_escolhida), pendentes_totais=max(1, len(fila_completa))
            )
            auditadas[item.id] = str(mod_escolhida)
            revisados.add(item.id)
            estado["viu_chamado"] = True
            st.rerun()
    return True


def _etapa_analise(item, txt: dict, agente: str = "Marina") -> None:
    t, niveis = item.triagem, txt["niveis"]
    estado = _estado_item(item)
    auditadas: dict[str, str] = st.session_state.setdefault("modalidades_auditadas", {})
    sug_mod = sugerir_modalidade(item)

    with st.container(border=True):
        st.markdown(f'<span class="hpd-eyebrow">{txt["lgpd_badge"]}</span>', unsafe_allow_html=True)
        st.markdown(f"> {item.texto_mascarado}")

        col_urg, col_mod = st.columns([0.9, 1.4], gap="medium")
        with col_urg:
            estado["urgencia"] = st.pills(
                txt["urg_lbl"].format(sug=niveis[t.urgencia]),
                options=["alta", "media", "baixa"],
                default=estado["urgencia"],
                format_func=lambda k: rotulo_urgencia(k, txt),
                key=f"urg_ui_{item.id}",
                on_change=_registrar_urgencia_ui,
                args=(item.id, agente),
                wrap=True,
            )
            if estado["urgencia"] is None:
                render_estado("info", txt["urg_hint"])
        with col_mod:
            mod_escolhida = st.pills(
                txt["modalidade_lbl"].format(sug=_rotulo_modalidade(sug_mod, txt)),
                options=list(MODALIDADES),
                default=auditadas.get(item.id, sug_mod),
                format_func=lambda k: _rotulo_modalidade(k, txt),
                key=f"mod_ui_{item.id}",
                wrap=True,
            )
            if mod_escolhida:
                auditadas[item.id] = str(mod_escolhida)

    with st.container(key="cta_step_1"):
        st.button(txt["go_2"], type="primary", width="stretch", key=f"go2_{item.id}",
                  on_click=_ir_para_etapa, args=(item.id, "decisao"))




def gerar_texto_com_passos_marcados(topico, passos, passos_marcados, idioma="PT", txt=None) -> str:
    """Gera o texto do 'Simular melhor resposta' a partir dos passos marcados.

    Usa SOMENTE os passos marcados, respeitando as regras de cada passo:
      - passo 1: as quedas também afetam outros usuários;
      - passo 2: acesso pelo portal web seguro, sem VPN;
      - passo 3: rede alternativa só se permitido pela política; nunca credenciais;
      - passo 4: encaminhado à equipe de redes com os horários das quedas.
    """
    pt = {
        1: "Identificamos que as quedas também afetam outros usuários.",
        2: "Como medida alternativa, orientamos o acesso aos sistemas pelo portal web seguro, sem utilização de VPN.",
        3: "Sugerimos uma rede alternativa, se permitido pela política da organização.",
        4: "O problema já foi encaminhado à equipe de redes, juntamente com os horários das interrupções, para análise.",
    }
    en = {
        1: "We identified that the outages also affect other users.",
        2: "As an alternative measure, we guided access to the systems via the secure web portal, without using VPN.",
        3: "We suggest an alternative network, if permitted by the organization's policy.",
        4: "The issue has already been forwarded to the network team, along with the outage times, for analysis.",
    }
    idioma_norm = idioma.upper()
    labels = pt if idioma_norm == "PT" else en
    marcacoes = (
        passos_marcados.get(topico.id, {})
        if isinstance(passos_marcados, dict) and topico.id in passos_marcados
        else (passos_marcados or {})
    )
    partes = []
    for indice in range(1, len(passos) + 1):
        if marcacoes.get(indice, False):
            frase = labels.get(indice, "")
            if frase:
                partes.append(frase)
    partes.append(
        "No momento, recomendamos aguardar o retorno da equipe técnica."
        if idioma_norm == "PT"
        else "For now, we recommend awaiting the technical team's response."
    )
    return " ".join(partes)

def _etapa_acervo(item, estado: dict, txt: dict) -> None:
    """Aba do Acervo: material descritivo, simulador de tempo, voltar e ir para resposta."""
    topico, palavras = topico_do_item(item)
    if topico is None:
        st.button(txt["acervo_back_btn"], key=f"voltar_acervo_{item.id}",
                  width="stretch", on_click=_voltar_do_acervo, args=(item.id,))
        return

    idioma = txt.get("lang_code", "PT")
    titulo = acervo.texto_topico(topico, "titulo", idioma)
    titulo_material = acervo.texto_material(topico.material_id, "titulo", idioma)
    problema = acervo.texto_topico(topico, "problema", idioma)
    solucao = acervo.texto_topico(topico, "solucao_provisoria", idioma)
    passos = acervo.texto_topico(topico, "passos", idioma)
    cenarios = acervo.cenarios_topico(topico, idioma)
    with st.container(border=True):
        st.markdown(f'<span class="hpd-eyebrow">{txt["acervo_tab_title"]}</span>', unsafe_allow_html=True)
        st.caption(txt["acervo_fictional_notice"])
        st.markdown(f"#### `{topico.id}` · {titulo}")
        st.caption(f"**{txt['acervo_material_lbl']}:** {topico.material_id} — {titulo_material}")
        if palavras:
            st.caption(f"**{txt['acervo_words'].capitalize()}:** {', '.join(palavras)}")
        st.markdown(f"**{txt['acervo_problem_lbl']}**\n\n{problema}")
        render_estado("info", f"**{txt['acervo_workaround_lbl']}:** `[{solucao}]`")
        st.markdown(f"**{txt['acervo_steps_lbl']}**")
        estado.setdefault("passos_marcados", {})
        estado["passos_marcados"].setdefault(topico.id, {})
        for indice, passo in enumerate(passos, start=1):
            chave = f"passo_{topico.id}_{indice}"
            estado["passos_marcados"][topico.id][indice] = st.checkbox(
                passo, key=chave, value=estado["passos_marcados"][topico.id].get(indice, False)
            )

        # --- botão de simulação dos passos marcados (Etapa 4) ---
        marcacoes_atuais = dict(estado["passos_marcados"].get(topico.id, {}))
        sim_ativo = (
            estado.get("solucao_simulada") is not None
            and estado.get("passos_simulados_ok") == marcacoes_atuais
        )
        lbl_sim_base = txt.get("acervo_sim_btn_simular", "Simular melhor resposta com os passos marcados")
        lbl_sim = f"✓ {lbl_sim_base}" if sim_ativo else lbl_sim_base
        cnt_sim = f"btn_usar_ativo_sim_{item.id}" if sim_ativo else f"btn_usar_padrao_sim_{item.id}"
        with st.container(key=cnt_sim):
            st.button(
                lbl_sim,
                key=f"simular_melhor_resposta_{item.id}",
                width="stretch",
                on_click=_simular_melhor_resposta,
                args=(item, estado, txt),
            )

    with st.container(border=True):
        st.markdown(f"**{txt['acervo_sim_title']}**")
        linhas_tempo = [
            {
                txt["acervo_sim_scenario"]: cenario,
                txt["acervo_sim_range"]: f"{faixa.min}–{faixa.max} min",
            }
            for faixa, cenario in zip(topico.tabela_tempo, cenarios)
        ]
        st.table(linhas_tempo, alt=txt["acervo_sim_title"])

        opcoes_idx = list(range(len(topico.tabela_tempo)))
        idx_padrao = st.session_state.get(f"sim_cenario_{item.id}", estado.get("cenario_tempo_idx", 0))
        if idx_padrao not in opcoes_idx:
            idx_padrao = 0
        st.session_state[f"sim_cenario_{item.id}"] = idx_padrao
        escolhido_idx = st.pills(
            txt["acervo_sim_choose"],
            options=opcoes_idx,
            format_func=lambda idx: f"{cenarios[idx]} ({topico.tabela_tempo[idx].min}–{topico.tabela_tempo[idx].max} min)",
            key=f"sim_cenario_{item.id}",
        )
        if escolhido_idx is None:
            escolhido_idx = 0
        estado["cenario_tempo_idx"] = escolhido_idx
        est = acervo.estimar(topico, escolhido_idx)
        lang = txt.get("lang_code", "PT")
        de_str = formatar_data_hora(est.previsto_de.isoformat(), lang=lang)
        ate_str = formatar_data_hora(est.previsto_ate.isoformat(), lang=lang)
        janela_lbl = txt["acervo_sim_result"].format(
            de=de_str, ate=ate_str, min=est.minutos_min, max=est.minutos_max
        )
        # Botão clicável (Etapa 5): ao clicar, acende e preenche o SEGUNDO [ ] (PEND_PRAZO) na sugestão OARS.
        prazo_ativo = (
            bool(estado.get(f"prazo_sim_{item.id}"))
            and estado.get("prazo_sim_cenario") == escolhido_idx
        )
        lbl_prazo_base = f"{txt['acervo_sim_btn_prazo']} · {janela_lbl.replace('**', '')}"
        lbl_prazo = f"✓ {lbl_prazo_base}" if prazo_ativo else lbl_prazo_base
        cnt_prazo = f"btn_usar_ativo_prazo_{item.id}" if prazo_ativo else f"btn_usar_padrao_prazo_{item.id}"
        with st.container(key=cnt_prazo):
            st.button(
                lbl_prazo,
                key=f"prazo_sim_{item.id}",
                width="stretch",
                on_click=_usar_prazo_sim,
                args=(item, estado, txt),
            )
        st.caption(txt["acervo_sim_caveat"])

    col_voltar, col_aplicar = st.columns(2, gap="medium")
    with col_voltar:
        st.button(
            txt["acervo_back_btn"],
            key=f"voltar_acervo_{item.id}",
            width="stretch",
            on_click=_voltar_do_acervo,
            args=(item.id,),
        )
    with col_aplicar, st.container(key="cta_step_3_acervo"):
        st.button(
            txt["acervo_apply_btn"],
            type="primary",
            key=f"ir_resp_acervo_{item.id}",
            width="stretch",
            on_click=_ir_para_resposta_do_acervo,
            args=(item,),
        )






def _usar_prazo_sim(item, estado: dict, txt: dict) -> None:
    """Preenche o segundo [ ] (PEND_PRAZO) na sugestão OARS com a janela simulada."""
    topico, _ = topico_do_item(item)
    if topico is None:
        return
    lang = str(txt.get("lang_code", "PT"))
    cenario = estado.get("cenario_tempo_idx", 0)
    janela = _janela_simulada(topico, lang, cenario)
    estado[f"prazo_sim_{item.id}"] = janela
    estado["prazo_sim_cenario"] = cenario
    _aplicar_acervo_na_sugestao(item, estado, topico, prazo_override=janela)


def _simular_melhor_resposta(item, estado: dict, txt: dict) -> None:
    """Gera a solução a partir dos passos marcados e atualiza a sugestão OARS."""
    topico, _ = topico_do_item(item)
    if topico is None:
        return
    idioma = txt.get("lang_code", "PT")
    passos = acervo.texto_topico(topico, "passos", idioma)
    marcacoes = dict(estado.get("passos_marcados", {}).get(topico.id, {}))
    solucao_simulada = gerar_texto_com_passos_marcados(
        topico, passos, marcacoes, idioma=idioma, txt=txt
    )
    estado["solucao_simulada"] = solucao_simulada
    estado["passos_simulados_ok"] = marcacoes
    _aplicar_acervo_na_sugestao(item, estado, topico, solucao_override=solucao_simulada)

def _etapa_decisao(item, estado: dict, txt: dict, agente: str) -> None:
    t, niveis = item.triagem, txt["niveis"]
    with st.container(border=True):
        # Mantém a mensagem mascarada do cliente visível durante a decisão (sem precisar voltar de aba).
        st.caption(txt["decisao_customer_ref"])
        st.markdown(f"> {item.texto_mascarado}")

        opcoes = leituras_do_item(item, auditoria.ler(LOG), carregar_config(CONFIG)) + [LEITURA_PROPRIA]
        leitura = st.pills(
            txt["reading_lbl"], options=opcoes,
            default=estado["leitura"] if estado["leitura"] in opcoes else None,
            format_func=lambda k: txt["reading_custom"] if k == LEITURA_PROPRIA else traduzir_leitura(k, txt),
            key=f"leit_ui_{item.id}",
        )
        estado["leitura"] = leitura
        if leitura == LEITURA_PROPRIA:
            estado["leitura_livre"] = st.text_input(
                txt["free_reading"], value=estado["leitura_livre"], key=f"livre_ui_{item.id}",
                on_change=_sincronizar_leitura_livre, args=(item.id,),
            )
            if estado["leitura_livre"].strip():
                st.caption(txt["free_reading_saved"])
        elif leitura:
            trechos = trechos_da_leitura(leitura, t, item.palpites)
            itens_tr = [
                {"titulo": f"“{m.trecho}”", "badge": nome_sinal(m.sinal, txt)}
                for m in trechos
            ]
            render_card_cascata(
                txt["reading_evidence_title"],
                itens_tr,
                chave_unica=f"ev_leitura_{item.id}_{leitura}",
                vazio=txt["reading_no_evidence"],
                envolver_card=False,
            )

        urgencia_confirmada_triagem = bool(
            estado.get("urgencia_confirmada_etapa1") and estado["urgencia"] is not None
        )
        if urgencia_confirmada_triagem:
            mod_atual = _rotulo_modalidade(_modalidade_efetiva(item), txt)
            st.caption(
                txt["decisao_confirmed_badge"].format(
                    urg=rotulo_urgencia(str(estado["urgencia"]), txt),
                    mod=mod_atual,
                )
            )
        else:
            estado["urgencia"] = st.pills(
                txt["urg_lbl"].format(sug=niveis[t.urgencia]),
                options=["alta", "media", "baixa"], default=estado["urgencia"],
                format_func=lambda k: rotulo_urgencia(k, txt),
                key=f"urg_ui_{item.id}", on_change=_registrar_urgencia_ui, args=(item.id, agente),
            )
            if estado["urgencia"] is None:
                render_estado("info", txt["urg_hint"])

        interpretacao_ok = bool(
            leitura and (leitura != LEITURA_PROPRIA or estado["leitura_livre"].strip())
        )
        if not interpretacao_ok:
            render_estado("aviso", txt["interp_required_warn"])

        estado["nota_interna"] = st.text_input(
            txt["internal_note_lbl"],
            value=str(estado.get("nota_interna") or ""),
            placeholder=txt["internal_note_placeholder"],
            key=f"nota_int_ui_{item.id}",
        )

        voltar, avancar = st.columns(2)
        voltar.button(txt["back_1"], width="stretch", key=f"back1_{item.id}",
                      on_click=_ir_para_etapa, args=(item.id, "chamado"))
        with avancar, st.container(key="cta_step_2"):
            st.button(
                txt["go_3"],
                type="primary",
                width="stretch",
                key=f"go3_{item.id}",
                disabled=not interpretacao_ok,
                on_click=_ir_para_etapa,
                args=(item.id, "resposta"),
            )


def _render_passo_solucao(item, estado: dict, txt: dict, chave_resposta: str) -> None:
    topico, _ = topico_do_item(item)
    if topico is None:
        _definir_passo_cascata(item.id, "horario")
        st.rerun()
        return
    lang = str(txt.get("lang_code", "PT"))
    # Passos orientativos foram movidos para o Painel da Equipe Técnica;
    # na resposta inicial da Marina, a solução provisória avança direto para a previsão de horário.
    proximo = "horario"
    solucao_raw = str(acervo.texto_topico(topico, "solucao_provisoria", lang))
    complemento = _montar_complemento_solucao(solucao_raw, lang=lang)
    with st.container(border=True, key=f"acervo_sol_{item.id}"):
        st.markdown(f"#### {txt['acervo_step_solution']}")
        st.caption(f"**{acervo.texto_topico(topico, 'titulo', lang)}**")
        st.markdown(complemento)
        c_inc, c_disp = st.columns(2, gap="small")
        c_inc.button(
            txt["btn_incorporate_step"],
            key=f"inc_sol_{item.id}",
            type="primary",
            width="stretch",
            on_click=_incorporar_trecho_na_resposta,
            args=(chave_resposta, complemento, item.id, "solucao", proximo),
        )
        c_disp.button(
            txt["btn_dismiss_step"],
            key=f"disp_sol_{item.id}",
            width="stretch",
            on_click=_dispensar_etapa_acervo,
            args=(item.id, "solucao", proximo),
        )


def _render_passo_passos(item, estado: dict, txt: dict, chave_resposta: str) -> None:
    topico, _ = topico_do_item(item)
    if topico is None:
        _definir_passo_cascata(item.id, "horario")
        st.rerun()
        return
    lang = str(txt.get("lang_code", "PT"))
    passos = list(acervo.texto_topico(topico, "passos", lang))
    with st.container(border=True, key=f"acervo_passos_{item.id}"):
        st.markdown(f"#### {txt['acervo_step_steps']}")
        st.caption(f"**{acervo.texto_topico(topico, 'titulo', lang)}**")
        marcacoes = estado.setdefault("passos_marcados", {}).setdefault(topico.id, {})
        for idx, passo in enumerate(passos):
            marcado = st.checkbox(
                passo,
                value=bool(marcacoes.get(idx, False)),
                key=f"inline_passo_{item.id}_{idx}",
            )
            marcacoes[idx] = marcado
        selecionados = [p for i, p in enumerate(passos) if marcacoes.get(i)]
        complemento = _montar_complemento_passos(selecionados or passos, lang=lang)
        c_inc, c_disp = st.columns(2, gap="small")
        c_inc.button(
            txt["btn_incorporate_step"],
            key=f"inc_passos_{item.id}",
            type="primary",
            width="stretch",
            on_click=_incorporar_trecho_na_resposta,
            args=(chave_resposta, complemento, item.id, "passos", "horario"),
        )
        c_disp.button(
            txt["btn_dismiss_step"],
            key=f"disp_passos_{item.id}",
            width="stretch",
            on_click=_dispensar_etapa_acervo,
            args=(item.id, "passos", "horario"),
        )


def _render_passo_horario(item, estado: dict, txt: dict, chave_resposta: str) -> None:
    lang = str(txt.get("lang_code", "PT"))
    modalidade = _modalidade_efetiva(item)
    pendentes_totais = max(1, int(st.session_state.get("_pendentes_fila_atual", 1)))
    urg_atual = str(estado.get("urgencia") or item.triagem.urgencia)
    slot = _banco_horarios().obter_slot(
        item.id, urg_atual, pendentes_totais=pendentes_totais
    )
    janela = formatar_slot_horario(slot, lang=lang)
    frase_prevista = _montar_complemento_horario(janela, modalidade, lang=lang)
    with st.container(border=True, key=f"acervo_horario_{item.id}"):
        st.markdown(f"#### {txt['acervo_step_schedule']}")
        st.caption(
            f"{_rotulo_modalidade(modalidade, txt)} · "
            + txt["schedule_fifo_caption"].format(
                urg=txt["niveis"].get(urg_atual, urg_atual),
                pos=slot.posicao_na_cor,
                pend=slot.pendentes_totais,
                slot=janela,
            )
        )
        st.markdown(f"> {frase_prevista}")
        c_inc, c_disp = st.columns(2, gap="small")
        c_inc.button(
            txt["btn_incorporate_step"],
            key=f"inc_prazo_{item.id}",
            type="primary",
            width="stretch",
            on_click=_incorporar_prazo_na_resposta,
            args=(chave_resposta, janela, item.id),
            kwargs={"modalidade": modalidade, "lang": lang},
        )
        c_disp.button(
            txt["btn_dismiss_step"],
            key=f"disp_prazo_{item.id}",
            width="stretch",
            on_click=_dispensar_etapa_acervo,
            args=(item.id, "prazo", "concluido"),
        )


def _etapa_resposta(item, estado: dict, txt: dict, agente: str, provider: str) -> None:
    leitura_registro, leitura_livre = _leitura_para_registro(estado)
    _retraduzir_sugestao_acervo(item, estado, txt)
    cache_rascunhos = st.session_state.setdefault("cache_rascunhos", {})
    modelo = modelo_padrao_provider(provider)
    chave_cache = (item.id, leitura_registro or "", provider or "regras", modelo or "")
    veio_do_cache = chave_cache in cache_rascunhos
    rascunho, origem = rascunho_adaptado(item, leitura_registro, provider, modelo, cache_rascunhos)
    _limitar_cache_rascunhos(cache_rascunhos)
    modalidade = _modalidade_efetiva(item)
    eh_presencial = modalidade == "atendimento_presencial"
    texto_sugestao_ia = estado.get("sugestao_acervo") or rascunho.texto
    chave_sugestao = f"sug_ui_{item.id}_{leitura_registro or 'base'}"
    chave_resposta = f"resp_ui_{item.id}"
    st.session_state.setdefault(
        chave_sugestao,
        _limpar_sugestao_para_resposta(texto_sugestao_ia, modalidade=modalidade),
    )
    st.session_state.setdefault(chave_resposta, estado["resposta"])

    pacote = detalhes_supervisao(item, leitura_registro, leitura_livre, estado["urgencia"], texto_sugestao_ia, origem)
    topico_ac, _ = topico_do_item(item)

    passo_atual = str(estado.get("passo_cascata") or "oars")
    if passo_atual not in _PASSOS_CASCATA_ORDEM:
        passo_atual = "oars"
        estado["passo_cascata"] = passo_atual
    if passo_atual == "passos":
        passo_atual = "horario"
        estado["passo_cascata"] = passo_atual

    total_passos = 4
    titulos_passos = {
        "oars": (1, txt["cascade_step_oars"]),
        "ctx": (2, txt["cascade_step_ctx"]),
        "solucao": (3, txt["cascade_step_sol"]),
        "horario": (4, txt["cascade_step_horario"]),
    }
    passo_anterior = {
        "ctx": "oars",
        "solucao": "ctx",
        "horario": "solucao" if topico_ac is not None else "ctx",
        "concluido": "horario",
    }

    # Barra de progresso da cascata: exibe apenas 1 etapa por vez com opção de voltar
    col_prog, col_voltar = st.columns([3.0, 1.3], vertical_alignment="center")
    with col_prog:
        if passo_atual in titulos_passos:
            num_p, nome_p = titulos_passos[passo_atual]
            st.caption(txt["cascade_progress"].format(atual=num_p, total=total_passos, titulo=nome_p))
        else:
            st.caption(txt["cascade_done_notice"])
    with col_voltar:
        if passo_atual in passo_anterior:
            st.button(
                txt["cascade_back_btn"],
                key=f"voltar_cascata_{item.id}_{passo_atual}",
                width="stretch",
                on_click=_definir_passo_cascata,
                args=(item.id, passo_anterior[passo_atual]),
            )

    # Renderiza SOMENTE o cartão da etapa ativa da cascata (1 por vez)
    if passo_atual == "oars":
        with st.container(border=True, key=f"cascata_oars_{item.id}"):
            st.markdown(f"**{txt['box_suggestion']}**")
            st.caption(f"{txt['box_suggestion_hint']} · {rotulo_origem_ia(origem, txt)}")
            if eh_presencial:
                st.caption(f"· {txt['oars_presencial_hint']}")
            if veio_do_cache:
                st.caption(f"· {txt['ia_cache_notice']}")
            for aviso in avisos_limitacao_ia(
                item.origem_triagem,
                origem,
                ner_disponivel=item.ner_disponivel,
                txt=txt,
            ):
                st.caption(f"· {aviso}")
            if estado.get("acervo_topico_id"):
                st.badge(txt["acervo_applied_badge"], icon=":material/check:", color="green")
            st.text_area(txt["box_suggestion"], key=chave_sugestao, height=180, label_visibility="collapsed")
            col_inc, col_disp = st.columns(2, gap="small")
            rotulo_inc = (
                f"✓ {txt['btn_incorporate_suggestion']}"
                if estado.get("usou_sugestao")
                else txt["btn_incorporate_suggestion"]
            )
            chave_cnt_usar = f"btn_usar_ativo_{item.id}" if estado.get("usou_sugestao") else f"btn_usar_padrao_{item.id}"
            with col_inc, st.container(key=chave_cnt_usar):
                st.button(
                    rotulo_inc,
                    key=f"usar_{item.id}",
                    type="primary",
                    width="stretch",
                    on_click=_usar_sugestao,
                    args=(chave_sugestao, chave_resposta, item.id),
                )
            with col_disp:
                st.button(
                    txt["btn_dismiss_suggestion"],
                    key=f"dispensar_{item.id}",
                    width="stretch",
                    on_click=_dispensar_sugestao,
                    args=(item.id,),
                )
    elif passo_atual == "ctx":
        with st.container(border=True, key=f"analise_contextual_{item.id}"):
            st.markdown(f"#### {txt['ctx_analysis_title']}")
            st.caption(txt["ethics_no_client_history"])
            niveis = txt["niveis"]
            opcoes_ctx: list[dict[str, str]] = []
            for p in item.palpites:
                hip_txt, perg_txt = traduzir_palpite(p, txt)
                opcoes_ctx.append({
                    "titulo": hip_txt,
                    "detalhe": f"{txt['confirm_q']} {perg_txt}",
                    "badge": niveis.get(p.confianca, p.confianca),
                })
            if not opcoes_ctx:
                opcoes_ctx.append({
                    "titulo": txt["intencoes"].get(item.triagem.intencao, item.triagem.intencao),
                    "detalhe": txt["no_guesses"],
                    "badge": niveis.get(item.triagem.confianca, item.triagem.confianca),
                })
            cols_ctx = st.columns(len(opcoes_ctx), gap="medium")
            for idx, (col, opt) in enumerate(zip(cols_ctx, opcoes_ctx)):
                with col, st.container(border=True, height="stretch"):
                    st.markdown(f"**{opt['titulo']}**")
                    st.caption(f"{opt['badge']} · {opt['detalhe']}")
                    if topico_ac is not None:
                        st.button(
                            txt["acervo_open_btn_sup"],
                            key=f"abrir_acervo_3_{item.id}" if idx == 0 else f"abrir_acervo_3_{item.id}_{idx}",
                            type="primary",
                            width="stretch",
                            on_click=_definir_passo_cascata,
                            args=(item.id, "solucao"),
                        )
            st.button(
                txt["cascade_skip_ctx_btn"],
                key=f"pular_ctx_{item.id}",
                width="stretch",
                on_click=_definir_passo_cascata,
                args=(item.id, "horario"),
            )
    elif passo_atual == "solucao":
        _render_passo_solucao(item, estado, txt, chave_resposta)
    elif passo_atual == "passos":
        _render_passo_passos(item, estado, txt, chave_resposta)
    elif passo_atual == "horario":
        _render_passo_horario(item, estado, txt, chave_resposta)
    else:
        render_estado("sucesso", txt["cascade_done_notice"])

    # Caixa de resposta ao cliente acompanha abaixo sendo montada de forma coesa
    with st.container(border=True, key="caixa_resposta"):
        st.markdown(f"**{txt['box_reply']}**")
        st.caption(txt["box_reply_hint"])
        resposta = st.text_area(
            txt["box_reply"], key=chave_resposta, height=220,
            placeholder=txt["reply_placeholder"], label_visibility="collapsed",
        )
        estado["resposta"] = resposta
        nome_assinatura = (agente or "Marina").strip().title()
        st.caption(txt["signature_preview"].format(agente=nome_assinatura))

        marcadores = pendencias_abertas(resposta)
        corpo = _PLACEHOLDER.sub("", resposta).strip()
        faltas = []
        if estado["urgencia"] is None:
            faltas.append(txt["need_urg"])
        if not corpo:
            faltas.append(txt["need_reply"])
        if marcadores:
            faltas.append(txt["need_brack"] + "; ".join(marcadores))
        if faltas:
            render_estado("aviso", txt["pending_banner"] + " | ".join(faltas) + ".")
        else:
            render_estado("sucesso", txt["ready_banner"])

        if st.button(txt["btn_register"], type="primary", width="stretch", key=f"ok_{item.id}", disabled=bool(faltas)):
            resposta_final = _anexar_assinatura_final(resposta, nome_assinatura, lang=_lang_code())
            decisao = classificar_resposta(texto_sugestao_ia, resposta_final)
            payload = payload_decisao(
                item, decisao, resposta_final, leitura=leitura_registro,
                leitura_livre=leitura_livre, urgencia_analista=estado["urgencia"],
                origem_triagem=item.origem_triagem, origem_rascunho=origem,
                usuario=agente,
            )
            repositorio.registrar_decisao(
                item.id, decisao, resposta_final, agente, detalhes=pacote,
                payload_auditoria=payload,
            )
            passos_acervo = (
                list(acervo.texto_topico(topico_ac, "passos", _lang_code()))
                if topico_ac is not None
                else []
            )
            ordem_tecnica = {
                "chamado_id": item.id,
                "texto_mascarado": item.texto_mascarado,
                "urgencia": str(estado["urgencia"]),
                "modalidade": modalidade,
                "janela_prevista": str(estado.get(f"prazo_sim_{item.id}") or "—"),
                "leitura": leitura_registro or "",
                "nota_interna": str(estado.get("nota_interna") or "").strip(),
                "topico_id": topico_ac.id if topico_ac is not None else None,
                "passos_sugeridos": passos_acervo,
                "passos_selecionados": [],
                "orientacao_tecnica": "",
                "status": "pendente",
            }
            st.session_state["fila_equipe_tecnica"] = enfileirar_ordem_tecnica(
                list(st.session_state.get("fila_equipe_tecnica") or []),
                ordem_tecnica,
            )
            if not repositorio.exportar_auditoria_pendente(LOG):
                render_estado(
                    "aviso",
                    txt.get("audit_sync_pending", "Decisão salva; a auditoria será sincronizada depois."),
                )
            pendentes_restantes = max(1, int(st.session_state.get("_pendentes_fila_atual", 1)) - 1)
            _banco_horarios().marcar_atendido(item.id, pendentes_restantes=pendentes_restantes)
            st.session_state["estado_chamados"].pop(item.id, None)
            st.toast(txt["toast_registered"].format(id=item.id))
            st.rerun()


# ---------------------------------------------------------------- tela

def tela_marina(provider: str, txt: dict, agente: str = "Marina") -> None:
    estado_db = repositorio.estado(repositorio.DATASET_FILA)
    fila_dinamica = st.session_state.get("fila_simulada_dinamica")
    if isinstance(fila_dinamica, list) and fila_dinamica:
        itens = list(fila_dinamica)
    elif estado_db and any(cid.startswith("S") for cid in estado_db):
        # Nova sessão aberta após um "Criar simulação / Reset": sincroniza com os tickets do banco.
        chamados_db = [
            {"id": cid, "texto": str(tk["texto_mascarado"])}
            for cid, tk in sorted(estado_db.items())
        ]
        try:
            itens = montar_fila(chamados_db, {}, provider=provider, model=modelo_padrao_provider(provider))
            st.session_state["fila_simulada_dinamica"] = itens
        except ValueError:
            _criar_simulacao_e_resetar(provider, txt)
            itens = list(st.session_state["fila_simulada_dinamica"])
    else:
        itens = fila_base(provider, modelo_padrao_provider(provider), txt=txt)
    feitos = repositorio.ids_concluidos(repositorio.DATASET_FILA)
    fila_completa = [i for i in itens if i.id not in feitos]
    st.session_state["_pendentes_fila_atual"] = len(fila_completa)

    def urgencia_efetiva(item) -> str:
        """Urgência confirmada pela analista prevalece sobre a sugestão da IA."""
        confirmada: str | None = estado_db.get(item.id, {}).get("urgencia_confirmada")
        return confirmada or item.triagem.urgencia

    fila_critica = [i for i in fila_completa if urgencia_efetiva(i) == "alta"]
    revisados_triagem: set[str] = st.session_state.setdefault("auditoria_itens_revisados", set())
    pendentes_triagem = sum(1 for i in fila_completa if i.id not in revisados_triagem)
    visao = _render_indicadores(
        txt,
        len(itens),
        len(fila_completa),
        len(fila_critica),
        len(feitos),
        bloquear_filas=(pendentes_triagem > 0),
    )

    if pendentes_triagem > 0:
        render_estado("info", txt["triage_lock_banner"].format(n=pendentes_triagem))

    col_reset_a, col_reset_b = st.columns([1, 1], gap="medium")
    with col_reset_a:
        st.caption(txt["ethics_no_client_history"])
    with col_reset_b:
        if st.button(
            txt["btn_new_simulation"],
            key="btn_criar_simulacao",
            icon=":material/refresh:",
            width="stretch",
        ):
            qtd = _criar_simulacao_e_resetar(provider, txt)
            st.toast(txt["toast_new_simulation"].format(n=qtd))
            st.rerun()

    if visao is None:
        if not _render_auditoria_modalidades(fila_completa, txt, agente):
            st.divider()
            with st.container(border=True):
                st.markdown(txt["welcome_md"])
        return
    if visao == "finalizados":
        _render_finalizados(itens, estado_db, txt)
        return

    base = fila_critica if visao == "critica" else fila_completa
    if not base:
        if visao == "fila":
            render_estado("sucesso", txt["queue_done"], titulo=txt["queue"])
        else:
            render_estado("vazio", txt["empty_filter"], titulo=txt["queue"])
        return

    esquerda, direita = st.columns([1.0, 2.1], gap="large")
    with esquerda:
        item = _render_fila(base, visao, txt, urgencia_efetiva)
    if item is None:
        return

    t, niveis, intencoes = item.triagem, txt["niveis"], txt["intencoes"]
    estado = _estado_item(item)
    # Valores dos campos já atualizados nesta execução (os campos só existem na etapa ativa).
    urgencia = st.session_state.get(f"urg_ui_{item.id}", estado["urgencia"])
    resposta = st.session_state.get(f"resp_ui_{item.id}", estado["resposta"])
    pronta = urgencia is not None and bool(_PLACEHOLDER.sub("", resposta or "").strip()) and not pendencias_abertas(resposta or "")
    alerta = any(p.sugere_subir_urgencia for p in item.palpites)

    etapas = {
        "chamado": ("✓" if estado["viu_chamado"] else ("!" if alerta else "●"), txt["layer_1"]),
        "decisao": ("✓" if urgencia is not None else "●", txt["layer_2"]),
        "resposta": ("✓" if pronta else "●", txt["layer_3"]),
    }
    if estado.get("aba_acervo_aberta"):
        etapas["acervo"] = ("📖", txt["acervo_label"])
    chips = (
        ("done", txt["chip_1_done"]) if estado["viu_chamado"]
        else (("alert", txt["chip_1_alert"]) if alerta else ("pending", txt["chip_1_pend"])),
        ("done", txt["chip_2_done"]) if urgencia is not None else ("pending", txt["chip_2_pend"]),
        ("done", txt["chip_3_done"]) if pronta else ("pending", txt["chip_3_pend"]),
    )

    with direita:
        st.markdown(
            f"#### `{item.id}` · {intencoes.get(t.intencao, t.intencao)}  "
            f"&nbsp;·&nbsp; **{rotulo_urgencia(t.urgencia, txt)}** ({t.pontuacao_urgencia} pts)"
        )
        st.caption(
            f"{txt['triage']}: **{rotulo_origem_ia(item.origem_triagem, txt)}** · "
            f"{txt['confidence']}: **{niveis.get(t.confianca, t.confianca)}**"
        )
        st.markdown(
            '<div class="layer-strip">'
            + "".join(
                f'<span class="layer-chip {estilo}"><span class="dot dot-{estilo}"></span>{rotulo}</span>'
                for estilo, rotulo in chips
            )
            + "</div>",
            unsafe_allow_html=True,
        )
        # Reatribuição explícita mantém a aba ativa selecionada no frontend (incluindo 📖 Acervo).
        aba_alvo = "acervo" if estado.get("aba_acervo_aberta") else estado["camada"]
        if aba_alvo not in etapas:
            aba_alvo = "chamado"
        st.session_state[f"camada_{item.id}"] = aba_alvo
        escolhida = st.segmented_control(
            txt["steps_label"], options=list(etapas), format_func=lambda k: f"{etapas[k][1]} {etapas[k][0]}",
            label_visibility="collapsed", key=f"camada_{item.id}",
            on_change=_ao_trocar_camada, args=(item.id,),
        )
        if escolhida in ("chamado", "decisao", "resposta") and not estado.get("aba_acervo_aberta"):
            estado["camada"] = escolhida

        if estado.get("aba_acervo_aberta"):
            _etapa_acervo(item, estado, txt)
        elif estado["camada"] == "chamado":
            _etapa_analise(item, txt, agente=agente)
        elif estado["camada"] == "decisao":
            estado["viu_chamado"] = True
            _etapa_decisao(item, estado, txt, agente)
        else:
            estado["viu_chamado"] = True
            _etapa_resposta(item, estado, txt, agente, provider)
