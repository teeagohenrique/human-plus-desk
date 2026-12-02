# Human [+] Desk — Assistente de Service Desk com Governança LGPD, Human-in-the-Loop e FinOps

[![CI](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml)

Assistente de service desk em Python e Streamlit para apoiar triagem, percepção contextual e redação empática de chamados. A arquitetura combina governança LGPD em modo `fail-closed`, controle humano obrigatório, autenticação RBAC granular, roteamento multi-provider com FinOps e detecção de drift (PSI) com curadoria ativa.

> **Princípio fundamental:** a IA apenas sugere, explica com evidência literal e registra. Quem decide e envia é sempre a analista.

---

## Visão Geral e Pilares Arquiteturais

### Governança LGPD (`fail-closed`)

A máscara roda offline em `src/mascara.py` e `src/ner_local.py`, combinando regex, heurísticas contextuais e NER local (Presidio + spaCy `pt_core_news_sm`) antes de qualquer processamento externo. Em senhas ditas em texto livre com `"e"` sem acento (ex.: `"minha senha e portal"`), a detecção avalia o contexto da cláusula, sem lista global de substantivos excluídos: em atribuição clara (`"minha senha e portal não funciona"`) o valor é mascarado por padrão, e só ficam preservadas frases de ação (`"Digitei minha senha e não entrou"`) ou coordenações (`"Minha senha e meu login não funcionam"`). Se o NER falhar, a trava `fail-closed` bloqueia o envio para a nuvem (`mascara_incompleta`) e mantém a execução em regras locais.

### Humano no controle (`human-in-the-loop`)

A urgência não vem pré-selecionada na interface. Os campos críticos ficam travados entre `[colchetes]` pelos guardrails OARS (`src/redator.py`), e a decisão final é 100% humana e auditada (`src/ui_marina.py`, `app.py`).

### Autenticação e RBAC granular

`src/auth.py` e `src/seguranca.py` implementam login local `fail-closed` em SQLite com `PBKDF2-HMAC-SHA256` (`120_000` iterações), `salt` aleatório por usuário e `hmac.compare_digest`, usando apenas a biblioteca padrão. As permissões granulares — `ver_fila_atendimento`, `consultar_acervo`, `decidir_chamado`, `ver_painel_gestao`, `calibrar_ia`, `reabrir_chamado` e `ver_finops` — são mapeadas sobre os papéis `analista`, `gerente` e `admin`, e o `username` autenticado é registrado na auditoria.

### Roteamento multi-provider (`src/llm.py`)

1. **Ganchos de cache injetáveis:** `gerar_resposta_roteada` aceita `cache_lookup_fn`, `cache_store_fn` e `validador_saida_fn`, permitindo reutilizar respostas validadas sem custo de API e sem acoplar um banco vetorial pesado. No Streamlit, fila e rascunhos usam cache em memória (`src/ui_comum.py`, `src/painel.py`).
2. **Camada local (`regras` e `ml_local`):** execução determinística e offline. `ml_local` atua apenas como *fallback* de intenção quando `regras` retorna `"indefinida"` (sem corrigir erros já cometidos pelas regras nem recalcular urgência), utilizando similaridade de cosseno sobre TF-IDF + subpalavras e `softmax_scores` (escores relativos normalizados com soma `1.0`, não probabilidades calibradas).
3. **Camadas em nuvem (`gemini`, `gpt` e `bedrock`):** Google Gemini com *pacer* de 4,6 s para a cota gratuita e *backoff* em 429/503; OpenAI GPT (via `OPENAI_API_KEY` e `OPENAI_MODEL` opcional); AWS Bedrock via Converse API, com importação tardia de `boto3`, suporte a Amazon Nova Micro/Lite, Claude 3 Haiku e *Inference Profiles* regionais. Falhas geram fallback determinístico automático.

### FinOps, drift (PSI) e curadoria ativa

`src/finops.py`, `src/drift_curadoria.py` e `src/ui_rafael.py` concentram:

- monitoramento acumulado por sessão de tokens de entrada e saída, custo estimado em USD (com aproximação pré-voo por heurística em `estimar_custo_usd` — sem garantia de limite superior nem equivalência à fatura oficial —, data de referência das tarifas em `DATA_REFERENCIA_TARIFAS` e sinalização de chamadas sem tarifa em `tarifa_conhecida` / `chamadas_sem_tarifa`, exibindo *"Tarifa desconhecida"* ou custo parcial com alerta na interface em vez de `$0`) e economia por cache ou fallback, protegido por `ver_finops`;
- cálculo estatístico em Python puro do **PSI (*Population Stability Index*)** para intenções e urgências, além das taxas de discordância humano-IA e de intervenção na resposta;
- exportação de dataset de curadoria ativa em `.jsonl`, duplamente mascarado pela trava LGPD (`src/mascara.py`), com exclusão de dados simulados por padrão e acesso protegido por `calibrar_ia`.

### Engenharia verificada

A suíte automatizada cobre domínio, máscara LGPD/NER com e sem acentos, negação local na triagem, espaço vetorial offline (`ml_local`), RBAC, FinOps, Drift (PSI) e fluxos de tela (`AppTest`), acompanhada de verificação estática com `mypy` (`--ignore-missing-imports`), lint com `ruff`, `compileall`, auditoria de dependências com `pip-audit` e CI no GitHub Actions. Os números vigentes de testes, cobertura, commit avaliado e status de CI ficam consolidados em [`docs/status.md`](docs/status.md).

---

## Fluxo Operacional (Human-in-the-Loop)

```mermaid
flowchart TD
    A["Recepção do Chamado"] --> B["Máscara LGPD Offline: Regex + NER Local"]
    B -->|NER indisponível| C["Trava Fail-Closed: Somente Regras Locais"]
    B -->|Mascarado| D{"Cache Injetado / Memória?"}
    D -->|Hit - sem custo de API| G["Agente 1: Triagem + Evidência Literal"]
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
│   ├── llm.py                 # Roteador Multi-Provider (Regras, ML Local, Gemini, GPT, Bedrock) + Guardrails
│   ├── prompt_config.py       # Engenharia de Prompt configurável (tom, formato/estilo e regras de resposta)
│   ├── empresas.py            # Catálogo das 3 empresas fictícias e envelope corporativo padronizado (LGPD por perfil)
│   ├── simulador.py           # Gerador dinâmico de chamados simulados (Reset / nova simulação)
│   ├── horarios.py            # Banco FIFO dinâmico de janelas de horário por urgência e fila pendente
│   ├── vetor_local.py         # Espaço vetorial TF-IDF + subpalavras + cosseno + softmax (offline, sem custo de API)
│   ├── finops.py              # Tarifas de referência por 1M tokens, estimativa pré-voo e cálculo em USD
│   ├── drift_curadoria.py     # Detector de Drift (PSI) e exportação JSONL mascarada
│   ├── triagem.py             # Agente 1: Intenção, urgência e trechos literais
│   ├── percepcao.py           # Agente 2: Hipóteses contextuais e vínculo com Acervo
│   ├── acervo.py              # Acervo de Soluções bilíngue e simulador de tempo útil
│   ├── redator.py             # Agente 3: Rascunho OARS com campos travados em [colchetes]
│   ├── pipeline.py            # Orquestração compartilhada entre CLI e painel
│   ├── painel.py              # Regras de fila, modalidades de atendimento, métricas e calibração (sem Streamlit)
│   ├── calibracao.py          # Calibração passiva de interpretações com aprovação do gestor
│   ├── auditoria.py           # Log JSONL append-only idempotente
│   ├── repositorio.py         # Persistência transacional SQLite + outbox JSONL
│   ├── config.py              # Carregamento de .env e validação fail-closed em produção
│   ├── ui_comum.py            # Cache de fila, formatação e helpers compartilhados
│   ├── ui_cliente.py          # Painel do Cliente (simulação sem login, fail-closed LGPD, em Marina e Rafael)
│   ├── ui_marina.py           # Interface operacional de atendimento (modalidades, pulso na fila e cascata 1-por-vez)
│   ├── ui_rafael.py           # Interface de gestão, FinOps, Drift PSI, Curadoria Ativa e Engenharia de Prompt
│   ├── autonomia.py           # Níveis de autonomia e limites de decisão humano-IA
│   ├── migracao_lgpd.py       # Migração/redução de dados sensíveis (LGPD)
│   ├── tema_dxc.py            # Fundamentos visuais Human + Desk (tokens Claro/Escuro) e cards em cascata
│   └── textos.py              # Dicionário bilíngue (PT/EN) com paridade testada
├── docs/
│   ├── adr/                   # Architectural Decision Records (ADRs 001 a 004)
│   ├── fundamentos-visuais.md # Guia curto de reutilização dos tokens visuais
│   ├── status.md              # Estado atual verificado do projeto
│   └── audio-transcricao-futura.md
└── tests/                     # Suíte automatizada (domínio, LGPD/NER, vetor local, RBAC, FinOps, Drift e AppTest)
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

# Console script instalado com `pip install -e` (equivalente a `python -m src.main`)
human-plus-desk --help
human-plus-desk --avaliar data/chamados_validacao_independente.json --provider regras

# 6. Iniciar interface web Streamlit
streamlit run app.py
```

### Configuração de ambiente e autenticação (`fail-closed`)

Copie `.env.example` para `.env` na raiz do projeto. O arquivo é ignorado pelo Git; nunca commite chaves ou senhas reais.

* **Login local (`AUTH_SEED_USUARIOS`):** nenhuma conta ou senha fica fixa no código. Sem `AUTH_SEED_USUARIOS` definido no `.env`, nenhuma conta é criada e o login permanece fechado (`fail-closed`). Defina uma lista JSON de usuários com `username`, `nome_exibicao`, `papel` (`analista`, `gerente` ou `admin`; `gestor` é aceito como apelido de `gerente`) e `senha`, conforme o modelo em `.env.example`.
* **Google Gemini:** defina `GEMINI_API_KEY` e `GEMINI_MODEL`. Sem chave, o sistema permanece em `regras`.
* **AWS Bedrock:** defina `LLM_PROVIDER=bedrock` (ou selecione na interface), `AWS_REGION` e `BEDROCK_MODEL_ID`. Em desenvolvimento, a interface exibe `us-east-1` e `amazon.nova-micro-v1:0` apenas como referência. Em `APP_ENV=producao`, ambos são obrigatórios e a ausência fecha o processo (`fail-closed`). Em produção na AWS, recomenda-se IAM Role sem chaves estáticas no `.env`.

---

## Piloto Organizado de Avaliação (89 Chamados: `50 V` + `39 SYN`)

`data/piloto_89_avaliacao.json` (`SHA256: 0F289084750117001CF72C19751FDDEE2DD69272DCB0070A1A48F922371282D1`) consolida **89 chamados sintéticos únicos**, preservando o campo `"origem"` de cada registro:

* **50 de origem `V`** (`V01–V50`, oriundos de `data/chamados_validacao_independente.json`, rotulados na taxonomia original de 6 rótulos);
* **39 de origem `SYN`** (`SYN-001` a `SYN-393`, 1 representante canônico limpo por bloco de cenário dos 166 chamados de TI — 127 variações repetidas de molde removidas por critério puramente textual, sem consultar o modelo).

O conjunto cobre todas as **10 classes da taxonomia vigente** (`falha_sistema`: 21, `acesso`: 17, `solicitacao`: 14, `duvida`: 10, `reclamacao`: 6, `indefinida`: 5, `rede_conectividade`: 4, `email_comunicacao`: 4, `hardware_perifericos`: 4, `dados_integracao`: 4) e **22 casos de urgência `alta`** (`13 V` + `9 SYN`). Deve ser lido como **piloto organizado de avaliação** congelado (não usar para ajustar regras, protótipos ou *few-shot*), e não como prova estatística definitiva.

**Medição reproduzível na mesma execução (`commit 5bbaa37`, taxonomia estrita de 10 rótulos):**

| Subconjunto | `regras` Intenção (F1 macro) | `ml_local` Intenção (F1 macro) | Urgência (ambos) | Recall `alta` (sub / graves) |
|---|---:|---:|---:|---:|
| Origem `V` (`50`) | 16/50 — 32,0% (32,6%) | 22/50 — 44,0% (43,3%) | 31/50 — 62,0% | 5/13 — 38,5% (8 / 2) |
| Origem `SYN` (`39`) | 22/39 — 56,4% (64,5%) | 26/39 — 66,7% (68,9%) | 25/39 — 64,1% | 6/9 — 66,7% (3 / 0) |
| **Total Piloto (`89`)** | **38/89 — 42,7% (46,4%)** | **48/89 — 53,9% (54,2%)** | **56/89 — 62,9%** | **11/22 — 50,0% (11 / 2)** |

A urgência é idêntica nos dois provedores porque `ml_local` (`src/vetor_local.py`) atua **exclusivamente como fallback de intenção quando `regras` retorna `"indefinida"`**, nunca sobrescrevendo regras literais nem recalculando urgência.

* **Leitura comparativa colapsada em 6 rótulos (sem penalizar `V` pelos 4 rótulos novos de TI):** `regras` `42/89 (47,2%)` e `ml_local` `53/89 (59,6%)` — trata-se de comparação taxonômica justa entre rótulos antigos e novos, não de melhoria do modelo.
* **Recorte curado complementar (85 casos, removendo 3 casos de contorno ambíguo e separando `SYN-104` para revisão humana):** `ml_local` `45/85 (52,9%)` em intenção, `55/85 (64,7%)` em urgência e `11/22 (50,0%)` no recall de `alta` (confirmando estabilidade sem viés otimista).

```powershell
python -m src.main --avaliar data/piloto_89_avaliacao.json --provider regras
python -m src.main --avaliar data/piloto_89_avaliacao.json --provider ml_local
```

`[Fonte: execução local em 2026-12-01 sobre data/piloto_89_avaliacao.json, branch feat/hardening-acentos-finops-vetor, commit de código 5bbaa37; suíte medida no commit c59a25b via python -m pytest -q --cov=src --cov-report=term → 452 passed, 0 warnings, 95% cobertura]`

O histórico de desenvolvimento nos 166 chamados brutos de TI (*in-sample*, com repetições de molde) e as medições anteriores em `V01–V50` e `V01–V36` ficam registrados em `docs/status.md`.

---

## Limites Honestos desta Versão

* **Amostra sintética (dev set exploratório) e escopo de `ml_local`:** os 50 casos de `data/chamados_validacao_independente.json` são fictícios, já foram consultados em diagnósticos e na calibração do limiar de `ml_local` (portanto **não** constituem validação cega independente) e ainda dependem de revisão por especialistas humanos de service desk antes da criação de um futuro lote cego reservado (`V51–V100`, estritamente proibido para ajustes). Além disso, `ml_local` complementa apenas intenções `"indefinida"` nas regras literais (não corrige classificações erradas das regras), e `softmax_scores` gera escores relativos normalizados (soma `1.0`), não probabilidades calibradas. Métricas em amostra sintética não substituem validação em produção.
* **Compatibilidade Python:** o projeto exige `Python >=3.14` (`pyproject.toml`, `Dockerfile` e CI); ampliar para versões anteriores (`3.12`/`3.13`) requer validar uma matriz de testes e dependências antes de relaxar o requisito.
* **Comparativo em nuvem:** a medição histórica do Gemini cobre apenas os 36 casos iniciais (V01–V36). Ainda não há benchmark em nuvem sobre o lote ampliado de 50 casos, nem para Bedrock.
* **Autenticação e armazenamento:** o login local (`src/auth.py`) e o SQLite local (`human_desk.db`) atendem demonstração e homologação controlada. Antes de qualquer dado real, são necessários SSO/autenticação corporativa no servidor, política de retenção auditada e armazenamento criptografado.
* **Escopo ético:** o sistema analisa apenas sinais textuais, nunca diagnostica nem rotula pessoas. Áudio transcrito permanece em fase futura planejada (`docs/audio-transcricao-futura.md`), sem análise de emoção na voz.
* **Escopo da negação heurística:** em `src/triagem.py` e `src/vetor_local.py`, a detecção de negação atua em janela local de cláusula (até 40 caracteres, delimitada por pontuação e conjunções adversativas como `mas`/`porém`), cobrindo modificadores e preposições usuais (ex.: `"não é muito urgente"`, `"não é para hoje"`, `"não está fora do ar"`) enquanto preserva falta real de acesso (`"não tem acesso"`) e sintomas afirmados após mudança de cláusula — sem análise sintática profunda de longa distância. No vetor, só a locução negada (e o sujeito neutro acoplado a ela, como em `"o sistema não está lento"`) é removida; sintomas afirmados antes da negação (`"o sistema travou e não está lento"`) e construções `não só`/`não apenas` são preservados.
* **Máscara por formato, com exageros aceitos:** a máscara prioriza não vazar e não valida dígitos verificadores de CPF/CNPJ. Como consequência, identificadores comuns podem ser mascarados como dados pessoais — decisão aceita pelo dono do projeto no espírito de "prefere mascarar demais a vazar". Casos verificados localmente: `sala 3456-7890 reservada` vira `sala [TELEFONE] reservada`; `Estrada Real 5 km` vira `[ENDERECO] km`; `Chamado 20261129123456` vira `Chamado [CNPJ]`. `[Fonte: saída local de mascarar() em src/mascara.py e testes em tests/test_mascara_formatos_br.py]`

---

## Decisões de Arquitetura (ADRs)

* [ADR-001: Governança LGPD Fail-Closed e Mascaramento Offline](docs/adr/001-governanca-lgpd-fail-closed.md)
* [ADR-002: Design Human-in-the-Loop e Guardrails OARS](docs/adr/002-human-in-the-loop-e-guardrails.md)
* [ADR-003: Roteador Multi-Provider (Regras, Gemini e AWS Bedrock) com FinOps](docs/adr/003-multi-provider-e-finops.md)
* [ADR-004: RBAC Granular, Detector de Drift (PSI) e Curadoria Ativa](docs/adr/004-rbac-drift-e-curadoria-ativa.md)
