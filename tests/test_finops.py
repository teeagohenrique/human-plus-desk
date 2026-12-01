"""Testes determinísticos do módulo de domínio FinOps (`src/finops.py`)."""

import pytest

from src.finops import (
    DATA_REFERENCIA_TARIFAS,
    NOTA_TARIFAS_REFERENCIA,
    TABELA_PRECOS_LLM,
    TABELA_PRECOS_USD_POR_1M,
    ResumoFinOps,
    calcular_custo_usd,
    obter_tarifa_modelo,
    tarifa_conhecida,
)


def test_tabela_precos_expoe_motores_locais_gemini_e_bedrock():
    assert TABELA_PRECOS_LLM is TABELA_PRECOS_USD_POR_1M
    for gratuito in (
        "regras",
        "regras-deterministicas-v2",
        "ml_local",
        "ml-local-tfidf-lr",
        "cache_semantico",
        "cache-semantico",
    ):
        assert calcular_custo_usd(gratuito, 50_000, 10_000) == 0.0

    assert TABELA_PRECOS_LLM["amazon.nova-micro-v1:0"] == {"entrada": 0.035, "saida": 0.14}
    assert TABELA_PRECOS_LLM["amazon.nova-lite-v1:0"] == {"entrada": 0.06, "saida": 0.24}
    assert TABELA_PRECOS_LLM["anthropic.claude-3-haiku-20240307-v1:0"] == {
        "entrada": 0.25,
        "saida": 1.25,
    }


def test_calcular_custo_usd_nova_micro_e_inference_profile_regional():
    # 1.000.000 entrada ($0.035) + 500.000 saída ($0.07) = $0.105
    custo = calcular_custo_usd("amazon.nova-micro-v1:0", 1_000_000, 500_000)
    assert custo == pytest.approx(0.105)

    # Inference profile da AWS com prefixo "us." deve resolver a mesma tarifa
    custo_us = calcular_custo_usd("us.amazon.nova-micro-v1:0", 1_000_000, 500_000)
    assert custo_us == custo


def test_calcular_custo_usd_gemini_e_claude_haiku():
    # gemini-2.5-flash-lite: 10k in ($0.001) + 5k out ($0.002) = $0.003
    assert calcular_custo_usd("gemini-2.5-flash-lite", 10_000, 5_000) == pytest.approx(0.003)

    # claude-3-haiku: 100k in ($0.025) + 20k out ($0.025) = $0.05
    assert calcular_custo_usd(
        "anthropic.claude-3-haiku-20240307-v1:0", 100_000, 20_000
    ) == pytest.approx(0.05)


def test_modelo_desconhecido_retorna_zero_e_tokens_negativos_falham():
    assert obter_tarifa_modelo("modelo-inexistente") == {"entrada": 0.0, "saida": 0.0}
    assert calcular_custo_usd("modelo-inexistente", 1_000, 1_000) == 0.0

    with pytest.raises(ValueError, match="negativa"):
        calcular_custo_usd("amazon.nova-micro-v1:0", -1, 10)
    with pytest.raises(ValueError, match="negativa"):
        calcular_custo_usd("amazon.nova-micro-v1:0", 10, -5)


def test_resumo_finops_padrao_imutavel():
    resumo = ResumoFinOps()
    assert resumo.chamadas == 0
    assert resumo.custo_usd == 0.0
    assert resumo.chamadas_sem_tarifa == 0


def test_tarifa_conhecida_metadados_e_alerta_em_uso_llm(caplog):
    from src.llm import RespostaLLM, _registrar_uso_llm, obter_resumo_finops, usar_contadores

    assert DATA_REFERENCIA_TARIFAS
    assert "fatura" in NOTA_TARIFAS_REFERENCIA.lower()
    assert tarifa_conhecida("us.amazon.nova-micro-v1:0") is True
    assert tarifa_conhecida("modelo-novo-sem-preco") is False

    with usar_contadores(), caplog.at_level("WARNING"):
        _registrar_uso_llm(
            RespostaLLM(
                texto="ok",
                provider="bedrock",
                modelo="modelo-novo-sem-preco",
                tokens_entrada=500,
                tokens_saida=100,
                custo_usd=0.0,
            )
        )
        resumo = obter_resumo_finops()

    assert resumo.chamadas == 1
    assert resumo.chamadas_sem_tarifa == 1
    assert "sem tarifa" in caplog.text.lower()


def test_provedores_locais_e_fallback_nunca_incrementam_chamadas_sem_tarifa():
    from src.llm import (
        gerar_resposta_roteada,
        obter_resumo_finops,
        triagem_com_origem,
        usar_contadores,
    )

    with usar_contadores():
        gerar_resposta_roteada(
            "teste regras",
            provider="regras",
            modelo="modelo-inexistente",
            fallback_offline_fn=lambda p: "ok",
        )
        gerar_resposta_roteada(
            "teste ml_local",
            provider="ml_local",
            modelo="modelo-inexistente",
            fallback_offline_fn=lambda p: "ok",
        )
        gerar_resposta_roteada(
            "teste fallback lgpd",
            provider="bedrock",
            modelo="modelo-inexistente",
            fallback_offline_fn=lambda p: "ok",
            ner_disponivel=False,
        )
        gerar_resposta_roteada(
            "teste cache",
            provider="regras",
            cache_lookup_fn=lambda p: "hit",
            fallback_offline_fn=lambda p: "ok",
        )
        triagem_com_origem("Preciso instalar o Excel", provider="regras", ner_disponivel=True)
        triagem_com_origem("Preciso instalar o Excel", provider="ml_local", ner_disponivel=True)
        resumo = obter_resumo_finops()

    assert resumo.chamadas == 4
    assert resumo.chamadas_sem_tarifa == 0
    assert resumo.custo_usd == 0.0

