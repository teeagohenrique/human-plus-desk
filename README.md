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
3. **Camadas em nuvem (`gemini` e `bedrock`):** Google Gemini com *pacer* de 4,6 s para a cota gratuita e *backoff* em 429/503; AWS Bedrock via Converse API, com importação tardia de `boto3`, suporte a Amazon Nova Micro/Lite, Claude 3 Haiku e *Inference Profiles* regionais. Falhas geram fallback determinístico automático.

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
│   ├── llm.py                 # Roteador Multi-Provider (Regras, ML Local, Gemini, Bedrock) + Guardrails
│   ├── vetor_local.py         # Espaço vetorial TF-IDF + subpalavras + cosseno + softmax (offline, sem custo de API)
│   ├── finops.py              # Tarifas de referência por 1M tokens, estimativa pré-voo e cálculo em USD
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

## Conjunto de Desenvolvimento de TI (166 Chamados)

`chamados_desk_ti_completo.json` (com versões `.csv` e `.xlsx`) reúne 166 chamados adaptados para Service Desk de TI, ordenados pelo sufixo numérico (`SYN-001` a `SYN-398`). É **conjunto de desenvolvimento**: regras e protótipos vetoriais foram ajustados com base nele. Não é *holdout* cego — nenhum número desta seção deve ser lido como generalização. `data/chamados_validacao_independente.json` (`V01–V50`) segue intacto e fora desta medição; a base original `holdout_sintetico_398_chamados.json` também não foi alterada.

**Taxonomia vigente:** 10 rótulos de TI — `falha_sistema`, `acesso`, `reclamacao`, `solicitacao`, `duvida`, `rede_conectividade`, `email_comunicacao`, `hardware_perifericos`, `dados_integracao` e `indefinida`. Para comparar com os gabaritos antigos, `desempenho_sistema` é mapeado para `falha_sistema`, `acesso_autenticacao`/`permissao_acesso` para `acesso` e `solicitacao_servico` para `solicitacao`.

**Medição vigente (166 chamados, 10 rótulos, in-sample):**

| Métrica | `regras` (offline) | `ml_local` (fallback vetorial, offline) |
|---|---:|---:|
| Intenção — acurácia | 108/166 (65,1%) | **129/166 (77,7%)** |
| Intenção — precisão macro | 69,7% | 68,1% |
| Intenção — recall macro | 54,6% | 59,9% |
| Intenção — F1 macro | 60,6% | 62,7% |
| Urgência — acurácia | 80/166 (48,2%) | 80/166 (48,2%) |
| Urgência — precisão macro | 58,5% | 58,5% |
| Urgência — recall macro | 58,9% | 58,9% |
| Urgência — F1 macro | 51,4% | 51,4% |
| Urgência crítica (`alta`) — recall | 30/47 (63,8%) | 30/47 (63,8%) |

A urgência é igual nos dois provedores porque, conforme `src/vetor_local.py:8-10`, o fallback **nunca recalcula urgência**: ele apenas preenche intenções que `regras` devolveu como `indefinida`, com evidência literal positiva. Subestimações de `alta`: 17, sendo 1 grave (`alta`→`baixa`). As confusões de intenção que mais pesam no `ml_local` são `acesso`→`falha_sistema` (10), `falha_sistema`→`acesso` (6) e `email_comunicacao`→`acesso` (3).

**Linha de base e delta registrados:** antes do ajuste de vocabulário, a medição nos mesmos 166 chamados era intenção `123/166 (74,1%)`, urgência `56/166 (33,7%)` e recall de `alta` `13/47 (27,7%)`. O ganho foi de **+3,6 p.p.** em intenção, **+14,5 p.p.** em urgência e **+36,1 p.p.** no recall crítico. Um termo candidato (`bloqueado`) foi removido porque transformava o caso `C12` de `baixa` em `media` e quebrava a regressão in-sample; os 433 testes voltaram a passar.

**Integridade dos arquivos consolidados** (gerados em `AppData\Local\Temp\opencode`, sem cópia para `Downloads` nesta rodada):

| Arquivo | Bytes | SHA256 |
|---|---:|---|
| `chamados_desk_ti_completo.json` | 63.143 | `9D0664606F4DFCFA5D396AC7640F8EFAB55CA7CD157D70E02998072DEB50987A` |
| `chamados_desk_ti_completo.csv` | 42.259 | `11B41EEFBAFD9C9317437772C721306D356DE771EFCA096283FE473D7D8EB747` |
| `chamados_desk_ti_completo.xlsx` | 17.640 | `957B2E6DBFAEC9825FDCBC2608F8B43BC081CE1740F0DEBE968454E022D9B26E` |

`[Fonte: medição local em 2026-12-01 sobre o conjunto consolidado, branch feat/hardening-acentos-finops-vetor, commit de código 5bbaa37; python -m pytest -q --cov=src --cov-report=term → 433 passed, 0 warnings, 92% cobertura]`

As medições antigas de `V01–V50` e `V01–V36` ficam registradas como histórico superado em `docs/status.md`; elas não são mais a referência vigente deste projeto.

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
