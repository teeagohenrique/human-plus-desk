"""Testes 100% gratuitos do adaptador AWS Bedrock e da cascata Multi-Provider.

Usa `unittest.mock` injetando `boto3` em `sys.modules` para validar Converse API,
contabilização de tokens FinOps, travas LGPD/OARS e fallbacks determinísticos
sem exigir `boto3` instalado nem credenciais AWS no desenvolvimento ou CI.
"""

import json
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from src import llm
from src.config import PLACEHOLDER_CHAVE, Config, resolver_config
from src.llm import (
    chamar_bedrock,
    extrair_json_limpo,
    gerar_resposta_roteada,
    modelo_padrao_provider,
    obter_contador_fallback,
    obter_contador_triagem,
    obter_resumo_finops,
    rascunho_com_origem,
    resolver_provider,
    triagem_com_origem,
    usar_contadores,
    zerar_contadores,
)
from src.redator import PEND_PRAZO, PEND_PROVISORIA
from src.triagem import Triagem, triar

CHAMADO_VPN = (
    "Bom dia, aqui é a [NOME], CPF [CPF]. Minha VPN caiu pela terceira vez hoje "
    "e preciso entregar a folha até as 14h."
)


def _instalar_boto3_mock(mock_client: MagicMock) -> tuple[ModuleType, MagicMock]:
    """Cria um módulo `boto3` simulado compatível com ambientes sem AWS SDK."""
    modulo_boto3 = ModuleType("boto3")
    mock_factory = MagicMock(return_value=mock_client)
    modulo_boto3.client = mock_factory  # type: ignore[attr-defined]
    return modulo_boto3, mock_factory


def _resposta_converse_fake(texto: str, tokens_in: int = 145, tokens_out: int = 42) -> dict:
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": texto}],
            }
        },
        "usage": {
            "inputTokens": tokens_in,
            "outputTokens": tokens_out,
        },
    }


def test_chamar_bedrock_converse_api_mockado():
    resposta_fake_aws = _resposta_converse_fake(
        '{"intencao": "acesso_vpn", "urgencia": "alta", "evidencias": ["VPN fora do ar"]}',
        tokens_in=145,
        tokens_out=42,
    )
    mock_client = MagicMock()
    mock_client.converse.return_value = resposta_fake_aws
    modulo_boto3, mock_boto = _instalar_boto3_mock(mock_client)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        res = chamar_bedrock(
            prompt_usuario="Chamado mascarado: Minha VPN fora do ar desde cedo",
            prompt_sistema="Classifique em JSON.",
            modelo_id="amazon.nova-micro-v1:0",
            regiao="us-east-1",
        )
        resumo = obter_resumo_finops()

    mock_boto.assert_called_once_with("bedrock-runtime", region_name="us-east-1")
    kwargs_enviados = mock_client.converse.call_args.kwargs
    assert kwargs_enviados["modelId"] == "amazon.nova-micro-v1:0"
    assert kwargs_enviados["system"] == [{"text": "Classifique em JSON."}]
    assert kwargs_enviados["messages"] == [
        {
            "role": "user",
            "content": [{"text": "Chamado mascarado: Minha VPN fora do ar desde cedo"}],
        }
    ]
    assert res.provider == "bedrock"
    assert res.modelo == "amazon.nova-micro-v1:0"
    assert res.tokens_entrada == 145
    assert res.tokens_saida == 42
    assert res.custo_usd > 0.0
    assert "acesso_vpn" in res.texto
    assert resumo.chamadas == 1
    assert resumo.tokens_entrada == 145
    assert resumo.tokens_saida == 42
    assert resumo.custo_usd == res.custo_usd


def test_chamar_bedrock_sem_boto3_instalado_levanta_runtime_error():
    with (
        patch.dict("sys.modules", {"boto3": None}),
        pytest.raises(RuntimeError, match="boto3"),
    ):
        chamar_bedrock("Teste sem SDK")


def test_extrair_json_limpo_suporta_bloco_markdown_texto_ao_redor_e_rejeita_lista():
    com_bloco = 'Segue análise:\n```json\n{"intencao": "acesso", "itens": [{"a": 1}]}\n```'
    assert extrair_json_limpo(com_bloco) == {"intencao": "acesso", "itens": [{"a": 1}]}

    sem_bloco = 'Resultado: {"urgencia": "alta"} fim.'
    assert extrair_json_limpo(sem_bloco) == {"urgencia": "alta"}

    with pytest.raises(ValueError, match="objeto"):
        extrair_json_limpo("[1, 2, 3]")


def test_gerar_resposta_roteada_cache_offline_validacao_e_fallback(monkeypatch):
    cache_mem: dict[str, str] = {}
    mock_client = MagicMock()
    mock_client.converse.return_value = _resposta_converse_fake("resposta nuvem ok", 100, 20)
    modulo_boto3, _ = _instalar_boto3_mock(mock_client)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        # 1. Chamada Bedrock preenche o cache após validação positiva
        r1 = gerar_resposta_roteada(
            "pergunta 1",
            provider="bedrock",
            fallback_offline_fn=lambda _: "fallback local",
            cache_lookup_fn=cache_mem.get,
            cache_store_fn=cache_mem.__setitem__,
            validador_saida_fn=lambda txt: "ok" in txt,
            ner_disponivel=True,
        )
        assert r1.provider == "bedrock"
        assert not r1.via_cache
        assert cache_mem["pergunta 1"] == "resposta nuvem ok"

        # 2. Segunda chamada idêntica vem do Cache Semântico a custo $0.00
        r2 = gerar_resposta_roteada(
            "pergunta 1",
            provider="bedrock",
            cache_lookup_fn=cache_mem.get,
            ner_disponivel=True,
        )
        assert r2.provider == "cache_semantico"
        assert r2.via_cache is True
        assert r2.custo_usd == 0.0
        assert mock_client.converse.call_count == 1

        # 3. Se o validador reprovar a saída da nuvem, NÃO polui o cache e cai em fallback
        mock_client.converse.return_value = _resposta_converse_fake("alucinacao proibida", 50, 10)
        r3 = gerar_resposta_roteada(
            "pergunta 2",
            provider="bedrock",
            fallback_offline_fn=lambda _: "contingencia deterministica",
            cache_lookup_fn=cache_mem.get,
            cache_store_fn=cache_mem.__setitem__,
            validador_saida_fn=lambda txt: "ok" in txt,
            ner_disponivel=True,
        )
        assert r3.fallback_acionado is True
        assert r3.provider == "regras"
        assert r3.texto == "contingencia deterministica"
        assert "pergunta 2" not in cache_mem

        # 4. Execução offline direta (regras e ml_local)
        r_local = gerar_resposta_roteada(
            "pergunta 3",
            provider="ml_local",
            fallback_offline_fn=lambda _: "predicao tfidf",
        )
        assert r_local.provider == "ml_local"
        assert r_local.modelo == "ml-local-tfidf-lr"
        assert r_local.custo_usd == 0.0

        resumo = obter_resumo_finops()
        assert resumo.hits_cache == 1
        assert resumo.fallbacks == 1


def test_gerar_resposta_roteada_bloqueia_envio_sem_ner_local_lgpd():
    mock_client = MagicMock()
    mock_client.converse.return_value = _resposta_converse_fake("resposta nuvem", 100, 20)
    modulo_boto3, _ = _instalar_boto3_mock(mock_client)
    cache_lookup = MagicMock(return_value=None)
    cache_store = MagicMock()

    with (
        usar_contadores() as contadores,
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        res = gerar_resposta_roteada(
            CHAMADO_VPN,
            provider="bedrock",
            fallback_offline_fn=lambda _: "contingencia deterministica",
            cache_lookup_fn=cache_lookup,
            cache_store_fn=cache_store,
        )
        resumo = obter_resumo_finops()

    assert res.provider == "regras"
    assert res.modelo == "regras-deterministicas-v2"
    assert res.texto == "contingencia deterministica"
    assert res.fallback_acionado is True
    assert mock_client.converse.call_count == 0
    assert cache_lookup.call_count == 0
    assert cache_store.call_count == 0
    assert contadores.fallback["mascara_incompleta"] == 1
    assert resumo.fallbacks == 1


def test_gerar_resposta_roteada_rejeita_provider_invalido_mesmo_com_fallback():
    with pytest.raises(ValueError, match="desconhecido"):
        gerar_resposta_roteada(
            "teste",
            provider="provedor_digitado_errado",
            fallback_offline_fn=lambda _: "nao deve engolir erro de configuracao",
        )
    with pytest.raises(ValueError, match="fallback_offline_fn"):
        gerar_resposta_roteada("teste", provider="regras")


def test_gerar_resposta_roteada_gemini_contabiliza_tokens(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-fake")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    uso_fake = SimpleNamespace(prompt_token_count=200, candidates_token_count=50)
    resp_fake = SimpleNamespace(text="resposta gemini", usage_metadata=uso_fake)

    monkeypatch.setattr(llm, "_cliente_gemini", lambda: object())
    monkeypatch.setattr(llm, "_chamar_api_gemini", lambda *a, **k: resp_fake)
    types_fake = ModuleType("google.genai.types")
    types_fake.GenerateContentConfig = lambda **kw: kw  # type: ignore[attr-defined]
    genai_fake = ModuleType("google.genai")
    genai_fake.types = types_fake  # type: ignore[attr-defined]
    google_fake = ModuleType("google")
    google_fake.genai = genai_fake  # type: ignore[attr-defined]

    with (
        usar_contadores(),
        patch.dict(
            "sys.modules",
            {
                "google": google_fake,
                "google.genai": genai_fake,
                "google.genai.types": types_fake,
            },
        ),
    ):
        res = gerar_resposta_roteada("oi", provider="gemini", ner_disponivel=True)
        assert res.provider == "gemini"
        assert res.tokens_entrada == 200
        assert res.tokens_saida == 50
        assert res.custo_usd > 0.0


def test_bedrock_bloqueia_envio_sem_ner_local_lgpd():
    with usar_contadores() as contadores:
        triagem, origem_t = triagem_com_origem(
            CHAMADO_VPN, provider="bedrock", ner_disponivel=False
        )
        rascunho, origem_r = rascunho_com_origem(
            CHAMADO_VPN, triagem, provider="bedrock", ner_disponivel=False
        )
    assert origem_t == "fallback"
    assert origem_r == "fallback"
    assert triagem == triar(CHAMADO_VPN)
    assert rascunho.passou_guardrail
    assert contadores.fallback["mascara_incompleta"] == 2


def test_triagem_e_rascunho_bedrock_sucesso_com_validacao_literal_e_guardrail():
    esperada = triar(CHAMADO_VPN)
    json_triagem = f"```json\n{json.dumps(esperada.model_dump(), ensure_ascii=False)}\n```"
    texto_rascunho = (
        f"Olá! Entendi o problema relatado no fechamento da folha. "
        f"{PEND_PROVISORIA} {PEND_PRAZO} Aparece alguma mensagem de erro na tela?"
    )

    mock_client = MagicMock()
    mock_client.converse.side_effect = [
        _resposta_converse_fake(json_triagem, tokens_in=310, tokens_out=95),
        _resposta_converse_fake(texto_rascunho, tokens_in=280, tokens_out=70),
    ]
    modulo_boto3, _ = _instalar_boto3_mock(mock_client)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        zerar_contadores()
        t, origem_t = triagem_com_origem(
            CHAMADO_VPN, provider="bedrock", ner_disponivel=True
        )
        r, origem_r = rascunho_com_origem(
            CHAMADO_VPN, t, provider="bedrock", ner_disponivel=True
        )
        contagem = obter_contador_triagem()
        finops = obter_resumo_finops()

    assert origem_t == "bedrock"
    assert isinstance(t, Triagem)
    assert t == esperada
    assert origem_r == "bedrock"
    assert r.passou_guardrail
    assert contagem["bedrock"] == 1
    assert finops.chamadas == 2
    assert finops.tokens_entrada == 590
    assert finops.tokens_saida == 165
    assert finops.custo_usd > 0.0


def test_triagem_bedrock_faz_retry_em_trecho_inventado_e_classifica_throttling_aws():
    invalida = triar(CHAMADO_VPN).model_copy(deep=True)
    invalida.motivos_intencao[0].trecho = "trecho que nao existe no chamado"

    mock_client = MagicMock()
    mock_client.converse.return_value = _resposta_converse_fake(
        json.dumps(invalida.model_dump(), ensure_ascii=False)
    )
    modulo_boto3, _ = _instalar_boto3_mock(mock_client)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        _, origem = triagem_com_origem(CHAMADO_VPN, provider="bedrock", ner_disponivel=True)
        assert origem == "fallback"
        assert mock_client.converse.call_count == 2
        assert obter_contador_fallback()["trecho_invalido"] == 1

    class ClientErrorAWS(Exception):
        def __init__(self) -> None:
            self.response = {
                "Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"},
                "ResponseMetadata": {"HTTPStatusCode": 429},
            }

    mock_client_429 = MagicMock()
    mock_client_429.converse.side_effect = ClientErrorAWS()
    modulo_429, _ = _instalar_boto3_mock(mock_client_429)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_429}),
    ):
        _, origem_429 = triagem_com_origem(
            CHAMADO_VPN, provider="bedrock", ner_disponivel=True
        )
        assert origem_429 == "fallback"
        assert obter_contador_fallback()["erro_api_429"] == 1


def test_bedrock_sem_sdk_registra_sdk_indisponivel_em_triagem_e_rascunho():
    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": None}),
    ):
        t, origem_t = triagem_com_origem(CHAMADO_VPN, provider="bedrock", ner_disponivel=True)
        r, origem_r = rascunho_com_origem(
            CHAMADO_VPN, t, provider="bedrock", ner_disponivel=True
        )
        motivos = obter_contador_fallback()

    assert origem_t == "fallback"
    assert origem_r == "fallback"
    assert r.passou_guardrail
    assert motivos["sdk_indisponivel"] == 2


def test_rascunho_bedrock_fallback_em_guardrail_marcadores_e_cliente_indisponivel():
    t = triar(CHAMADO_VPN)
    mock_client = MagicMock()
    mock_client.converse.side_effect = [
        _resposta_converse_fake("Você está nervoso; resolvo até amanhã."),
        _resposta_converse_fake(f"Olá! Entendi o problema. {PEND_PRAZO}"),
    ]
    modulo_boto3, _ = _instalar_boto3_mock(mock_client)

    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_boto3}),
    ):
        r, origem = rascunho_com_origem(
            CHAMADO_VPN, t, provider="bedrock", ner_disponivel=True
        )
        motivos = obter_contador_fallback()

    assert origem == "fallback"
    assert r.passou_guardrail
    assert motivos["marcadores_faltantes"] == 1

    modulo_quebrado = ModuleType("boto3")
    modulo_quebrado.client = MagicMock(side_effect=RuntimeError("sem regiao"))  # type: ignore[attr-defined]
    with (
        usar_contadores(),
        patch.dict("sys.modules", {"boto3": modulo_quebrado}),
    ):
        _, origem_cli_t = triagem_com_origem(
            CHAMADO_VPN, provider="bedrock", ner_disponivel=True
        )
        _, origem_cli_r = rascunho_com_origem(
            CHAMADO_VPN, t, provider="bedrock", ner_disponivel=True
        )
        assert origem_cli_t == "fallback"
        assert origem_cli_r == "fallback"
        assert obter_contador_fallback()["cliente_indisponivel"] == 2


def test_config_e_apelidos_bedrock(monkeypatch):
    assert resolver_provider("AWS Bedrock (API)") == "bedrock"
    monkeypatch.setenv("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
    assert modelo_padrao_provider("bedrock") == "amazon.nova-lite-v1:0"

    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setenv("APP_ENV", "producao")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)

    # Sem AWS_REGION explícito, produção falha fechado.
    cfg_sem_regiao = resolver_config()
    with pytest.raises(RuntimeError, match="AWS_REGION"):
        cfg_sem_regiao.validar_producao()

    monkeypatch.setenv("AWS_REGION", "us-east-1")
    cfg = resolver_config()
    assert cfg.llm_provider == "bedrock"
    # Em produção na AWS via IAM Role (sem AWS_ACCESS_KEY_ID no .env), deve passar:
    cfg.validar_producao()

    # Mas se colocarem o placeholder de exemplo em AWS_ACCESS_KEY_ID, deve bloquear:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", PLACEHOLDER_CHAVE)
    with pytest.raises(RuntimeError, match="AWS_ACCESS_KEY_ID"):
        cfg.validar_producao()

    cfg_invalida = Config(
        gemini_api_key="",
        gemini_model="",
        llm_provider="bedrock",
        ambiente="producao",
        aws_region="",
        bedrock_model_id="amazon.nova-micro-v1:0",
    )
    with pytest.raises(RuntimeError, match="AWS_REGION"):
        cfg_invalida.validar_producao()


def test_producao_bedrock_rejeita_placeholder_aws_secret_access_key(monkeypatch):
    """Regressão do PR #12: o segredo de exemplo é recusado como a chave de acesso."""
    monkeypatch.setenv("LLM_PROVIDER", "bedrock")
    monkeypatch.setenv("APP_ENV", "producao")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("BEDROCK_MODEL_ID", "amazon.nova-micro-v1:0")
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", PLACEHOLDER_CHAVE)

    with pytest.raises(RuntimeError, match="AWS_SECRET_ACCESS_KEY"):
        resolver_config().validar_producao()
