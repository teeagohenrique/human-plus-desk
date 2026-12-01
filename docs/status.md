# Status do Projeto — Human + Desk (v2)

> *Revisão: 1 de dezembro de 2026*

---

## Estado atual

* Branch `main` remota em `9463b6b` (`386` testes validados no último CI do GitHub Actions, PRs 24–29 após `b537fad`). As medições locais abaixo foram executadas em `2026-12-01` na branch `feat/hardening-acentos-finops-vetor` sobre o commit de código `db5a6cc` (antecedido por `acded77`, `12d808e`, `79e7571`, `ee71e61`, `8142d4c` e `a20697e`) e só passam a contar como validadas pelo CI após execução da pipeline nessa branch.
* **Suíte de testes e cobertura (medição local em `2026-12-01`, commit `db5a6cc`):** comando `python -m pytest -q --cov=src --cov-report=term` → **`433 passed`** e **nenhum warning**, cobertura global **`92%`** (`TOTAL 3782` declarações, `284` não cobertas; destaque para `src/finops.py` 100%, `src/redator.py` 100%, `src/triagem.py` 99%, `src/vetor_local.py` 97%, `src/mascara.py` 93% e `src/main.py` 92%, antes 86%).
* **Regressão in-sample (`db5a6cc`, medida novamente):** `python -m src.main --avaliar data/chamados_simulados.json` → `regras` e `ml_local` com Intenção `16/16 (100%)` e Urgência `16/16 (100%)`. Como esses 16 casos também alimentam os centroides de `ml_local`, o resultado é guarda de regressão, não medida de generalização.
* **Medição exploratória offline em `2026-12-01` (commit `db5a6cc`, 50 casos sintéticos de *dev set* — apesar do nome histórico `chamados_validacao_independente.json`, `V01–V50` já serviram a diagnósticos e ao ajuste de `LIMIAR_COSSENO_INTENCAO = 0.06`, não constituindo *holdout* cego; um eventual lote `V51–V100` permanece reservado e vedado a ajustes):**
  * `python -m src.main --avaliar data/chamados_validacao_independente.json --provider regras` → Intenção `16/50 (32%)`, Urgência `31/50 (62%)`, Urgência crítica (`alta`): recall `5/13 (38%)`, `subestimações=8 (graves=3)`. Em lotes sem casos `"alta"`, a CLI reporta `recall 0/0 (indefinido)`.
  * `python -m src.main --avaliar data/chamados_validacao_independente.json --provider ml_local` → Intenção `25/50 (50%)` (+9 acertos em casos `indefinida`, offline e sem custo de API; centroides construídos com `chamados_simulados.json`, inclusive `"indefinida"`, mais `acervo_simulado.json`), Urgência `31/50 (62%)`, Urgência crítica (`alta`): recall `5/13 (38%)`, `subestimações=8 (graves=3)`. `ml_local` atua apenas como *fallback* quando `regras` retorna `"indefinida"` (não corrige erros das regras literais), e `softmax_scores` gera escores relativos normalizados (soma `1.0`), não probabilidades calibradas. Testes sobre os 16 casos de `chamados_simulados.json` constituem exclusivamente **regressão in-sample**. A negação em `triagem` e `vetor_local` usa heurística em janela local de cláusula (até 40 caracteres com modificadores/preposições), sem análise sintática de longa distância.
* **FinOps pré-voo e tarifa desconhecida:** `estimar_custo_usd` usa heurística aproximada (~3,5 caracteres/token), **não garante limite superior** e **não equivale à fatura oficial do provedor**. Chamadas de provedores externos (`PROVIDERS_EXTERNOS`, excluindo `regras`, `ml_local`, cache e fallbacks locais) com modelo fora da tabela incrementam `chamadas_sem_tarifa` e a interface sinaliza `"Tarifa desconhecida"` ou custo `(parcial)` com aviso explícito, sem mascarar custo desconhecido como `$0`.
* **Qualidade estática (`db5a6cc`):** `ruff check app.py src tests` limpo (`All checks passed!`), `compileall` limpo e `mypy src --ignore-missing-imports` limpo em **27 arquivos** (`Success: no issues found in 27 source files`).
* **Governança e segurança:** trava LGPD *fail-closed* (`ner_disponivel`) ativa para `gemini` e `bedrock` (`src/llm.py`) e também no guardrail do redator (`src/redator.py:89`); autenticação local `PBKDF2-HMAC-SHA256` *fail-closed* com PBKDF2 dummy contra enumeração por tempo (`src/auth.py`) e RBAC granular (`src/seguranca.py`); retenção de log no startup (`app.py`); dupla blindagem LGPD na exportação de Curadoria Ativa (`src/drift_curadoria.py`); recusa de placeholder de `AWS_SECRET_ACCESS_KEY` em produção (`src/config.py`); runtime Docker sem root, HEALTHCHECK e contexto enxuto (`Dockerfile`, `.dockerignore`).
* **Trilha de auditoria:** `payload_decisao` mantém `"agente": "analista"` como papel do evento e acrescenta `"usuario": username` em campo separado. Os filtros de domínio que dependem do literal não foram alterados.
* **Documentação consolidada:** `README.md` atualizado com badge de CI, diagrama Mermaid e 4 ADRs em `docs/adr/` (`001` a `004`), além de `docs/escopo.md` (escopo aprovado em 29/11/2026).
* **Etapa 2 concluída:** PR 16 (startup/cache de retenção — merge `e1336f9`), PR 17 (6 cenários de regressão, 7 testes novos — merge `cbb6cfa`), PR 18 (`ner_disponivel` fail-closed em `gerar_resposta_roteada`, sem cache quando o NER falha — merge `dd84a76`) e PR 19 (helper `usuario` repassado à auditoria — merge `2f21fcb`), todos com `verify pass` no CI.
* **Pendência resolvida no PR 19:** `src/painel.py::registrar_decisao` montava `payload_decisao` com `usuario`, mas não repassava o campo a `auditoria.registrar`. Agora `auditoria.registrar` aceita `usuario` keyword-only e o helper repassa o valor, com teste cobrindo o evento JSONL.
* **PR 20 (merge `d72bf30`):** testes adversariais de LGPD sobre o prompt efetivamente enviado a Gemini e Bedrock (`tests/test_lgpd_prompt_adversarial.py`), com sentinelas sintéticas por origem (histórico, hipótese e leitura). Achado corrigido: `_prompt_rascunho` interpolava hipóteses e leitura sem reaplicar a máscara; agora ambas passam por `mascarar_texto_livre` antes da composição.
* **PR 21 (merge `fe2eb84`):** job `docker` no CI valida o build da imagem sem publicar; `verify pass` e `docker pass`.
* **PR 22 (merge `f447077`):** callback `_sincronizar_leitura_livre` preserva a interpretação livre ao avançar sem Enter; chaves PT/EN e AppTest dedicados; `verify pass`.
* **PR 23 (merge `b537fad`):** fundamentos visuais próprios do Human + Desk em `src/tema_dxc.py`, tokens claro/escuro, contraste WCAG AA dos CTAs, guia `docs/fundamentos-visuais.md` e consumo dos tokens em `src/ui_comum.py` e `src/ui_rafael.py`; `verify pass` e `docker pass`.

---

## Etapas concluídas

| Etapa | Escopo entregue | Evidência |
|---|---|---|
| **Base v2 + Refactor** | Núcleo SOLID, máscara LGPD + NER local, 3 agentes, Acervo bilíngue, SQLite + outbox JSONL, login local e CI. | 284 testes verdes, `ruff` e `mypy` bloqueantes no CI. |
| **Etapa 1 — Bedrock + FinOps** | `src/finops.py`, `RespostaLLM`, `chamar_bedrock` (Converse API + lazy import `boto3`), `gerar_resposta_roteada`, `_triagem_bedrock`/`_rascunho_bedrock`, `.env.example`, `pyproject.toml` (`[aws]`) e testes mockados gratuitos. | Commit `a949477` · 306 testes passando. |
| **Etapa 2 — RBAC Granular + UI Bedrock/FinOps** | Permissões granulares em `src/auth.py`, seletor `AWS Bedrock (API)` e acumulador `finops_sessao` em `app.py`, painel FinOps em `src/ui_rafael.py`, paridade PT/EN em `src/textos.py` e novos `AppTest`. | Commit `d21ce48` · 311 testes passando. |
| **Etapa 3 — Detector de Drift (PSI) + Curadoria Ativa** | `src/drift_curadoria.py` (100% stdlib + `src/mascara.py`), indicadores PSI e download JSONL mascarado em `src/ui_rafael.py` protegidos por `calibrar_ia`, paridade PT/EN e testes dedicados. | Commit `87cc158` · 317 testes passando. |
| **Documentação Final** | Consolidação fiel do `README.md` + 4 ADRs em `docs/adr/001..004`. | Revisão auditada contra o código real. |
| **Escopo service desk (PR 4)** | Três empresas fictícias com matrícula no lugar de CPF; Rafael vê nome, empresa e função, Marina não; acervo PT/EN alinhado ao service desk e histórico coerente para C09. | Merge commit `1d67f05` · 349 testes passando; `ruff`, `mypy` e CI verdes. |
| **Etapa 1 — Blindagem final (PRs 5–13)** | Fila de PRs fechada na ordem aprovada: curadoria *fail-closed*, status, console script, RBAC com agente autenticado, timing do login, auditoria com `usuario`, guardrail do redator com `ner_disponivel`, validação de `AWS_SECRET_ACCESS_KEY` e Docker endurecido. | Merge commits `a73f1d45`, `d49afb26`, `088090fa`, `2193de9c`, `a3170b58`, `3497c18d`, `dbad150d`, `18d86a1d`, `284e1df0` · `verify pass` no CI de cada PR · 349 testes e gates locais verdes. |
| **UI, Transparência e Gestão (PRs 24–29)** | Consolidação de status, componentes e estados compartilhados, login e cores de urgência, explicação de procedência/cache, painel do Rafael por perguntas operacionais e validação integrada. | Merge commits até `9463b6b` (`8229475`, `2978832`, `94a1ca7`, `7477116`, `c161545`, `9463b6b`) · 386 testes na `main` antes das adições locais. |
| **Hardening local (commit `a20697e`)** | Blindagem de acentos (`triagem`, `mascara`, `redator`, `percepcao`), negação direta em `triagem`, recall/subestimação crítica em `main.avaliar`, estimador pré-voo aproximado (sem teto garantido nem valor de fatura) e alerta de modelo sem tarifa em `finops`/`llm`/`app`. | **408 passed** e **92%** de cobertura medidos localmente antes da integração vetorial (`ruff` e `mypy` verdes); validação no CI pendente. |
| **Vetor local offline (`8142d4c`..`db5a6cc`)** | `src/vetor_local.py` (TF-IDF + subpalavras + cosseno + `softmax_scores` normalizados nas `LEITURAS` e fallback `ml_local` apenas em intenção `indefinida`), máscara contextual de senha, negação seletiva com modificadores e centroide `indefinida`, recall `0/0 (indefinido)`, contador `chamadas_sem_tarifa` restrito a `PROVIDERS_EXTERNOS`, alerta de tarifa desconhecida na UI e cobertura do orquestrador da CLI em `src/main.py`. | **433 passed** e **92%** (`3782/284`) via `python -m pytest -q --cov=src --cov-report=term` em `2026-12-01`; `ml_local` **25/50 (50%)** vs. `regras` **16/50 (32%)** em intenção e **31/50 (62%)** em urgência no *dev set* `V01–V50`; validação no CI pendente. |

---

## Registros de decisão e pendências

* **`agente` x `usuario`:** não substituir `"agente": "analista"` pelo username. Os filtros em `src/painel.py:125`, `src/calibracao.py:47` e `src/autonomia.py:82` exigem esse literal. O username fica no campo `usuario` do payload; `Evento` aceita campos extras e o campo não entra em `_CAMPOS_LIVRES`, portanto não é corrompido pela máscara.
* **Build Docker:** o daemon local está indisponível (`npipe:////./pipe/dockerDesktopLinuxEngine`), então `docker build --check` não roda neste ambiente. O CI constrói a imagem em job próprio (`docker build`, sem publicar); o job `docker` ficou verde no PR 21 e no PR 23. A imagem só deve ser publicada após autorização explícita.
* **Polimento de dados sinalizado na auditoria:** revisar o encaixe em inglês dos 17 itens de `M01-T01` a `M05-T01` (T01–T04 em M01–M04 e T01 em M05) mais `M05-T03` de `data/acervo_simulado_en.json`; revisar a persona em `C07`/`C13` e a função atribuída a Patrícia Gomes em `C09` de `data/supervisao_simulada.json`.
* **Validação com dados reais:** benchmark Gemini/Bedrock segue bloqueado sem chave real de nuvem; todo o lote `V01–V50` (`chamados_validacao_independente.json`) já foi usado como *dev set* exploratório (diagnósticos e escolha do limiar `0.06` de `ml_local`), portanto um futuro lote cego `V51–V100` revisado por especialista de service desk é necessário como *holdout* real.

---

## Próximos passos sugeridos

1. Revisar os rótulos V37–V50 com especialistas de service desk e executar benchmark em nuvem (Gemini e Bedrock) sobre os 50 casos.
2. Ampliar o conjunto de validação para 100 casos com lote reservado.
3. Antes de dados reais em produção: substituir login local por SSO/OIDC corporativo, auditar retenção e persistir telemetria FinOps em banco compartilhado.
4. Cobertura: a métrica global medida localmente na branch (commit `db5a6cc`) é **92%** (`3782` declarações, `284` não cobertas); `src/main.py` subiu de 86% para 92% com os testes do orquestrador da CLI. Priorizar novos testes em `src/ui_rafael.py` (80%), `src/migracao_lgpd.py` (82%), `src/percepcao.py` (85%), `src/repositorio.py` (86%) e `src/ui_marina.py` (87%) antes de buscar aumentos na métrica global.
5. Evolução futura planejada: `docs/audio-transcricao-futura.md`.
