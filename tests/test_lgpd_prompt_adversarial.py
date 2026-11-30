"""Testes adversariais de LGPD sobre o prompt final enviado ao provedor.

Não validam apenas `mascarar()`: interceptam o texto que chega ao client de cada
provedor, depois da composição de chamado, histórico, hipóteses e leitura. Cada
origem recebe uma sentinela distinta, para que uma falha diga qual parte da
composição deixou passar o dado bruto. As mensagens de falha não imprimem os
valores das sentinelas.
"""

from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src import llm, pipeline
from src.mascara import ResultadoMascara
from src.percepcao import Historico, perceber
from src.redator import PEND_PRAZO, PEND_PROVISORIA
from src.triagem import triar

CHAMADO_MASCARADO = (
    "Bom dia, aqui é o [NOME], CPF [CPF], e-mail [EMAIL]. "
    "O sistema de faturamento travou pela terceira vez e preciso fechar o mês até o meio-dia."
)

# PII sintético reconhecível pelo mascarador, um formato por origem.
SENT_HISTORICO = "historico.teste@exemplo.invalid"
SENT_HIPOTESE = "111.444.777-35"
SENT_LEITURA = "21988887777"

# Histórico deliberadamente contaminado: simula registros antigos não mascarados.
HISTORICO_CONTAMINADO = [
    Historico(
        chamado_id="H-01",
        texto_mascarado=(
            f"{SENT_HISTORICO} relatou que o sistema travou novamente pela terceira vez."
        ),
        dias_atras=3,
    ),
    Historico(
        chamado_id="H-02",
        texto_mascarado=f"{SENT_HISTORICO} disse que o sistema travou outra vez.",
        dias_atras=5,
    ),
]


def _mascarar_com_ner(_texto: str) -> ResultadoMascara:
    return ResultadoMascara(
        texto=CHAMADO_MASCARADO,
        tipos_encontrados=["NOME", "CPF", "EMAIL"],
        ner_disponivel=True,
    )


def _perceber_com_hipotese_contaminada(texto, triagem, historico=None):
    """Simula hipótese e leitura com dado bruto vindo da composição."""
    palpites = perceber(texto, triagem, historico)
    if palpites:
        leituras = list(palpites[0].leituras)
        if leituras:
            leituras[0] = f"{leituras[0]} {SENT_LEITURA}"
        palpites[0] = palpites[0].model_copy(update={
            "hipotese": f"{palpites[0].hipotese} {SENT_HIPOTESE}",
            "leituras": leituras,
        })
    return palpites


def _assert_prompt_limpo(prompt: str) -> None:
    for origem, valor in (
        ("histórico", SENT_HISTORICO),
        ("hipótese", SENT_HIPOTESE),
        ("leitura", SENT_LEITURA),
    ):
        sem_vazamento = valor.lower() not in prompt.lower()
        assert sem_vazamento, (
            f"dado sintético de {origem} vazou no prompt enviado ao provedor"
        )
    assert "[NOME]" in prompt, "o chamado mascarado não chegou ao prompt"


def _preparar_provedor(monkeypatch) -> list[str]:
    """Instala máscara com NER e hipótese contaminada; devolve a lista de prompts."""
    prompts_vistos: list[str] = []
    monkeypatch.setattr(pipeline, "mascarar", _mascarar_com_ner)
    monkeypatch.setattr(pipeline, "perceber", _perceber_com_hipotese_contaminada)
    return prompts_vistos


def _instalar_boto3_mock() -> ModuleType:
    modulo_boto3 = ModuleType("boto3")
    cliente = MagicMock()
    cliente.converse.return_value = {
        "output": {"message": {"content": [{"text": "resposta invalida"}]}},
        "usage": {"inputTokens": 10, "outputTokens": 5},
    }
    modulo_boto3.client = MagicMock(return_value=cliente)  # type: ignore[attr-defined]
    return modulo_boto3


def test_prompt_gemini_final_nao_vaza_por_composicao(monkeypatch):
    prompts_vistos = _preparar_provedor(monkeypatch)

    def chamar_falso(_cliente, _modelo, prompt, _config):
        prompts_vistos.append(prompt)
        return SimpleNamespace(
            parsed=triar(CHAMADO_MASCARADO),
            text=f"Olá, entendi o problema. {PEND_PRAZO} {PEND_PROVISORIA}",
            usage_metadata=None,
        )

    monkeypatch.setenv("GEMINI_API_KEY", "chave-teste")
    monkeypatch.setenv("GEMINI_MODEL", "modelo-teste")
    monkeypatch.setattr(llm, "_cliente_gemini", lambda: object())
    monkeypatch.setattr(llm, "_chamar_api_gemini", chamar_falso)

    resultado = pipeline.processar_chamado(
        CHAMADO_MASCARADO, provider="gemini", historico=HISTORICO_CONTAMINADO
    )

    assert any(p.tipo == "padrao" for p in resultado.palpites), "histórico não entrou na composição"
    leitura_injetada = bool(
        resultado.leitura_inicial and SENT_LEITURA in resultado.leitura_inicial
    )
    assert leitura_injetada, "sentinela de leitura não chegou à composição"
    assert prompts_vistos, "nenhum prompt chegou ao client Gemini"
    for prompt in prompts_vistos:
        _assert_prompt_limpo(prompt)


def test_prompt_bedrock_final_nao_vaza_por_composicao(monkeypatch):
    prompts_vistos = _preparar_provedor(monkeypatch)

    def chamar_falso(*, prompt_usuario, **_kwargs):
        prompts_vistos.append(prompt_usuario)
        return SimpleNamespace(texto="resposta invalida", provider="bedrock", modelo="teste")

    monkeypatch.setattr(llm, "chamar_bedrock", chamar_falso)

    with patch.dict("sys.modules", {"boto3": _instalar_boto3_mock()}):
        resultado = pipeline.processar_chamado(
            CHAMADO_MASCARADO, provider="bedrock", historico=HISTORICO_CONTAMINADO
        )

    assert any(p.tipo == "padrao" for p in resultado.palpites), "histórico não entrou na composição"
    leitura_injetada = bool(
        resultado.leitura_inicial and SENT_LEITURA in resultado.leitura_inicial
    )
    assert leitura_injetada, "sentinela de leitura não chegou à composição"
    assert prompts_vistos, "nenhum prompt chegou ao client Bedrock"
    for prompt in prompts_vistos:
        _assert_prompt_limpo(prompt)


def test_pipeline_bloqueia_bedrock_quando_ner_falha(monkeypatch):
    def nao_enviar(*_args, **_kwargs):
        pytest.fail("chamada externa com NER indisponível")

    monkeypatch.setattr(pipeline, "mascarar", lambda texto: ResultadoMascara(
        texto="Nome não mascarado", tipos_encontrados=[], ner_disponivel=False
    ))
    monkeypatch.setattr(llm, "_triagem_bedrock", nao_enviar)
    monkeypatch.setattr(llm, "_rascunho_bedrock", nao_enviar)

    resultado = pipeline.processar_chamado("texto original", provider="bedrock")

    assert resultado.origem_triagem == "fallback"
    assert resultado.origem_rascunho == "fallback"
