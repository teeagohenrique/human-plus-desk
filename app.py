"""Human + Desk (Streamlit). Rodar:  streamlit run app.py

Ponto de entrada: configura a página, o ambiente e a navegação. As telas vivem
em `src/ui_marina.py` (Central de Atendimento) e `src/ui_rafael.py`
(Gestão e Qualidade); textos em `src/textos.py`; identidade visual em
`src/tema.py`.

A IA só sugere; aqui nada é enviado de verdade: toda decisão fica registrada
na auditoria.
"""
import logging
import os

import streamlit as st

from src import auditoria, repositorio, seguranca
from src.auth import (
    PERMISSAO_ATENDIMENTO,
    PERMISSAO_DECISAO,
    PERMISSAO_GESTAO,
    PERMISSAO_TECNICO,
    UsuarioAutenticado,
    autenticar_usuario,
)
from src.config import (
    carregar_env,
    configurar_log,
    resolver_config,
    validar_ambiente,
)
from src.finops import ResumoFinOps
from src.llm import (
    AWS_REGION_PADRAO,
    GPT_MODEL_PADRAO,
    modelo_padrao_provider,
    obter_resumo_finops,
    usar_contadores,
)
from src.painel import ids_decididos
from src.tema import (
    I18N,
    render_language_selector,
    render_marca,
    render_tema,
)
from src.ui_comum import LOG, RAIZ, render_estado
from src.ui_marina import tela_marina
from src.ui_rafael import tela_rafael
from src.ui_tecnico import tela_tecnico

logger = logging.getLogger(__name__)


# Infraestrutura: logging + config + validação de segurança (fail-closed).
# Executada uma única vez por processo, não a cada rerun do Streamlit.
@st.cache_resource(show_spinner=False)
def _iniciar_infraestrutura() -> None:
    configurar_log()
    carregar_env(RAIZ / ".env")
    _config = resolver_config()
    validar_ambiente(_config)


# A retenção precisa continuar em processos de longa duração: sem ttl ela só
# rodaria no boot. Aqui ela roda no máximo uma vez por hora; uma falha também
# expira em uma hora, permitindo nova tentativa automática.
@st.cache_resource(ttl=3600, show_spinner=False)
def _reter_logs_periodico() -> None:
    if LOG.exists():
        try:
            removidas = seguranca.reter_logs(LOG)
            if removidas:
                logger.info("app: retenção removeu %s linha(s) antigas do JSONL", removidas)
        except (OSError, ValueError):
            logger.exception("app: falha na retenção do log; seguindo sem alterá-lo")
    if repositorio.DB_PATH.exists():
        try:
            expurgados = repositorio.expurgar_eventos_antigos()
            if expurgados:
                logger.info("app: retenção removeu %s evento(s) antigos do SQLite", expurgados)
        except (OSError, ValueError, Exception):
            logger.exception("app: falha na retenção de eventos no SQLite; seguindo sem alterá-los")


_iniciar_infraestrutura()
_reter_logs_periodico()


def _render_login() -> None:
    """Formulário local de acesso; sem sessão válida, interrompe o script."""
    idioma_login = st.session_state.setdefault("login_lang", "PT")
    tema_login = st.session_state.setdefault("login_tema", "Escuro")
    txt = I18N[idioma_login]
    modo_escuro = tema_login != "Claro"

    render_tema(modo_escuro)

    with st.container(key="login_controles"):
        col_idioma, col_tema = st.columns([1, 1], gap="small")
        with col_idioma:
            idioma_login = st.segmented_control(
                txt["login_language"],
                options=["PT", "EN"],
                format_func=lambda k: "PT" if k == "PT" else "EN",
                key="login_lang",
            )
        with col_tema:
            tema_login = st.segmented_control(
                txt["login_theme"],
                options=["Escuro", "Claro"],
                format_func=lambda k: txt["dark"] if k == "Escuro" else txt["light"],
                key="login_tema",
            )

    txt = I18N[idioma_login]
    modo_escuro = tema_login != "Claro"
    st.session_state["lang"] = idioma_login
    st.session_state["tema_ui"] = tema_login

    left, right = st.columns([0.95, 1.05], gap="large")
    with left:
        render_marca(modo_escuro, animate_plus=True, escala=1.5, centralizar=True)
        st.space("large")
        with st.container(horizontal_alignment="center"):
            st.markdown(f"### {txt['login_title']}")
            st.caption(txt["login_description"])

    with right:
        with st.container(border=True, key="login_card"):
            with st.container(horizontal_alignment="center"):
                st.markdown(f"#### {txt['login_access']}")
            with st.form("login_rbac"):
                st.text_input(txt["login_user"], key="login_usuario")
                st.text_input(txt["login_password"], type="password", key="login_senha")
                if st.form_submit_button(txt["login_enter"], type="primary", width="stretch"):
                    st.session_state["_login_validando"] = True

        if st.session_state.pop("_login_validando", False):
            conn = None
            usuario = None
            falha_tecnica = False
            try:
                conn = repositorio.conectar()
                with st.spinner(txt["login_validating"]):
                    usuario = autenticar_usuario(
                        conn,
                        st.session_state.get("login_usuario", ""),
                        st.session_state.get("login_senha", ""),
                    )
            except Exception:
                falha_tecnica = True
                logger.exception("app: falha ao autenticar")
                render_estado("erro", txt["login_technical"])
            finally:
                if conn is not None:
                    conn.close()
            if usuario is not None:
                st.session_state["usuario_logado"] = usuario
                st.rerun()
            elif not falha_tecnica:
                render_estado("erro", txt["login_invalid"])
    st.stop()


st.set_page_config(
    page_title="Human + Desk",
    page_icon="💠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Sem sessão autenticada, o formulário interrompe o script antes do banco.
usuario_atual: UsuarioAutenticado | None = st.session_state.get("usuario_logado")
if usuario_atual is None:
    _render_login()

# Cria human_desk.db na raiz do projeto e reconcilia decisões antigas do JSONL.
# Uma única vez por processo quando há sucesso. Exceções NÃO são
# cacheadas pelo Streamlit, então uma falha transitória é tentada de novo no
# rerun seguinte; o tratamento fica fora da função cacheada exatamente por isso.
@st.cache_resource(show_spinner=False)
def _iniciar_banco() -> None:
    repositorio.init_db(concluidos=ids_decididos(auditoria.ler(LOG)))
    repositorio.exportar_auditoria_pendente(LOG)


try:
    _iniciar_banco()
except Exception:  # pragma: no cover - IO/DB temporária, não quebra a UI
    logger.exception("app: inicialização do banco/atlas falhou; rodando sem persistência")
    st.warning(
        "Não foi possível inicializar o banco de dados. "
        "Apenas a demonstração local será exibida."
    )


def _acumular_finops_sessao(delta: ResumoFinOps) -> ResumoFinOps:
    """Acumula telemetria FinOps entre reruns do Streamlit na sessão atual."""
    atual = st.session_state.get("finops_sessao")
    if not isinstance(atual, ResumoFinOps):
        atual = ResumoFinOps()
    acumulado = ResumoFinOps(
        chamadas=atual.chamadas + delta.chamadas,
        tokens_entrada=atual.tokens_entrada + delta.tokens_entrada,
        tokens_saida=atual.tokens_saida + delta.tokens_saida,
        custo_usd=round(atual.custo_usd + delta.custo_usd, 8),
        hits_cache=atual.hits_cache + delta.hits_cache,
        fallbacks=atual.fallbacks + delta.fallbacks,
        chamadas_sem_tarifa=atual.chamadas_sem_tarifa + delta.chamadas_sem_tarifa,
    )
    st.session_state["finops_sessao"] = acumulado
    return acumulado


def main() -> None:
    """Painel: sidebar, navegação e render de uma das telas.

    A parte de manipulação de estado de sessão (tema, idioma, provedor) fica
    aqui, e a renderização de cada tela é tratada com uma defesa final, para
    que um vazamento de exceção em uma tela não mate a sessão.
    """
    if usuario_atual is None:
        txt = I18N[st.session_state.get("lang", "PT")]
        render_estado("erro", txt["session_ended"])
        st.stop()
        return

    _, coluna_idioma = st.columns([9.4, 1.6])
    with coluna_idioma:
        # Alternar um slot vazio antes do popover muda seu delta_path no React
        # a cada clique em PT/EN, desmontando o popover aberto e fechando-o.
        if int(st.session_state.get("_lang_seq", 0)) % 2 == 1:
            st.empty()
        idioma = render_language_selector()
    txt = I18N[idioma]

    with st.sidebar:
        # Reatribuir as chaves antes dos widgets força o Streamlit a enviar
        # set_value=True com o raw_value traduzido do idioma atual (evita radio
        # desmarcado e selectbox preso no texto do idioma anterior ao trocar
        # PT <-> EN).
        st.session_state["tema_ui"] = (
            "Claro" if st.session_state.get("tema_ui") == "Claro" else "Escuro"
        )
        tema = st.segmented_control(
            txt["appearance"],
            options=["Escuro", "Claro"],
            format_func=lambda k: txt["dark"] if k == "Escuro" else txt["light"],
            key="tema_ui",
        )
        modo_escuro = tema != "Claro"
        render_tema(modo_escuro)
        render_marca(modo_escuro)

        opcoes_pagina: list[str] = []
        if usuario_atual.tem_permissao(PERMISSAO_ATENDIMENTO):
            opcoes_pagina.append("marina")
        if usuario_atual.tem_permissao(PERMISSAO_TECNICO):
            opcoes_pagina.append("tecnico")
        if usuario_atual.tem_permissao(PERMISSAO_GESTAO):
            opcoes_pagina.append("rafael")
        if not opcoes_pagina:
            opcoes_pagina = ["marina"]
        rotulos_pagina = {
            "marina": txt["nav_marina"],
            "tecnico": txt["nav_tecnico"],
            "rafael": txt["nav_rafael"],
        }
        pagina_atual = st.session_state.get("nav_pagina_ui")
        st.session_state["nav_pagina_ui"] = (
            pagina_atual if pagina_atual in opcoes_pagina else opcoes_pagina[0]
        )
        pagina = st.radio(
            txt["nav_label"],
            opcoes_pagina,
            format_func=lambda k: rotulos_pagina[k],
            key="nav_pagina_ui",
        )
        st.divider()
        valor_prov = str(st.session_state.get("provider_ui", "regras")).strip().lower()
        if "bedrock" in valor_prov:
            st.session_state["provider_ui"] = "bedrock"
        elif "gpt" in valor_prov or "openai" in valor_prov:
            st.session_state["provider_ui"] = "gpt"
        elif "gemini" in valor_prov:
            st.session_state["provider_ui"] = "gemini"
        else:
            st.session_state["provider_ui"] = "regras"
        rotulos_provider = {
            "regras": txt["rules_opt"],
            "gemini": txt["gemini_opt"],
            "gpt": txt["gpt_opt"],
            "bedrock": txt["bedrock_opt"],
        }
        if usuario_atual.tem_permissao("calibrar_ia"):
            provider = st.selectbox(
                txt["adapter"],
                ["regras", "gemini", "gpt", "bedrock"],
                format_func=lambda k: rotulos_provider[k],
                help=txt["adapter_help"],
                key="provider_ui",
                filter_mode=None,
            )
            if provider == "gemini":
                st.info(txt["gemini_first_load_warn"])
                if not os.getenv("GEMINI_API_KEY"):
                    st.warning(txt["gemini_missing_key"])
                if not os.getenv("GEMINI_MODEL"):
                    st.warning(txt["gemini_missing_model"])
                st.caption(txt["gemini_env_caption"])
            elif provider == "gpt":
                if not os.getenv("OPENAI_API_KEY"):
                    st.warning(txt["gpt_missing_key"])
                st.caption(
                    txt["gpt_env_caption"].format(
                        modelo=os.getenv("OPENAI_MODEL") or GPT_MODEL_PADRAO,
                    )
                )
            elif provider == "bedrock":
                st.caption(
                    txt["bedrock_env_caption"].format(
                        modelo=modelo_padrao_provider("bedrock"),
                        regiao=os.getenv("AWS_REGION", AWS_REGION_PADRAO),
                    )
                )
        else:
            provider = str(st.session_state["provider_ui"])
            st.caption(
                txt["adapter_readonly_caption"].format(
                    motor=rotulos_provider.get(provider, txt["rules_opt"]),
                )
            )

        st.caption(f"Usuário: {usuario_atual.nome_exibicao} · {usuario_atual.papel}")
        if st.button(
            txt["logout"], key="logout_btn", icon=":material/logout:", width="stretch"
        ):
            st.session_state.clear()
            st.rerun()
        st.caption(txt["footer"])

    # Barreira antes do try: st.stop() lança StopExecution e não pode ser
    # capturada pela defesa genérica de renderização abaixo.
    if pagina == "marina":
        if not usuario_atual.tem_permissao(PERMISSAO_ATENDIMENTO):
            st.error("Acesso negado: seu papel nao permite a fila de atendimento.")
            st.stop()
            return
    elif pagina == "tecnico":
        if not usuario_atual.tem_permissao(PERMISSAO_TECNICO):
            st.error("Acesso negado: seu papel nao permite a fila da equipe tecnica.")
            st.stop()
            return
    elif not usuario_atual.tem_permissao(PERMISSAO_GESTAO):
        st.error("Acesso negado: seu papel nao permite o painel de gestao.")
        st.stop()
        return

    # Cada rerun ganha contadores próprios: a tela nunca suja as métricas da CLI.
    finops_sessao = st.session_state.get("finops_sessao")
    if not isinstance(finops_sessao, ResumoFinOps):
        finops_sessao = ResumoFinOps()
    try:
        with usar_contadores():
            try:
                if pagina == "marina":
                    tela_marina(
                        provider,
                        txt,
                        agente=usuario_atual.username,
                        pode_decidir=usuario_atual.tem_permissao(PERMISSAO_DECISAO),
                        pode_acervo=usuario_atual.tem_permissao("consultar_acervo"),
                    )
                elif pagina == "tecnico":
                    tela_tecnico(txt, agente=usuario_atual.username)
                else:
                    tela_rafael(
                        provider,
                        escuro=modo_escuro,
                        txt=txt,
                        agente=usuario_atual.username,
                        finops=finops_sessao,
                        pode_ver_finops=usuario_atual.tem_permissao("ver_finops"),
                        pode_calibrar=usuario_atual.tem_permissao("calibrar_ia"),
                        pode_reabrir=usuario_atual.tem_permissao("reabrir_chamado"),
                    )
            finally:
                _acumular_finops_sessao(obter_resumo_finops())
    except Exception:  # pragma: no cover - defesa contra exceção em uma tela
        logger.exception("app: tela %r lançou exceção", pagina)
        st.error(
            "Ocorreu um erro ao renderizar esta tela. "
            "Confira o log do servidor."
        )


if __name__ == "__main__":
    main()
