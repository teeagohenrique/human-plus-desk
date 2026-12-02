# Avaliação Reproduzível — Human + Desk

Este documento registra a metodologia, a taxonomia, os critérios de curadoria, os hashes de integridade e os resultados reproduzíveis obtidos diretamente pela CLI sobre o piloto congelado de 89 chamados.

> **Aviso metodológico:** todos os dados avaliados são **sintéticos**. Os percentuais abaixo servem para diagnóstico comparativo, rastreabilidade e demonstração de método — **não** representam desempenho em produção real.

---

## 1. Conjunto Avaliado e Integridade

* **Arquivo congelado:** `data/piloto_89_avaliacao.json`
* **SHA256:** `0F289084750117001CF72C19751FDDEE2DD69272DCB0070A1A48F922371282D1`
* **Commit avaliado:** `599f19c` (`main`, merge da PR #31)
* **Composição (89 chamados únicos):**
  * **50 casos `V` (`V01–V50`):** oriundos de `data/chamados_validacao_independente.json` (taxonomia inicial de 6 rótulos). **Importante:** este subconjunto já foi consultado em diagnósticos e escolha de limiares de `ml_local`, configurando **conjunto de desenvolvimento (*dev set*)**, não validação cega.
  * **39 casos `SYN` (`SYN-001` a `SYN-393`):** 1 representante canônico limpo por cenário após remoção puramente textual de 127 repetições de molde (critério de exclusão: duplicidade estrutural de template, sem consultar o modelo).
* **Taxonomia vigente (10 classes de intenção):**
  `falha_sistema` (21), `acesso` (17), `solicitacao` (14), `duvida` (10), `reclamacao` (6), `indefinida` (5), `rede_conectividade` (4), `email_comunicacao` (4), `hardware_perifericos` (4), `dados_integracao` (4).
* **Urgência crítica (`alta`):** 22 casos (`13 V` + `9 SYN`).

---

## 2. Resultados Reproduzíveis (`regras` vs. `ml_local`)

Gerados diretamente em `2026-12-02` sobre o commit `599f19c` com intervalo de confiança de **Wilson (95%)**:

| Métrica | `regras` | IC Wilson 95% (`regras`) | `ml_local` | IC Wilson 95% (`ml_local`) |
|---|---:|---:|---:|---:|
| **Acurácia de Intenção** | `38/89` (42,7%) | `[32,9%, 53,1%]` | `48/89` (53,9%) | `[43,6%, 63,9%]` |
| **F1-macro (Intenção)** | 46,4% | — | 54,2% | — |
| **Acurácia de Urgência** | `56/89` (62,9%) | `[52,5%, 72,2%]` | `56/89` (62,9%) | `[52,5%, 72,2%]` |
| **Recall Urgência `alta`** | `11/22` (50,0%) | `[30,7%, 69,3%]` | `11/22` (50,0%) | `[30,7%, 69,3%]` |
| **Subestimações críticas** | `11` (graves: `2`) | — | `11` (graves: `2`) | — |

> A urgência é idêntica nos dois modos porque `ml_local` atua **exclusivamente como fallback de intenção** quando `regras` retorna `"indefinida"`, preservando regras literais e cálculo de urgência.

---

## 3. Métricas por Classe de Intenção (`ml_local`)

| Classe | Suporte | Acertos | Precisão | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| `acesso` | 17 | 7 | 53,8% | 41,2% | 46,7% |
| `dados_integracao` | 4 | 2 | 50,0% | 50,0% | 50,0% |
| `duvida` | 10 | 3 | 75,0% | 30,0% | 42,9% |
| `email_comunicacao` | 4 | 3 | 75,0% | 75,0% | 75,0% |
| `falha_sistema` | 21 | 17 | 47,2% | 81,0% | 59,6% |
| `hardware_perifericos` | 4 | 4 | 50,0% | 100,0% | 66,7% |
| `indefinida` | 5 | 4 | 50,0% | 80,0% | 61,5% |
| `reclamacao` | 6 | 1 | 33,3% | 16,7% | 22,2% |
| `rede_conectividade` | 4 | 3 | 75,0% | 75,0% | 75,0% |
| `solicitacao` | 14 | 4 | 80,0% | 28,6% | 42,1% |

---

## 4. Matriz de Confusão (`ml_local`, Gabarito → Previsto)

| Gabarito | Distribuição Prevista |
|---|---|
| `acesso` | `acesso` (7), `dados_integracao` (1), `falha_sistema` (7), `rede_conectividade` (1), `solicitacao` (1) |
| `dados_integracao` | `dados_integracao` (2), `falha_sistema` (2) |
| `duvida` | `acesso` (1), `duvida` (3), `email_comunicacao` (1), `falha_sistema` (4), `reclamacao` (1) |
| `email_comunicacao` | `email_comunicacao` (3), `falha_sistema` (1) |
| `falha_sistema` | `falha_sistema` (17), `hardware_perifericos` (2), `indefinida` (1), `reclamacao` (1) |
| `hardware_perifericos` | `hardware_perifericos` (4) |
| `indefinida` | `acesso` (1), `indefinida` (4) |
| `reclamacao` | `falha_sistema` (2), `indefinida` (3), `reclamacao` (1) |
| `rede_conectividade` | `acesso` (1), `rede_conectividade` (3) |
| `solicitacao` | `acesso` (3), `dados_integracao` (1), `duvida` (1), `falha_sistema` (3), `hardware_perifericos` (2), `solicitacao` (4) |

---

## 5. Como Reproduzir pela CLI

Qualquer pessoa pode regenerar o relatório completo em Markdown diretamente a partir do repositório:

```powershell
python -m src.main --avaliar data/piloto_89_avaliacao.json --provider regras --relatorio-md relatorio_regras.md
python -m src.main --avaliar data/piloto_89_avaliacao.json --provider ml_local --relatorio-md relatorio_ml_local.md
```

---

## 6. Limitações e Próximo Experimento

1. **Viés conhecido no subconjunto `V01–V50`:** já consultado em diagnósticos e escolha de limiares.
2. **Baixo recall em `reclamacao` (`16,7%`) e `solicitacao` (`28,6%`):** indica fronteira léxica sobreposta com `falha_sistema` quando o cliente relata frustração sem termos explícitos.
3. **Próximo experimento planejado:** revisar e congelar o **holdout cego `V51–V100`** com especialistas de service desk (estritamente proibido para ajustes de regras ou protótipos) e executar benchmark comparativo uniforme entre `regras`, `ml_local`, `gemini`, `gpt` e `bedrock`.
