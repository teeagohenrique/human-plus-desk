# ADR-005: Três Perfis Operacionais, Ordens Técnicas em SQLite, Turnos sem Login e Áudio Simulado

* **Status:** Aceito
* **Data:** 2026-12-03
* **Módulos relacionados:** `src/ui_tecnico.py`, `src/ui_cliente.py`, `src/repositorio.py`, `src/mascara.py`, `src/adaptador_transcricao.py`, `src/adaptador_simulado.py`, `src/auth.py`, `src/seguranca.py`, `src/ui_marina.py`, `src/ui_rafael.py`, `app.py`

## Contexto

Com a evolução do atendimento de service desk para duas modalidades distintas (**Suporte técnico orientado** e **Atendimento técnico presencial**), concentrar triagem, comunicação inicial, execução técnica e interação com o cliente em um único perfil gerava duas fragilidades:

1. **Mistura de responsabilidades e dados:** instruções operacionais internas e passos técnicos corriam risco de vazar para a resposta inicial ao cliente, enquanto a analista de triagem (Marina) não pode identificar o cliente nem conduzir conversa contínua.
2. **Contradição de estado em memória:** manter a fila técnica apenas em `st.session_state` fazia o mesmo chamado constar como concluído em `tickets` (após a resposta da Marina) e desaparecer para o técnico e para a gestão após logout ou reinício da sessão.

## Decisão

1. **Separação em 3 perfis RBAC com barreiras granulares (`src/seguranca.py`, `src/auth.py`, `app.py`):**
   * **Marina (`analista`):** triagem inicial neutra com trava passo a passo (urgência `alta`/`media`/`baixa` e modalidade `suporte_orientado`/`atendimento_presencial`), fila ordenada por prioridade/cor, resposta única acolhedora (OARS) e encaminhamento. Guardas reais em `ver_fila_atendimento`, `decidir_chamado` e `consultar_acervo`.
   * **Lucas (`tecnico`):** acesso exclusivo à tela `src/ui_tecnico.py` (`ver_fila_tecnica` e `consultar_acervo`), sem visão de nome/empresa do cliente e sem acesso à gestão. É o único perfil com acesso ao **Painel do Cliente**.
   * **Rafael (`gerente`/`admin`):** acesso aos 3 painéis (`ver_painel_gestao`, `calibrar_ia`, `reabrir_chamado`, `ver_finops`), acompanhamento gerencial das ordens técnicas direto do SQLite e visão corporativa das 3 empresas fictícias (`src/empresas.py`).
   * **Isolamento de sessão no logout:** `app.py` executa `st.session_state.clear()` ao sair, evitando vazamento de estado entre perfis no mesmo navegador.
2. **Ciclo próprio de execução técnica no SQLite (`src/repositorio.py`, `src/mascara.py`):**
   * Criar a tabela `ordens_tecnicas` (`PK chamado_id`, `FK tickets(id) ON DELETE CASCADE`, CHECKs de `modalidade`/`urgencia`/`status` e índice `idx_ordens_status`) com ciclo independente (`pendente`/`concluida`), preservando `tickets.status = 'concluido'` para o registro da resposta inicial da Marina.
   * Garantir mascaramento LGPD *fail-closed* na escrita de `nota_interna` e `orientacao_tecnica` (`_CAMPOS_LIVRES`), preservando a assinatura institucional padrão do técnico, com evento append-only `conclusao_tecnica` exportado no outbox JSONL (`WHERE acao IN ('decisao', 'conclusao_tecnica')`).
   * Ignorar reenfileiramento silencioso de ordem já concluída (`ON CONFLICT ... WHERE status <> 'concluida'`).
3. **Painel do Cliente com conversa simulada por turnos (`src/ui_cliente.py`):**
   * Vincular `render_painel_cliente` ao `chamado_id` ativo na aba `1. Suporte técnico orientado · Lucas`, isolando chaves de sessão por chamado (`cliente_<prefixo>_<chamado_id>_turnos`), pré-carregando a resposta inicial da Marina e a orientação do Lucas, mascarando comunicados do cliente em modo *fail-closed* e permitindo confirmação de resolução sem gravar no SQLite nem exigir login do cliente.
4. **Entrada simulada por áudio/transcrição com revisão humana (`src/adaptador_transcricao.py`, `src/adaptador_simulado.py`):**
   * Definir contrato abstrato `AdaptadorTranscricao` e validação segura de mídia (`validar_arquivo_audio`: extensão `.wav`/`.mp3`, limite de `5 MB` e verificação de *magic bytes* `RIFF....WAVE`, `ID3` ou frame sync MPEG) sem armazenar binários nem executar mídia.
   * Integrar `AdaptadorSimulado` na ponta do Lucas com **revisão humana obrigatória**, máscara LGPD *fail-closed* após revisão e proibição explícita de análise emocional de voz ou envio de áudio bruto a LLMs (`docs/audio-transcricao-futura.md`).

## Consequências

* **Positivas:** elimina a contradição de estado entre Marina, Lucas e Rafael; garante persistência e auditabilidade de ponta a ponta (`533 passed`, `91,53%` de cobertura global na CI com piso `--cov-fail-under=85`); fecha 100% da matriz RBAC sem permissões decorativas; prepara o contrato de transcrição para futura troca por ASR real sem acoplar o domínio.
* **Trade-offs:** o Painel do Cliente por turnos permanece propositalmente em `st.session_state` (demonstração sem login e sem chat em tempo real); a transcrição de áudio atual é sintética (`AdaptadorSimulado`) até que um provedor real de ASR seja aprovado com seus controles de retenção e privacidade.
