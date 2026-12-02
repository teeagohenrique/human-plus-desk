# Human + Desk

[![CI](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml/badge.svg)](https://github.com/teeagohenrique/human-plus-desk/actions/workflows/ci.yml)

Assistente de **Service Desk** em Python e Streamlit construído como **demonstração de portfólio (não destinada a dados reais)** para evidenciar **engenharia de IA auditável**: privacidade LGPD *fail-closed*, busca vetorial local (`ml_local`), Painel do Cliente sem login, Engenharia de Prompt configurável, provedor multi-cloud (`gemini`, `gpt`, `bedrock`) com fallback determinístico, trilha append-only e avaliação reproduzível pela CLI.

> **Princípio central:** a IA sugere com evidência literal e respeita guardrails objetivos; a classificação final, os compromissos de prazo e o envio ao cliente permanecem 100% sob controle humano.

---

## Demo Walkthrough & Capturas de Tela

> *Espaço reservado para o vídeo walkthrough de 3–5 minutos (login → chamado mascarado → sugestão da IA → edição humana → auditoria + demonstração do fallback `fail-closed` do NER) e capturas da Central de Atendimento e do Painel de Gestão.*

---

## Por que estas decisões arquiteturais?

Antes da lista de recursos, quatro escolhas estruturais definem o projeto (detalhadas em [`docs/arquitetura.md`](docs/arquitetura.md)):

1. **Privacidade `fail-closed` antes de qualquer IA (`src/mascara.py`, `src/ner_local.py`):** se o NER offline (Presidio + spaCy `pt_core_news_sm`) falhar, o roteador bloqueia chamadas externas (`mascara_incompleta`) e degrada automaticamente para `regras`.
2. **Human-in-the-Loop sem pré-seleção (`src/ui_marina.py`, `src/redator.py`):** urgência e interpretação iniciam desmarcadas; compromissos críticos ficam travados em `[colchetes]` pelos guardrails OARS, e a Etapa 3 guia a analista em cascata (1 passo por vez) com horário adaptado à modalidade (*suporte orientado* vs. *presencial*).
3. **Segregação de dados por perfil (`src/empresas.py`, `src/auth.py`, `src/seguranca.py`):** mensagens das 3 empresas fictícias chegam com envelope corporativo padronizado — removido integralmente na máscara da analista (**Marina**) e preservado de forma organizada na auditoria da gestão (**Rafael**), protegido por RBAC granular (`PBKDF2-HMAC-SHA256`).
4. **Roteamento multi-provider + auditoria append-only (`src/llm.py`, `src/repositorio.py`, `src/auditoria.py`):** suporte unificado a `regras`, `ml_local`, `gemini`, `gpt` e `bedrock` com fallback determinístico, Engenharia de Prompt configurável (`src/prompt_config.py`), FinOps por sessão, detector de drift (**PSI**) e persistência SQLite com *outbox* JSONL.

### Exemplo literal: Antes e Depois da Máscara LGPD

```text
# Entrada recebida (envelope corporativo + PII em texto livre)
[ORIGEM CORPORATIVA] Usuário: Carlos Silva | Empresa: Aster Comércio (fictícia) | CNPJ: 11.222.333/0001-81
---
Olá, aqui é Carlos Silva, CPF 123.456.789-00. Minha senha e portal123 não funciona no ERP.

# Saída entregue à analista (Marina) e ao roteador de IA
Olá, aqui é [NOME], CPF [CPF]. Minha senha [SENHA] não funciona no ERP.
```

---

## Fluxo Operacional

```mermaid
flowchart TD
    A["Recepção do Chamado (Envelope Corporativo)"] --> B["Máscara LGPD Offline: Regex + NER Local"]
    B -->|NER indisponível| C["Trava Fail-Closed: Somente Regras Locais"]
    B -->|Mascarado| D{"Cache Injetado / Memória?"}
    D -->|Hit - sem custo de API| G["Agente 1: Triagem + Evidência Literal"]
    D -->|Miss| E{"Roteador Multi-Provider (src/llm.py)"}
    E -->|regras / ml_local| G
    E -->|gemini / gpt / bedrock| F["Chamada Nuvem + Telemetria FinOps"]
    F -->|Erro / 429 / 503 / Guardrail| C
    F --> G
    C --> G
    G --> H["Agente 2: Percepção + Acervo + Modalidade"]
    H --> I["Agente 3: Redator OARS + Prompt Config + Guardrail"]
    I --> J["Central de Atendimento - Marina (Cascata 1-por-vez, LGPD)"]
    J --> K["Decisão Humana Obrigatória"]
    K --> L[("Auditoria SQLite + Outbox JSONL")]
    L --> M["Gestão e Qualidade - Rafael (Empresas, FinOps, Drift PSI, Prompt)"]
```

---

## Avaliação Reproduzível (Linha-Base Congelada)

Linha-base única medida diretamente pela CLI sobre [`data/piloto_89_avaliacao.json`](data/piloto_89_avaliacao.json) (`SHA256 canônico LF: 954C82020BB365198F88237ED17FD36F2F6C09FE3F84DC168CC3AF6D31D1B16E`, **89 chamados sintéticos**, 10 classes TI):

| Provedor | Acurácia Intenção (IC Wilson 95% descritivo) | F1-macro | Acurácia Urgência (IC Wilson 95% descritivo) | Recall `alta` (sub / graves) |
|---|---:|---:|---:|---:|
| `regras` | `38/89` — **42,7%** `[32,9%, 53,1%]` | 46,4% | `56/89` — **62,9%** `[52,5%, 72,2%]` | `11/22` — **50,0%** (`11` / `2`) |
| `ml_local` | `48/89` — **53,9%** `[43,6%, 63,9%]` | 54,2% | `56/89` — **62,9%** `[52,5%, 72,2%]` | `11/22` — **50,0%** (`11` / `2`) |

> **Rigor metodológico:** os dados são **100% sintéticos** e os intervalos de Wilson são **descritivos** (não representam estimativa em produção). Como `V` (`50` casos, *dev set* já consultado) usa 6 classes e `SYN` (`39` casos) usa 10 classes, [`docs/avaliacao.md`](docs/avaliacao.md) traz a quebra por origem, a comparação harmonizada em 6 classes (`regras 47,2%` vs. `ml_local 59,6%`), o recall por classe e a matriz de confusão.

Reproduza e gere o relatório verificável em Markdown localmente:

```powershell
python -m src.main --avaliar data/piloto_89_avaliacao.json --provider ml_local --relatorio-md relatorio_ml_local.md
```

---

## Execução Rápida

Requisito: **Python `>= 3.14`**.

```powershell
pip install -e ".[dev]"
# Opcionais de nuvem (fallback local automático se não instalados):
# pip install -e ".[openai]"   # habilita provedor GPT (OpenAI)
# pip install -e ".[aws]"      # habilita provedor AWS Bedrock
python -m spacy download pt_core_news_sm
pytest -q --cov=src --cov-report=term
streamlit run app.py
```

* **Configuração (`.env`, ignorado pelo Git):** copie `.env.example` para `.env`. Defina `AUTH_SEED_USUARIOS` (obrigatório em modo *fail-closed* para login local) e, opcionalmente, `GEMINI_API_KEY`, `OPENAI_API_KEY` ou `AWS_REGION` + `BEDROCK_MODEL_ID`.
* **O que a suíte de testes protege (`505+ passed`, `91%` cobertura global com piso `--cov-fail-under=85`, `ruff`, `compileall`, `mypy` 33 arquivos, `pip-audit` e Docker — verificado na `main` em `330eb9f`, `2026-12-02`):**
  * **Blindagem LGPD adversarial:** bloqueio *fail-closed* quando o NER falha, remoção do envelope corporativo para a analista e testes sobre o prompt efetivamente enviado à nuvem.
  * **Guardrail OARS & Prompt Injection:** bloqueio de promessas de prazo, rótulos sobre pessoas e instruções injetadas no texto do chamado.
  * **Controle humano & RBAC (3 perfis — Marina, Lucas e Rafael):** trava passo a passo na triagem inicial sem pré-seleção, cascata 1-por-vez (`oars → ctx → solucao → horario`), painel dedicado de Suporte Técnico Orientado (`src/ui_tecnico.py`) com Painel do Cliente exclusivo, acompanhamento técnico em Gestão (`src/ui_rafael.py`), `PBKDF2-HMAC-SHA256` contra enumeração por tempo e isolamento de sessão no logout (`st.session_state.clear()`).
  * **Qualidade & Drift:** estabilidade semântica em `ml_local`, divergência intenção × urgência, PSI e geração reproduzível do relatório com IC Wilson 95% — detalhes em [`docs/status.md`](docs/status.md).

---

## Limites Conhecidos

* **Amostra sintética (`dev set` vs. `holdout`):** `V01–V50` já foi usado para diagnósticos e calibração de limiares; o próximo marco experimental é o *holdout* cego `V51–V100`.
* **Heurística FinOps:** `estimar_custo_usd` estima ~3,5 caracteres/token sem teto garantido nem equivalência à fatura oficial; modelos sem tarifa sinalizam alerta explícito.
* **Prontidão para produção:** login local (`src/auth.py`), SQLite local (`human_desk.db`) e FinOps em sessão atendem demonstração/portfólio; produção real exige SSO/OIDC corporativo, armazenamento criptografado com retenção auditada e telemetria compartilhada.
* **Máscara conservadora:** prioriza não vazar sobre evitar falsos positivos (`sala 3456-7890` → `[TELEFONE]`, `Chamado 20261129123456` → `[CNPJ]`).

---

## Documentação Técnica e ADRs

* [Arquitetura, Sequência Real e Comparativo de Provedores (`docs/arquitetura.md`)](docs/arquitetura.md)
* [Avaliação Reproduzível, Matriz de Confusão e IC Wilson 95% (`docs/avaliacao.md`)](docs/avaliacao.md)
* [Estado Atual, Gates e Histórico de Marcos (`docs/status.md`)](docs/status.md)
* [Fundamentos Visuais e Acessibilidade (`docs/fundamentos-visuais.md`)](docs/fundamentos-visuais.md)
* [ADR-001: Governança LGPD Fail-Closed e Mascaramento Offline](docs/adr/001-governanca-lgpd-fail-closed.md)
* [ADR-002: Design Human-in-the-Loop e Guardrails OARS](docs/adr/002-human-in-the-loop-e-guardrails.md)
* [ADR-003: Roteador Multi-Provider com FinOps](docs/adr/003-multi-provider-e-finops.md)
* [ADR-004: RBAC Granular, Detector de Drift (PSI) e Curadoria Ativa](docs/adr/004-rbac-drift-e-curadoria-ativa.md)
