"""Domínio FinOps: tabela de tarifas por modelo e cálculo de custo em USD.

Mantém o cálculo financeiro isolado de SDKs de nuvem e de camadas de interface
(`ui_*.py`), permitindo auditoria determinística de custos por chamada e sessão.
"""

import math
from dataclasses import dataclass

# Custo estimado em dólares (USD) por 1.000.000 de tokens.
TABELA_PRECOS_USD_POR_1M: dict[str, dict[str, float]] = {
    # Motores locais e cache (custo zero de API)
    "regras": {"entrada": 0.0, "saida": 0.0},
    "regras-deterministicas-v2": {"entrada": 0.0, "saida": 0.0},
    "ml_local": {"entrada": 0.0, "saida": 0.0},
    "ml-local-tfidf-lr": {"entrada": 0.0, "saida": 0.0},
    "cache_semantico": {"entrada": 0.0, "saida": 0.0},
    "cache-semantico": {"entrada": 0.0, "saida": 0.0},
    # Google Gemini
    "gemini-2.5-flash-lite": {"entrada": 0.10, "saida": 0.40},
    "gemini-2.5-flash": {"entrada": 0.30, "saida": 2.50},
    "gemini-3.5-flash-lite": {"entrada": 0.10, "saida": 0.40},
    # OpenAI GPT
    "gpt-4o-mini": {"entrada": 0.15, "saida": 0.60},
    "gpt-4.1-mini": {"entrada": 0.40, "saida": 1.60},
    # AWS Bedrock (modelos econômicos compatíveis com Converse API)
    "amazon.nova-micro-v1:0": {"entrada": 0.035, "saida": 0.14},
    "amazon.nova-lite-v1:0": {"entrada": 0.06, "saida": 0.24},
    "anthropic.claude-3-haiku-20240307-v1:0": {"entrada": 0.25, "saida": 1.25},
}

# Alias compatível com contratos externos e painéis de observabilidade.
TABELA_PRECOS_LLM = TABELA_PRECOS_USD_POR_1M
DATA_REFERENCIA_TARIFAS = "2026-11"
NOTA_TARIFAS_REFERENCIA = (
    "Valores estimados de referência por 1M tokens (USD); "
    "não substituem conciliação com a fatura oficial do provedor."
)

_PREFIXOS_INFERENCE_PROFILE = ("us.", "eu.", "apac.", "global.")


@dataclass(frozen=True)
class ResumoFinOps:
    """Agregado imutável de consumo de tokens e custo estimado em USD."""

    chamadas: int = 0
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: float = 0.0
    hits_cache: int = 0
    fallbacks: int = 0
    chamadas_sem_tarifa: int = 0


def _normalizar_modelo_tarifa(modelo: str) -> str:
    """Normaliza o identificador e remove prefixo regional de Inference Profile AWS."""
    limpo = modelo.strip()
    if limpo in TABELA_PRECOS_USD_POR_1M:
        return limpo
    for prefixo in _PREFIXOS_INFERENCE_PROFILE:
        if limpo.startswith(prefixo):
            sem_prefixo = limpo.removeprefix(prefixo)
            if sem_prefixo in TABELA_PRECOS_USD_POR_1M:
                return sem_prefixo
    return limpo


def tarifa_conhecida(modelo: str) -> bool:
    """Informa se o modelo (com ou sem prefixo regional) possui tarifa cadastrada."""
    return _normalizar_modelo_tarifa(modelo) in TABELA_PRECOS_USD_POR_1M


def obter_tarifa_modelo(modelo: str) -> dict[str, float]:
    """Devolve `{'entrada': ..., 'saida': ...}` por 1M de tokens (0.0 se desconhecido)."""
    chave = _normalizar_modelo_tarifa(modelo)
    tarifa = TABELA_PRECOS_USD_POR_1M.get(chave)
    if tarifa is None:
        return {"entrada": 0.0, "saida": 0.0}
    return {"entrada": tarifa["entrada"], "saida": tarifa["saida"]}


def calcular_custo_usd(modelo: str, tokens_entrada: int, tokens_saida: int) -> float:
    """Calcula o custo estimado da chamada em dólares (USD) com precisão de 8 casas."""
    if tokens_entrada < 0 or tokens_saida < 0:
        raise ValueError("Contagem de tokens não pode ser negativa.")
    tarifa = obter_tarifa_modelo(modelo)
    custo_in = (tokens_entrada / 1_000_000) * tarifa["entrada"]
    custo_out = (tokens_saida / 1_000_000) * tarifa["saida"]
    return round(custo_in + custo_out, 8)


# Estimativa pré-voo: heurística offline aproximada (~3,5 caracteres/token), sem
# tokenizador de provedor. NÃO garante limite superior (entradas densas em símbolos,
# código ou números podem gerar mais tokens, e a resposta real pode superar
# `saida_esperada`) nem equivale à fatura oficial.
CARACTERES_POR_TOKEN_ESTIMADO = 3.5
SAIDA_ESPERADA_PADRAO = 300


@dataclass(frozen=True)
class EstimativaCusto:
    """Custo previsto ANTES da chamada. Aproximação sem teto garantido nem valor de fatura."""

    tokens_entrada: int
    tokens_saida: int
    custo_usd: float
    tarifa_conhecida: bool  # False = modelo fora da tabela; custo 0.0 NÃO significa grátis
    aproximado: bool = True


def estimar_tokens(texto: str) -> int:
    """Estima tokens de um texto (≈ caracteres / 3,5, arredondado para cima).

    Cada provedor tokeniza de um jeito (BPE, SentencePiece...), então o número real
    varia e pode ser maior ou menor. Use o `usage` da API para o custo real
    (`calcular_custo_usd`), lembrando que mesmo ele não substitui a fatura oficial.
    """
    if not isinstance(texto, str):
        raise TypeError("texto deve ser str")
    if not texto:
        return 0
    return math.ceil(len(texto) / CARACTERES_POR_TOKEN_ESTIMADO)


def estimar_custo_usd(
    modelo: str, prompt: str, saida_esperada: int = SAIDA_ESPERADA_PADRAO
) -> EstimativaCusto:
    """Prevê o custo aproximado em USD de enviar `prompt` ao `modelo`.

    Não garante limite superior nem substitui a conciliação com a fatura do provedor.
    """
    if saida_esperada < 0:
        raise ValueError("saida_esperada não pode ser negativa.")
    tokens_in = estimar_tokens(prompt)
    conhecida = tarifa_conhecida(modelo)
    return EstimativaCusto(
        tokens_entrada=tokens_in,
        tokens_saida=saida_esperada,
        custo_usd=calcular_custo_usd(modelo, tokens_in, saida_esperada),
        tarifa_conhecida=conhecida,
    )

