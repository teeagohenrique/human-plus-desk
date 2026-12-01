"""Estimativa pré-voo de tokens e custo (`src/finops.py`)."""

import pytest

from src.finops import (
    EstimativaCusto,
    calcular_custo_usd,
    estimar_custo_usd,
    estimar_tokens,
)


def test_estimar_tokens_vazio_e_arredondamento_para_cima():
    assert estimar_tokens("") == 0
    assert estimar_tokens("a") == 1
    assert estimar_tokens("a" * 7) == 2      # 7 / 3,5 = 2
    assert estimar_tokens("a" * 8) == 3      # 8 / 3,5 = 2,28 -> 3


def test_estimar_tokens_rejeita_nao_string():
    with pytest.raises(TypeError):
        estimar_tokens(None)  # type: ignore[arg-type]


def test_estimativa_usa_a_mesma_conta_do_custo_real():
    prompt = "x" * 4200                       # 1200 tokens estimados
    est = estimar_custo_usd("gemini-2.5-flash-lite", prompt, saida_esperada=300)
    assert isinstance(est, EstimativaCusto)
    assert est.tokens_entrada == 1200
    assert est.custo_usd == calcular_custo_usd("gemini-2.5-flash-lite", 1200, 300)
    assert est.custo_usd == pytest.approx(0.00024)
    assert est.tarifa_conhecida and est.aproximado


def test_modelo_local_custa_zero_mas_e_conhecido():
    est = estimar_custo_usd("regras", "qualquer texto")
    assert est.custo_usd == 0.0
    assert est.tarifa_conhecida is True


def test_modelo_desconhecido_nao_parece_gratuito():
    est = estimar_custo_usd("modelo-inexistente", "texto")
    assert est.custo_usd == 0.0
    assert est.tarifa_conhecida is False     # sinaliza ao chamador que 0.0 é "sem tarifa"


def test_inference_profile_regional_e_reconhecido():
    est = estimar_custo_usd("us.amazon.nova-micro-v1:0", "texto")
    assert est.tarifa_conhecida is True


def test_saida_negativa_e_rejeitada():
    with pytest.raises(ValueError):
        estimar_custo_usd("regras", "texto", saida_esperada=-1)
