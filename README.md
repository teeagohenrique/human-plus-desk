# Human [+] Desk — Assistente de Service Desk com Governança LGPD, Human-in-the-Loop e FinOps

[![CI](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml)

Assistente de service desk em Python e Streamlit que apoia a triagem, percepção contextual e redação empática de chamados com **governança LGPD (*fail-closed*)**, **controle humano obrigatório (*Human-in-the-Loop*)**, **autenticação RBAC granular**, **roteamento Multi-Provider com FinOps** e **Detector de Drift (PSI) + Curadoria Ativa**.

> **Princípio fundamental:** A IA apenas sugere, explica com evidência literal e registra. Quem decide e envia é sempre a analista.

---

## Visão Geral e Pilares Arquiteturais

* **Governança LGPD (*Fail-Closed*):** Mascaramento offline de CPF, CNPJ, e-mail, telefone e nomes próprios (`src/mascara.py`, `src/ner_local.py`) via regex, heurísticas e NER local (`Presidio` + `spaCy` `pt_core_news_sm`) antes de qualquer processamento externo. Se o NER local falhar, a trava *fail-closed* bloqueia o envio para nuvem (`mascara_incompleta`) e mantém a execução em regras locais.
* **Humano no Controle (*Human-in-the-Loop*):** Urgência sem pré-seleção na interface, campos críticos travados entre `[colchetes]` pelos guardrails OARS (`src/redator.py`) e decisão final 100% humana auditada (`src/ui_marina.py`, `app.py`).
* **Autenticação & RBAC Granular (`src/auth.py`, `src/seguranca.py`):** Login local *fail-closed* em SQLite com `PBKDF2-HMAC-SHA256` (`120_000` iterações), `salt` aleatório por usuário e `hmac.compare_digest` (100% stdlib). Permissões granulares (`ver_fila_atendimento`, `consultar_acervo`, `decidir_chamado`, `ver_painel_gestao`, `calibrar_ia`, `reabrir_chamado`, `ver_finops`) mapeadas sobre os papéis `analista`, `gerente` e `admin`, registrando o `username` autenticado na auditoria.
* **Cascata Multi-Provider & Resiliência (`src/llm.py`):**
  1. **Ganchos de Cache Injetáveis:** `gerar_resposta_roteada` aceita `cache_lookup_fn`, `cache_store_fn` e `validador_saida_fn` para reutilizar respostas validadas a custo `US$ 0.00` sem acoplar banco vetorial pesado; no Streamlit, fila e rascunhos usam cache em memória (`src/ui_comum.py`, `src/painel.py`).
  2. **Camada Local (`regras`):** Execução 100% determinística, offline e gratuita por padrão.
  3. **Camada Nuvem (`gemini` / `bedrock`):** Suporte ao **Google Gemini** (com *pacer* de 4,6 s para cota gratuita e *backoff* 429/503) e **AWS Bedrock** (Converse API com *lazy import* de `boto3`, suporte a Amazon Nova Micro/Lite, Claude 3 Haiku e *Inference Profiles* regionais), sempre com **fallback determinístico automático** em caso de erro.
* **FinOps, Detector de Drift (PSI) & Curadoria Ativa (`src/finops.py`, `src/drift_curadoria.py`, `src/ui_rafael.py`):**
  * Monitoramento acumulado por sessão de tokens de entrada/saída, custo estimado em USD e economia por cache/fallback, protegido por `ver_finops`.
  * Cálculo estatístico em Python puro de **PSI (*Population Stability Index*)** para intenções e urgências, além das taxas de discordância humano-IA e intervenção na resposta.
  * Exportação de dataset de **Curadoria Ativa** em `.jsonl` duplamente mascarado pela trava LGPD (`src/mascara.py`), excluindo dados simulados por padrão e protegida por `calibrar_ia`.
* **Engenharia Verificada & Quality Gate:** **317 testes automatizados passando** (`pytest` + `AppTest` + regressões de máscara/NER, RBAC, FinOps e Drift), tipagem estática verificada com `mypy` (com `--ignore-missing-imports` para dependências sem stubs), lint (`ruff`), `pip-audit` e CI no GitHub Actions.

---

## Fluxo Operacional (Human-in-the-Loop)

```mermaid
flowchart TD
    A["Recepção do Chamado"] --> B["Máscara LGPD Offline: Regex + NER Local"]
    B -->|NER indisponível| C["Trava Fail-Closed: Somente Regras Locais"]
    B -->|Mascarado| D{"Cache Injetado / Memória?"}
    D -->|Hit - US$ 0.00| G["Agente 1: Triagem + Evidência Literal"]
    D -->|Miss| E{"Roteador Multi-Provider (src/llm.py)"}
    E -->|regras| G
    E -->|gemini / bedrock| F["Chamada Nuvem + Telemetria FinOps"]
    F -->|Erro / 429 / 503 / Guardrail| C
    F --> G
    C --> G
    G --> H["Agente 2: Percepção + Acervo de Soluções"]
    H --> I["Agente 3: Redator OARS + Guardrail Colchetes"]
    I --> J["Central de Atendimento - RBAC Analista (Marina)"]
    J --> K["Decisão Humana Obrigatória"]
    K --> L[("Auditoria SQLite + Outbox JSONL")]
    L --> M["Gestão e Qualidade - RBAC Gerente (Rafael): FinOps, Drift PSI e Curadoria"]
```

---

## Estrutura do Projeto

```text
human-plus-desk/
├── app.py                     # Entrada Streamlit, Login/Logout, RBAC, acumulador FinOps e PT/EN
├── src/
│   ├── auth.py                # Autenticação PBKDF2-HMAC-SHA256 e permissões granulares RBAC
│   ├── seguranca.py           # Matriz de papéis (analista, gerente, admin) e retenção de logs
│   ├── mascara.py             # Mascaramento LGPD determinístico + integração NER
│   ├── ner_local.py           # Reconhecimento de entidades nomeadas offline (Presidio + spaCy)
│   ├── llm.py                 # Roteador Multi-Provider (Regras, Gemini, Bedrock) + Guardrails
│   ├── finops.py              # Tabela de tarifas por 1M tokens e cálculo de custo em USD
│   ├── drift_curadoria.py     # Detector de Drift (PSI) e exportação JSONL mascarada
│   ├── triagem.py             # Agente 1: Intenção, urgência e trechos literais
│   ├── percepcao.py           # Agente 2: Hipóteses contextuais e vínculo com Acervo
│   ├── acervo.py              # Acervo de Soluções bilíngue e simulador de tempo útil
│   ├── redator.py             # Agente 3: Rascunho OARS com campos travados em [colchetes]
│   ├── pipeline.py            # Orquestração compartilhada entre CLI e painel
│   ├── painel.py              # Regras de fila, métricas e calibração (sem Streamlit)
│   ├── calibracao.py          # Calibração passiva de interpretações com aprovação do gestor
│   ├── auditoria.py           # Log JSONL append-only idempotente
│   ├── repositorio.py         # Persistência transacional SQLite + outbox JSONL
│   ├── config.py              # Carregamento de .env e validação fail-closed em produção
│   ├── ui_comum.py            # Cache de fila, formatação e helpers compartilhados
│   ├── ui_marina.py           # Interface operacional de atendimento
│   ├── ui_rafael.py           # Interface de gestão, FinOps, Drift PSI e Curadoria Ativa
│   ├── tema_dxc.py            # Identidade visual DXC (Claro/Escuro) e cards em cascata
│   └── textos.py              # Dicionário bilíngue (PT/EN) com paridade testada
├── docs/
│   ├── adr/                   # Architectural Decision Records (ADRs 001 a 004)
│   ├── status.md              # Estado atual verificado do projeto
│   └── audio-transcricao-futura.md
└── tests/                     # 317 testes (domínio, LGPD/NER, RBAC, FinOps, Drift e AppTest)
```

---

## Como Executar

```powershell
# 1. Instalar dependências base e de desenvolvimento (100% gratuito e offline)
pip install -e ".[dev]"

# (Opcional) Para habilitar o conector AWS Bedrock:
pip install -e ".[aws]"

# 2. Baixar o modelo NER local de português (obrigatório para liberar envio à nuvem)
python -m spacy download pt_core_news_sm

# 3. Executar suíte completa de testes
pytest -q

# 4. Verificar lint, compilação e tipagem estática
ruff check app.py src tests
python -m compileall -q app.py src tests
mypy src --ignore-missing-imports

# 5. Rodar a CLI (demonstração ou avaliação de benchmark)
python -m src.main
python -m src.main --avaliar data/chamados_validacao_independente.json --provider regras

# 6. Iniciar interface web Streamlit
streamlit run app.py
```

### Configuração de Ambiente e Autenticação (*Fail-Closed*)

Copie `.env.example` para `.env` na raiz do projeto (arquivo ignorado pelo Git; nunca commite chaves ou senhas reais):

* **Login local (`AUTH_SEED_USUARIOS`):** nenhuma conta ou senha fica fixa no código. Sem `AUTH_SEED_USUARIOS` definido no `.env`, nenhuma conta é criada e o login permanece fechado (*fail-closed*). Defina uma lista JSON de usuários com `username`, `nome_exibicao`, `papel` (`analista`, `gerente` ou `admin`; `gestor` é aceito como apelido de `gerente`) e `senha` conforme o modelo em `.env.example`.
* **Google Gemini:** defina `GEMINI_API_KEY` e `GEMINI_MODEL`. Sem chave, o sistema permanece em `regras`.
* **AWS Bedrock:** defina `LLM_PROVIDER=bedrock` (ou selecione na interface), `AWS_REGION` e `BEDROCK_MODEL_ID`. Em desenvolvimento, a interface exibe `us-east-1` e `amazon.nova-micro-v1:0` apenas como referência; em `APP_ENV=producao` ambos são obrigatórios e a ausência fecha o processo (*fail-closed*). Em produção na AWS, recomenda-se IAM Role sem chaves estáticas no `.env`.

---

## Benchmark de Validação (50 Chamados Sintéticos)

`data/chamados_validacao_independente.json` reúne 50 casos sintéticos (V01–V36 originais + V37–V50 complementares, com revisão de V39 e V45 preservando backup em `data/_backup/`). Todos os dados são fictícios e os resultados são exploratórios.

**Baseline atual verificada para o motor de regras (50 chamados):**

| Métrica | Regras (offline) | Resultado |
|---|---:|---:|
| Intenção | 16/50 | 32% |
| Urgência | 29/50 | 58% |

`[Fonte: saída local de python -m src.main --avaliar data/chamados_validacao_independente.json --provider regras]`

**Medição histórica no lote original (36 chamados — V01–V36):**

| Métrica | Regras | Gemini (histórico) | Diferença |
|---|---|---|---|
| Intenção | 8/36 (22%) | **32/36 (89%)** | +24 acertos |
| Urgência | 20/36 (56%) | **27/36 (75%)** | +7 acertos |

`[Fonte: saída histórica de rodar_comparativo.ps1 em V01–V36: "Origem: gemini=36 | regras=0 | fallback=0"]`

---

## Limites Honestos desta Versão

* **Amostra sintética:** os 50 casos de validação são fictícios e ainda dependem de revisão por especialistas humanos de service desk; métricas em amostra sintética não substituem validação em produção.
* **Comparativo em nuvem:** a medição histórica do Gemini cobre apenas os 36 casos iniciais (V01–V36); ainda não há benchmark executado em nuvem sobre o lote ampliado de 50 casos (nem para Bedrock).
* **Autenticação e armazenamento:** o login local (`src/auth.py`) e o SQLite local (`human_desk.db`) atendem demonstração e homologação controlada; antes de qualquer dado real, são necessários SSO/autenticação corporativa no servidor, política de retenção auditada e armazenamento criptografado.
* **Escopo ético:** o sistema analisa apenas sinais textuais, nunca diagnostica nem rotula pessoas. Áudio transcrito permanece em fase futura planejada (`docs/audio-transcricao-futura.md`), sem análise de emoção na voz.
* **Máscara por formato, com exageros aceitos:** a máscara prioriza não vazar e não valida dígitos verificadores de CPF/CNPJ. Isso faz com que identificadores comuns sejam mascarados como dados pessoais — decisão aceita pelo dono do projeto dentro do princípio "prefere mascarar demais a vazar". Casos verificados localmente: `sala 3456-7890 reservada` vira `sala [TELEFONE] reservada`; `Estrada Real 5 km` vira `[ENDERECO] km`; `Chamado 20261129123456` vira `Chamado [CNPJ]`. `[Fonte: saída local de mascarar() em src/mascara.py e testes em tests/test_mascara_formatos_br.py]`

---

## Decisões de Arquitetura (ADRs)

* [ADR-001: Governança LGPD Fail-Closed e Mascaramento Offline](docs/adr/001-governanca-lgpd-fail-closed.md)
* [ADR-002: Design Human-in-the-Loop e Guardrails OARS](docs/adr/002-human-in-the-loop-e-guardrails.md)
* [ADR-003: Roteador Multi-Provider (Regras, Gemini e AWS Bedrock) com FinOps](docs/adr/003-multi-provider-e-finops.md)
* [ADR-004: RBAC Granular, Detector de Drift (PSI) e Curadoria Ativa](docs/adr/004-rbac-drift-e-curadoria-ativa.md)
