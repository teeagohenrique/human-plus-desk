# ADR-002: Design Human-in-the-Loop e Guardrails OARS

* **Status:** Aceito
* **Data:** 2026-11-28
* **Módulos relacionados:** `src/triagem.py`, `src/percepcao.py`, `src/redator.py`, `src/llm.py`, `src/ui_marina.py`

## Contexto

Modelos generativos podem alucinar prazos, prometer soluções inexistentes, rotular emocionalmente o cliente ou classificar urgências críticas de forma equivocada. Em atendimento operacional, a automação cega gera risco jurídico, quebra de SLA e perda de confiança.

## Decisão

1. **Evidência literal obrigatória (*"sem trecho, sem campo"*):** `validar_triagem_trechos` (`src/llm.py`) exige que todo trecho citado como motivo de intenção ou urgência exista literalmente no chamado mascarado, preservando capitalização e fronteiras de palavra. Em caso de violação, o adaptador solicita correção e, persistindo o erro, degrada para regras locais.
2. **Urgência sem pré-seleção humana:** na interface operacional (`src/ui_marina.py`), a sugestão da IA é exibida como apoio, mas a analista precisa selecionar explicitamente a urgência real para concluir o atendimento, evitando viés de concordância automática.
3. **Rascunho OARS com campos travados entre `[colchetes]`:** o redator (`src/redator.py`) produz rascunhos em linguagem OARS (reflexão, afirmação, resumo e pergunta aberta) validados por `validar_rascunho`, que bloqueia promessas de prazo, rótulos pessoais, números inventados e dados sem máscara, exigindo os marcadores `[PRAZO DE RETORNO: a analista preenche]` e `[SOLUÇÃO PROVISÓRIA, se houver: a analista preenche]`.
4. **Portão de autonomia desligado no MVP:** `src/autonomia.py` (intervalo estatístico Clopper-Pearson) permanece desativado na interface até existir volume real auditado.

## Consequências

* **Positivas:** elimina envios automáticos não supervisionados e constrói uma trilha auditável vinculando cada decisão ao `username` autenticado no SQLite e no outbox JSONL.
* **Trade-offs:** adiciona um passo consciente de revisão humana por chamado, priorizando segurança, empatia e responsabilidade sobre velocidade bruta.
