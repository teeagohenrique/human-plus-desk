# Status do Projeto — Human + Desk (v2)

> *Revisão: 29 de novembro de 2026*

---

## Estado atual

* Branch `main` em `1d67f05` (merge do PR 4), com as entregas das Etapas 1, 2 e 3 (`a949477`, `d21ce48`, `87cc158`) e o escopo aprovado de service desk integrado.
* **Suíte de testes:** **349 passed** (`pytest -q`).
* **Qualidade estática:** `ruff check app.py src tests` limpo (`All checks passed!`), `compileall` limpo e `mypy src --ignore-missing-imports` limpo em **26 arquivos** (`Success: no issues found in 26 source files`).
* **Governança e segurança:** trava LGPD *fail-closed* (`ner_disponivel`) ativa para `gemini` e `bedrock` (`src/llm.py`), autenticação local `PBKDF2-HMAC-SHA256` *fail-closed* com RBAC granular (`src/auth.py`, `src/seguranca.py`), retenção de log no startup (`app.py`) e dupla blindagem LGPD na exportação de Curadoria Ativa (`src/drift_curadoria.py`).
* **Documentação consolidada:** `README.md` atualizado com badge de CI, diagrama Mermaid e 4 ADRs em `docs/adr/` (`001` a `004`), além de `docs/escopo.md` (escopo aprovado em 29/11/2026).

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

---

## Próximos passos sugeridos

1. Revisar os rótulos V37–V50 com especialistas de service desk e executar benchmark em nuvem (Gemini e Bedrock) sobre os 50 casos.
2. Ampliar o conjunto de validação para 100 casos com lote reservado.
3. Antes de dados reais em produção: substituir login local por SSO/OIDC corporativo, auditar retenção e persistir telemetria FinOps em banco compartilhado.
4. Cobertura: priorizar novos testes em `src/ui_rafael.py` (78%), `src/ui_marina.py` (84%) e `src/repositorio.py` (86%) antes de buscar aumentos na métrica global.
5. Evolução futura planejada: `docs/audio-transcricao-futura.md`.
