# ADR-003: Roteador Multi-Provider (Regras, Gemini e AWS Bedrock) com FinOps

* **Status:** Aceito
* **Data:** 2026-11-28
* **Módulos relacionados:** `src/llm.py`, `src/finops.py`, `src/config.py`, `app.py`, `src/ui_rafael.py`

## Contexto

O sistema precisa operar a custo zero em desenvolvimento, CI e ambientes offline, mas permitir escalabilidade corporativa com modelos em nuvem (Google Gemini ou AWS Bedrock) mantendo previsibilidade financeira, neutralidade de fornecedor e resiliência diante de falhas de API.

## Decisão

1. **Camada unificada com *lazy import* (`src/llm.py`):** empilhar `RespostaLLM`, `chamar_bedrock` (Converse API via `boto3`, com suporte a Amazon Nova Micro/Lite e Anthropic Claude) e `gerar_resposta_roteada` sob os contratos existentes (`triagem_com_origem` e `rascunho_com_origem`), mantendo `boto3` como dependência opcional (`pip install -e ".[aws]"`).
2. **Ganchos injetáveis de Cache Semântico e validação antes do cache:** `gerar_resposta_roteada` aceita `cache_lookup_fn`, `cache_store_fn` e `validador_saida_fn`, garantindo que apenas respostas aprovadas pelas regras de domínio possam ser armazenadas em cache. No Streamlit, filas e rascunhos permanecem em cache de memória para evitar chamadas duplicadas em reruns.
3. **Resiliência e fallback determinístico:** o adaptador Gemini aplica espaçamento de 4,6 s e *backoff* para 429/503; tanto Gemini quanto Bedrock classificam erros de API (`erro_api_429`, `erro_api_503`, `sdk_indisponivel`, `cliente_indisponivel`) e degradam graciosamente para `regras` sem derrubar a tela da analista.
4. **Domínio FinOps isolado (`src/finops.py`):** centralizar `TABELA_PRECOS_USD_POR_1M` (incluindo normalização de prefixos regionais de *Inference Profiles* da AWS como `us.amazon.nova-micro-v1:0`) e `calcular_custo_usd`, acumulando `ResumoFinOps` por sessão em `st.session_state["finops_sessao"]` para visualização no painel do gestor (`src/ui_rafael.py`).

## Consequências

* **Positivas:** independência de fornecedor (*vendor neutrality*), testes 100% gratuitos via `unittest.mock` (injetando `boto3` em `sys.modules` sem exigir instalação no CI) e visibilidade financeira em tempo real.
* **Trade-offs:** o monitoramento FinOps atual é acumulado por sessão do Streamlit; em produção multi-instância, deverá ser persistido em banco dedicado.
