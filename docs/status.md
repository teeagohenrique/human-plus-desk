# Status do Projeto — Human + Desk (v2)

> *Revisão: 30 de novembro de 2026*

---

## Estado atual

* Branch `main` em `b537fad` (merge do PR 23), com a Etapa 1 de blindagem concluída nos PRs 5–15 e a Etapa 2 concluída nos PRs 16–19; a blindagem do prompt foi fechada no PR 20, e as integrações de CI Docker, leitura livre e fundamentos visuais foram fechadas nos PRs 21–23.
* **Suíte de testes:** **366 passed** (`pytest -q`) na `main`, incluindo os 3 testes adversariais de prompt do PR 20 e os testes adicionados nos PRs 22 e 23.
* **Cobertura medida localmente:** **91%** (`TOTAL 3369` declarações, `292` não cobertas), obtida com `pytest -q --cov=src --cov-report=term` em revisão anterior (`2f21fcb`, 358 testes); não remensurada após os PRs 21–23.
* **Qualidade estática:** `ruff check app.py src tests` limpo (`All checks passed!`), `compileall` limpo e `mypy src --ignore-missing-imports` limpo em **26 arquivos** (`Success: no issues found in 26 source files`).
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

---

## Registros de decisão e pendências

* **`agente` x `usuario`:** não substituir `"agente": "analista"` pelo username. Os filtros em `src/painel.py:125`, `src/calibracao.py:47` e `src/autonomia.py:82` exigem esse literal. O username fica no campo `usuario` do payload; `Evento` aceita campos extras e o campo não entra em `_CAMPOS_LIVRES`, portanto não é corrompido pela máscara.
* **Build Docker:** o daemon local está indisponível (`npipe:////./pipe/dockerDesktopLinuxEngine`), então `docker build --check` não roda neste ambiente. O CI constrói a imagem em job próprio (`docker build`, sem publicar); o job `docker` ficou verde no PR 21 e no PR 23. A imagem só deve ser publicada após autorização explícita.
* **Polimento de dados sinalizado na auditoria:** revisar o encaixe em inglês dos 17 itens de `M01-T01` a `M05-T01` (T01–T04 em M01–M04 e T01 em M05) mais `M05-T03` de `data/acervo_simulado_en.json`; revisar a persona em `C07`/`C13` e a função atribuída a Patrícia Gomes em `C09` de `data/supervisao_simulada.json`.
* **Validação com dados reais:** benchmark Gemini/Bedrock segue bloqueado sem chave real de nuvem; o lote cego V51–V100 depende de revisão por especialista de service desk. V37–V50 já foram usados no diagnóstico e não devem servir como holdout.

---

## Próximos passos sugeridos

1. Revisar os rótulos V37–V50 com especialistas de service desk e executar benchmark em nuvem (Gemini e Bedrock) sobre os 50 casos.
2. Ampliar o conjunto de validação para 100 casos com lote reservado.
3. Antes de dados reais em produção: substituir login local por SSO/OIDC corporativo, auditar retenção e persistir telemetria FinOps em banco compartilhado.
4. Cobertura: a métrica global medida é **91%** (`3369/292`); priorizar novos testes em `src/ui_rafael.py` (78%), `src/ui_marina.py` (84%), `src/migracao_lgpd.py` (82%) e `src/repositorio.py` (86%) antes de buscar aumentos na métrica global.
5. Evolução futura planejada: `docs/audio-transcricao-futura.md`.
