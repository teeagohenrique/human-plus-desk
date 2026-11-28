"""Domínio FinOps: tabela de tarifas por modelo e cálculo de custo em USD.

Mantém o cálculo financeiro isolado de SDKs de nuvem e de camadas de interface
(`ui_*.py`), permitindo auditoria determinística de custos por chamada e sessão.
"""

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
    # AWS Bedrock (modelos econômicos compatíveis com Converse API)
    "amazon.nova-micro-v1:0": {"entrada": 0.035, "saida": 0.14},
    "amazon.nova-lite-v1:0": {"entrada": 0.06, "saida": 0.24},
    "anthropic.claude-3-haiku-20240307-v1:0": {"entrada": 0.25, "saida": 1.25},
}

# Alias compatível com contratos externos e painéis de observabilidade.
TABELA_PRECOS_LLM = TABELA_PRECOS_USD_POR_1M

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
