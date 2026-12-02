# Arquitetura — Human + Desk

Este documento descreve as decisões técnicas centrais, a sequência real de execução entre camadas, os contratos de privacidade LGPD e o comparativo entre provedores de IA.

---

## 1. Decisões Arquiteturais Principais

1. **Privacidade `fail-closed` antes de qualquer IA (`src/mascara.py`, `src/ner_local.py`):**
   nenhum texto bruto vai direto para a tela operacional nem para provedores externos. Se o NER local (Presidio + spaCy `pt_core_news_sm`) não estiver operacional, o roteador bloqueia o envio à nuvem (`mascara_incompleta`) e degrada de forma determinística para `regras`.
2. **Segregação de dados por perfil (`src/empresas.py`, `src/auth.py`, `src/seguranca.py`):**
   chamados simulados chegam com envelope corporativo padronizado (`[ORIGEM CORPORATIVA]`: usuário, empresa, CNPJ, telefone e e-mail). Esse bloco é removido integralmente na máscara da analista (**Marina**) e preservado de forma estruturada na auditoria da gestão (**Rafael**).
3. **Human-in-the-Loop sem pré-seleção (`src/ui_marina.py`, `src/redator.py`):**
   urgência e interpretação iniciam desmarcadas; compromissos de prazo e solução provisória ficam travados em `[colchetes]` pelos guardrails OARS até intervenção humana explícita.
4. **Persistência transacional + auditoria append-only (`src/repositorio.py`, `src/auditoria.py`):**
   decisões são persistidas em SQLite com padrão *outbox* sincronizado em JSONL append-only, registrando papel (`agente="analista"`) e `usuario` autenticado separadamente.
5. **Roteamento multi-provider com fallback determinístico e FinOps (`src/llm.py`, `src/finops.py`):**
   a mesma interface orquestra `regras`, `ml_local`, `gemini`, `gpt` e `bedrock` com ganchos de cache injetáveis, telemetria de tokens/USD e alerta explícito para modelos sem tarifa conhecida.

---

## 2. Sequência Real de Execução

```mermaid
sequenceDiagram
    participant C as Chamado / Envelope
    participant M as Máscara LGPD + NER Local
    participant R as Roteador (src/llm.py)
    participant A as Agentes (Triagem, Percepção, Redator)
    participant U as Marina (Analista)
    participant DB as SQLite + Outbox JSONL
    participant G as Rafael (Gestão)

    C->>M: Texto bruto + [ORIGEM CORPORATIVA]
    M->>M: Remove envelope + regex + NER offline
    alt NER indisponível (fail-closed)
        M-->>R: ner_disponivel=False (bloqueia nuvem)
        R->>A: Execução local determinística (regras)
    else NER disponível
        M-->>R: Texto mascarado + ner_disponivel=True
        R->>A: Cache -> provedor ativo -> fallback regras
    end
    A-->>U: Evidências literais + Rascunho OARS [colchetes]
    U->>U: Escolhe urgência, interpretação e cascata 1-por-vez
    U->>DB: Registra decisão humana + resposta final
    DB-->>G: Auditoria + Empresas + FinOps + Drift (PSI)
```

---

## 3. Exemplo Literal: Antes e Depois da Máscara LGPD

**Entrada recebida (com envelope corporativo + PII em texto livre):**
```text
[ORIGEM CORPORATIVA]
Usuário: Carlos Silva
Empresa: Aster Comércio (fictícia)
CNPJ: 11.222.333/0001-81
Telefone: (11) 3001-1001
E-mail: suporte@astercomercio.exemplo
---
Olá, aqui é Carlos Silva, CPF 123.456.789-00. Minha senha e portal123 não funciona no ERP e o financeiro parou.
```

**Saída entregue à analista (Marina) e ao roteador de IA:**
```text
Olá, aqui é [NOME], CPF [CPF]. Minha senha [SENHA] não funciona no ERP e o financeiro parou.
```

* O bloco `[ORIGEM CORPORATIVA]` é removido integralmente antes da exibição operacional e antes de qualquer envio externo.
* Na tela de gestão (**Rafael**), os metadados corporativos (`Aster Comércio (fictícia)`, CNPJ, telefone e e-mail) permanecem rastreados de forma organizada para auditoria.

---

## 4. Comparativo de Provedores (`src/llm.py` + `src/finops.py`)

| Provedor | Execução | Custo de API | Privacidade / Trava | Papel na Arquitetura |
|---|---|---:|---|---|
| `regras` | 100% offline, determinístico | `$0` | Sem saída externa | Linha-base auditável e fallback obrigatório de segurança |
| `ml_local` | 100% offline (TF-IDF + cosseno) | `$0` | Sem saída externa | Fallback de intenção apenas quando `regras` retorna `"indefinida"` |
| `gemini` | Nuvem (Google Gemini API) | Variável (tabela `finops.py`) | Bloqueado se `ner_disponivel=False` | Triagem/redação com *pacer* 4,6 s e *backoff* 429/503 |
| `gpt` | Nuvem (OpenAI API) | Variável (tabela `finops.py`) | Bloqueado se `ner_disponivel=False` | Alternativa/fallback configurável com máscara prévia |
| `bedrock` | Nuvem (AWS Converse API) | Variável (tabela `finops.py`) | Bloqueado se `ner_disponivel=False` | Integração corporativa AWS (Nova Micro/Lite, Claude Haiku) |

> **Nota FinOps:** `estimar_custo_usd` utiliza heurística aproximada (~3,5 caracteres/token), não estabelece teto garantido e não substitui a fatura oficial do provedor. Modelos fora da tabela incrementam `chamadas_sem_tarifa` e exibem alerta explícito na interface.
