"""Testes dedicados para cores semânticas de urgência, Painel do Cliente e provedor GPT."""
from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src import config, finops, llm, tema_dxc, ui_cliente
from src.textos import I18N
from src.triagem import triar

TXT_PT = I18N["PT"]
TXT_EN = I18N["EN"]


# ------------------------------------------------ 1. Cores semânticas de urgência


@pytest.mark.parametrize("dark_mode", [False, True])
def test_tema_aplica_cores_semanticas_de_urgencia_na_fila_e_no_seletor(dark_mode):
    with patch.object(tema_dxc.st, "markdown") as mock_md:
        tema_dxc.render_tema(dark_mode=dark_mode)
        css = mock_md.call_args[0][0]

    for seletor in (
        ".st-key-filtro_urgencia div[data-testid=\"stButtonGroup\"] button:nth-child(2)",
        ".st-key-filtro_urgencia div[data-testid=\"stButtonGroup\"] button:nth-child(3)",
        ".st-key-filtro_urgencia div[data-testid=\"stButtonGroup\"] button:nth-child(4)",
        "div[class*=\"st-key-urg_ui_\"] div[data-testid=\"stButtonGroup\"] button:nth-child(1)",
        "div[class*=\"st-key-urg_ui_\"] div[data-testid=\"stButtonGroup\"] button:nth-child(2)",
        "div[class*=\"st-key-urg_ui_\"] div[data-testid=\"stButtonGroup\"] button:nth-child(3)",
        "--hpd-state-error-fg",
        "--hpd-state-warning-fg",
        "--hpd-state-success-fg",
    ):
        assert seletor in css, f"Seletor/token ausente ({dark_mode=}): {seletor}"


# ------------------------------------------------ 2. Painel do Cliente (sem login)


def test_analisar_comunicado_cliente_sem_pii_e_com_pii():
    with pytest.raises(ValueError, match="comunicado"):
        ui_cliente.analisar_comunicado_cliente("   ")

    limpo = ui_cliente.analisar_comunicado_cliente(
        "O sistema de faturamento travou hoje cedo.",
        fora_horario=True,
    )
    assert limpo.requer_redirecionamento is False
    assert limpo.tipos_dados_pessoais == ()
    assert limpo.fora_horario_comercial is True

    com_pii = ui_cliente.analisar_comunicado_cliente(
        "Meu CPF é 123.456.789-09 e meu e-mail é joao@empresa.com.",
        fora_horario=False,
    )
    assert com_pii.requer_redirecionamento is True
    assert "CPF" in com_pii.tipos_dados_pessoais
    assert "EMAIL" in com_pii.tipos_dados_pessoais
    assert "123.456.789-09" not in com_pii.texto_mascarado
    assert "joao@empresa.com" not in com_pii.texto_mascarado


@pytest.mark.parametrize("prefixo", ["marina", "rafael"])
def test_render_painel_cliente_funciona_sem_login_em_marina_e_rafael(monkeypatch, prefixo):
    st_falso = MagicMock()
    st_falso.session_state = {
        f"cliente_{prefixo}_texto": "Meu e-mail é maria@empresa.com e o portal travou.",
    }
    st_falso.expander.side_effect = lambda *a, **kw: nullcontext()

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
    st_falso.toggle.return_value = True
    st_falso.button.return_value = True

    estados: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_cliente, "st", st_falso)
    monkeypatch.setattr(
        ui_cliente, "render_estado", lambda tipo, msg, **kw: estados.append((tipo, msg))
    )

    ui_cliente.render_painel_cliente(TXT_PT, chave_prefixo=prefixo)

    tipos_estado = [tipo for tipo, _ in estados]
    assert "sucesso" in tipos_estado
    assert "info" in tipos_estado  # aviso de horário comercial
    assert "aviso" in tipos_estado  # redirecionamento por dado pessoal (EMAIL)
    assert any("EMAIL" in msg for tipo, msg in estados if tipo == "aviso")


# ------------------------------------------------ 3. Suporte a GPT (OpenAI) + fallback


def test_resolver_provider_gpt_faz_fallback_sem_chave_e_ativa_com_chave(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert llm.resolver_provider("gpt") == "regras"
    assert llm.resolver_provider("openai") == "regras"
    assert llm.resolver_provider("GPT / OpenAI (API)") == "regras"

    monkeypatch.setenv("OPENAI_API_KEY", "sk-teste-ficticio")
    assert llm.resolver_provider("gpt") == "gpt"
    assert llm.resolver_provider("openai") == "gpt"
    assert llm.modelo_padrao_provider("gpt") == llm.GPT_MODEL_PADRAO


def test_chamar_gpt_mockado_contabiliza_tokens_e_custo_finops():
    class _CompletionsFake:
        def create(self, **kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Resposta GPT simulada"))],
                usage=SimpleNamespace(prompt_tokens=1000, completion_tokens=500),
            )

    cliente_fake = SimpleNamespace(chat=SimpleNamespace(completions=_CompletionsFake()))

    with llm.usar_contadores():
        resp = llm.chamar_gpt(
            prompt_usuario="Teste",
            prompt_sistema="Sistema",
            modelo="gpt-4o-mini",
            cliente=cliente_fake,
        )
        resumo = llm.obter_resumo_finops()

    assert resp.provider == "gpt"
    assert resp.modelo == "gpt-4o-mini"
    assert resp.texto == "Resposta GPT simulada"
    assert resp.tokens_entrada == 1000
    assert resp.tokens_saida == 500
    assert resp.custo_usd == finops.calcular_custo_usd("gpt-4o-mini", 1000, 500)
    assert resumo.chamadas == 1
    assert resumo.custo_usd == resp.custo_usd


def test_gpt_respeita_fail_closed_sem_ner_e_fallback_em_erro(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-teste-ficticio")
    texto = "O sistema de faturamento travou hoje cedo."

    with llm.usar_contadores():
        res_ner = llm.gerar_resposta_roteada(
            texto,
            provider="gpt",
            fallback_offline_fn=lambda _: "ok-local",
            ner_disponivel=False,
        )
    assert res_ner.provider == "regras"
    assert res_ner.fallback_acionado is True

    with llm.usar_contadores():
        _, origem_tri = llm.triagem_com_origem(texto, provider="gpt", ner_disponivel=False)
        _, origem_rasc = llm.rascunho_com_origem(
            texto, triar(texto), provider="gpt", ner_disponivel=False
        )
    assert origem_tri == "fallback"
    assert origem_rasc == "fallback"

    with (
        llm.usar_contadores(),
        patch.object(llm, "chamar_gpt", side_effect=RuntimeError("erro simulado openai")),
    ):
        res_err = llm.gerar_resposta_roteada(
            texto,
            provider="gpt",
            fallback_offline_fn=lambda _: "fallback-local",
            ner_disponivel=True,
        )
    assert res_err.provider == "regras"
    assert res_err.texto == "fallback-local"
    assert res_err.fallback_acionado is True


def test_config_producao_exige_openai_api_key_para_gpt(monkeypatch):
    monkeypatch.setenv("APP_ENV", "producao")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cfg = config.resolver_config()
    assert cfg.llm_provider == "gpt"
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        cfg.validar_producao()


def test_painel_cliente_fail_closed_omite_texto_quando_ner_falha():
    from src.mascara import PLACEHOLDER_OMITIDO, ResultadoMascara

    with patch.object(
        ui_cliente,
        "mascarar",
        return_value=ResultadoMascara(
            texto="Relato com Beatriz Lima sem NER",
            tipos_encontrados=[],
            ner_disponivel=False,
        ),
    ):
        res = ui_cliente.analisar_comunicado_cliente("Relato com Beatriz Lima sem NER")

    assert res.ner_disponivel is False
    assert res.requer_redirecionamento is True
    assert res.texto_mascarado == PLACEHOLDER_OMITIDO
    assert "Beatriz Lima" not in res.texto_mascarado
    assert "NER_INDISPONIVEL" in res.tipos_dados_pessoais


def test_gpt_nao_chama_api_nem_vaza_pii_quando_ner_falha(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-teste-ficticio")
    chamou_api = []

    def _nao_deve_chamar(*args, **kwargs):
        chamou_api.append((args, kwargs))
        raise AssertionError("API GPT não pode ser chamada com ner_disponivel=False")

    with (
        llm.usar_contadores(),
        patch.object(llm, "chamar_gpt", side_effect=_nao_deve_chamar),
    ):
        tri, origem_tri = llm.triagem_com_origem(
            "CPF 123.456.789-09 travou o sistema",
            provider="gpt",
            ner_disponivel=False,
        )
        _, origem_rasc = llm.rascunho_com_origem(
            "CPF 123.456.789-09 travou o sistema",
            tri,
            provider="gpt",
            ner_disponivel=False,
        )

    assert chamou_api == []
    assert origem_tri == "fallback"
    assert origem_rasc == "fallback"


# ------------------------------------------------ 4. Modalidades e fluxo progressivo Marina


def test_sugerir_modalidade_separa_orientado_e_presencial(itens_regras):
    from src.painel import sugerir_modalidade

    item_base = itens_regras[0]
    presencial = item_base.model_copy(
        update={"texto_mascarado": "A impressora do 3o andar travou e o notebook nao liga."}
    )
    orientado = item_base.model_copy(
        update={
            "texto_mascarado": "Esqueci minha senha do portal e preciso redefinir o acesso.",
            "triagem": item_base.triagem.model_copy(update={"intencao": "acesso"}),
        }
    )

    assert sugerir_modalidade(presencial) == "atendimento_presencial"
    assert sugerir_modalidade(orientado) == "suporte_orientado"


def test_callbacks_etapa3_incorporar_e_dispensar_atualizam_resposta_e_estado(monkeypatch):
    from src import ui_marina
    from src.redator import PEND_PRAZO

    st_falso = MagicMock()
    st_falso.session_state = {
        "estado_chamados": {"C01": {"resposta": ""}},
        "resp_ui_C01": f"Olá! Retorno {PEND_PRAZO}.",
    }
    monkeypatch.setattr(ui_marina, "st", st_falso)

    ui_marina._dispensar_sugestao("C01")
    assert st_falso.session_state["estado_chamados"]["C01"]["decidiu_sugestao_oars"] == "dispensar"

    ui_marina._incorporar_trecho_na_resposta("resp_ui_C01", "Usar portal web.", "C01", "solucao")
    assert "Usar portal web." in st_falso.session_state["resp_ui_C01"]
    assert st_falso.session_state["estado_chamados"]["C01"]["etapas_acervo_status"]["solucao"] == "incorporar"

    ui_marina._incorporar_prazo_na_resposta("resp_ui_C01", "hoje até 16h", "C01")
    assert "hoje até 16h" in st_falso.session_state["resp_ui_C01"]
    assert PEND_PRAZO not in st_falso.session_state["resp_ui_C01"]
    assert PEND_PRAZO not in st_falso.session_state["resp_ui_C01"]

    ui_marina._dispensar_etapa_acervo("C01", "passos")
    assert st_falso.session_state["estado_chamados"]["C01"]["etapas_acervo_status"]["passos"] == "dispensar"
