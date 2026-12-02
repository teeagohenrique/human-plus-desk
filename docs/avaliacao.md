# Avaliação Reproduzível — Human + Desk

Este documento registra a metodologia, a taxonomia, os critérios de curadoria, os hashes de integridade e os resultados reproduzíveis obtidos diretamente pela CLI sobre o piloto congelado de 89 chamados.

> **Aviso metodológico:** todos os dados avaliados são **sintéticos**. Os percentuais abaixo servem para diagnóstico comparativo, rastreabilidade e demonstração de método — **não** representam desempenho em produção real.

---

## 1. Conjunto Avaliado e Integridade

* **Arquivo congelado:** `data/piloto_89_avaliacao.json`
* **SHA256 canônico (LF):** `954C82020BB365198F88237ED17FD36F2F6C09FE3F84DC168CC3AF6D31D1B16E` *(normalizado para LF em `_sha256_arquivo`, idêntico em Windows, Linux e macOS)*
* **Commit base:** `599f19c` (`main`, merge da PR #31; reproduzido na PR #33 em `docs/portfolio-avaliacao-e-cobertura`)
* **Composição (89 chamados únicos):**
  * **50 casos `V` (`V01–V50`):** oriundos de `data/chamados_validacao_independente.json` (taxonomia inicial de 6 rótulos). **Importante:** este subconjunto já foi consultado em diagnósticos e escolha de limiares de `ml_local`, configurando **conjunto de desenvolvimento (*dev set*)**, não validação cega.
  * **39 casos `SYN` (`SYN-001` a `SYN-393`):** 1 representante canônico limpo por cenário após remoção puramente textual de 127 repetições de molde (critério de exclusão: duplicidade estrutural de template, sem consultar o modelo).
* **Taxonomia vigente (10 classes de intenção):**
  `falha_sistema` (21), `acesso` (17), `solicitacao` (14), `duvida` (10), `reclamacao` (6), `indefinida` (5), `rede_conectividade` (4), `email_comunicacao` (4), `hardware_perifericos` (4), `dados_integracao` (4).
* **Urgência crítica (`alta`):** 22 casos (`13 V` + `9 SYN`).

---

## 2. Resultados Reproduzíveis (`regras` vs. `ml_local`)

Gerados diretamente pela CLI sobre o lote congelado com intervalos de confiança de **Wilson (95%) descritivos** (por tratar-se de amostra sintética/curada que inclui um *dev set* já consultado, os intervalos descrevem a incerteza finita do lote e **não** constituem estimativa populacional de produção):

| Métrica | `regras` | IC Wilson 95% (descritivo) | `ml_local` | IC Wilson 95% (descritivo) |
|---|---:|---:|---:|---:|
| **Acurácia de Intenção (10 classes)** | `38/89` (42,7%) | `[32,9%, 53,1%]` | `48/89` (53,9%) | `[43,6%, 63,9%]` |
| **F1-macro (Intenção)** | 46,4% | — | 54,2% | — |
| **Acurácia de Urgência** | `56/89` (62,9%) | `[52,5%, 72,2%]` | `56/89` (62,9%) | `[52,5%, 72,2%]` |
| **Recall Urgência `alta`** | `11/22` (50,0%) | `[30,7%, 69,3%]` | `11/22` (50,0%) | `[30,7%, 69,3%]` |
| **Subestimações críticas** | `11` (graves: `2`) | — | `11` (graves: `2`) | — |

### Quebra por Origem e Comparação Harmonizada (Taxonomia Mista)

Como `V` (`50` casos) foi rotulado na taxonomia anterior de **6 classes** e os 4 rótulos novos de TI aparecem apenas em `SYN` (`39` casos), a acurácia agregada de 10 classes combina granularidades distintas. A leitura justa por subconjunto e harmonizada em 6 classes é:

| Recorte | `regras` Intenção | `ml_local` Intenção | Urgência (ambos) | Recall `alta` |
|---|---:|---:|---:|---:|
| Origem `V` (`50` casos · 6 classes, *dev set*) | `16/50` (32,0%) | `22/50` (44,0%) | `31/50` (62,0%) | `5/13` (38,5%) |
| Origem `SYN` (`39` casos · 10 classes) | `22/39` (56,4%) | `26/39` (66,7%) | `25/39` (64,1%) | `6/9` (66,7%) |
| **Harmonizado em 6 classes (`89` casos)** | **`42/89` (47,2%)** | **`53/89` (59,6%)** | `56/89` (62,9%) | `11/22` (50,0%) |

> A urgência é idêntica nos dois modos porque `ml_local` atua **exclusivamente como fallback de intenção** quando `regras` retorna `"indefinida"`, preservando regras literais e cálculo de urgência. A CLI também emite automaticamente o estado Git (`<sha>` ou `<sha>-dirty`) para impedir relatórios ambíguos sobre árvores modificadas.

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
