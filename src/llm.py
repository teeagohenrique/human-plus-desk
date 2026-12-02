"""Camada de adaptadores LLM (Regras, Gemini e AWS Bedrock) com fallback determinístico.

Princípios:
- As funções puras (`src.triagem.triar`, `src.redator.gerar_rascunho`) permanecem
  intactas; este módulo injeta o adaptador sem quebrar os testes offline.
- Import dos SDKs (`google.genai`, `boto3`) é LAZY (dentro da função do adaptador).
- Se `LLM_PROVIDER` estiver ausente ou `GEMINI_API_KEY` não estiver definida para
  o provedor Gemini, seleciona o adaptador `regras` silenciosamente.
- `validar_trechos` vale para TODOS os adaptadores (regras, Gemini e Bedrock):
  compara cada trecho exatamente (normalizando apenas espaços) contra o texto MASCARADO.
- O adaptador Gemini espaça chamadas e aplica backoff limitado: 3 tentativas
  para 429 (respeitando o `retryDelay`) e 5 para 503 (picos de demanda).
- O adaptador AWS Bedrock usa a Converse API (`client.converse`), padronizando
  Amazon Nova e Anthropic Claude com contabilização nativa de tokens para FinOps.
- `CONTADOR_TRIAGEM` registra a origem de cada triagem (`gemini`, `bedrock`,
  `regras` ou `fallback`).
- `CONTADOR_FALLBACK` separa o MOTIVO de cada fallback efetivo (SDK ausente,
  cliente indisponível, erro de API por status, schema inválido, trecho inválido,
  guardrail, marcadores faltantes, configuração inválida e máscara incompleta).
- `usar_contadores()` isola métricas de origem, fallback e FinOps no contexto atual.
- `triagem_com_origem` e `rascunho_com_origem` devolvem `(objeto, origem)` para
  que o painel mostre o selo de procedência em cada chamado.
"""
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from src.config import esconde_chave
from src.finops import (
    TABELA_PRECOS_LLM,
    TABELA_PRECOS_USD_POR_1M,
    ResumoFinOps,
    calcular_custo_usd,
    tarifa_conhecida,
)
from src.mascara import mascarar_texto_livre
from src.prompt_config import carregar_prompt_config, instrucoes_prompt_llm
from src.redator import (
    PEND_PRAZO,
    PEND_PROVISORIA,
    Rascunho,
    gerar_rascunho,
    validar_rascunho,
)
from src.triagem import Triagem, triar
from src.vetor_local import triar_vetorial

__all__ = [
    "AWS_REGION_PADRAO",
    "BEDROCK_MODEL_PADRAO",
    "CONTADOR_FALLBACK",
    "CONTADOR_TRIAGEM",
    "MOTIVOS_FALLBACK",
    "PROVIDERS",
    "TABELA_PRECOS_LLM",
    "TABELA_PRECOS_USD_POR_1M",
    "Contadores",
    "RespostaLLM",
    "ResumoFinOps",
    "calcular_custo_usd",
    "chamar_bedrock",
    "chamar_gpt",
    "extrair_json_limpo",
    "GPT_MODEL_PADRAO",
    "gerar_resposta_roteada",
    "modelo_padrao_provider",
    "obter_contador_fallback",
    "obter_contador_triagem",
    "obter_resumo_finops",
    "rascunho_com_llm",
    "rascunho_com_origem",
    "resolver_provider",
    "tarifa_conhecida",
    "triagem_com_llm",
    "triagem_com_origem",
    "usar_contadores",
    "validar_trechos",
    "validar_triagem_trechos",
    "zerar_contador_triagem",
    "zerar_contadores",
]

logger = logging.getLogger(__name__)

# Timeout da requisição HTTP para o adaptador Gemini. O SDK (google-genai) aplica
# `timeout` dentro de `GenerateContentConfig`; mantêmho como constante de
# configuração, permitindo redefini-la via .env sem tocar no código.
TIMEOUT_S = 30

PROVIDERS = ("regras", "ml_local", "gemini", "gpt", "bedrock")
PROVIDERS_EXTERNOS = ("gemini", "gpt", "bedrock")
PROVIDERS_CASCATA = ("regras", "ml_local", "gemini", "gpt", "bedrock")

BEDROCK_MODEL_PADRAO = "amazon.nova-micro-v1:0"
AWS_REGION_PADRAO = "us-east-1"
GEMINI_MODEL_ROTEADOR_PADRAO = "gemini-2.5-flash-lite"
GPT_MODEL_PADRAO = "gpt-4o-mini"


@dataclass(frozen=True)
class RespostaLLM:
    """Envelope imutável de resposta Multi-Provider com telemetria FinOps."""

    texto: str
    provider: str
    modelo: str
    tokens_entrada: int = 0
    tokens_saida: int = 0
    custo_usd: float = 0.0
    via_cache: bool = False
    fallback_acionado: bool = False

# A camada gratuita do Gemini limita a 15 requisições por minuto, por modelo.
# O espaçamento abaixo vale somente para o adaptador Gemini; o modo regras
# continua sem qualquer pausa.
INTERVALO_MINIMO_GEMINI = 4.6
MAX_TENTATIVAS_API = 3          # 429: cota por minuto
MAX_TENTATIVAS_503 = 5          # 503: pico de demanda do provedor
ESPERA_503_BASE = 10.0
ESPERA_503_TETO = 60.0
STATUS_TRANSIENTES = (429, 503)
_ULTIMA_CHAMADA_GEMINI: float | None = None

# A cota da API é por chave/modelo, não por sessão: o relógio do pacer continua
# global, mas agora com reserva atômica de slot e espera fora do lock.
_TRAVA_PAUSA = threading.Lock()

# A inicialização do cliente é custosa e a chave é a mesma em todo o processo:
# uma instância por chave, criada sob demanda e nunca fixada no código.
_CLIENTES_GEMINI: dict[str, Any] = {}
_TRAVA_CLIENTE = threading.Lock()

CONTADOR_TRIAGEM = {"gemini": 0, "regras": 0, "fallback": 0}
_CHAVES_BASE_TRIAGEM = ("gemini", "regras", "fallback")

MOTIVOS_FALLBACK = (
    "sdk_indisponivel",
    "cliente_indisponivel",
    "erro_api_429",
    "erro_api_503",
    "erro_api_outro",
    "schema_invalido",
    "trecho_invalido",
    "guardrail",
    "marcadores_faltantes",
    "configuracao_invalida",
    "mascara_incompleta",
)
CONTADOR_FALLBACK = {motivo: 0 for motivo in MOTIVOS_FALLBACK}


def _finops_inicial() -> dict[str, int | float]:
    return {
        "chamadas": 0,
        "tokens_entrada": 0,
        "tokens_saida": 0,
        "custo_usd": 0.0,
        "hits_cache": 0,
        "fallbacks": 0,
        "chamadas_sem_tarifa": 0,
    }


_CONTADOR_FINOPS: dict[str, int | float] = _finops_inicial()


@dataclass
class Contadores:
    """Contadores de uma sessão ou de uma medição isolada."""

    triagem: dict[str, int] = field(
        default_factory=lambda: {"gemini": 0, "regras": 0, "fallback": 0}
    )
    fallback: dict[str, int] = field(
        default_factory=lambda: {motivo: 0 for motivo in MOTIVOS_FALLBACK}
    )
    finops: dict[str, int | float] = field(default_factory=_finops_inicial)


_CONTEXT_CONTADORES: ContextVar[Contadores | None] = ContextVar(
    "contadores_llm", default=None
)


@contextmanager
def usar_contadores() -> Iterator[Contadores]:
    """Isola origem, motivos de fallback e telemetria FinOps no contexto atual.

    Fora dele, as funções de contagem continuam usando as variáveis globais de
    sempre — nenhuma assinatura pública mudou.
    """
    novos = Contadores()
    token = _CONTEXT_CONTADORES.set(novos)
    try:
        yield novos
    finally:
        _CONTEXT_CONTADORES.reset(token)


def _contadores() -> tuple[dict[str, int], dict[str, int]]:
    ativo = _CONTEXT_CONTADORES.get()
    if ativo is not None:
        return ativo.triagem, ativo.fallback
    return CONTADOR_TRIAGEM, CONTADOR_FALLBACK


def _contador_finops() -> dict[str, int | float]:
    ativo = _CONTEXT_CONTADORES.get()
    if ativo is not None:
        return ativo.finops
    return _CONTADOR_FINOPS


def zerar_contador_triagem() -> None:
    """Zera as categorias antes de uma medição.

    API legada mantida apenas para os testes; a CLI usa `zerar_contadores()`.
    """
    triagem, _ = _contadores()
    triagem.clear()
    for chave in _CHAVES_BASE_TRIAGEM:
        triagem[chave] = 0


def zerar_contadores() -> None:
    """Zera origem, motivos e telemetria FinOps antes de uma medição completa."""
    triagem, fallback = _contadores()
    triagem.clear()
    for chave in _CHAVES_BASE_TRIAGEM:
        triagem[chave] = 0
    for chave in fallback:
        fallback[chave] = 0
    finops = _contador_finops()
    finops.update(_finops_inicial())


def obter_contador_triagem() -> dict[str, int]:
    """Devolve uma cópia, para que chamadores não alterem o contador."""
    return dict(_contadores()[0])


def obter_contador_fallback() -> dict[str, int]:
    """Devolve uma cópia dos motivos, sem expor o contador interno."""
    return dict(_contadores()[1])


def obter_resumo_finops() -> ResumoFinOps:
    """Devolve o acumulado imutável de tokens e custo estimado em USD."""
    fin = _contador_finops()
    return ResumoFinOps(
        chamadas=int(fin["chamadas"]),
        tokens_entrada=int(fin["tokens_entrada"]),
        tokens_saida=int(fin["tokens_saida"]),
        custo_usd=round(float(fin["custo_usd"]), 8),
        hits_cache=int(fin["hits_cache"]),
        fallbacks=int(fin["fallbacks"]),
        chamadas_sem_tarifa=int(fin.get("chamadas_sem_tarifa", 0)),
    )


def _registrar_uso_llm(resposta: RespostaLLM) -> None:
    fin = _contador_finops()
    fin["chamadas"] = int(fin["chamadas"]) + 1
    fin["tokens_entrada"] = int(fin["tokens_entrada"]) + resposta.tokens_entrada
    fin["tokens_saida"] = int(fin["tokens_saida"]) + resposta.tokens_saida
    fin["custo_usd"] = round(float(fin["custo_usd"]) + resposta.custo_usd, 8)
    if resposta.via_cache:
        fin["hits_cache"] = int(fin["hits_cache"]) + 1
    if resposta.fallback_acionado:
        fin["fallbacks"] = int(fin["fallbacks"]) + 1
    elif (
        not resposta.via_cache
        and resposta.provider in PROVIDERS_EXTERNOS
        and not tarifa_conhecida(resposta.modelo)
    ):
        fin["chamadas_sem_tarifa"] = int(fin.get("chamadas_sem_tarifa", 0)) + 1
        logger.warning(
            "finops: modelo %r sem tarifa cadastrada; custo USD reportado como 0.0",
            resposta.modelo,
        )


def _registrar_triagem(categoria: str) -> None:
    triagem = _contadores()[0]
    triagem[categoria] = triagem.get(categoria, 0) + 1


def _registrar_fallback(motivo: str) -> None:
    contador = _contadores()[1]
    if motivo not in contador:
        raise ValueError(f"Motivo de fallback desconhecido: {motivo!r}")
    contador[motivo] += 1


def _pausar_entre_chamadas() -> None:
    """Reserva o próximo slot do adaptador Gemini sem estourar a cota por minuto."""
    global _ULTIMA_CHAMADA_GEMINI
    with _TRAVA_PAUSA:
        agora = time.monotonic()
        anterior = _ULTIMA_CHAMADA_GEMINI
        inicio = max(agora, anterior + INTERVALO_MINIMO_GEMINI) if anterior is not None else agora
        _ULTIMA_CHAMADA_GEMINI = inicio
    espera = inicio - time.monotonic()
    if espera > 0:
        time.sleep(espera)


def _status_erro(exc: Exception) -> int | None:
    """Status HTTP exposto pelo SDK Gemini (`code`), HTTP ou `ClientError` do boto3."""
    for nome in ("code", "status_code"):
        valor = getattr(exc, nome, None)
        if isinstance(valor, int):
            return valor
    resposta_aws = getattr(exc, "response", None)
    if isinstance(resposta_aws, dict):
        meta = resposta_aws.get("ResponseMetadata")
        if isinstance(meta, dict):
            http_status = meta.get("HTTPStatusCode")
            if isinstance(http_status, int):
                return http_status
        erro_aws = resposta_aws.get("Error")
        if isinstance(erro_aws, dict):
            codigo_aws = str(erro_aws.get("Code") or "")
            if codigo_aws in {"ThrottlingException", "TooManyRequestsException"}:
                return 429
            if codigo_aws in {"ServiceUnavailableException", "ModelNotReadyException"}:
                return 503
    return None


def _registrar_erro_api(exc: Exception) -> str:
    """Classifica a exceção da API por status e devolve o motivo registrado."""
    status = _status_erro(exc)
    motivo = "erro_api_outro" if status is None else {429: "erro_api_429", 503: "erro_api_503"}.get(
        status, "erro_api_outro"
    )
    _registrar_fallback(motivo)
    return motivo


def _retry_delay(exc: Exception) -> float | None:
    """Lê o `retryDelay` do RetryInfo da API (ex.: '9.099506196s')."""
    dados = getattr(exc, "details", None)
    if not isinstance(dados, dict):
        return None
    bloco = dados.get("error", dados)
    if not isinstance(bloco, dict):
        return None
    for item in bloco.get("details") or []:
        if not isinstance(item, dict):
            continue
        bruto = item.get("retryDelay")
        if not isinstance(bruto, str):
            continue
        encontrado = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*s\s*", bruto)
        if encontrado:
            # Pequena margem para não repetir no limite exato; teto de 60s.
            return min(float(encontrado.group(1)) + 0.2, 60.0)
    return None


def _chamar_api_gemini(cliente: Any, modelo: str, contents: str, config: Any) -> Any:
    """Chama a API com espaçamento e backoff limitado para 429/503."""
    for tentativa in range(max(MAX_TENTATIVAS_API, MAX_TENTATIVAS_503)):
        _pausar_entre_chamadas()
        try:
            return cliente.models.generate_content(model=modelo, contents=contents, config=config)
        except Exception as exc:
            status = _status_erro(exc)
            limite = MAX_TENTATIVAS_503 if status == 503 else MAX_TENTATIVAS_API
            if status not in STATUS_TRANSIENTES or tentativa >= limite - 1:
                raise
            espera = _retry_delay(exc)
            if espera is None:
                if status == 503:
                    espera = min(ESPERA_503_BASE * 2 ** tentativa, ESPERA_503_TETO)
                else:
                    espera = min(2.0 ** tentativa, 30.0)
            time.sleep(espera)
    raise RuntimeError(f"_chamar_api_gemini: falha após {max(MAX_TENTATIVAS_API, MAX_TENTATIVAS_503)} tentativas para modelo {modelo}")

def _normalizar_espacos(texto: str) -> str:
    return " ".join(texto.split())


def _trecho_esta_na_base(trecho_norm: str, base: str) -> bool:
    """Confere presença literal com fronteira de palavra nas pontas alfanuméricas."""
    padrao = re.escape(trecho_norm)
    if trecho_norm[0].isalnum() or trecho_norm[0] == "_":
        padrao = rf"(?<!\w){padrao}"
    if trecho_norm[-1].isalnum() or trecho_norm[-1] == "_":
        padrao = rf"{padrao}(?!\w)"
    return re.search(padrao, base) is not None


def validar_trechos(trechos: list[str], texto_mascarado: str) -> tuple[bool, list[str]]:
    """Confere se cada trecho é evidência LITERAL presente em `texto_mascarado`.

    Normaliza apenas espaços consecutivos, preservando capitalização exata e
    fronteira de palavra (ex.: 'cai' não casa dentro de 'caiu'). Compara
    exclusivamente contra o texto já mascarado, para barrar citações inventadas
    e trechos que vazem dados pessoais removidos pela máscara.
    """
    base = _normalizar_espacos(texto_mascarado)
    invalidos: list[str] = []
    for trecho in trechos:
        t = _normalizar_espacos(trecho)
        if not t or not _trecho_esta_na_base(t, base):
            invalidos.append(trecho)
    return (len(invalidos) == 0), invalidos


def validar_triagem_trechos(triagem: Triagem, texto_mascarado: str) -> tuple[bool, list[str]]:
    trechos = [m.trecho for m in triagem.motivos_intencao + triagem.motivos_urgencia]
    return validar_trechos(trechos, texto_mascarado)


def _triagem_regras_validada(texto_mascarado: str, origem: str) -> tuple[Triagem, str]:
    """Triagem local com `validar_trechos`, inclusive no fallback por máscara.

    A regra 'sem trecho, sem campo' vale tanto no adaptador de regras quanto no
    fallback que substitui o Gemini quando o NER local falhou: os dois caminhos
    usam `triar` e devem exigir evidência literal contra o texto mascarado.
    """
    triagem = triar(texto_mascarado)
    ok, invalidos = validar_triagem_trechos(triagem, texto_mascarado)
    if not ok:
        raise ValueError(f"Trechos inválidos na triagem por regras: {invalidos}")
    return triagem, origem


def _triagem_ml_local_validada(texto_mascarado: str) -> tuple[Triagem, str]:
    """Triagem híbrida local (regras + vetor cosseno) com `validar_triagem_trechos`."""
    triagem = triar_vetorial(texto_mascarado)
    ok, invalidos = validar_triagem_trechos(triagem, texto_mascarado)
    if not ok:
        raise ValueError(f"Trechos inválidos na triagem vetorial: {invalidos}")
    return triagem, "ml_local"


_APELIDOS_PROVIDER = {
    "motor de regras (offline)": "regras",
    "regras (offline)": "regras",
    "rule engine (offline)": "regras",
    "vetor cosseno (offline)": "ml_local",
    "cosine vector (offline)": "ml_local",
    "ml local": "ml_local",
    "rules": "regras",
    "gemini (api)": "gemini",
    "openai": "gpt",
    "gpt (api)": "gpt",
    "gpt / openai (api)": "gpt",
    "openai (api)": "gpt",
    "aws bedrock": "bedrock",
    "aws bedrock (api)": "bedrock",
    "bedrock (api)": "bedrock",
}


def resolver_provider(provider: str | None = None) -> str:
    """Resolve o provedor ativo (`regras` por padrão).

    Aceita também os rótulos de exibição da interface (PT/EN) para evitar erro
    caso o estado de sessão carregue o texto visível em vez do identificador.
    Se `gemini` for pedido sem `GEMINI_API_KEY` (ou `gpt` sem `OPENAI_API_KEY`),
    faz fallback silencioso para `regras`.
    """
    bruto = (provider or os.getenv("LLM_PROVIDER") or "regras").strip().lower()
    escolhido = _APELIDOS_PROVIDER.get(bruto, bruto)
    if escolhido not in PROVIDERS:
        raise ValueError(f"Provedor desconhecido: {escolhido!r}. Use um de: {PROVIDERS}")
    if escolhido == "gemini" and not os.getenv("GEMINI_API_KEY"):
        return "regras"
    if escolhido == "gpt" and not os.getenv("OPENAI_API_KEY"):
        return "regras"
    return escolhido


def modelo_padrao_provider(provider: str | None = None) -> str:
    """Devolve o modelo configurado no ambiente para o provedor escolhido."""
    ativo = resolver_provider(provider)
    if ativo == "gemini":
        return os.getenv("GEMINI_MODEL", "").strip()
    if ativo == "gpt":
        return (os.getenv("OPENAI_MODEL") or GPT_MODEL_PADRAO).strip()
    if ativo == "bedrock":
        return (os.getenv("BEDROCK_MODEL_ID") or BEDROCK_MODEL_PADRAO).strip()
    return ""


def extrair_json_limpo(texto_bruto: str) -> dict[str, Any]:
    """Extrai objeto JSON mesmo se o LLM envolver em blocos ```json ... ```."""
    texto = texto_bruto.strip()
    bloco = re.search(r"```(?:json)?\s*(\{.*\})\s*```", texto, flags=re.DOTALL)
    if bloco:
        texto = bloco.group(1)
    else:
        inicio = texto.find("{")
        fim = texto.rfind("}")
        if inicio != -1 and fim != -1 and fim > inicio:
            texto = texto[inicio : fim + 1]
    dados = json.loads(texto)
    if not isinstance(dados, dict):
        raise ValueError("O JSON extraído não é um objeto (dict).")
    return dados


def _extrair_tokens_gemini(resp: Any) -> tuple[int, int]:
    uso = getattr(resp, "usage_metadata", None)
    bruto_in = getattr(uso, "prompt_token_count", 0)
    bruto_out = getattr(uso, "candidates_token_count", 0)
    tokens_in = bruto_in if isinstance(bruto_in, int) and bruto_in > 0 else 0
    tokens_out = bruto_out if isinstance(bruto_out, int) and bruto_out > 0 else 0
    return tokens_in, tokens_out


def _cliente_gemini() -> Any:
    """Reutiliza o cliente Gemini da chave atual; cria um só por chave."""
    from google import genai

    chave = os.getenv("GEMINI_API_KEY") or ""
    with _TRAVA_CLIENTE:
        cliente = _CLIENTES_GEMINI.get(chave)
        if cliente is None:
            cliente = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
            _CLIENTES_GEMINI[chave] = cliente
    return cliente


def _modelo_gemini(model: str | None = None) -> str:
    escolhido = (model or os.getenv("GEMINI_MODEL") or "").strip()
    if not escolhido:
        raise ValueError(
            "Defina a variável de ambiente GEMINI_MODEL (ou passe `model=...`) "
            "para usar o adaptador Gemini sem fixar modelo no código."
        )
    return escolhido


def _modelo_bedrock(model: str | None = None) -> str:
    return (model or os.getenv("BEDROCK_MODEL_ID") or BEDROCK_MODEL_PADRAO).strip()


def _modelo_gpt(model: str | None = None) -> str:
    return (model or os.getenv("OPENAI_MODEL") or GPT_MODEL_PADRAO).strip()


def chamar_gpt(
    prompt_usuario: str,
    prompt_sistema: str = "",
    modelo: str | None = None,
    temperatura: float = 0.1,
    max_tokens: int = 800,
    *,
    cliente: Any | None = None,
) -> RespostaLLM:
    """Invoca modelos OpenAI GPT via SDK oficial (importação tardia) com FinOps."""
    if cliente is None:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY não configurada no ambiente.")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError(
                "Pacote 'openai' não instalado. Rode: pip install openai"
            ) from exc
        client: Any = OpenAI(api_key=api_key, timeout=TIMEOUT_S)
    else:
        client = cliente

    modelo_efetivo = _modelo_gpt(modelo)
    mensagens: list[dict[str, str]] = []
    if prompt_sistema:
        mensagens.append({"role": "system", "content": prompt_sistema})
    mensagens.append({"role": "user", "content": prompt_usuario})

    resp = client.chat.completions.create(
        model=modelo_efetivo,
        messages=mensagens,
        temperature=temperatura,
        max_tokens=max_tokens,
    )
    escolhas = getattr(resp, "choices", None) or []
    mensagem = getattr(escolhas[0], "message", None) if escolhas else None
    texto_saida = str(getattr(mensagem, "content", "") or "")
    uso = getattr(resp, "usage", None)
    bruto_in = getattr(uso, "prompt_tokens", 0)
    bruto_out = getattr(uso, "completion_tokens", 0)
    tokens_in = bruto_in if isinstance(bruto_in, int) and bruto_in > 0 else 0
    tokens_out = bruto_out if isinstance(bruto_out, int) and bruto_out > 0 else 0
    custo = calcular_custo_usd(modelo_efetivo, tokens_in, tokens_out)
    resultado = RespostaLLM(
        texto=texto_saida,
        provider="gpt",
        modelo=modelo_efetivo,
        tokens_entrada=tokens_in,
        tokens_saida=tokens_out,
        custo_usd=custo,
    )
    _registrar_uso_llm(resultado)
    return resultado


def _regiao_bedrock(regiao: str | None = None) -> str:
    return (regiao or os.getenv("AWS_REGION") or AWS_REGION_PADRAO).strip()


def _chamar_gemini(
    prompt_usuario: str,
    prompt_sistema: str = "",
    modelo: str | None = None,
    temperatura: float = 0.1,
) -> RespostaLLM:
    """Invoca Google Gemini via SDK oficial com reuso de cliente, pacer e backoff."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não configurada no ambiente.")

    try:
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError(
            "Pacote 'google-genai' não instalado. Rode: pip install google-genai"
        ) from exc

    modelo_efetivo = (
        modelo or os.getenv("GEMINI_MODEL") or GEMINI_MODEL_ROTEADOR_PADRAO
    ).strip()
    client = _cliente_gemini()
    config = types.GenerateContentConfig(
        temperature=temperatura,
        system_instruction=prompt_sistema or None,
    )
    resp = _chamar_api_gemini(client, modelo_efetivo, prompt_usuario, config)
    texto_saida = resp.text or ""
    tokens_in, tokens_out = _extrair_tokens_gemini(resp)
    custo = calcular_custo_usd(modelo_efetivo, tokens_in, tokens_out)
    resultado = RespostaLLM(
        texto=texto_saida,
        provider="gemini",
        modelo=modelo_efetivo,
        tokens_entrada=tokens_in,
        tokens_saida=tokens_out,
        custo_usd=custo,
    )
    _registrar_uso_llm(resultado)
    return resultado


def chamar_bedrock(
    prompt_usuario: str,
    prompt_sistema: str = "",
    modelo_id: str | None = None,
    regiao: str | None = None,
    temperatura: float = 0.1,
    max_tokens: int = 800,
    *,
    modelo: str | None = None,
    cliente: Any | None = None,
) -> RespostaLLM:
    """Invoca modelos no AWS Bedrock via Converse API (baixo custo com Amazon Nova Micro)."""
    if cliente is None:
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "Pacote 'boto3' não instalado. Rode: pip install -e \".[aws]\""
            ) from exc
        regiao_efetiva = _regiao_bedrock(regiao)
        client = boto3.client("bedrock-runtime", region_name=regiao_efetiva)
    else:
        client = cliente

    model_id_efetivo = _modelo_bedrock(modelo_id or modelo)

    kwargs: dict[str, Any] = {
        "modelId": model_id_efetivo,
        "messages": [
            {
                "role": "user",
                "content": [{"text": prompt_usuario}],
            }
        ],
        "inferenceConfig": {
            "temperature": temperatura,
            "maxTokens": max_tokens,
        },
    }
    if prompt_sistema:
        kwargs["system"] = [{"text": prompt_sistema}]

    resposta = client.converse(**kwargs)
    blocos = resposta.get("output", {}).get("message", {}).get("content", [])
    partes_texto = [
        bloco["text"]
        for bloco in blocos
        if isinstance(bloco, dict) and isinstance(bloco.get("text"), str)
    ]
    texto_saida = partes_texto[0] if len(partes_texto) == 1 else "\n".join(partes_texto)

    uso = resposta.get("usage", {})
    tokens_in = int(uso.get("inputTokens", 0) or 0) if isinstance(uso, dict) else 0
    tokens_out = int(uso.get("outputTokens", 0) or 0) if isinstance(uso, dict) else 0
    custo = calcular_custo_usd(model_id_efetivo, tokens_in, tokens_out)

    resultado = RespostaLLM(
        texto=texto_saida,
        provider="bedrock",
        modelo=model_id_efetivo,
        tokens_entrada=tokens_in,
        tokens_saida=tokens_out,
        custo_usd=custo,
    )
    _registrar_uso_llm(resultado)
    return resultado


_chamar_bedrock = chamar_bedrock


def gerar_resposta_roteada(
    prompt_usuario: str,
    prompt_sistema: str = "",
    provider: str | None = None,
    modelo: str | None = None,
    temperatura: float = 0.1,
    fallback_offline_fn: Callable[[str], str] | None = None,
    cache_lookup_fn: Callable[[str], str | None] | None = None,
    cache_store_fn: Callable[[str, str], None] | None = None,
    validador_saida_fn: Callable[[str], bool] | None = None,
    *,
    ner_disponivel: bool = False,
) -> RespostaLLM:
    """Executa a cascata: Cache Semântico -> Provider Escolhido -> Fallback Offline."""
    bruto = (provider or os.getenv("LLM_PROVIDER") or "regras").strip().lower()
    provider_efetivo = _APELIDOS_PROVIDER.get(bruto, bruto)
    if provider_efetivo not in PROVIDERS_CASCATA:
        raise ValueError(
            f"Provider LLM desconhecido: {provider_efetivo!r}. "
            f"Use um de: {PROVIDERS_CASCATA}"
        )

    fallback_ner = provider_efetivo in PROVIDERS_EXTERNOS and not ner_disponivel
    if fallback_ner:
        _registrar_fallback("mascara_incompleta")
        provider_efetivo = "regras"

    # 1. Camada de Cache Semântico (custo zero). Pulada quando o NER falhou:
    # as funções são injetáveis e o prompt pode conter PII sem máscara válida.
    if not fallback_ner and cache_lookup_fn is not None:
        hit = cache_lookup_fn(prompt_usuario)
        if hit:
            res_cache = RespostaLLM(
                texto=hit,
                provider="cache_semantico",
                modelo="cache-semantico",
                tokens_entrada=0,
                tokens_saida=0,
                custo_usd=0.0,
                via_cache=True,
            )
            _registrar_uso_llm(res_cache)
            return res_cache

    # 2. Execução direta offline quando configurado para regras ou ml_local
    if provider_efetivo in {"regras", "ml_local"}:
        if fallback_offline_fn is None:
            raise ValueError(
                f"Provider '{provider_efetivo}' requer 'fallback_offline_fn'."
            )
        texto_local = fallback_offline_fn(prompt_usuario)
        modelo_local = (
            "ml-local-tfidf-lr"
            if provider_efetivo == "ml_local"
            else "regras-deterministicas-v2"
        )
        res_local = RespostaLLM(
            texto=texto_local,
            provider=provider_efetivo,
            modelo=modelo_local,
            custo_usd=0.0,
            fallback_acionado=fallback_ner,
        )
        _registrar_uso_llm(res_local)
        return res_local

    # 3. Chamada aos provedores em nuvem (Gemini, GPT ou Bedrock) com Fail-Safe
    try:
        if provider_efetivo == "gemini":
            resultado = _chamar_gemini(
                prompt_usuario=prompt_usuario,
                prompt_sistema=prompt_sistema,
                modelo=modelo,
                temperatura=temperatura,
            )
        elif provider_efetivo == "gpt":
            resultado = chamar_gpt(
                prompt_usuario=prompt_usuario,
                prompt_sistema=prompt_sistema,
                modelo=modelo,
                temperatura=temperatura,
            )
        else:
            resultado = chamar_bedrock(
                prompt_usuario=prompt_usuario,
                prompt_sistema=prompt_sistema,
                modelo=modelo,
                temperatura=temperatura,
            )

        if validador_saida_fn is not None and not validador_saida_fn(resultado.texto):
            raise ValueError("Resposta reprovada pelo validador de domínio.")

        if cache_store_fn is not None and resultado.texto:
            cache_store_fn(prompt_usuario, resultado.texto)

        return resultado
    except Exception:
        if fallback_offline_fn is not None:
            texto_fallback = fallback_offline_fn(prompt_usuario)
            res_fallback = RespostaLLM(
                texto=texto_fallback,
                provider="regras",
                modelo="regras-deterministicas-v2",
                custo_usd=0.0,
                fallback_acionado=True,
            )
            _registrar_uso_llm(res_fallback)
            return res_fallback
        raise


def _prompt_triagem(texto_mascarado: str) -> str:
    return (
        "Você é um classificador de chamados de service desk. Sua tarefa é analisar "
        "o chamado abaixo e extrair intenção, urgência e motivos.\n\n"
        "### Formato de saída (JSON estrito, sem texto fora do JSON)\n"
        "```json\n"
        "{\n"
        "  \"intencao\": \"<falha_sistema | acesso | reclamacao | solicitacao | duvida | indefinida>\",\n"
        "  \"urgencia\": \"<baixa | media | alta>\",\n"
        "  \"recorrente\": <true | false>,\n"
        "  \"motivos_intencao\": [\n"
        "    {\"sinal\": \"<palavra_chave | prazo | recorrencia | ...>\", \"trecho\": \"<trecho literal do texto MASCARADO>\"},\n"
        "    ...\n"
        "  ],\n"
        "  \"motivos_urgencia\": [\n"
        "    {\"sinal\": \"<palavra_chave | ...>\", \"trecho\": \"<trecho literal do texto MASCARADO>\"},\n"
        "    ...\n"
        "  ],\n"
        "  \"pontuacao_urgencia\": <0-100>,\n"
        "  \"confianca\": \"<baixa | media | alta>\"\n"
        "}\n```\n\n"
        "### Regras obrigatórias\n"
        "1. `trecho` deve ser um trecho LITERAL copiado exatamente do texto mascarado "
        "(mesma grafia, capitalização e pontuação). Use a forma MASCARADA (ex.: [NOME] "
        "para nomes, [EMAIL] para e-mails, [TELEFONE] para telefones).\n"
        "2. Nunca invente trechos, nunca reconstrua dados mascarados e nunca altere "
        "capitalização ou pontuação do trecho original.\n"
        "3. `urgencia` só pode ser `media` ou `alta` se existir pelo menos um trecho "
        "em `motivos_urgencia` com evidência clara. Caso contrário, use `baixa`.\n"
        "4. `intencao` deve ser `indefinida` apenas se não houver nenhum trecho em "
        "`motivos_intencao`.\n"
        "5. `motivos_intencao` e `motivos_urgencia` devem conter os trechos que "
        "JUSTIFICAM a intenção/urgência escolhida. Se a intenção for `indefinida`, "
        "`motivos_intencao` pode estar vazio.\n"
        "6. `pontuacao_urgencia` deve ser um inteiro de 0 a 100 baseado na urgência "
        "real do chamado.\n"
        "7. `confianca` deve refletir a certeza na classificação: `alta` se os "
        "trechos forem claros, `baixa` se houver dúvida.\n\n"
        "### Exemplo de entrada e saída correta\n"
        "Entrada (mascarada): \"Olá, meu e-mail é [EMAIL] e telefone [TELEFONE]. Meu "
        "nome é [NOME]. Preciso acessar o sistema \"X\" para resolver um problema.\"\n"
        "Saída:\n"
        "```json\n"
        "{\n"
        "  \"intencao\": \"acesso\",\n"
        "  \"urgencia\": \"baixa\",\n"
        "  \"recorrente\": false,\n"
        "  \"motivos_intencao\": [\n"
        "    {\"sinal\": \"palavra_chave\", \"trecho\": \"Preciso acessar o sistema\"}\n"
        "  ],\n"
        "  \"motivos_urgencia\": [],\n"
        "  \"pontuacao_urgencia\": 20,\n"
        "  \"confianca\": \"alta\"\n"
        "}\n```\n\n"
        f"Chamado mascarado a classificar:\n{texto_mascarado}"
    )


def _prompt_rascunho(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
) -> str:
    # Defesa em profundidade: hipóteses e leitura são compostas aqui, depois da
    # máscara inicial do chamado. Reaplicar a máscara impede que qualquer campo
    # contaminado chegue ao provedor externo.
    contexto_palpites = mascarar_texto_livre(
        "; ".join(getattr(p, "hipotese", str(p)) for p in (palpites or [])) or "nenhum"
    )
    leitura_mascarada = mascarar_texto_livre(leitura)
    diretrizes_prompt = mascarar_texto_livre(instrucoes_prompt_llm(carregar_prompt_config()))
    return (
        "Escreva um rascunho curto de resposta de service desk em português no estilo OARS "
        "(reflexão, afirmação, resumo e pergunta aberta).\n"
        f"{diretrizes_prompt}\n"
        "Regras obrigatórias (verificadas por guardrail determinístico):\n"
        f"1. Nunca prometa prazo ou compromisso; inclua os marcadores {PEND_PRAZO} e {PEND_PROVISORIA}.\n"
        "2. Nunca rotule a pessoa (ex.: 'você está nervoso'); fale apenas de sinais do texto.\n"
        "3. Nunca invente números que não estejam no chamado mascarado.\n"
        "4. Nunca inclua dados pessoais sem máscara.\n\n"
        f"Chamado mascarado: {texto_mascarado}\n"
        f"Triagem: intencao={triagem.intencao}, urgencia={triagem.urgencia}, recorrente={triagem.recorrente}\n"
        f"Leitura escolhida: {leitura_mascarada or 'nenhuma'}\n"
        f"Palpites: {contexto_palpites}"
    )


def _triagem_gemini(
    texto_mascarado: str,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Triagem, str]:
    try:
        from google.genai import types
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    try:
        modelo = _modelo_gemini(model)
    except ValueError:
        _registrar_fallback("configuracao_invalida")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"
    try:
        client = _cliente_gemini()
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"
    prompt_base = _prompt_triagem(texto_mascarado)

    feedback = ""
    motivo_falha = "schema_invalido"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = prompt_base if not feedback else f"{prompt_base}\n\nCorrija o erro anterior: {feedback}"
        try:
            resp = _chamar_api_gemini(
                client,
                modelo,
                prompt,
                types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=Triagem,
                    temperature=0.0,
                ),
            )
        except Exception as exc:
            # Cota esgotada, 503 persistente ou queda de rede: a tela não pode
            # quebrar. Sai do loop e devolve a triagem determinística.
            motivo_api = _registrar_erro_api(exc)
            break
        tokens_in, tokens_out = _extrair_tokens_gemini(resp)
        _registrar_uso_llm(
            RespostaLLM(
                texto="",
                provider="gemini",
                modelo=modelo,
                tokens_entrada=tokens_in,
                tokens_saida=tokens_out,
                custo_usd=calcular_custo_usd(modelo, tokens_in, tokens_out),
            )
        )
        triagem = resp.parsed
        if isinstance(triagem, Triagem):
            ok, invalidos = validar_triagem_trechos(triagem, texto_mascarado)
            if ok:
                return triagem, "gemini"
            motivo_falha = "trecho_invalido"
            feedback = f"Os seguintes trechos não aparecem literalmente no chamado mascarado: {invalidos}."
        else:
            motivo_falha = "schema_invalido"
            feedback = "A resposta não seguiu o esquema Pydantic Triagem."

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
        logger.warning(
            "llm: triagem caindo em fallback (modelo=%s, motivo=%s, chave=%s)",
            modelo,
            motivo_falha,
            esconde_chave(os.getenv("GEMINI_API_KEY", "")),
        )
    else:
        logger.info(
            "llm: triagem atingiu fallback por falha de API (modelo=%s, motivo=%s)",
            modelo,
            motivo_api or motivo_falha,
        )
    return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"


def _rascunho_gemini(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Rascunho, str]:
    try:
        from google.genai import types
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    try:
        modelo = _modelo_gemini(model)
    except ValueError:
        _registrar_fallback("configuracao_invalida")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"
    try:
        client = _cliente_gemini()
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"
    prompt_base = _prompt_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura)

    feedback = ""
    motivo_falha = "guardrail"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = prompt_base if not feedback else f"{prompt_base}\n\nCorrija a violação de guardrail: {feedback}"
        try:
            resp = _chamar_api_gemini(
                client,
                modelo,
                prompt,
                types.GenerateContentConfig(temperature=0.2),
            )
        except Exception as exc:
            motivo_api = _registrar_erro_api(exc)
            break
        texto = (resp.text or "").strip()
        tokens_in, tokens_out = _extrair_tokens_gemini(resp)
        _registrar_uso_llm(
            RespostaLLM(
                texto=texto,
                provider="gemini",
                modelo=modelo,
                tokens_entrada=tokens_in,
                tokens_saida=tokens_out,
                custo_usd=calcular_custo_usd(modelo, tokens_in, tokens_out),
            )
        )
        ok, retorno = validar_rascunho(texto, texto_mascarado)
        # Exigir os dois marcadores impede que o modelo decida o prazo no lugar
        # da analista: o guardrail sozinho remove os placeholders e não bloqueia.
        faltantes = [p for p in (PEND_PRAZO, PEND_PROVISORIA) if p not in texto]
        if ok and not faltantes:
            return Rascunho(
                texto=texto,
                pendencias=[PEND_PRAZO, PEND_PROVISORIA],
                passou_guardrail=True,
                feedback_guardrail="",
            ), "gemini"
        if not ok:
            motivo_falha = "guardrail"
            feedback = retorno
        else:
            motivo_falha = "marcadores_faltantes"
            feedback = f"Faltam os marcadores obrigatórios entre colchetes: {faltantes}. Inclua-os exatamente como fornecidos."

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
        logger.warning(
            "llm: rascunho caindo em fallback (origem=%s, motivo=%s, chave=%s)",
            os.getenv("LLM_PROVIDER", "regras"),
            motivo_falha,
            esconde_chave(os.getenv("GEMINI_API_KEY", "")),
        )
    else:
        logger.info(
            "llm: rascunho atingiu fallback por falha de API (origem=%s, motivo=%s)",
            os.getenv("LLM_PROVIDER", "regras"),
            motivo_api or motivo_falha,
        )
    return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"


def _triagem_bedrock(
    texto_mascarado: str,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Triagem, str]:
    try:
        import boto3
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    modelo = _modelo_bedrock(model)
    regiao = _regiao_bedrock()
    try:
        client = boto3.client("bedrock-runtime", region_name=regiao)
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    prompt_base = _prompt_triagem(texto_mascarado)
    feedback = ""
    motivo_falha = "schema_invalido"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = (
            prompt_base
            if not feedback
            else f"{prompt_base}\n\nCorrija o erro anterior: {feedback}"
        )
        try:
            resp = chamar_bedrock(
                prompt_usuario=prompt,
                prompt_sistema="Responda exclusivamente com JSON válido seguindo o esquema Triagem.",
                modelo_id=modelo,
                regiao=regiao,
                temperatura=0.0,
                cliente=client,
            )
        except Exception as exc:
            motivo_api = _registrar_erro_api(exc)
            break

        try:
            dados = extrair_json_limpo(resp.texto)
            triagem = Triagem.model_validate(dados)
        except (json.JSONDecodeError, ValueError, ValidationError):
            motivo_falha = "schema_invalido"
            feedback = "A resposta não seguiu o esquema JSON Pydantic Triagem."
            continue

        ok, invalidos = validar_triagem_trechos(triagem, texto_mascarado)
        if ok:
            return triagem, "bedrock"
        motivo_falha = "trecho_invalido"
        feedback = (
            "Os seguintes trechos não aparecem literalmente no chamado mascarado: "
            f"{invalidos}."
        )

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
        logger.warning(
            "llm: triagem bedrock caindo em fallback (modelo=%s, regiao=%s, motivo=%s)",
            modelo,
            regiao,
            motivo_falha,
        )
    else:
        logger.info(
            "llm: triagem bedrock atingiu fallback por falha de API (modelo=%s, motivo=%s)",
            modelo,
            motivo_api,
        )
    return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"


def _rascunho_bedrock(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Rascunho, str]:
    try:
        import boto3
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    modelo = _modelo_bedrock(model)
    regiao = _regiao_bedrock()
    try:
        client = boto3.client("bedrock-runtime", region_name=regiao)
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    prompt_base = _prompt_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura)
    feedback = ""
    motivo_falha = "guardrail"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = (
            prompt_base
            if not feedback
            else f"{prompt_base}\n\nCorrija a violação de guardrail: {feedback}"
        )
        try:
            resp = chamar_bedrock(
                prompt_usuario=prompt,
                modelo_id=modelo,
                regiao=regiao,
                temperatura=0.2,
                cliente=client,
            )
        except Exception as exc:
            motivo_api = _registrar_erro_api(exc)
            break

        texto = resp.texto.strip()
        ok, retorno = validar_rascunho(texto, texto_mascarado)
        faltantes = [p for p in (PEND_PRAZO, PEND_PROVISORIA) if p not in texto]
        if ok and not faltantes:
            return Rascunho(
                texto=texto,
                pendencias=[PEND_PRAZO, PEND_PROVISORIA],
                passou_guardrail=True,
                feedback_guardrail="",
            ), "bedrock"
        if not ok:
            motivo_falha = "guardrail"
            feedback = retorno
        else:
            motivo_falha = "marcadores_faltantes"
            feedback = (
                f"Faltam os marcadores obrigatórios entre colchetes: {faltantes}. "
                "Inclua-os exatamente como fornecidos."
            )

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
        logger.warning(
            "llm: rascunho bedrock caindo em fallback (modelo=%s, regiao=%s, motivo=%s)",
            modelo,
            regiao,
            motivo_falha,
        )
    else:
        logger.info(
            "llm: rascunho bedrock atingiu fallback por falha de API (modelo=%s, motivo=%s)",
            modelo,
            motivo_api,
        )
    return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"


def _triagem_gpt(
    texto_mascarado: str,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Triagem, str]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        _registrar_fallback("cliente_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    try:
        from openai import OpenAI
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    modelo = _modelo_gpt(model)
    try:
        client = OpenAI(api_key=api_key, timeout=TIMEOUT_S)
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"

    prompt_base = _prompt_triagem(texto_mascarado)
    feedback = ""
    motivo_falha = "schema_invalido"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = (
            prompt_base
            if not feedback
            else f"{prompt_base}\n\nCorrija o erro anterior: {feedback}"
        )
        try:
            resp = chamar_gpt(
                prompt_usuario=prompt,
                prompt_sistema="Responda exclusivamente com JSON válido seguindo o esquema Triagem.",
                modelo=modelo,
                temperatura=0.0,
                cliente=client,
            )
        except Exception as exc:
            motivo_api = _registrar_erro_api(exc)
            break

        try:
            dados = extrair_json_limpo(resp.texto)
            triagem = Triagem.model_validate(dados)
        except (json.JSONDecodeError, ValueError, ValidationError):
            motivo_falha = "schema_invalido"
            feedback = "A resposta não seguiu o esquema JSON Pydantic Triagem."
            continue

        ok, invalidos = validar_triagem_trechos(triagem, texto_mascarado)
        if ok:
            return triagem, "gpt"
        motivo_falha = "trecho_invalido"
        feedback = (
            "Os seguintes trechos não aparecem literalmente no chamado mascarado: "
            f"{invalidos}."
        )

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
    return _triagem_regras_validada(texto_mascarado, "fallback")[0], "fallback"


def _rascunho_gpt(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
    model: str | None = None,
    max_tentativas: int = 2,
) -> tuple[Rascunho, str]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        _registrar_fallback("cliente_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    try:
        from openai import OpenAI
    except ImportError:
        _registrar_fallback("sdk_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    modelo = _modelo_gpt(model)
    try:
        client = OpenAI(api_key=api_key, timeout=TIMEOUT_S)
    except Exception:
        _registrar_fallback("cliente_indisponivel")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"

    prompt_base = _prompt_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura)
    feedback = ""
    motivo_falha = "guardrail"
    motivo_api: str | None = None
    for _ in range(max_tentativas):
        prompt = (
            prompt_base
            if not feedback
            else f"{prompt_base}\n\nCorrija a violação de guardrail: {feedback}"
        )
        try:
            resp = chamar_gpt(
                prompt_usuario=prompt,
                modelo=modelo,
                temperatura=0.2,
                cliente=client,
            )
        except Exception as exc:
            motivo_api = _registrar_erro_api(exc)
            break

        texto = resp.texto.strip()
        ok, retorno = validar_rascunho(texto, texto_mascarado)
        faltantes = [p for p in (PEND_PRAZO, PEND_PROVISORIA) if p not in texto]
        if ok and not faltantes:
            return Rascunho(
                texto=texto,
                pendencias=[PEND_PRAZO, PEND_PROVISORIA],
                passou_guardrail=True,
                feedback_guardrail="",
            ), "gpt"
        if not ok:
            motivo_falha = "guardrail"
            feedback = retorno
        else:
            motivo_falha = "marcadores_faltantes"
            feedback = (
                f"Faltam os marcadores obrigatórios entre colchetes: {faltantes}. "
                "Inclua-os exatamente como fornecidos."
            )

    if motivo_api is None:
        _registrar_fallback(motivo_falha)
    return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"


def triagem_com_origem(
    texto_mascarado: str,
    provider: str | None = None,
    model: str | None = None,
    ner_disponivel: bool = False,
) -> tuple[Triagem, str]:
    """Devolve `(triagem, origem)`; sem NER local, não envia texto ao provedor externo."""
    ativo = resolver_provider(provider)
    if ativo in PROVIDERS_EXTERNOS and not ner_disponivel:
        _registrar_fallback("mascara_incompleta")
        triagem, origem = _triagem_regras_validada(texto_mascarado, "fallback")
    elif ativo == "gemini":
        triagem, origem = _triagem_gemini(texto_mascarado, model=model)
    elif ativo == "gpt":
        triagem, origem = _triagem_gpt(texto_mascarado, model=model)
    elif ativo == "bedrock":
        triagem, origem = _triagem_bedrock(texto_mascarado, model=model)
    elif ativo == "ml_local":
        triagem, origem = _triagem_ml_local_validada(texto_mascarado)
    else:
        triagem, origem = _triagem_regras_validada(texto_mascarado, "regras")
    _registrar_triagem(origem)
    return triagem, origem


def triagem_com_llm(
    texto_mascarado: str,
    provider: str | None = None,
    model: str | None = None,
    ner_disponivel: bool = False,
) -> Triagem:
    """Compatibilidade: devolve só a triagem, sem a origem."""
    return triagem_com_origem(
        texto_mascarado,
        provider=provider,
        model=model,
        ner_disponivel=ner_disponivel,
    )[0]


def rascunho_com_origem(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    ner_disponivel: bool = False,
) -> tuple[Rascunho, str]:
    """Devolve `(rascunho, origem)`; sem NER local, não envia texto ao provedor externo."""
    ativo = resolver_provider(provider)
    if ativo in PROVIDERS_EXTERNOS and not ner_disponivel:
        _registrar_fallback("mascara_incompleta")
        return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "fallback"
    if ativo == "gemini":
        return _rascunho_gemini(
            texto_mascarado, triagem, palpites=palpites, leitura=leitura, model=model
        )
    if ativo == "gpt":
        return _rascunho_gpt(
            texto_mascarado, triagem, palpites=palpites, leitura=leitura, model=model
        )
    if ativo == "bedrock":
        return _rascunho_bedrock(
            texto_mascarado, triagem, palpites=palpites, leitura=leitura, model=model
        )
    return gerar_rascunho(texto_mascarado, triagem, palpites=palpites, leitura=leitura), "regras"


def rascunho_com_llm(
    texto_mascarado: str,
    triagem: Triagem,
    palpites: list | None = None,
    leitura: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    ner_disponivel: bool = False,
) -> Rascunho:
    """Compatibilidade: devolve só o rascunho, sem a origem."""
    return rascunho_com_origem(
        texto_mascarado,
        triagem,
        palpites=palpites,
        leitura=leitura,
        provider=provider,
        model=model,
        ner_disponivel=ner_disponivel,
    )[0]
