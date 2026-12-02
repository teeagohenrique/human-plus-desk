"""Elementos compartilhados pelas telas: caminhos, cache da fila, formatação e gráficos.

Camada de apresentação. Regras de negócio ficam em `src/painel.py`,
persistência em `src/repositorio.py` e textos em `src/textos.py`.
"""
import inspect
import json
import re
from collections.abc import Callable
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import altair as alt
import streamlit as st

from src import acervo
from src.empresas import rastreio_corporativo
from src.painel import carregar_historico, montar_fila
from src.percepcao import JANELA_DIAS, LEITURAS
from src.tema_dxc import obter_tokens_tema

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "data" / "painel_log.jsonl"
LOG_SIM = RAIZ / "data" / "painel_simulado.jsonl"
CONFIG = RAIZ / "data" / "calibracao_config.json"
FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")

ICONE_URGENCIA = {
    "alta": ":material/warning:",
    "media": ":material/error:",
    "baixa": ":material/info:",
}
COR_URGENCIA = {
    "alta": "red",
    "media": "yellow",
    "baixa": "green",
}
_ESTADOS: dict[str, tuple[Callable[..., object], str]] = {
    "info": (st.info, ":material/info:"),
    "vazio": (st.info, ":material/inbox:"),
    "sucesso": (st.success, ":material/check_circle:"),
    "aviso": (st.warning, ":material/warning:"),
    "erro": (st.error, ":material/error:"),
}


def rotulo_urgencia(chave: str, txt: dict) -> str:
    """Rótulo de urgência com ícone Material, cor e texto explícito."""
    icone = ICONE_URGENCIA.get(chave, "")
    rotulo = txt["niveis"].get(chave, chave)
    cor = COR_URGENCIA.get(chave)
    texto = f":{cor}[{rotulo}]" if cor else rotulo
    return f"{icone} {texto}".strip()


def rotulo_origem_ia(origem: str | None, txt: dict) -> str:
    """Mostra a origem efetiva registrada, sem expor identificadores internos."""
    if not origem:
        return str(txt["origem_desconhecida"])
    return str(txt.get("origens", {}).get(origem, txt["origem_desconhecida"]))


def avisos_limitacao_ia(
    *origens: str | None,
    ner_disponivel: bool | None = None,
    txt: dict,
) -> list[str]:
    """Avisos curtos sobre limitações com evidência no processamento.

    Não infere o motivo do fallback: os motivos ficam em contadores globais,
    não no registro por chamado.
    """
    avisos: list[str] = []
    if any(origem == "fallback" for origem in origens):
        avisos.append(txt["ia_fallback_notice"])
    if ner_disponivel is False:
        avisos.append(txt["ia_ner_notice"])
    return avisos


def render_estado(tipo: str, mensagem: str, *, titulo: str | None = None) -> None:
    """Renderiza um estado com o comando Streamlit nativo e ícone padronizado."""
    comando, icone = _ESTADOS[tipo]
    comando(mensagem, title=titulo, icon=icone, width="stretch")


_TOKENS_GRAFICO_PADRAO = obter_tokens_tema(dark_mode=True).grafico
DESTAQUE_ROXO = _TOKENS_GRAFICO_PADRAO.destaque_primario
DESTAQUE_LARANJA = _TOKENS_GRAFICO_PADRAO.destaque_secundario
_RE_PADRAO = re.compile(r"há (\d+) chamados.*?últimos (\d+) dias")


@st.cache_resource
def _cache_filas() -> dict[tuple[str, str, str], list]:
    return {}


def _aceita_progresso(fn) -> bool:
    try:
        return "ao_avancar" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False


def _limpar_cache_filas() -> None:
    _cache_filas().clear()


def fila_base(provider: str = "regras", model: str = "", txt: dict | None = None):
    chave = (provider, model or "", "acervo_v2")
    cache = _cache_filas()
    if chave in cache:
        return list(cache[chave])

    chamados = json.loads((RAIZ / "data" / "chamados_simulados.json").read_text(encoding="utf-8"))["chamados"]
    hist = carregar_historico(RAIZ / "data" / "historico_simulado.json")
    modelo_arg = model or None

    if provider in ("gemini", "gpt", "bedrock") and _aceita_progresso(montar_fila):
        total_etapas = len(chamados) * 2
        t = txt or {}
        if provider == "bedrock":
            tpl_init = t.get("bedrock_progress_init", "Montando a fila com AWS Bedrock: 0/{total}…")
            tpl_step = t.get("bedrock_progress_step", "Montando a fila com AWS Bedrock: {passo}/{total} ({etapa})")
        elif provider == "gpt":
            tpl_init = t.get("gpt_progress_init", "Montando a fila com GPT (OpenAI): 0/{total}…")
            tpl_step = t.get("gpt_progress_step", "Montando a fila com GPT (OpenAI): {passo}/{total} ({etapa})")
        else:
            tpl_init = t.get("gemini_progress_init", "Montando a fila com Gemini: 0/{total}…")
            tpl_step = t.get("gemini_progress_step", "Montando a fila com Gemini: {passo}/{total} ({etapa})")
        lbl_triagem = t.get("triage", "Triagem")
        lbl_sugestao = t.get("draft", "Sugestão")
        slot = st.empty()
        barra = slot.progress(0.0, text=tpl_init.format(total=total_etapas))

        def _atualizar(passo: int, total: int, etapa: str) -> None:
            cid, fase = etapa.split(":", 1) if ":" in etapa else ("", etapa)
            fase_lbl = lbl_triagem if fase == "triagem" else lbl_sugestao
            desc = f"{cid} · {fase_lbl}" if cid else fase_lbl
            frac = min(1.0, passo / total) if total else 1.0
            barra.progress(frac, text=tpl_step.format(passo=passo, total=total, etapa=desc))

        try:
            itens = montar_fila(chamados, hist, provider=provider, model=modelo_arg, ao_avancar=_atualizar)
        finally:
            slot.empty()
    else:
        itens = montar_fila(chamados, hist, provider=provider, model=modelo_arg)

    cache[chave] = list(itens)
    return itens


setattr(fila_base, "clear", _limpar_cache_filas)


def formatar_data_hora(iso_str: str | None, lang: str = "PT") -> str:
    """Converte timestamp ISO para horário de São Paulo (PT ou EN)."""
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str)
        if dt.tzinfo is not None:
            dt = dt.astimezone(FUSO_LOCAL)
        fmt = "%Y-%m-%d at %H:%M:%S" if lang == "EN" else "%d/%m/%Y às %H:%M:%S"
        return dt.strftime(fmt)
    except ValueError:
        return iso_str[:19].replace("T", " ")


def nome_sinal(sinal: str, txt: dict) -> str:
    """Rótulo legível de um sinal da triagem (ou de uma evidência do histórico)."""
    if sinal.startswith("historico:"):
        prefixo = txt.get("history_prefix", "Histórico")
        return f"{prefixo} ({sinal.split(':', 1)[1]})"
    rotulo: str = txt["sinais"].get(sinal, sinal.replace("_", " ").capitalize())
    return rotulo


def traduzir_leitura(chave: str, txt: dict) -> str:
    """Rótulo traduzido de uma interpretação padronizada do caso."""
    return txt.get("leituras", {}).get(chave) or LEITURAS.get(chave, chave)


def traduzir_palpite(palpite, txt: dict) -> tuple[str, str]:
    """Traduz hipótese e pergunta de confirmação a partir de `palpite.tipo`."""
    tipo = getattr(palpite, "tipo", "")
    hip_tpl = txt.get("hipoteses", {}).get(tipo)
    perg = txt.get("perguntas_hipotese", {}).get(tipo) or palpite.pergunta_confirmacao
    if not hip_tpl:
        return palpite.hipotese, perg
    n_ev = len(getattr(palpite, "evidencias", ()) or ())
    return hip_tpl.format(n=n_ev, dias=JANELA_DIAS), perg


def linha_acervo(topico_id: str | None, palavras: list[str] | None, txt: dict) -> str:
    """Linha da Análise Contextual que liga o problema ao tópico do acervo (ou '' se não houver)."""
    topico = acervo.obter_topico(topico_id) if topico_id else None
    if topico is None:
        return ""
    idioma = txt.get("lang_code", "PT")
    titulo_material = acervo.texto_material(topico.material_id, "titulo", idioma)
    titulo_topico = acervo.texto_topico(topico, "titulo", idioma)
    solucao = acervo.texto_topico(topico, "solucao_provisoria", idioma)
    partes = [f"{txt['acervo_label']}: {titulo_material} › {titulo_topico}"]
    if palavras:
        partes.append(f"{txt['acervo_words']}: {', '.join(palavras)}")
    partes.append(f"{txt['acervo_solution']}: {solucao}")
    return " | ".join(partes)


def topico_do_item(item) -> tuple[acervo.Topico | None, list[str]]:
    """Tópico do acervo e palavras-chave associadas ao chamado, se houver."""
    for p in getattr(item, "palpites", ()) or ():
        tid = getattr(p, "acervo_topico_id", None)
        if tid:
            topico = acervo.obter_topico(tid)
            if topico is not None:
                return topico, list(getattr(p, "acervo_palavras", ()) or ())
    achado = acervo.buscar(item.texto_mascarado, item.triagem.intencao)
    if achado is not None:
        return achado.topico, achado.palavras
    return None, []


@lru_cache(maxsize=1)
def _cadastro_simulado_supervisao() -> dict[str, str]:
    caminho = RAIZ / "data" / "supervisao_simulada.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    return {str(chave): str(nome) for chave, nome in dados.get("clientes", {}).items()}


@lru_cache(maxsize=1)
def _cadastro_simulado_supervisao_completo() -> dict[str, dict[str, str]]:
    """Cadastro fictício completo: nome, empresa, função e matrícula por chamado."""
    caminho = RAIZ / "data" / "supervisao_simulada.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    nomes = {str(chave): str(valor) for chave, valor in dados.get("clientes", {}).items()}
    empresas = {str(chave): str(valor) for chave, valor in dados.get("empresas", {}).items()}
    funcoes = {str(chave): str(valor) for chave, valor in dados.get("funcoes", {}).items()}
    matriculas = {str(chave): str(valor) for chave, valor in dados.get("matriculas", {}).items()}
    return {
        cid: {
            "nome": nome,
            "empresa": empresas.get(cid, "Empresa não informada"),
            "funcao": funcoes.get(cid, "Função não informada"),
            "matricula": matriculas.get(cid, "—"),
        }
        for cid, nome in nomes.items()
    }


def dados_simulados_supervisao(chamado_id: str) -> dict[str, str]:
    """Dados de identificação do solicitante na visão do Rafael; Marina não os recebe."""
    base = _cadastro_simulado_supervisao_completo().get(chamado_id)
    if base is not None:
        rastreio = rastreio_corporativo(chamado_id, nome_empresa=base.get("empresa"))
        return {
            **base,
            "cnpj": rastreio["cnpj"],
            "telefone": rastreio["telefone"],
            "email": rastreio["email"],
        }
    rastreio = rastreio_corporativo(chamado_id)
    return {
        "nome": rastreio["usuario"],
        "empresa": rastreio["empresa"],
        "cnpj": rastreio["cnpj"],
        "telefone": rastreio["telefone"],
        "email": rastreio["email"],
        "funcao": "Usuário corporativo (simulado)",
        "matricula": f"M-{chamado_id}",
    }



def resolver_arroba_rafael(chamado_id: str, texto: str | None) -> str:
    """Substitui o `@` pelo nome do cliente/paciente exclusivamente na visão do Rafael.

    A Marina só vê `@` (inclusive em Finalizados); o Rafael vê o nome resolvido.
    """
    if not texto:
        return ""
    nome = _cadastro_simulado_supervisao().get(chamado_id, f"Cliente {chamado_id}")
    return re.sub(r"(?<!\w)@(?!\w)", nome, texto)


def traduzir_hipotese_salva(texto: str, n_evidencias: int, txt: dict) -> str:
    """Traduz hipóteses salvas em registros de supervisão pela estrutura PT."""
    hips = txt.get("hipoteses", {})
    if not hips or txt.get("lang_code") == "PT":
        return texto
    if "solução provisória" in texto or "prazo mencionado" in texto:
        traducao: str = hips.get("necessidade_nao_dita", texto)
        return traducao
    if "caso isolado" in texto:
        m = _RE_PADRAO.search(texto)
        n = int(m.group(1)) if m else n_evidencias
        dias = int(m.group(2)) if m else JANELA_DIAS
        tpl = hips.get("padrao")
        return tpl.format(n=n, dias=dias) if tpl else texto
    if "repetição pode estar pesando" in texto:
        traducao_risco: str = hips.get("risco_recorrencia", texto)
        return traducao_risco
    return texto


def estilizar_grafico(chart: alt.Chart, escuro: bool = True) -> alt.Chart:
    """Ajusta eixos e legendas de um gráfico Altair aos tokens do tema Claro/Escuro."""
    g = obter_tokens_tema(dark_mode=escuro).grafico
    grafico: alt.Chart = (
        chart.configure_view(strokeWidth=0, fill="transparent")
        .configure(background="transparent")
        .configure_axis(
            labelColor=g.eixo_rotulo,
            titleColor=g.eixo_titulo,
            gridColor=g.grade,
            domainColor=g.dominio,
        )
        .configure_legend(labelColor=g.eixo_rotulo, titleColor=g.eixo_titulo)
    )
    return grafico
