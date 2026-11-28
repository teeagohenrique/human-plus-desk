# ADR-004: RBAC Granular, Detector de Drift (PSI) e Curadoria Ativa

* **Status:** Aceito
* **Data:** 2026-11-28
* **Módulos relacionados:** `src/auth.py`, `src/seguranca.py`, `src/drift_curadoria.py`, `src/ui_rafael.py`, `app.py`

## Contexto

Operações de service desk sofrem mudanças sazonais na natureza dos incidentes (*data/concept drift*) e exigem segregação clara de funções entre atendimento operacional e gestão de qualidade, custos e calibração. Além disso, o sistema não pode conter senhas fixas no código.

## Decisão

1. **Autenticação local *fail-closed* e RBAC granular (`src/auth.py`, `src/seguranca.py`):**
   * Persistir contas na tabela SQLite `usuarios` com hash `PBKDF2-HMAC-SHA256` (`120_000` iterações), `salt` aleatório de 16 bytes e comparação em tempo constante (`hmac.compare_digest`), 100% stdlib.
   * Semear contas iniciais apenas via variável de ambiente `AUTH_SEED_USUARIOS`; sem ela, nenhuma conta é criada e o login permanece fechado.
   * Mapear permissões granulares (`ver_fila_atendimento`, `consultar_acervo`, `decidir_chamado`, `ver_painel_gestao`, `calibrar_ia`, `reabrir_chamado`, `ver_finops`) sobre a matriz canônica de papéis (`analista`, `gerente`, `admin`) em `src/seguranca.py :: verificar_permissao`.
2. **Detector de Drift estatístico sem dependências externas (`src/drift_curadoria.py`):**
   * Calcular o **PSI (*Population Stability Index*)** sobre distribuições de intenções e urgências das decisões vigentes (`< 0.10` estável, `0.10–0.24` moderado, `>= 0.25` crítico), além da taxa de discordância de urgência humano-IA e da taxa de intervenção na resposta.
3. **Curadoria Ativa com exportação JSONL mascarada:**
   * Expor no painel de gestão (`src/ui_rafael.py`), protegido por `calibrar_ia`, o download de decisões auditadas em formato `.jsonl`, excluindo dados simulados por padrão e reaplicando `src.mascara.mascarar` em todos os campos textuais.

## Consequências

* **Positivas:** fecha o ciclo contínuo de governança (operação → auditoria → detecção de drift → curadoria segura) sem dependências novas e com separação efetiva de papéis validada em `tests/test_auth_rbac.py`, `tests/test_drift_curadoria.py` e `tests/test_ui_rafael_tela.py`.
* **Trade-offs:** a autenticação local em SQLite atende demonstrações e homologação controlada; antes de dados reais em produção, deve ser integrada ao provedor corporativo de identidade (SSO/OIDC).
* **Trade-offs do PSI:** `MINIMO_AMOSTRA_DRIFT = 10` é aplicado ao total de decisões vigentes; com exatamente 10 decisões, a janela automática compara 5 contra 5. Os limiares `0,10`/`0,25` e essa amostra mínima são constantes declaradas no projeto, não parâmetros validados por fonte externa. O painel de drift deve ser lido como sinal exploratório até existir volume real auditado, e uma baseline parcial é ignorada silenciosamente quando apenas uma distribuição é informada.
