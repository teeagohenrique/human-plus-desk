# ADR-001: Governança LGPD Fail-Closed e Mascaramento Offline

* **Status:** Aceito
* **Data:** 2026-11-28
* **Módulos relacionados:** `src/mascara.py`, `src/ner_local.py`, `src/llm.py`, `src/drift_curadoria.py`

## Contexto

Chamados de service desk frequentemente contêm dados pessoais identificáveis (CPF, CNPJ, e-mail, telefone e nomes próprios). Enviar texto bruto a APIs de nuvem ou gravá-lo sem máscara em logs/datasets viola princípios da LGPD (minimização e proteção desde a concepção) e expõe clientes e colaboradores.

## Decisão

1. **Mascaramento 100% offline antes de qualquer processamento (`src/mascara.py`):** substituir CPF, CNPJ, e-mail, telefone e nomes próprios por marcadores (`[CPF]`, `[CNPJ]`, `[EMAIL]`, `[TELEFONE]`, `[NOME]`) usando padrões determinísticos, heurísticas de prefixo e NER local em português (`Presidio` + `spaCy` `pt_core_news_sm` em `src/ner_local.py`).
2. **Trava *Fail-Closed* para provedores em nuvem (`src/llm.py`):** tanto `triagem_com_origem` quanto `rascunho_com_origem` verificam o sinal `ner_disponivel`. Se o NER local não estiver disponível e um provedor externo (`gemini` ou `bedrock`) for solicitado, o texto **não sai da máquina** — o fluxo cai automaticamente para o motor determinístico de regras locais e contabiliza o motivo `mascara_incompleta`.
3. **Validação exclusiva sobre texto mascarado:** `validar_trechos` e `validar_rascunho` confrontam saídas de IA exclusivamente contra o texto já mascarado, barrando qualquer tentativa de reconstrução ou vazamento de dado pessoal.
4. **Dupla blindagem na exportação de Curadoria Ativa (`src/drift_curadoria.py`):** `exportar_dataset_curadoria` reaplica `mascarar(...)` em todos os campos textuais antes de serializar o arquivo JSONL.

## Consequências

* **Positivas:** garantia verificável em testes automatizados (`tests/test_mascara.py`, `tests/test_ner_local.py`, `tests/test_llm.py`, `tests/test_bedrock_provider.py`, `tests/test_drift_curadoria.py`) de que PII não é enviado à nuvem nem exportado em datasets.
* **Trade-offs:** exige o download prévio do modelo local `pt_core_news_sm` (`python -m spacy download pt_core_news_sm`) para habilitar o envio a provedores em nuvem; o mascaramento automático reduz risco mas não substitui controles corporativos de armazenamento e acesso antes de operar com dados reais.
