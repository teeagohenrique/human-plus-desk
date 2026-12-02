"""Fundamentos visuais, tokens semânticos e textos da interface Human + Desk.

Camada de apresentação própria do projeto (sem afiliação oficial com terceiros):
- tokens semânticos imutáveis (`obter_tokens_tema(dark_mode)`) para cores,
  tipografia, espaçamento, bordas e estados (`sucesso`, `aviso`, `erro`, `info`);
- variáveis CSS (`--hpd-*`) injetadas no tema Claro/Escuro via `render_tema`;
- marca própria (`render_marca`), seletor de idioma PT/EN e cards em cascata.

Como reutilizar os tokens:
- Em Python (gráficos Altair, componentes): `tokens = obter_tokens_tema(escuro)`
  e acesse `tokens.sucesso.texto`, `tokens.grafico.destaque_primario`, etc.
- Em CSS/HTML dos componentes existentes: use as propriedades `--hpd-*`
  (ex.: `var(--hpd-bg-card)`, `var(--hpd-space-md)`, `var(--hpd-state-info-fg)`).

Nenhuma regra de negócio, persistência ou chamada de modelo vive aqui.
"""
import html
import textwrap
from dataclasses import dataclass
from typing import Literal

import streamlit as st

from src.textos import I18N  # noqa: F401  (reexportado: fonte unica dos rotulos)


@dataclass(frozen=True)
class TokensEstado:
    """Par de cores semânticas de um estado (sucesso, aviso, erro ou info)."""

    fundo: str
    borda: str
    texto: str
    destaque: str


@dataclass(frozen=True)
class TokensTipografia:
    """Escala tipográfica compartilhada entre os modos claro e escuro."""

    familia_corpo: str = "'Inter', sans-serif"
    familia_titulo: str = "'Space Grotesk', sans-serif"
    tam_xs: str = "0.72rem"
    tam_sm: str = "0.82rem"
    tam_md: str = "0.90rem"
    tam_lg: str = "0.96rem"
    tam_kpi: str = "1.65rem"
    peso_normal: int = 400
    peso_medio: int = 500
    peso_destaque: int = 600
    peso_titulo: int = 700
    altura_linha: str = "1.50"


@dataclass(frozen=True)
class TokensEspacamento:
    """Escala de espaçamento reutilizável pelos componentes da interface."""

    xs: str = "4px"
    sm: str = "8px"
    md: str = "12px"
    lg: str = "16px"
    xl: str = "20px"


@dataclass(frozen=True)
class TokensBorda:
    """Raios, larguras de borda e sombra por tema."""

    raio_sm: str
    raio_md: str
    raio_lg: str
    raio_pill: str
    largura_padrao: str
    largura_ativa: str
    sombra_card: str


@dataclass(frozen=True)
class TokensGrafico:
    """Paleta semântica para gráficos Altair no modo claro ou escuro."""

    eixo_rotulo: str
    eixo_titulo: str
    grade: str
    dominio: str
    destaque_primario: str
    destaque_secundario: str
    decisao_aprovou: str
    decisao_editou: str
    decisao_rejeitou: str


@dataclass(frozen=True)
class TokensTema:
    """Conjunto completo de fundamentos visuais de um modo (claro ou escuro)."""

    modo: Literal["claro", "escuro"]
    fundo_app: str
    fundo_sidebar: str
    fundo_card: str
    fundo_citacao: str
    fundo_widget: str
    fundo_cabecalho: str
    fundo_alerta: str
    fundo_ativo: str
    fundo_hover: str
    fundo_cascata_1: str
    fundo_cascata_2: str
    fundo_radio_inativo: str
    fundo_desabilitado: str
    texto_principal: str
    texto_secundario: str
    texto_sutil: str
    texto_ativo: str
    texto_sobre_destaque: str
    texto_desabilitado: str
    icone_sutil: str
    marca_escura: str
    marca_primaria: str
    marca_secundaria: str
    marca_acento: str
    marca_gradiente: str
    cta_intermediario: str
    etiqueta_fundo: str
    etiqueta_texto: str
    etiqueta_borda: str
    borda_padrao: str
    borda_ativa: str
    borda_radio_inativo: str
    borda_cascata_1: str
    anel_foco: str
    sucesso: TokensEstado
    aviso: TokensEstado
    erro: TokensEstado
    info: TokensEstado
    tipografia: TokensTipografia
    espacamento: TokensEspacamento
    borda: TokensBorda
    grafico: TokensGrafico


TIPOGRAFIA = TokensTipografia()
ESPACAMENTO = TokensEspacamento()

TEMA_ESCURO = TokensTema(
    modo="escuro",
    fundo_app=(
        "radial-gradient(circle at 12% 0%, rgba(91, 44, 152, 0.16), transparent 40%), "
        "radial-gradient(circle at 88% 6%, rgba(255, 107, 0, 0.08), transparent 36%), #0E1017"
    ),
    fundo_sidebar="#151822",
    fundo_card="#1A1E2B",
    fundo_citacao="#0E1017",
    fundo_widget="#1A1E2B",
    fundo_cabecalho="rgba(14, 16, 23, 0.88)",
    fundo_alerta="#151822",
    fundo_ativo="rgba(124, 58, 237, 0.38)",
    fundo_hover="#252B3D",
    fundo_cascata_1="#212638",
    fundo_cascata_2="#151822",
    fundo_radio_inativo="#1A1E2B",
    fundo_desabilitado="#252A3D",
    texto_principal="#F8FAFC",
    texto_secundario="#94A3B8",
    texto_sutil="#64748B",
    texto_ativo="#FFFFFF",
    texto_sobre_destaque="#FFFFFF",
    texto_desabilitado="#64748B",
    icone_sutil="#CBD5E1",
    marca_escura="#3B2371",
    marca_primaria="#7C3AED",
    marca_secundaria="#D92B6B",
    marca_acento="#FF6B00",
    marca_gradiente="linear-gradient(90deg, #4F2D7F 0%, #B82968 50%, #C2410C 100%)",
    cta_intermediario="#4F2D7F",
    etiqueta_fundo="rgba(91, 44, 152, 0.18)",
    etiqueta_texto="#E9D5FF",
    etiqueta_borda="rgba(217, 43, 107, 0.42)",
    borda_padrao="#2D3348",
    borda_ativa="#A78BFA",
    borda_radio_inativo="#475569",
    borda_cascata_1="rgba(124, 58, 237, 0.45)",
    anel_foco="rgba(167, 139, 250, 0.28)",
    sucesso=TokensEstado(
        fundo="rgba(16, 185, 129, 0.14)",
        borda="rgba(16, 185, 129, 0.45)",
        texto="#A7F3D0",
        destaque="#10B981",
    ),
    aviso=TokensEstado(
        fundo="rgba(245, 158, 11, 0.14)",
        borda="rgba(245, 158, 11, 0.48)",
        texto="#FDE68A",
        destaque="#F59E0B",
    ),
    erro=TokensEstado(
        fundo="rgba(225, 29, 72, 0.16)",
        borda="rgba(217, 43, 107, 0.55)",
        texto="#FDA4AF",
        destaque="#D92B6B",
    ),
    info=TokensEstado(
        fundo="rgba(56, 189, 248, 0.14)",
        borda="rgba(56, 189, 248, 0.45)",
        texto="#BAE6FD",
        destaque="#38BDF8",
    ),
    tipografia=TIPOGRAFIA,
    espacamento=ESPACAMENTO,
    borda=TokensBorda(
        raio_sm="8px",
        raio_md="10px",
        raio_lg="12px",
        raio_pill="999px",
        largura_padrao="1px",
        largura_ativa="2px",
        sombra_card="0 6px 24px rgba(0, 0, 0, 0.28)",
    ),
    grafico=TokensGrafico(
        eixo_rotulo="#CBD5E1",
        eixo_titulo="#94A3B8",
        grade="rgba(148, 163, 184, 0.12)",
        dominio="rgba(148, 163, 184, 0.25)",
        destaque_primario="#7C3AED",
        destaque_secundario="#FF6B00",
        decisao_aprovou="#10B981",
        decisao_editou="#7C3AED",
        decisao_rejeitou="#F43F5E",
    ),
)

TEMA_CLARO = TokensTema(
    modo="claro",
    fundo_app=(
        "radial-gradient(circle at 12% 0%, rgba(91, 44, 152, 0.06), transparent 40%), "
        "radial-gradient(circle at 88% 6%, rgba(255, 107, 0, 0.05), transparent 36%), #F8FAFC"
    ),
    fundo_sidebar="#F1F5F9",
    fundo_card="#FFFFFF",
    fundo_citacao="#F8FAFC",
    fundo_widget="#FFFFFF",
    fundo_cabecalho="rgba(248, 250, 252, 0.92)",
    fundo_alerta="#F1F5F9",
    fundo_ativo="#EDE9FE",
    fundo_hover="#F1F5F9",
    fundo_cascata_1="#F8F6FC",
    fundo_cascata_2="#F8FAFC",
    fundo_radio_inativo="#FFFFFF",
    fundo_desabilitado="#E2E8F0",
    texto_principal="#0F172A",
    texto_secundario="#475569",
    texto_sutil="#64748B",
    texto_ativo="#4C1D95",
    texto_sobre_destaque="#FFFFFF",
    texto_desabilitado="#94A3B8",
    icone_sutil="#64748B",
    marca_escura="#3B2371",
    marca_primaria="#7C3AED",
    marca_secundaria="#D92B6B",
    marca_acento="#FF6B00",
    marca_gradiente="linear-gradient(90deg, #4F2D7F 0%, #B82968 50%, #C2410C 100%)",
    cta_intermediario="#4F2D7F",
    etiqueta_fundo="rgba(91, 44, 152, 0.08)",
    etiqueta_texto="#5B2C98",
    etiqueta_borda="rgba(91, 44, 152, 0.26)",
    borda_padrao="#CBD5E1",
    borda_ativa="#7C3AED",
    borda_radio_inativo="#94A3B8",
    borda_cascata_1="rgba(91, 44, 152, 0.28)",
    anel_foco="rgba(124, 58, 237, 0.20)",
    sucesso=TokensEstado(
        fundo="#ECFDF5",
        borda="rgba(4, 120, 87, 0.35)",
        texto="#047857",
        destaque="#059669",
    ),
    aviso=TokensEstado(
        fundo="#FFFBEB",
        borda="rgba(180, 83, 9, 0.35)",
        texto="#B45309",
        destaque="#D97706",
    ),
    erro=TokensEstado(
        fundo="#FFF1F2",
        borda="rgba(190, 18, 60, 0.35)",
        texto="#BE123C",
        destaque="#E11D48",
    ),
    info=TokensEstado(
        fundo="#F0F9FF",
        borda="rgba(3, 105, 161, 0.35)",
        texto="#0369A1",
        destaque="#0284C7",
    ),
    tipografia=TIPOGRAFIA,
    espacamento=ESPACAMENTO,
    borda=TokensBorda(
        raio_sm="8px",
        raio_md="10px",
        raio_lg="12px",
        raio_pill="999px",
        largura_padrao="1px",
        largura_ativa="2px",
        sombra_card="0 4px 18px rgba(15, 23, 42, 0.06)",
    ),
    grafico=TokensGrafico(
        eixo_rotulo="#334155",
        eixo_titulo="#475569",
        grade="rgba(15, 23, 42, 0.08)",
        dominio="rgba(15, 23, 42, 0.18)",
        destaque_primario="#7C3AED",
        destaque_secundario="#FF6B00",
        decisao_aprovou="#10B981",
        decisao_editou="#7C3AED",
        decisao_rejeitou="#F43F5E",
    ),
)


def obter_tokens_tema(dark_mode: bool = False) -> TokensTema:
    """Devolve o conjunto imutável de tokens semânticos do modo selecionado."""
    return TEMA_ESCURO if dark_mode else TEMA_CLARO


def get_text(key: str) -> str:
    """Retorna o texto traduzido conforme o idioma ativo no session_state."""
    lang = st.session_state.get("lang", "PT")
    texto: str = I18N.get(lang, I18N["PT"]).get(key, key)
    return texto


def render_tema(dark_mode: bool = False) -> None:
    """Injeta os tokens semânticos (`--hpd-*`) e o tema Claro/Escuro do Human + Desk."""
    t = obter_tokens_tema(dark_mode)
    bg_app = t.fundo_app
    bg_side = t.fundo_sidebar
    bg_card = t.fundo_card
    bg_quote = t.fundo_citacao
    border_card = t.borda_padrao
    shadow = t.borda.sombra_card
    txt_main = t.texto_principal
    txt_muted = t.texto_secundario
    txt_sub = t.texto_sutil
    eyebrow_bg = t.etiqueta_fundo
    eyebrow_fg = t.etiqueta_texto
    eyebrow_bd = t.etiqueta_borda
    chip_bg = t.fundo_sidebar if dark_mode else t.fundo_card
    bg_widget = t.fundo_widget
    bg_header = t.fundo_cabecalho
    bg_alert = t.fundo_alerta
    bg_active = t.fundo_ativo
    bd_active = t.borda_ativa
    ring_active = t.anel_foco
    fg_active = t.texto_ativo
    radio_off_bg = t.fundo_radio_inativo
    radio_off_bd = t.borda_radio_inativo
    icon_muted = t.icone_sutil
    hover_pill_bg = t.fundo_hover
    step_cta_bg = t.cta_intermediario
    bg_cascata_1 = t.fundo_cascata_1
    bg_cascata_2 = t.fundo_cascata_2
    bd_cascata_1 = t.borda_cascata_1
    pend_fg, alert_fg, done_fg = t.aviso.texto, t.erro.texto, t.sucesso.texto
    btn_dis_bg, btn_dis_fg = t.fundo_desabilitado, t.texto_desabilitado

    st.markdown(
        textwrap.dedent(
            f"""
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Space+Grotesk:wght@600;700&display=swap">

        <style>
        :root {{
            --hpd-bg-sidebar: {bg_side};
            --hpd-bg-card: {bg_card};
            --hpd-bg-quote: {bg_quote};
            --hpd-bg-widget: {bg_widget};
            --hpd-bg-alert: {bg_alert};
            --hpd-bg-active: {bg_active};
            --hpd-bg-hover: {hover_pill_bg};
            --hpd-text-main: {txt_main};
            --hpd-text-muted: {txt_muted};
            --hpd-text-subtle: {txt_sub};
            --hpd-border-default: {border_card};
            --hpd-border-active: {bd_active};
            --hpd-focus-ring: {ring_active};
            --hpd-shadow-card: {shadow};
            --hpd-brand-primary: {t.marca_primaria};
            --hpd-brand-secondary: {t.marca_secundaria};
            --hpd-brand-accent: {t.marca_acento};
            --hpd-brand-gradient: {t.marca_gradiente};
            --hpd-font-body: {t.tipografia.familia_corpo};
            --hpd-font-heading: {t.tipografia.familia_titulo};
            --hpd-space-xs: {t.espacamento.xs};
            --hpd-space-sm: {t.espacamento.sm};
            --hpd-space-md: {t.espacamento.md};
            --hpd-space-lg: {t.espacamento.lg};
            --hpd-space-xl: {t.espacamento.xl};
            --hpd-radius-sm: {t.borda.raio_sm};
            --hpd-radius-md: {t.borda.raio_md};
            --hpd-radius-lg: {t.borda.raio_lg};
            --hpd-radius-pill: {t.borda.raio_pill};
            --hpd-state-success-bg: {t.sucesso.fundo};
            --hpd-state-success-bd: {t.sucesso.borda};
            --hpd-state-success-fg: {t.sucesso.texto};
            --hpd-state-success-dot: {t.sucesso.destaque};
            --hpd-state-warning-bg: {t.aviso.fundo};
            --hpd-state-warning-bd: {t.aviso.borda};
            --hpd-state-warning-fg: {t.aviso.texto};
            --hpd-state-warning-dot: {t.aviso.destaque};
            --hpd-state-error-bg: {t.erro.fundo};
            --hpd-state-error-bd: {t.erro.borda};
            --hpd-state-error-fg: {t.erro.texto};
            --hpd-state-error-dot: {t.erro.destaque};
            --hpd-state-info-bg: {t.info.fundo};
            --hpd-state-info-bd: {t.info.borda};
            --hpd-state-info-fg: {t.info.texto};
            --hpd-state-info-dot: {t.info.destaque};
        }}

        .stApp {{
            background: {bg_app};
            color: {txt_main};
            font-family: var(--hpd-font-body);
        }}
        header[data-testid="stHeader"] {{
            background: {bg_header} !important;
            backdrop-filter: blur(6px);
        }}
        header[data-testid="stHeader"] * {{
            color: {txt_main} !important;
        }}
        .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5 {{
            font-family: 'Space Grotesk', sans-serif !important;
            letter-spacing: -0.02em;
            color: {txt_main};
        }}
        .stApp p, .stApp label, .stApp span {{ color: {txt_main}; }}
        .stApp [data-testid="stCaptionContainer"] p {{ color: {txt_muted} !important; }}
        section[data-testid="stSidebar"] {{
            background-color: {bg_side};
            border-right: 1px solid {border_card};
        }}
        section[data-testid="stSidebar"] * {{ color: {txt_main}; }}

        /* Widgets nativos adaptados ao modo Claro e Escuro (Streamlit 1.67+) */
        div[data-testid="stButtonGroup"] button,
        div[data-testid="stPopover"] button,
        button[kind="secondary"],
        button[kind="segmented_control"],
        button[kind="pills"] {{
            background-color: {bg_widget} !important;
            color: {txt_main} !important;
            border: 1px solid {border_card} !important;
        }}
        div[data-testid="stButtonGroup"] button *,
        div[data-testid="stPopover"] button *,
        button[kind="secondary"] *,
        button[kind="segmented_control"] *,
        button[kind="pills"] * {{
            color: {txt_main} !important;
        }}
        button[kind="secondary"]:disabled {{
            background-color: {btn_dis_bg} !important;
            color: {btn_dis_fg} !important;
            opacity: 0.55 !important;
            cursor: not-allowed !important;
        }}
        button[kind="secondary"]:disabled * {{
            color: {btn_dis_fg} !important;
        }}
        div[data-testid="stButtonGroup"] button:not([data-selected]):not([aria-checked="true"]):not([aria-pressed="true"]):hover,
        div[data-testid="stButtonGroup"] button:not([data-selected]):not([aria-checked="true"]):not([aria-pressed="true"])[data-hovered] {{
            background-color: {hover_pill_bg} !important;
            border-color: {bd_active} !important;
        }}
        div[data-testid="stButtonGroup"] button[data-selected],
        div[data-testid="stButtonGroup"] button[aria-checked="true"],
        div[data-testid="stButtonGroup"] button[aria-pressed="true"],
        div[data-testid="stButtonGroup"] button[data-testid*="Active"],
        button[kind="segmented_controlActive"],
        button[kind="pillsActive"],
        div[class*="st-key-btn_usar_ativo"] button {{
            background-color: {bg_active} !important;
            color: {fg_active} !important;
            border: 2px solid {bd_active} !important;
            box-shadow: 0 0 0 2px {ring_active} !important;
            font-weight: 600 !important;
        }}
        div[data-testid="stButtonGroup"] button[data-selected] *,
        div[data-testid="stButtonGroup"] button[aria-checked="true"] *,
        div[data-testid="stButtonGroup"] button[aria-pressed="true"] *,
        div[data-testid="stButtonGroup"] button[data-testid*="Active"] *,
        button[kind="segmented_controlActive"] *,
        button[kind="pillsActive"] *,
        div[class*="st-key-btn_usar_ativo"] button * {{
            color: {fg_active} !important;
            font-weight: 600 !important;
        }}
        /* Cores semânticas de urgência (Alta=vermelho, Média=amarelo, Baixa=verde)
           no filtro da Fila (todas, alta, media, baixa) e na Urgência real (alta, media, baixa). */
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(2),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(1) {{
            border-color: var(--hpd-state-error-bd) !important;
            color: var(--hpd-state-error-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(2) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(1) * {{
            color: var(--hpd-state-error-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(2):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(1):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) {{
            background-color: var(--hpd-state-error-bg) !important;
            border: 2px solid var(--hpd-state-error-dot) !important;
            box-shadow: 0 0 0 2px var(--hpd-state-error-bd) !important;
            color: var(--hpd-state-error-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(2):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(1):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) * {{
            color: var(--hpd-state-error-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(3),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(2) {{
            border-color: var(--hpd-state-warning-bd) !important;
            color: var(--hpd-state-warning-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(3) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(2) * {{
            color: var(--hpd-state-warning-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(3):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(2):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) {{
            background-color: var(--hpd-state-warning-bg) !important;
            border: 2px solid var(--hpd-state-warning-dot) !important;
            box-shadow: 0 0 0 2px var(--hpd-state-warning-bd) !important;
            color: var(--hpd-state-warning-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(3):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(2):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) * {{
            color: var(--hpd-state-warning-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(4),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(3) {{
            border-color: var(--hpd-state-success-bd) !important;
            color: var(--hpd-state-success-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(4) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(3) * {{
            color: var(--hpd-state-success-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(4):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]),
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(3):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) {{
            background-color: var(--hpd-state-success-bg) !important;
            border: 2px solid var(--hpd-state-success-dot) !important;
            box-shadow: 0 0 0 2px var(--hpd-state-success-bd) !important;
            color: var(--hpd-state-success-fg) !important;
        }}
        .st-key-filtro_urgencia div[data-testid="stButtonGroup"] button:nth-child(4):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) *,
        div[class*="st-key-urg_ui_"] div[data-testid="stButtonGroup"] button:nth-child(3):is([data-selected], [aria-checked="true"], [aria-pressed="true"], [kind="pillsActive"]) * {{
            color: var(--hpd-state-success-fg) !important;
        }}
        div[data-testid="stPopover"] button {{
            min-width: 82px !important;
            white-space: nowrap !important;
        }}
        div[data-testid="stSelectbox"] div:has(> input),
        div[data-testid="stSelectbox"] div:has(> button[aria-label="Open"]) {{
            background-color: {bg_widget} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
            cursor: pointer !important;
            user-select: none !important;
        }}
        div[data-testid="stSelectbox"] input {{
            background-color: transparent !important;
            color: {txt_main} !important;
            caret-color: transparent !important;
            cursor: pointer !important;
            user-select: none !important;
        }}
        div[data-testid="stSelectbox"] button[aria-label="Open"],
        div[data-testid="stSelectbox"] button[aria-label="Clear value"] {{
            background-color: transparent !important;
            color: {icon_muted} !important;
        }}
        div[data-testid="stSelectbox"] button[aria-label="Open"]:hover,
        div[data-testid="stSelectbox"] button[aria-label="Clear value"]:hover {{
            color: #7C3AED !important;
        }}
        div[data-testid="stSelectbox"] button[aria-label="Open"] svg,
        div[data-testid="stSelectbox"] button[aria-label="Clear value"] svg,
        div[data-testid="stSelectbox"] [data-testid="stSelectboxIcon"] svg {{
            fill: currentColor !important;
            color: inherit !important;
        }}
        [data-testid="stTooltipIcon"] svg,
        [data-testid="stTooltipHoverTarget"] svg {{
            fill: none !important;
            stroke: {icon_muted} !important;
            color: {icon_muted} !important;
        }}
        [data-testid="stTooltipIcon"]:hover svg,
        [data-testid="stTooltipHoverTarget"]:hover svg {{
            stroke: #7C3AED !important;
            color: #7C3AED !important;
        }}
        div[data-testid="stSelectboxVirtualDropdown"],
        div[data-testid="stSelectboxVirtualDropdown"] ul,
        div[data-testid="stSelectboxVirtualDropdown"] li,
        div[data-testid="stSelectboxVirtualDropdown"] [role="listbox"],
        div[data-testid="stSelectboxVirtualDropdown"] [role="option"] {{
            background-color: {bg_card} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
        }}
        div[data-testid="stSelectboxVirtualDropdown"] [data-hovered] [data-item-hl],
        div[data-testid="stSelectboxVirtualDropdown"] [data-focused] [data-item-hl] {{
            background-color: {bg_active} !important;
            color: {fg_active} !important;
        }}
        div[data-baseweb="select"] > div,
        div[data-baseweb="base-input"],
        textarea,
        input {{
            background-color: {bg_widget} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
        }}
        div[data-baseweb="select"] *,
        div[data-baseweb="select"] button {{
            background-color: transparent !important;
        }}
        div[data-baseweb="select"] > div {{
            background-color: {bg_widget} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
        }}
        div[data-baseweb="select"] svg {{
            fill: {icon_muted} !important;
        }}
        /* Alertas (st.info / st.warning / st.success) legíveis no Claro e Escuro */
        div[data-testid="stAlert"],
        div[data-testid="stAlert"] > div,
        div[data-testid="stAlert"] > div > div,
        div[data-testid="stAlertContainer"],
        div[data-testid="stNotification"],
        div[data-testid="stNotification"] > div,
        div[role="alert"],
        div[role="alert"] > div {{
            background-color: {bg_alert} !important;
            color: {txt_main} !important;
            border-radius: 10px !important;
        }}
        div[data-testid="stAlert"],
        div[data-testid="stNotification"] {{
            border: 1px solid {border_card} !important;
        }}
        div[data-testid="stAlert"] *,
        div[data-testid="stNotification"] *,
        div[role="alert"] * {{
            color: {txt_main} !important;
        }}
        /* Bolinhas de radio harmonizadas nos modos Claro e Escuro */
        label[data-testid="stRadioOption"]:not([data-selected]):not(:has(input:checked)) > div > div:first-child,
        div[role="radiogroup"] label:not([data-selected]):not(:has(input:checked)) > div:first-child {{
            background-color: {radio_off_bg} !important;
            border: 1.5px solid {radio_off_bd} !important;
        }}
        label[data-testid="stRadioOption"]:not([data-selected]):not(:has(input:checked)):hover > div > div:first-child {{
            background-color: {hover_pill_bg} !important;
            border-color: {bd_active} !important;
        }}
        label[data-testid="stRadioOption"][data-selected] > div > div:first-child,
        label[data-testid="stRadioOption"]:has(input:checked) > div > div:first-child,
        div[role="radiogroup"] label:has(input:checked) > div:first-child {{
            background-color: #7C3AED !important;
            border: 1.5px solid #7C3AED !important;
        }}
        label[data-testid="stRadioOption"][data-selected] > div > div:first-child > div,
        label[data-testid="stRadioOption"]:has(input:checked) > div > div:first-child > div,
        div[role="radiogroup"] label:has(input:checked) > div:first-child > div {{
            background-color: #FFFFFF !important;
        }}
        /* Alinhamento simétrico da fila + micro-feedback (deslocamento + seta) no item ativo */
        .st-key-fila_bento_card {{
            min-height: 440px;
        }}
        .st-key-fila_bento_card div[role="radiogroup"] label {{
            padding: 5px 10px;
            border-radius: 8px;
            border-left: 3px solid transparent;
            transition: padding-left 0.15s ease, background-color 0.15s ease;
            width: 100%;
        }}
        .st-key-fila_bento_card div[role="radiogroup"] label:has(input:checked),
        .st-key-fila_bento_card div[role="radiogroup"] label[data-selected] {{
            background-color: {bg_active} !important;
            border-left: 3px solid #7C3AED !important;
            padding-left: 15px !important;
            font-weight: 600 !important;
        }}
        .st-key-fila_bento_card div[role="radiogroup"] label:has(input:checked)::after,
        .st-key-fila_bento_card div[role="radiogroup"] label[data-selected]::after {{
            content: "→";
            margin-left: auto;
            color: {bd_active};
            font-weight: 700;
        }}
        div[data-baseweb="popover"],
        div[data-baseweb="popover"] > div,
        ul[role="listbox"],
        li[role="option"] {{
            background-color: {bg_card} !important;
            color: {txt_main} !important;
        }}
        div[data-testid="stExpander"],
        div[data-testid="stExpander"] details,
        div[data-testid="stExpander"] summary,
        div[data-testid="stExpander"] summary:focus,
        div[data-testid="stExpander"] div[data-testid="stExpanderDetails"] {{
            background-color: {bg_card} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
        }}
        div[data-testid="stExpander"] summary * {{
            color: {txt_main} !important;
        }}
        div[data-testid="stExpander"] summary:hover {{
            background-color: {bg_alert} !important;
            color: {txt_main} !important;
        }}
        div[data-testid="stExpander"] summary svg {{
            color: {icon_muted} !important;
            fill: currentColor !important;
        }}
        div[data-testid="stTable"] > div {{
            border-color: {border_card} !important;
            background-color: {bg_card} !important;
        }}
        div[data-testid="stTable"] table {{
            background-color: {bg_card} !important;
            color: {txt_main} !important;
        }}
        div[data-testid="stTable"] thead th {{
            background-color: {bg_alert} !important;
            color: {txt_muted} !important;
            border-color: {border_card} !important;
            font-weight: 600 !important;
        }}
        div[data-testid="stTable"] tbody th,
        div[data-testid="stTable"] tbody td {{
            background-color: {bg_card} !important;
            color: {txt_main} !important;
            border-color: {border_card} !important;
        }}
        div[data-testid="stTable"] tbody th {{
            font-weight: 600 !important;
        }}
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background: {bg_card};
            border: 1px solid {border_card} !important;
            border-radius: 12px !important;
            box-shadow: {shadow};
        }}
        .bento-kpi {{
            background: {bg_card};
            border: 1px solid {border_card};
            border-radius: 10px;
            padding: 14px 18px;
            min-height: 92px;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            position: relative;
            overflow: hidden;
            box-shadow: {shadow};
            transition: border-color 0.2s ease, box-shadow 0.2s ease;
        }}
        @keyframes hpdPulse {{
            0%, 100% {{
                box-shadow: 0 0 0 0 rgba(217, 43, 107, 0.38), {shadow};
                border-color: rgba(217, 43, 107, 0.68);
            }}
            50% {{
                box-shadow: 0 0 0 5px rgba(255, 107, 0, 0.10), 0 0 18px rgba(217, 43, 107, 0.34);
                border-color: rgba(255, 107, 0, 0.85);
            }}
        }}
        @keyframes hpdPlusSpin {{
            0% {{ transform: rotate(0deg) scale(0.92); }}
            70% {{ transform: rotate(360deg) scale(1); }}
            100% {{ transform: rotate(360deg) scale(1); }}
        }}
        .hpd-plus-spin {{
            transform-origin: center;
            animation: hpdPlusSpin 900ms cubic-bezier(.22,.61,.36,1) infinite;
        }}
        @media (prefers-reduced-motion: reduce) {{
            .hpd-plus-spin {{
                animation: none;
                transform: none;
            }}
        }}
        .bento-kpi.pulse-alert {{
            animation: hpdPulse 2.2s ease-in-out infinite;
        }}
        .bento-kpi.kpi-selected {{
            border: 2px solid #7C3AED !important;
            box-shadow: 0 0 16px rgba(124, 58, 237, 0.24);
        }}
        .kpi-dot-new {{
            display: inline-block;
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: #FF6B00;
            box-shadow: 0 0 8px rgba(255, 107, 0, 0.85);
            margin-left: 6px;
            vertical-align: middle;
        }}
        .msg-sent-box {{
            background: {bg_quote};
            border-left: 3px solid #10B981 !important;
            border: 1px solid rgba(16, 185, 129, 0.35);
            border-radius: 0 10px 10px 0;
            padding: 14px 16px;
            color: {txt_main};
            line-height: 1.55;
            white-space: pre-wrap;
        }}
        .st-key-caixa_resposta > div[data-testid="stVerticalBlockBorderWrapper"],
        div[class*="st-key-caixa_resposta"] {{
            border-color: rgba(124, 58, 237, 0.48) !important;
            box-shadow: 0 0 18px rgba(124, 58, 237, 0.14);
        }}
        .cascata-header {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 8px;
        }}
        .cascata-title {{
            font-family: 'Space Grotesk', sans-serif;
            font-weight: 700;
            font-size: 0.96rem;
            color: {txt_main};
        }}
        .cascata-counter {{
            font-size: 0.72rem;
            font-weight: 600;
            padding: 2px 9px;
            border-radius: 999px;
            background: {eyebrow_bg};
            color: {eyebrow_fg};
            border: 1px solid {eyebrow_bd};
            white-space: nowrap;
        }}
        .cascata-primary {{
            background: {bg_cascata_1};
            border: 1px solid {bd_cascata_1};
            border-left: 3px solid #7C3AED;
            border-radius: 10px;
            padding: 11px 14px;
            margin-bottom: 8px;
        }}
        .cascata-secondary {{
            background: {bg_cascata_2};
            border: 1px solid {border_card};
            border-left: 2px solid {txt_sub};
            border-radius: 8px;
            padding: 9px 12px;
            margin-bottom: 6px;
            margin-left: 8px;
        }}
        div[class*="st-key-cascata_box_"] {{
            background: {bg_cascata_1};
            border: 1px solid {bd_cascata_1} !important;
            border-left: 3px solid #7C3AED !important;
            border-radius: 10px !important;
            padding: 11px 14px !important;
            margin-bottom: 8px !important;
        }}
        div[class*="st-key-cascata_box_"] .cascata-box-inner {{
            margin-bottom: 8px;
        }}
        .cascata-item-top {{
            display: flex;
            flex-wrap: wrap;
            align-items: flex-start;
            justify-content: space-between;
            gap: 8px;
        }}
        .cascata-item-title {{
            font-weight: 600;
            font-size: 0.90rem;
            color: {txt_main};
            line-height: 1.4;
        }}
        .cascata-item-detail {{
            font-size: 0.82rem;
            color: {txt_muted};
            margin-top: 4px;
            line-height: 1.45;
        }}
        .cascata-badge {{
            font-size: 0.70rem;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 999px;
            background: {chip_bg};
            border: 1px solid {border_card};
            color: {txt_muted};
            white-space: nowrap;
        }}
        .bento-kpi::before {{
            content: "";
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 3px;
            background: linear-gradient(90deg, #5B2C98 0%, #D92B6B 50%, #FF6B00 100%);
        }}
        .bento-kpi-label {{
            font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em;
            text-transform: uppercase; color: {txt_muted}; margin-bottom: 4px;
        }}
        .bento-kpi-val {{
            font-family: 'Space Grotesk', sans-serif;
            font-size: 1.65rem; font-weight: 700; color: {txt_main}; line-height: 1.15;
        }}
        .bento-kpi-sub {{ font-size: 0.78rem; color: {txt_sub}; margin-top: 2px; }}
        .layer-strip {{ display: flex; gap: 8px; margin: 8px 0 10px 0; flex-wrap: wrap; }}
        .layer-chip {{
            display: inline-flex; align-items: center; gap: 7px;
            font-size: 0.76rem; font-weight: 600; padding: 4px 11px; border-radius: 999px;
            background: {chip_bg}; border: 1px solid {border_card}; color: {txt_muted};
        }}
        .layer-chip.pending {{ border-color: var(--hpd-state-warning-bd); color: {pend_fg}; }}
        .layer-chip.alert   {{ border-color: var(--hpd-state-error-bd); color: {alert_fg}; }}
        .layer-chip.done    {{ border-color: var(--hpd-state-success-bd); color: {done_fg}; }}
        .layer-chip.info    {{ border-color: var(--hpd-state-info-bd); color: var(--hpd-state-info-fg); }}
        .dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
        .dot-pending {{ background: var(--hpd-state-warning-dot); box-shadow: 0 0 8px rgba(245, 158, 11, 0.7); }}
        .dot-alert   {{ background: var(--hpd-state-error-dot); box-shadow: 0 0 8px rgba(217, 43, 107, 0.75); }}
        .dot-done    {{ background: var(--hpd-state-success-dot); box-shadow: 0 0 8px rgba(16, 185, 129, 0.7); }}
        .dot-info    {{ background: var(--hpd-state-info-dot); box-shadow: 0 0 8px rgba(56, 189, 248, 0.65); }}
        .hpd-state-success {{
            background: var(--hpd-state-success-bg);
            border: 1px solid var(--hpd-state-success-bd);
            color: var(--hpd-state-success-fg);
            border-radius: var(--hpd-radius-md);
            padding: var(--hpd-space-sm) var(--hpd-space-md);
        }}
        .hpd-state-warning {{
            background: var(--hpd-state-warning-bg);
            border: 1px solid var(--hpd-state-warning-bd);
            color: var(--hpd-state-warning-fg);
            border-radius: var(--hpd-radius-md);
            padding: var(--hpd-space-sm) var(--hpd-space-md);
        }}
        .hpd-state-error {{
            background: var(--hpd-state-error-bg);
            border: 1px solid var(--hpd-state-error-bd);
            color: var(--hpd-state-error-fg);
            border-radius: var(--hpd-radius-md);
            padding: var(--hpd-space-sm) var(--hpd-space-md);
        }}
        .hpd-state-info {{
            background: var(--hpd-state-info-bg);
            border: 1px solid var(--hpd-state-info-bd);
            color: var(--hpd-state-info-fg);
            border-radius: var(--hpd-radius-md);
            padding: var(--hpd-space-sm) var(--hpd-space-md);
        }}
        blockquote {{
            background: {bg_quote};
            border-left: 3px solid var(--hpd-brand-secondary) !important;
            border-radius: 0 var(--hpd-radius-md) var(--hpd-radius-md) 0;
            padding: var(--hpd-space-md) var(--hpd-space-lg) !important;
            color: {txt_main} !important;
        }}
        button[kind="primary"] {{
            background: var(--hpd-brand-gradient) !important;
            border: none !important;
            border-radius: 24px !important;
            color: {t.texto_sobre_destaque} !important;
            font-family: var(--hpd-font-heading) !important;
            font-weight: {t.tipografia.peso_destaque} !important;
        }}
        /* Passos intermediários (1 e 2): fundo sólido acessível #4F2D7F; degradê acessível reservado ao Passo 3 */
        div[class*="st-key-go2_"] button[kind="primary"],
        div[class*="st-key-go3_"] button[kind="primary"],
        .st-key-cta_step_1 button[kind="primary"],
        .st-key-cta_step_2 button[kind="primary"] {{
            background: {step_cta_bg} !important;
        }}
        button[kind="primary"] * {{ color: {t.texto_sobre_destaque} !important; }}
        button[kind="primary"]:disabled {{
            background: {btn_dis_bg} !important;
            color: {btn_dis_fg} !important;
        }}
        button[kind="primary"]:disabled * {{ color: {btn_dis_fg} !important; }}
        button:focus-visible,
        [role="radio"]:focus-visible {{
            outline: 3px solid var(--hpd-focus-ring) !important;
            outline-offset: 2px !important;
        }}
        .hpd-eyebrow {{
            display: inline-block; font-size: 0.70rem; letter-spacing: 0.12em;
            text-transform: uppercase; color: {eyebrow_fg} !important;
            background: {eyebrow_bg}; border: 1px solid {eyebrow_bd};
            border-radius: var(--hpd-radius-pill); padding: 3px 10px; margin-bottom: 6px; font-weight: 600;
        }}
        @keyframes hpdTicketPulse {{
            0%, 100% {{
                box-shadow: 0 0 0 0 rgba(124, 58, 237, 0.35);
                border-color: rgba(124, 58, 237, 0.55);
            }}
            50% {{
                box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.14);
                border-color: rgba(217, 43, 107, 0.72);
            }}
        }}
        .st-key-chamado_ativo_fila div[role="radiogroup"] label:has(span[style*="color"] ~ span[style*="color"]) {{
            border: 1px solid rgba(124, 58, 237, 0.45);
            border-radius: 8px;
            padding: 4px 8px;
            animation: hpdTicketPulse 2.2s ease-in-out infinite;
        }}
        @media (prefers-reduced-motion: reduce) {{
            .st-key-chamado_ativo_fila div[role="radiogroup"] label:has(span[style*="color"] ~ span[style*="color"]) {{
                animation: none !important;
            }}
        }}
        #MainMenu {{ visibility: hidden; }}
        [data-testid="stAppDeployButton"] {{ display: none; }}
        .st-key-login_controles {{
            margin-top: -32px !important;
            margin-bottom: 32px !important;
        }}
        </style>
        """
        ).strip(),
        unsafe_allow_html=True,
    )


# Alias de compatibilidade preservado para chamadores e testes existentes.
render_dxc_theme = render_tema


def render_marca(
    dark_mode: bool = False,
    *,
    animate_plus: bool = False,
    escala: float = 1.0,
    centralizar: bool = False,
) -> None:
    """Renderiza a marca própria Human + Desk (tipografia e símbolo geométrico `+`)."""
    t = obter_tokens_tema(dark_mode)
    logo_color = t.texto_principal
    classe_plus = " hpd-plus-spin" if animate_plus else ""
    tamanho_svg = round(34 * escala)
    justificativa = "justify-content:center;" if centralizar else ""
    alinhamento_texto = "text-align:center;" if centralizar else ""
    st.markdown(
        f"""
        <div role="img" aria-label="Human + Desk" style="display:flex;align-items:center;{justificativa}gap:{t.espacamento.md};margin:6px 0 {t.espacamento.xl} 0;">
            <div style="font-family:{t.tipografia.familia_titulo};font-size:calc({t.tipografia.tam_kpi} * {escala});font-weight:{t.tipografia.peso_titulo};line-height:1.05;color:{logo_color};{alinhamento_texto}">
                Human<br>Desk
            </div>
            <svg class="{classe_plus.strip()}" width="{tamanho_svg}" height="{tamanho_svg}" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
                <defs>
                    <linearGradient id="hpdGrad" x1="0" y1="0" x2="40" y2="40" gradientUnits="userSpaceOnUse">
                        <stop offset="0%" stop-color="{t.marca_escura}"/>
                        <stop offset="50%" stop-color="{t.marca_secundaria}"/>
                        <stop offset="100%" stop-color="{t.marca_acento}"/>
                    </linearGradient>
                </defs>
                <path d="M14 4H26V14H36V26H26V36H14V26H4V14H14V4Z" fill="url(#hpdGrad)"/>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )


# Alias de compatibilidade preservado para chamadores e testes existentes.
render_dxc_logo = render_marca


def _definir_idioma(novo: str) -> None:
    """Atualiza o idioma e gira `_lang_seq` para fechar o popover no rerun."""
    st.session_state["lang"] = novo
    st.session_state["_lang_seq"] = int(st.session_state.get("_lang_seq", 0)) + 1


def render_language_selector() -> str:
    """Renderiza o seletor PT/EN e devolve o idioma ativo."""
    if "lang" not in st.session_state:
        st.session_state["lang"] = "PT"
    idioma_antes = st.session_state["lang"]
    with st.popover(f"🌐 {idioma_antes}"):
        if st.button(
            "Português (PT)",
            width="stretch",
            key="set_lang_pt",
            on_click=_definir_idioma,
            args=("PT",),
        ):
            st.session_state["lang"] = "PT"
            if idioma_antes != "PT":
                st.session_state["_lang_seq"] = int(st.session_state.get("_lang_seq", 0)) + 1
                st.rerun()
        if st.button(
            "English (EN)",
            width="stretch",
            key="set_lang_en",
            on_click=_definir_idioma,
            args=("EN",),
        ):
            st.session_state["lang"] = "EN"
            if idioma_antes != "EN":
                st.session_state["_lang_seq"] = int(st.session_state.get("_lang_seq", 0)) + 1
                st.rerun()
    lang: str = st.session_state["lang"]
    return lang


def _avancar_cascata(state_key: str, total: int) -> None:
    """Revela o próximo item da lista progressiva até o limite total."""
    atual = int(st.session_state.get(state_key, 1))
    st.session_state[state_key] = min(atual + 1, total)


def _recolher_cascata(state_key: str) -> None:
    """Recolhe os níveis secundários, mantendo apenas o destaque principal."""
    st.session_state[state_key] = 1


def render_card_cascata(
    titulo: str,
    itens: list[dict],
    chave_unica: str,
    vazio: str = "Nenhum item disponível.",
    subtitulo: str | None = None,
    envolver_card: bool = True,
) -> None:
    """Renderiza um bloco com exibição progressiva em cascata (fundamentos visuais Human + Desk).

    Exibe cabeçalho com contador, nível 1 em destaque e revelação progressiva sob
    demanda dos itens secundários. Cada dict aceita `titulo`, `detalhe`, `badge`
    e `alerta` (todos opcionais exceto `titulo`).
    """
    state_key = f"cascata_visiveis_{chave_unica}"
    total = len(itens)
    lang = st.session_state.get("lang", "PT")
    min_visiveis = max([1] + [i + 1 for i, it in enumerate(itens) if it.get("button")]) if total > 0 else 0
    visiveis = min(max(int(st.session_state.get(state_key, min_visiveis)), min_visiveis), total) if total > 0 else 0
    if total > 0:
        contador = f"{visiveis} de {total}" if lang == "PT" else f"{visiveis} of {total}"
    else:
        contador = "Total: 0"

    def _render_corpo() -> None:
        st.markdown(
            f'<div class="cascata-header">'
            f'<span class="cascata-title">{html.escape(titulo)}</span>'
            f'<span class="cascata-counter">{html.escape(contador)}</span>'
            f"</div>",
            unsafe_allow_html=True,
        )
        if subtitulo:
            st.caption(subtitulo)
        if total == 0:
            st.caption(vazio)
            return

        for idx, item in enumerate(itens[:visiveis]):
            classe = "cascata-primary" if idx == 0 else "cascata-secondary"
            item_titulo = html.escape(str(item.get("titulo", "")))
            item_badge = str(item.get("badge") or "").strip()
            item_detalhe = str(item.get("detalhe") or "").strip()
            badge_html = f'<span class="cascata-badge">{html.escape(item_badge)}</span>' if item_badge else ""
            detalhe_html = (
                f'<div class="cascata-item-detail">{html.escape(item_detalhe)}</div>'
                if item_detalhe
                else ""
            )
            _render_btn = item.get("button")
            if _render_btn:
                with st.container(key=f"cascata_box_{chave_unica}_{idx}"):
                    st.markdown(
                        f'<div class="cascata-box-inner">'
                        f'<div class="cascata-item-top">'
                        f'<span class="cascata-item-title">{item_titulo}</span>'
                        f"{badge_html}"
                        f"</div>"
                        f"{detalhe_html}"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    if item.get("alerta"):
                        st.warning(item["alerta"])
                    ativo_btn = bool(_render_btn.get("active"))
                    lbl_btn = _render_btn["label"]
                    if ativo_btn and not lbl_btn.startswith("✓"):
                        lbl_btn = f"✓ {lbl_btn}"
                    cnt_key = (
                        f"btn_usar_ativo_{_render_btn['key']}"
                        if ativo_btn
                        else f"btn_usar_padrao_{_render_btn['key']}"
                    )
                    with st.container(key=cnt_key):
                        st.button(
                            lbl_btn,
                            key=_render_btn["key"],
                            width="stretch",
                            on_click=_render_btn["on_click"],
                            args=_render_btn.get("args", ()),
                        )
            else:
                st.markdown(
                    f'<div class="{classe}">'
                    f'<div class="cascata-item-top">'
                    f'<span class="cascata-item-title">{item_titulo}</span>'
                    f"{badge_html}"
                    f"</div>"
                    f"{detalhe_html}"
                    f"</div>",
                    unsafe_allow_html=True,
                )
                if item.get("alerta"):
                    st.warning(item["alerta"])

        if total > 1:
            lbl_next = "Mostrar próximo (+1) ↓" if lang == "PT" else "Show next (+1) ↓"
            lbl_reset = "Recolher ↑" if lang == "PT" else "Collapse ↑"
            if visiveis < total and visiveis > 1:
                with st.container(horizontal=True):
                    st.button(
                        lbl_next,
                        key=f"cascata_next_{chave_unica}",
                        width="stretch",
                        on_click=_avancar_cascata,
                        args=(state_key, total),
                    )
                    st.button(
                        lbl_reset,
                        key=f"cascata_reset_{chave_unica}",
                        width="stretch",
                        on_click=_recolher_cascata,
                        args=(state_key,),
                    )
            elif visiveis < total:
                st.button(
                    lbl_next,
                    key=f"cascata_next_{chave_unica}",
                    width="stretch",
                    on_click=_avancar_cascata,
                    args=(state_key, total),
                )
            else:
                st.button(
                    lbl_reset,
                    key=f"cascata_reset_{chave_unica}",
                    width="stretch",
                    on_click=_recolher_cascata,
                    args=(state_key,),
                )

    if envolver_card:
        with st.container(border=True):
            _render_corpo()
    else:
        _render_corpo()
