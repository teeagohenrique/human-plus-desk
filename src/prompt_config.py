"""Configuração de Engenharia de Prompt (tom, formato/estilo e regras de resposta).

Permite ajustar como o Redator OARS (offline) e os adaptadores LLM (Gemini, GPT,
Bedrock) redigem sugestões de resposta, preservando sempre os guardrails de
`[colchetes]` e a trava LGPD.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

TomResposta = Literal["empatico", "executivo", "tecnico"]
FormatoResposta = Literal["estruturado", "corrido", "curto"]

TONS_VALIDOS: tuple[TomResposta, ...] = ("empatico", "executivo", "tecnico")
FORMATOS_VALIDOS: tuple[FormatoResposta, ...] = ("estruturado", "corrido", "curto")

RAIZ = Path(__file__).resolve().parent.parent
CAMINHO_PROMPT_CONFIG = RAIZ / "data" / "prompt_config.json"

REGRAS_PADRAO = (
    "Nunca prometer prazo definitivo sem confirmação humana; "
    "manter linguagem clara, respeitosa e sem rótulos sobre a pessoa; "
    "destacar sempre o próximo passo prático."
)


@dataclass(frozen=True)
class ConfigPrompt:
    """Parâmetros ativos de engenharia de prompt para sugestões de resposta."""

    tom: TomResposta = "empatico"
    formato: FormatoResposta = "estruturado"
    regras: str = REGRAS_PADRAO


def carregar_prompt_config(caminho: Path | None = None) -> ConfigPrompt:
    """Lê a configuração salva ou devolve o padrão seguro."""
    destino = caminho if caminho is not None else CAMINHO_PROMPT_CONFIG
    if not destino.exists():
        return ConfigPrompt()
    try:
        bruto = json.loads(destino.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ConfigPrompt()
    if not isinstance(bruto, dict):
        return ConfigPrompt()
    tom = bruto.get("tom", "empatico")
    formato = bruto.get("formato", "estruturado")
    regras = str(bruto.get("regras") or REGRAS_PADRAO).strip() or REGRAS_PADRAO
    return ConfigPrompt(
        tom=tom if tom in TONS_VALIDOS else "empatico",
        formato=formato if formato in FORMATOS_VALIDOS else "estruturado",
        regras=regras,
    )


def salvar_prompt_config(cfg: ConfigPrompt, caminho: Path | None = None) -> None:
    """Persiste a configuração de engenharia de prompt em JSON."""
    destino = caminho if caminho is not None else CAMINHO_PROMPT_CONFIG
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def instrucoes_prompt_llm(cfg: ConfigPrompt) -> str:
    """Gera bloco objetivo de instruções de tom, formato e regras para prompts LLM."""
    desc_tom = {
        "empatico": "empático, acolhedor e calmo",
        "executivo": "executivo, direto e profissional",
        "tecnico": "técnico, preciso e objetivo",
    }[cfg.tom]
    desc_fmt = {
        "estruturado": "em blocos/tópicos organizados",
        "corrido": "em texto corrido fluido",
        "curto": "curto e direto ao ponto (máximo 3 frases)",
    }[cfg.formato]
    return (
        f"Tom obrigatório: {desc_tom}.\n"
        f"Formato obrigatório: {desc_fmt}.\n"
        f"Regras adicionais da operação: {cfg.regras}"
    )
