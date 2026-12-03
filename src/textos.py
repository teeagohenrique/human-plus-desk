"""Textos da interface Human + Desk (PT/EN).

Fonte única dos rótulos exibidos na tela. Nomes internos do projeto
(`percepcao.py`, `triagem.py`, `redator.py`) permanecem técnicos; aqui vive o
vocabulário de negócio mostrado ao usuário. Sem dependência de Streamlit.
"""
from typing import Any

I18N: dict[str, dict[str, Any]] = {
    "PT": {
        # Navegação e identidade
        "lang_code": "PT",
        "nav_label": "Navegação",
        "nav_marina": "Central de Atendimento",
        "nav_rafael": "Gestão e Qualidade",
        "appearance": "Aparência",
        "dark": "Escuro",
        "light": "Claro",
        "login_language": "Idioma",
        "login_theme": "Tema",
        "login_title": "Central de atendimento inteligente",
        "login_description": "Acesse sua área de trabalho. A decisão final continua humana.",
        "login_access": "Acesso restrito",
        "login_user": "Usuário",
        "login_password": "Senha",
        "login_enter": "Entrar",
        "login_validating": "Validando credenciais...",
        "login_invalid": "Credenciais inválidas ou usuário inativo.",
        "login_technical": "Não foi possível validar as credenciais.",
        "logout": "Sair",
        "session_ended": "Sessão encerrada. Faça login novamente.",
        "adapter": "Motor de IA",
        "rules_opt": "Motor de regras (offline)",
        "gemini_opt": "Gemini (API)",
        "gpt_opt": "GPT / OpenAI (API)",
        "bedrock_opt": "AWS Bedrock (API)",
        "adapter_help": (
            "O motor de regras é determinístico e funciona offline. Gemini, GPT (OpenAI) e AWS Bedrock "
            "enviam apenas o texto já mascarado pela LGPD e caem para regras em caso de indisponibilidade."
        ),
        "gemini_first_load_warn": (
            "A primeira carga com Gemini processa 16 chamados (32 chamadas à API com intervalo da "
            "cota gratuita) e leva cerca de 2 a 3 minutos. Depois fica em cache."
        ),
        "gemini_missing_key": "Sem GEMINI_API_KEY no .env: o painel usará o motor de regras.",
        "gemini_missing_model": "Defina GEMINI_MODEL no .env para escolher o modelo.",
        "gemini_env_caption": "Modelo lido do .env; para trocar, edite o arquivo e recarregue.",
        "gemini_progress_init": "Montando a fila com Gemini: 0/{total}… (primeira carga leva cerca de 2 a 3 min)",
        "gemini_progress_step": "Montando a fila com Gemini: {passo}/{total} ({etapa})",
        "gpt_missing_key": "Sem OPENAI_API_KEY no .env: o painel usará o motor de regras.",
        "gpt_env_caption": "Modelo ({modelo}) lido de OPENAI_MODEL no .env ou padrão gpt-4o-mini.",
        "gpt_progress_init": "Montando a fila com GPT (OpenAI): 0/{total}…",
        "gpt_progress_step": "Montando a fila com GPT (OpenAI): {passo}/{total} ({etapa})",
        "bedrock_env_caption": "Modelo ({modelo}) e região ({regiao}) lidos do .env ou padrão Nova Micro.",
        "bedrock_progress_init": "Montando a fila com AWS Bedrock: 0/{total}…",
        "bedrock_progress_step": "Montando a fila com AWS Bedrock: {passo}/{total} ({etapa})",
        "eyebrow_marina": "Human+ · Console de Atendimento",
        "eyebrow_rafael": "Human+ · Observabilidade e Calibração",
        "title_marina": "Central de Atendimento",
        "title_rafael": "Gestão e Qualidade",
        "sub_rafael": "Acompanhamento de qualidade, calibração passiva e transparência das decisões humanas.",
        "footer": "Human + Desk v2 · Enterprise Adaptive · humano no controle",
        # Indicadores e fila
        "kpi_pending": "Em Fila",
        "kpi_of_queue": "de {n} na fila",
        "kpi_high": "Prioridade Crítica",
        "kpi_priority": "prioridade imediata",
        "kpi_done": "Finalizados",
        "kpi_registered": "{n} registrados",
        "queue": "Fila de Atendimento",
        "all": "Todas",
        "empty_filter": "Sem chamados nesse filtro.",
        "queue_done": "Fila zerada! Todas as decisões foram registradas na auditoria.",
        "btn_open_queue": "Abrir fila",
        "btn_hide_queue": "Ocultar fila",
        "btn_open_critical": "Abrir críticos",
        "btn_hide_critical": "Ocultar críticos",
        "btn_open_resolved": "Ver finalizados",
        "btn_hide_resolved": "Ocultar finalizados",
        "welcome_md": (
            "#### Selecione um bloco acima para começar\n"
            "- **Em Fila:** abre toda a fila de atendimento.\n"
            "- **Prioridade Crítica:** isola apenas os chamados de atenção imediata.\n"
            "- **Finalizados:** mostra os chamados já respondidos, **como a mensagem chegou ao cliente**, "
            "com **data e hora**."
        ),
        # Vocabulários
        "niveis": {"alta": "Alta", "media": "Média", "baixa": "Baixa"},
        "decisoes": {
            "aprovou": "Usou a sugestão",
            "editou": "Adaptou a sugestão",
            "rejeitou": "Resposta própria",
        },
        "intencoes": {
            "falha_sistema": "Falha no sistema", "acesso": "Acesso", "reclamacao": "Reclamação",
            "solicitacao": "Solicitação", "duvida": "Dúvida", "indefinida": "Indefinida",
            "rede_conectividade": "Rede e conectividade",
            "email_comunicacao": "E-mail e comunicação",
            "hardware_perifericos": "Hardware e periféricos",
            "dados_integracao": "Dados e integração",
        },
        "sinais": {
            "prazo": "Prazo", "recorrencia": "Recorrência", "processo_critico": "Processo crítico",
            "muitos_afetados": "Muitos afetados", "bloqueio": "Bloqueio",
            "risco_saida": "Risco de cancelamento", "palavra_chave": "Termo-chave",
        },
        "origens": {
            "gemini": "Gemini (API)",
            "gpt": "GPT / OpenAI (API)",
            "bedrock": "AWS Bedrock (API)",
            "regras": "Motor de regras (offline)",
            "ml_local": "Vetor cosseno (offline)",
            "fallback": "Contingência por regras",
            "cache_semantico": "Cache semântico",
        },
        "origem_desconhecida": "Origem não identificada",
        "ia_fallback_notice": (
            "Sugestão por contingência local; revise o texto antes de registrar. "
            "A decisão continua humana."
        ),
        "ia_ner_notice": (
            "Identificação de nomes inconclusiva; o texto permaneceu mascarado por regras locais. "
            "Revise a sugestão antes de registrar."
        ),
        "ia_cache_notice": "Sugestão reutilizada do cache desta sessão; revise antes de registrar.",
        "leituras": {
            "pressa_prazo": "Pressão de prazo",
            "cansaco_repeticao": "Cansaço com a repetição do problema",
            "perda_de_confianca": "Perda de confiança no serviço",
            "inseguranca_solucao": "Insegurança sobre a solução",
            "duvida_de_uso": "Dúvida de uso, não falha",
        },
        "hipoteses": {
            "necessidade_nao_dita": "Pode ser que, além da correção, ajude uma solução provisória para cumprir o prazo mencionado.",
            "padrao": "Pode não ser um caso isolado: há {n} chamados parecidos nos últimos {dias} dias.",
            "risco_recorrencia": "Parece que a repetição pode estar pesando na relação com o serviço; uma resposta padrão talvez não baste.",
        },
        "perguntas_hipotese": {
            "necessidade_nao_dita": "Existe um caminho provisório que ajudaria a cumprir esse prazo antes da correção definitiva?",
            "padrao": "Esses chamados podem ter a mesma causa? Vale investigar a raiz em vez de tratar cada um?",
            "risco_recorrencia": "Faz sentido tratar este caso com prioridade maior e avisar que o histórico foi considerado?",
        },
        "acoes": {
            "urgencia_alterada": "Urgência alterada",
            "decisao": "Decisão registrada",
            "reabriu": "Chamado reaberto",
        },
        "history_prefix": "Histórico",
        "filter_label": "Filtrar",
        "steps_label": "Etapas",
        "triage": "Triagem",
        "draft": "Sugestão",
        "confidence": "Confiança",
        # Etapas do atendimento
        "chip_1_done": "1 · Análise realizada",
        "chip_1_alert": "1 · Análise · alerta de prioridade",
        "chip_1_pend": "1 · Revisar análise",
        "chip_2_done": "2 · Urgência definida",
        "chip_2_pend": "2 · Definir urgência",
        "chip_3_done": "3 · Resposta pronta",
        "chip_3_pend": "3 · Escrever resposta",
        "layer_1": "1 · Análise",
        "layer_2": "2 · Decisão",
        "layer_3": "3 · Resposta",
        "lgpd_badge": "LGPD · Dados pessoais mascarados",
        "evidences": "Trechos-chave do chamado",
        "no_evidences": "Sem sinais literais encontrados.",
        "perception": "Análise Contextual",
        "hyp_one": "hipótese de apoio",
        "hyp_many": "hipóteses de apoio",
        "no_guesses": "Sem evidência, sem hipótese.",
        "confirm_q": "Confirmar:",
        "acervo_label": "Acervo",
        "acervo_words": "palavras relacionadas",
        "acervo_solution": "solução provisória descrita",
        "acervo_open_btn": "📖 Consultar solução no Acervo: {titulo} →",
        "acervo_tab_title": "Acervo de Soluções · Registro de Supervisão",
        "acervo_fictional_notice": "Conteúdo e tempos fictícios. Confirme a orientação com a pessoa responsável antes de aplicar.",
        "acervo_material_lbl": "Material de referência",
        "acervo_problem_lbl": "Problema recorrente identificado",
        "acervo_workaround_lbl": "Solução provisória recomendada (vai para a sugestão OARS)",
        "acervo_steps_lbl": "Procedimento e passos de verificação",
        "acervo_sim_title": "Simulador de tempo de retorno (apoio à decisão da analista)",
        "acervo_sim_scenario": "Cenário de atendimento",
        "acervo_sim_range": "Faixa de referência (min. úteis)",
        "acervo_sim_choose": "Simular previsão para o cenário:",
        "acervo_sim_result": "Janela estimada para retorno: **{de}** até **{ate}** ({min} a {max} min)",
        "acervo_sim_caveat": "Minutos úteis, seg–sex, 09h–18h (São Paulo); feriados não considerados. Cenários fictícios, sem valor de SLA.",
        "acervo_sim_btn_simular": "Simular melhor resposta com os passos marcados",
        "acervo_sim_btn_prazo": "Preencher prazo com a janela de retorno",
        "acervo_back_btn": "← Voltar à página anterior",
        "acervo_apply_btn": "Levar solução para Sugestão OARS e ir para Resposta →",
        "acervo_applied_badge": "Solução provisória do Acervo aplicada na sugestão OARS",
        "acervo_open_btn_sup": "Consultar solução do Acervo",
        "acervo_steps_verif_lbl": "Verificar os passos do Acervo",
        "rafael_msg_title": "Mensagem enviada ao cliente (visão da supervisão com @ resolvido)",
        "rafael_ident_title": "Solicitante (visão da supervisão)",
        "raise_warn": "Sugestão: avaliar subir prioridade.",
        "go_2": "Avançar para Etapa 2 · Decisão →",
        "back_1": "← Voltar à Análise",
        "go_3": "Avançar para Etapa 3 · Resposta →",
        # Etapa 2: interpretação e urgência
        "reading_lbl": "Interpretação do caso (orienta a sugestão de resposta)",
        "reading_custom": "✎ Escrever minha interpretação",
        "free_reading": "Sua interpretação do caso",
        "free_reading_saved": "✓ Interpretação própria registrada nesta sessão — será salva na auditoria ao concluir a Etapa 3.",
        "reading_evidence_title": "Trechos-chave que sustentam esta interpretação",
        "reading_no_evidence": "Esta interpretação não tem trecho literal associado no chamado. Use com critério.",
        "urg_lbl": "Urgência real — a IA sugeriu {sug} (escolha explicitamente):",
        "urg_hint": "Escolha a urgência acima para concluir esta etapa.",
        # Etapa 3: três caixas
        "box_suggestion": "Sugestão de resposta (OARS)",
        "box_suggestion_hint": "Referência editável. Use o botão para levar o texto à sua resposta.",
        "btn_use_suggestion": "Usar na minha resposta",
        "box_supervision": "Registro de supervisão",
        "box_supervision_hint": "Somente leitura. Para alterar, volte à Etapa 2.",
        "sup_analysis": "Análise Contextual apresentada",
        "sup_no_hyp": "Nenhuma hipótese de apoio neste chamado.",
        "sup_reading": "Interpretação adotada",
        "sup_reading_none": "Nenhuma interpretação escolhida.",
        "sup_urgency": "Urgência: a IA sugeriu **{ia}** · definida pela analista **{humano}**",
        "sup_urgency_pending": "Urgência: a IA sugeriu **{ia}** · ainda não definida",
        "sup_urg_set": "IA: {ia} · Analista: {humano}",
        "sup_urg_pending": "IA: {ia} · A definir",
        "box_reply": "Resposta ao cliente",
        "box_reply_hint": "Esta é a resposta que o cliente receberá. O corretor ortográfico é o do seu navegador.",
        "reply_placeholder": "Escreva ou complemente aqui a resposta ao cliente...",
        "btn_register": "Registrar resposta",
        "need_urg": "defina a **urgência** na Etapa 2 · Decisão",
        "need_reply": "escreva a **resposta ao cliente**",
        "need_brack": "preencha ou remova: ",
        "pending_banner": "Pendente para liberar: ",
        "ready_banner": "Tudo validado — pronto para registrar (nenhum envio automático).",
        "toast_registered": "Chamado {id} registrado na auditoria.",
        "audit_sync_pending": "Decisão salva; a cópia da auditoria será sincronizada automaticamente.",
        # Finalizados
        "fin_empty": (
            "Nenhum chamado finalizado ainda. Quando você registrar uma resposta, ele aparecerá aqui "
            "com a mensagem enviada, data e hora."
        ),
        "fin_meta": "Registrado em: **{quando}** · Analista: **{analista}** · Urgência: **{urgencia}** · Decisão: **{decisao}**",
        "fin_delivered": "Como a mensagem chegou ao cliente",
        "fin_logged": "Data e hora do registro",
        "fin_no_reply": "Resposta registrada sem texto (registro anterior à gravação do texto final).",
        "fin_customer_msg": "Mensagem recebida do cliente",
        "fin_suggestion_ia": "Sugestão da IA (para comparação)",
        "fin_summary_expander": "Resumo do atendimento (opcional)",
        "fin_summary_empty": "Nenhum resumo estruturado registrado para este chamado.",
        # Rafael
        "kpi_total": "Decisões",
        "kpi_adapted": "Adaptadas",
        "kpi_own": "Próprias",
        "kpi_recurrent": "Recorrentes",
        "chart_decisions": "Como a analista respondeu",
        "chart_by_urgency": "Decisão por urgência",
        "chart_per_day": "Atendimentos por dia",
        "chart_readings": "Interpretações adotadas",
        "sim_toggle": "Usar dados SIMULADOS (demonstração)",
        "sim_btn": "Gerar / atualizar simulados",
        "sim_warn": "Dados INVENTADOS apenas para demonstração visual. Não representam resultados reais.",
        "no_decisions": "Ainda não há decisões registradas. Finalize alguns chamados na Central de Atendimento ou ative os dados simulados.",
        # Organização por perguntas operacionais (apresentação, sem novos cálculos)
        "rafael_q_decisions": "1. Como as decisões humanas se distribuíram?",
        "rafael_decisions_ctx": (
            "Decisões, Adaptadas e Próprias usam decisões vigentes por chamado, após a última reabertura "
            "(contagem e porcentagem do total). Recorrentes conta o sinal de recorrência vindo da triagem "
            "sobre essas mesmas decisões, sem janela temporal própria."
        ),
        "rafael_sample_sim": (
            "Amostra: {n} decisões vigentes simuladas (dados inventados para demonstração)."
        ),
        "rafael_sample_real": (
            "Amostra: {n} decisões vigentes registradas localmente (demonstração/homologação controlada)."
        ),
        "rafael_overview_ctx": (
            "Distribuição, urgência e interpretações sobre as decisões vigentes. "
            "'Atendimentos por dia' conta a data dos eventos em todos os dias presentes no log, sem janela fixa."
        ),
        "rafael_q_readings": "2. A lista de interpretações ainda serve?",
        "rafael_readings_ctx": (
            "Limiares iniciais declarados no projeto, a ajustar com a equipe; não vêm de pesquisa. "
            "A amostra pode ser insuficiente para propor mudanças."
        ),
        "rafael_q_urgency": "3. A urgência sugerida acompanhou a decidida?",
        "rafael_urgency_ctx": (
            "Compara só decisões com urgência confirmada e não automática; "
            "a analista escolhe sem pré-seleção. Amostra: {n} respostas. Unidade: porcentagem e contagem."
        ),
        "rafael_q_audit": "4. O que ficou registrado e pode ser auditado?",
        "rafael_audit_ctx": (
            "Estado atual do SQLite: chamados concluídos, mensagem enviada e últimos eventos. "
            "A identificação do solicitante vem de cadastro fictício."
        ),
        "rafael_q_finops": "5. Quanto a sessão consumiu e qual o custo estimado?",
        "rafael_finops_ctx": (
            "Contadores acumulados nesta sessão do Streamlit; custo estimado com tarifas de referência "
            "declaradas no projeto, sem fonte externa nos materiais."
        ),
        "rafael_q_drift": "6. Há sinal de mudança e dados para curadoria?",
        "rafael_drift_ctx": (
            "PSI compara a primeira metade com a segunda metade das decisões vigentes; "
            "limites e amostra mínima são constantes declaradas, não parâmetros validados por fonte externa."
        ),
        "tab_overview": "Visão geral",
        "tab_readings": "Calibração das interpretações",
        "tab_urgency": "Calibração da urgência",
        "db_title": "Auditoria e rastreabilidade",
        "db_caption": "Estado salvo em human_desk.db: sobrevive a F5 e ao reinício do Streamlit.",
        "db_reopen_select": "Chamado finalizado",
        "db_reopen_btn": "Reabrir chamado (registra Rafael)",
        "db_reopen_done": "Chamado reaberto e registrado no banco.",
        "db_empty": "Nenhum chamado finalizado no banco.",
        "db_events": "Últimos eventos registrados",
        "col_decision": "Decisão",
        "col_tickets": "Chamados",
        "col_urgency": "Urgência",
        "col_day": "Dia",
        "col_handled": "Atendimentos",
        "col_reading": "Interpretação",
        "col_times": "Vezes",
        "col_share": "Uso",
        "col_responses": "Respostas",
        "col_agreed": "Concordou",
        "col_rate": "Taxa",
        "readings_custom_count": "{n} vez(es) a analista escreveu a própria interpretação.",
        "readings_none_yet": "Nenhuma interpretação registrada ainda.",
        "overview_caution": "Poucas decisões = poucos dados: leia estes gráficos como indícios, não como conclusões.",
        "cal_progress": "{respostas} de {minimo} respostas necessárias para propor mudanças na lista",
        "cal_share_axis": "Participação nas respostas",
        "cal_caption": (
            "Interpretação própria escrita pela analista: {livre} (acima de {lim_livre} a lista não é reduzida). "
            "Uma interpretação só é proposta para sair se ficar abaixo de {lim_rara}."
        ),
        "cal_exp_insufficient": "Informação insuficiente: {respostas} de {minimo} respostas. Faltam {faltam}.",
        "cal_exp_high_custom": (
            "A analista escreveu a própria leitura em {share} dos casos (limite {lim_livre}). "
            "A lista pode não cobrir a realidade: não reduzir."
        ),
        "cal_exp_min_active": "A lista já está no mínimo ({min_ativas} leituras).",
        "cal_exp_candidate": "Há uma leitura candidata a sair. Precisa da aprovação do gestor.",
        "cal_exp_none": "Nenhuma leitura abaixo do limite de uso. Nada a propor.",
        "cal_prop_reason": "Escolhida em {uso} de {respostas} respostas (limite {lim_rara}).",
        "cal_proposal_line": "**Proposta:** retirar “{leitura}”. {motivo}",
        "cal_approve_sim": "Aprovar (indisponível com dados simulados)",
        "cal_approve_btn": "Aprovar a retirada (gestor)",
        "cal_active_today": "Interpretações ativas hoje: ",
        "urg_cal_empty": "Ainda não há urgências confirmadas pela analista.",
        "urg_cal_agree": "Concordância IA × analista",
        "urg_cal_higher": "Analista achou MAIS urgente",
        "urg_cal_higher_help": "Erro mais crítico: a IA subestimou.",
        "urg_cal_lower": "Analista achou MENOS urgente",
        "urg_cal_insufficient": "Informação insuficiente para concluir: {n} de {minimo} respostas.",
        "urg_cal_by_conf": "Concordância por confiança da IA",
        "urg_cal_axis": "Concordância",
        "urg_cal_matrix_title": "Matriz (IA sugeriu × Analista decidiu)",
        "urg_cal_matrix_index": "IA sugeriu",
        "urg_cal_caption": (
            "A analista escolhe a urgência explicitamente (sem pré-seleção) para evitar concordância automática."
        ),
        "finops_title": "FinOps — Consumo de tokens e custo estimado",
        "finops_caption": (
            "Acumulado nesta sessão (regras offline e cache semântico não geram custo de API). "
            "Valores de referência em dólares por 1 milhão de tokens."
        ),
        "finops_origem_notice": (
            "Contagens agregadas da sessão; a origem efetiva de cada sugestão aparece na fila."
        ),
        "finops_kpi_tokens": "Tokens consumidos",
        "finops_kpi_cost": "Custo estimado (USD)",
        "finops_cost_unknown": "Tarifa desconhecida",
        "finops_cost_partial": "{custo} (parcial)",
        "finops_unpriced_warn": (
            "{n} chamada(s) usaram modelo sem tarifa cadastrada na tabela de referência; "
            "o custo real não é US$ 0 e deve ser conferido na fatura do provedor."
        ),
        "finops_kpi_savings": "Economia (cache / offline)",
        "finops_kpi_calls": "Chamadas registradas",
        "finops_tokens_detail": "Entrada: {entrada} · Saída: {saida}",
        "finops_savings_detail": "{hits} via cache · {fallbacks} fallback(s)",
        "finops_rates_title": "Tabela de referência (USD por 1M de tokens)",
        "finops_col_model": "Modelo",
        "finops_col_in": "Entrada (USD / 1M)",
        "finops_col_out": "Saída (USD / 1M)",
        "drift_title": "Detector de Drift (PSI) e Curadoria Ativa",
        "drift_caption": (
            "Monitora a estabilidade das intenções e urgências (PSI) e a taxa de intervenção humana. "
            "A exportação JSONL reaplica a máscara LGPD em todos os textos."
        ),
        "drift_kpi_psi_intent": "PSI · Intenção",
        "drift_kpi_psi_urgency": "PSI · Urgência",
        "drift_kpi_disagree": "Discordância urgência",
        "drift_kpi_intervention": "Intervenção na resposta",
        "drift_status_estavel": "Estável (< 0.10)",
        "drift_status_moderado": "Moderado (0.10–0.24)",
        "drift_status_critico": "Crítico (>= 0.25)",
        "drift_insufficient": (
            "Informação insuficiente para calcular PSI entre janelas: {total} de {minimo} decisões."
        ),
        "drift_export_btn": "Baixar dataset de curadoria (JSONL mascarado · {n} registros)",
        "drift_export_empty": "Ainda não há decisões auditadas elegíveis para exportação.",
        "autonomy_title": "Visão futura (desligado no MVP): Portão de Autonomia",
        "autonomy_info": (
            "No MVP (v2), todas as decisões permanecem 100% humanas. O módulo `src/autonomia.py` "
            "(portão estatístico Clopper-Pearson) permanece guardado no repositório para fases futuras, "
            "quando houver volume real de chamados e modelos treinados."
        ),
        # Painel do Cliente (simulação sem login próprio)
        "client_panel_title": "Painel do Cliente (Simulação sem login)",
        "client_panel_subtitle": (
            "Teste na prática como o cliente envia um comunicado sem login próprio. "
            "A resposta automática não inclui dados pessoais, e-mail ou telefone."
        ),
        "client_panel_input_label": "Comunicado simulado do cliente",
        "client_panel_input_placeholder": (
            "Ex.: O sistema de faturamento travou hoje cedo. Preciso de apoio para concluir o fechamento."
        ),
        "client_panel_after_hours_toggle": "Simular envio fora do horário comercial",
        "client_panel_send_btn": "Simular envio do cliente",
        "client_panel_empty_warn": "Digite um comunicado antes de simular o envio.",
        "client_panel_auto_reply_title": "Mensagem automática exibida ao cliente",
        "client_panel_auto_reply_body": (
            "Recebemos o seu comunicado com segurança. Para sua privacidade, esta confirmação "
            "não exibe identificação pessoal, e-mail ou telefone. Nossa equipe de atendimento "
            "humano analisará o relato e retornará pelo canal oficial."
        ),
        "client_panel_after_hours_notice": (
            "Aviso de horário comercial: atendimentos ocorrem de segunda a sexta, das 08h às 18h "
            "(horário de Brasília). Seu comunicado foi enfileirado para o próximo expediente."
        ),
        "client_panel_pii_redirect": (
            "Dados pessoais detectados ({tipos}): por governança LGPD, este comunicado será "
            "redirecionado ao setor responsável em canal protegido, sem exposição na fila comum."
        ),
        "client_panel_preview_label": "Texto protegido pela máscara LGPD:",
        # Modalidades (Etapa 1), Trava Etapa 2 e Resposta Progressiva (Etapa 3)
        "modalidade_section_title": "Etapa 1 · Auditoria inicial por modalidade",
        "modalidade_section_hint": (
            "Selecione uma das duas modalidades de atendimento para auditar os relatos 1 por 1, "
            "confirmar a urgência real e validar se a classificação da IA está correta."
        ),
        "modalidade_orientado": "1. Suporte técnico orientado",
        "modalidade_presencial": "2. Atendimento técnico presencial",
        "modalidade_orientado_desc": "Atendimento remoto, orientação de uso, acessos e sistemas.",
        "modalidade_presencial_desc": "Equipamentos físicos, impressoras, estações e rede local.",
        "modalidade_open_btn": "Auditar esta modalidade",
        "modalidade_count_label": "{n} chamados nesta caixa",
        "modalidade_audit_progress": "Auditoria {atual} de {total}",
        "modalidade_lbl": "Modalidade real — a IA sugeriu {sug} (confirme ou ajuste)",
        "modalidade_save_next": "Confirmar e próximo →",
        "modalidade_need_urg": "Escolha explicitamente a urgência real (Alta, Média ou Baixa) para avançar.",
        "modalidade_done": "Auditoria concluída para esta modalidade. Todos os chamados foram revisados.",
        "modalidade_back_boxes": "← Voltar às modalidades",
        "interp_required_warn": "Selecione uma interpretação do caso (ou escreva a sua) para avançar à Etapa 3.",
        "ctx_analysis_title": "Análise Contextual",
        "ctx_analysis_unlock_hint": "Decida primeiro sobre a sugestão OARS acima (incorporar ou dispensar) para liberar a Análise Contextual.",
        "btn_incorporate_suggestion": "Incorporar na resposta",
        "btn_dismiss_suggestion": "Dispensar sugestão",
        "btn_incorporate_step": "Incorporar na resposta",
        "btn_dismiss_step": "Dispensar",
        "suggestion_dismissed_info": "Sugestão inicial dispensada. Você pode compor a resposta abaixo ou usar a Análise Contextual.",
        "acervo_inline_title": "Acervo de Soluções · Aplicação etapa por etapa",
        "acervo_step_solution": "1. Solução provisória sugerida",
        "acervo_step_steps": "2. Passos orientativos",
        "acervo_step_schedule": "3. Previsão de horário",
        "acervo_step_dismissed": "Etapa dispensada para este chamado.",
        "cascade_progress": "Etapa {atual} de {total} · {titulo}",
        "cascade_done_notice": "Etapas de apoio concluídas. Revise a resposta organizada abaixo e registre o atendimento.",
        "cascade_back_btn": "‹ Voltar etapa anterior",
        "cascade_skip_ctx_btn": "Avançar sem Acervo →",
        "cascade_step_oars": "Sugestão inicial (OARS)",
        "cascade_step_ctx": "Análise Contextual",
        "cascade_step_sol": "Solução provisória",
        "cascade_step_passos": "Passos práticos",
        "cascade_step_horario": "Previsão de horário",
        "adapter_readonly_caption": "Motor de IA ativo: **{motor}** (definido pela gestão).",
        "triage_inbox_title": "Etapa 1 · Caixa única de triagem",
        "triage_inbox_desc": (
            "Todos os novos chamados entram juntos em ordem neutra, sem priorização automática pela IA. "
            "Valide urgência e modalidade antes do agrupamento."
        ),
        "triage_inbox_btn": "Iniciar triagem (1 por 1)",
        "triage_inbox_pending": "{n} chamados aguardando triagem humana",
        "triage_done_banner": "Triagem inicial concluída — chamados agrupados pela modalidade e urgência que você validou.",
        "decisao_customer_ref": "Relato mascarado do cliente (referência)",
        "decisao_confirmed_badge": "Confirmado na Etapa 1 · Urgência: **{urg}** · Modalidade: **{mod}**",
        "signature_preview": "Assinatura aplicada automaticamente ao registrar: Atenciosamente, {agente} — Analista de Suporte | Human + Desk",
        "oars_presencial_hint": "Atendimento presencial: acolhimento objetivo, sem perguntas de diagnóstico remoto nem passos orientativos.",
        "internal_note_lbl": "Interno — Nota de encaminhamento para a Equipe Técnica (não enviada ao cliente)",
        "internal_note_placeholder": "Ex.: setor afetado, contexto adicional ou observação para o técnico responsável.",
        "tech_panel_title": "Painel da Equipe Técnica (simulação sem login)",
        "tech_panel_subtitle": "Recebe os chamados encaminhados pela Marina ordenados por prioridade validada e janela prevista. Dados internos nunca são exibidos ao cliente.",
        "tech_panel_empty": "Nenhum chamado encaminhado pela Marina ainda. Conclua uma triagem na Central de Atendimento para vê-lo chegar aqui.",
        "tech_tab_empty": "Nenhum chamado encaminhado para esta modalidade ainda.",
        "tech_tab_orientado": "1. Suporte técnico orientado · Lucas",
        "tech_tab_presencial": "2. Atendimento técnico presencial",
        "tech_steps_title": "Passos orientativos sugeridos (Acervo — marque os que fazem sentido)",
        "tech_build_guidance_btn": "Montar orientação técnica com passos marcados",
        "tech_send_client_btn": "Enviar orientação ao cliente (simulação)",
        "tech_send_client_done": "Orientação enviada para a conversa simulada de {id}.",
        "tech_send_audio_btn": "Enviar áudio ao cliente (simulação)",
        "tech_send_audio_done": "Áudio simulado gerado e enviado para a conversa de {id}.",
        "client_panel_audio_caption": "Áudio enviado pelo Suporte Técnico (simulação)",
        "tech_open_chat_btn": "Abrir conversa com o cliente ({id})",
        "tech_audio_upload_label": "Anexar áudio de suporte (simulação · revisão humana obrigatória)",
        "tech_audio_transcricao_title": "Transcrição simulada para revisão humana",
        "tech_audio_revisar_label": "Revise e edite a transcrição antes de enviar ao cliente",
        "tech_audio_aprovar_btn": "Aprovar transcrição e enviar ao cliente",
        "tech_audio_enviado": "Áudio transcrito, revisado, mascarado e enviado à conversa de {id}.",
        "tech_audio_invalido": "Arquivo de áudio inválido (aceita apenas .wav ou .mp3 válidos até 5 MB).",
        "tech_audio_vazio_warn": "A transcrição retornou vazia; digite manualmente o texto revisado antes de enviar.",
        "tech_audio_ner_indisponivel": "NER indisponível: modo fail-closed ativado (texto omitido por segurança LGPD).",
        "tech_layer_internal_title": "Etapa A — Execução técnica (interna · apenas equipe)",
        "tech_layer_external_title": "Etapa B — Orientação ao cliente (comunicação externa)",
        "tech_observacao_passo": "Observação interna",
        "tech_observacao_placeholder": "O que foi testado ou verificado neste passo (interno)",
        "tech_linha_aberta": "Linha Aberta com o Cliente",
        "tech_linha_aberta_msg": "{n} nova(s) mensagem(ns) recebida(s) do cliente",
        "tech_linha_aberta_marcar_lida": "Marcar como lida",
        "tech_queue_progress": "Atendimento ativo {atual} de {total} na fila orientada (ordem de urgência validada por Marina)",
        "tech_next_ticket_btn": "Próximo chamado da fila",
        "tech_all_done_orientado": "Todos os chamados de suporte orientado foram concluídos.",
        "tech_done_expander": "Concluídos nesta modalidade ({n})",
        "client_panel_conversa_title": "Conversa simulada por turnos · Chamado `{id}`",
        "client_panel_turno_marina": "Marina (Triagem)",
        "client_panel_turno_lucas": "Lucas (Suporte Técnico)",
        "client_panel_turno_cliente": "Cliente (mascarado)",
        "client_panel_resolucao_confirmada": "Cliente confirmou que o problema foi resolvido.",
        "client_panel_confirm_resolucao": "Confirmo que meu problema foi resolvido",
        "client_panel_resolucao_sucesso": "Obrigado pela confirmação. Lucas já pode registrar o desfecho técnico.",
        "client_panel_resolucao_ja_confirmada": "Resolução já confirmada pelo cliente nesta simulação.",
        "tech_reply_lbl": "Orientação técnica ao cliente (ou relato de visita)",
        "tech_outcome_btn": "Registrar desfecho técnico",
        "tech_outcome_done": "Desfecho técnico registrado para {id}.",
        "tech_status_pending": "Aguardando atuação técnica",
        "tech_status_done": "Concluído pela equipe técnica",
        "nav_tecnico": "Suporte Técnico · Lucas",
        "title_tecnico": "Suporte Técnico Orientado · Lucas",
        "eyebrow_tecnico": "HUMAN+ · EQUIPE TÉCNICA",
        "triage_lock_hint": "Conclua a triagem inicial de todos os chamados para liberar esta fila.",
        "triage_lock_banner": (
            "Passo 1 obrigatório: conclua a triagem inicial ({n} chamado(s) pendente(s) abaixo) "
            "para liberar as filas Na fila e Prioridade crítica."
        ),
        "rafael_tech_title": "Operação técnica · Lucas (fila orientada e presencial)",
        "rafael_tech_caption": (
            "Acompanhamento gerencial das ordens encaminhadas pela Marina para o Suporte Técnico "
            "(Lucas) e atendimento presencial."
        ),
        "rafael_tech_empty": (
            "Nenhuma ordem técnica encaminhada nesta sessão ainda. Assim que Marina finalizar uma "
            "triagem, ela aparece aqui para acompanhamento."
        ),
        "rafael_tech_kpi_total": "Ordens encaminhadas",
        "rafael_tech_kpi_pending": "Na fila (Lucas)",
        "rafael_tech_kpi_done": "Concluídas (Lucas)",
        "rafael_tech_kpi_rate": "Taxa de conclusão técnica",
        "rafael_tech_col_ticket": "Chamado",
        "rafael_tech_col_company": "Empresa",
        "rafael_tech_col_mod": "Modalidade",
        "rafael_tech_col_urg": "Urgência",
        "rafael_tech_col_window": "Janela prevista",
        "rafael_tech_col_status": "Status técnico",
        "rafael_tech_col_steps": "Passos aplicados",
        "rafael_tech_col_owner": "Responsável",
        "acervo_step_applied": "Incorporado à resposta ao cliente.",
        "btn_new_simulation": "Criar simulação / Reset",
        "toast_new_simulation": "Nova simulação criada com {n} chamados automáticos e fila reiniciada.",
        "ethics_no_client_history": (
            "Privacidade e ética: Marina não vê identidade nem histórico pessoal do cliente; "
            "a IA aprende apenas com padrões anônimos de frases e classificações (Alta/Média/Baixa)."
        ),
        "schedule_fifo_caption": (
            "Fila dinâmica por urgência ({urg}): {pos}º da cor · dividido entre {pend} pendentes · "
            "slot exato: {slot}"
        ),
        # Engenharia de Prompt (Tom, Formato e Regras)
        "prompt_eng_title": "Engenharia de Prompt (Tom, Formato e Regras)",
        "prompt_eng_caption": (
            "Personalize o tom, o formato e as regras aplicadas às sugestões de resposta "
            "(offline e APIs), preservando os guardrails de [colchetes] e LGPD."
        ),
        "prompt_eng_tone": "Tom da resposta",
        "prompt_eng_format": "Formato / estilo",
        "prompt_eng_rules": "Regras operacionais de resposta",
        "prompt_eng_save": "Aplicar configuração de prompt",
        "prompt_eng_saved": "Configuração de prompt salva e aplicada às próximas sugestões.",
        "prompt_tones": {
            "empatico": "Empático e acolhedor",
            "executivo": "Executivo e objetivo",
            "tecnico": "Técnico e estruturado",
        },
        "prompt_formats": {
            "estruturado": "Estruturado (blocos)",
            "corrido": "Texto corrido",
            "curto": "Curto (direto ao ponto)",
        },
    },
    "EN": {
        # Navigation and identity
        "lang_code": "EN",
        "nav_label": "Navigation",
        "nav_marina": "Service Console",
        "nav_rafael": "Quality Management",
        "appearance": "Appearance",
        "dark": "Dark",
        "light": "Light",
        "login_language": "Language",
        "login_theme": "Theme",
        "login_title": "Intelligent service desk",
        "login_description": "Access your workspace. The final decision remains human.",
        "login_access": "Restricted access",
        "login_user": "Username",
        "login_password": "Password",
        "login_enter": "Sign in",
        "login_validating": "Validating credentials...",
        "login_invalid": "Invalid credentials or inactive user.",
        "login_technical": "Unable to validate credentials.",
        "logout": "Sign out",
        "session_ended": "Session ended. Please sign in again.",
        "adapter": "AI Engine",
        "rules_opt": "Rules engine (offline)",
        "gemini_opt": "Gemini (API)",
        "gpt_opt": "GPT / OpenAI (API)",
        "bedrock_opt": "AWS Bedrock (API)",
        "adapter_help": (
            "The rules engine is deterministic and runs offline. Gemini, GPT (OpenAI), and AWS Bedrock "
            "send only LGPD-masked text and fall back to rules if unavailable."
        ),
        "gemini_first_load_warn": (
            "First load with Gemini processes 16 tickets (32 API calls with free-tier rate spacing) "
            "and takes about 2–3 minutes. Subsequent views use the cache."
        ),
        "gemini_missing_key": "No GEMINI_API_KEY in .env: the console will use the rules engine.",
        "gemini_missing_model": "Set GEMINI_MODEL in .env to choose the model.",
        "gemini_env_caption": "Model read from .env; to switch, edit the file and reload.",
        "gemini_progress_init": "Building queue with Gemini: 0/{total}… (first load takes ~2–3 min)",
        "gemini_progress_step": "Building queue with Gemini: {passo}/{total} ({etapa})",
        "gpt_missing_key": "No OPENAI_API_KEY in .env: the console will use the rules engine.",
        "gpt_env_caption": "Model ({modelo}) read from OPENAI_MODEL in .env or default gpt-4o-mini.",
        "gpt_progress_init": "Building queue with GPT (OpenAI): 0/{total}…",
        "gpt_progress_step": "Building queue with GPT (OpenAI): {passo}/{total} ({etapa})",
        "bedrock_env_caption": "Model ({modelo}) and region ({regiao}) read from .env or Nova Micro default.",
        "bedrock_progress_init": "Building queue with AWS Bedrock: 0/{total}…",
        "bedrock_progress_step": "Building queue with AWS Bedrock: {passo}/{total} ({etapa})",
        "eyebrow_marina": "Human+ · AI-Assisted Service Desk",
        "eyebrow_rafael": "Human+ · Observability & Calibration",
        "title_marina": "Service Console",
        "title_rafael": "Quality Management",
        "sub_rafael": "Quality tracking, passive calibration, and transparency of human decisions.",
        "footer": "Human + Desk v2 · Enterprise Adaptive · human-in-the-loop",
        # Indicators and queue
        "kpi_pending": "In Queue",
        "kpi_of_queue": "of {n} in queue",
        "kpi_high": "Critical Priority",
        "kpi_priority": "immediate priority",
        "kpi_done": "Resolved",
        "kpi_registered": "{n} logged",
        "queue": "Service Queue",
        "all": "All",
        "empty_filter": "No tickets in this filter.",
        "queue_done": "Queue cleared! All decisions have been recorded in the audit log.",
        "btn_open_queue": "Open queue",
        "btn_hide_queue": "Hide queue",
        "btn_open_critical": "Open critical",
        "btn_hide_critical": "Hide critical",
        "btn_open_resolved": "View resolved",
        "btn_hide_resolved": "Hide resolved",
        "welcome_md": (
            "#### Select a card above to begin\n"
            "- **In Queue:** opens the full service queue.\n"
            "- **Critical Priority:** isolates only tickets needing immediate attention.\n"
            "- **Resolved:** shows answered tickets, **how the message reached the customer**, "
            "with **date and time**."
        ),
        # Vocabularies
        "niveis": {"alta": "High", "media": "Medium", "baixa": "Low"},
        "decisoes": {
            "aprovou": "Used suggestion",
            "editou": "Adapted suggestion",
            "rejeitou": "Own reply",
        },
        "intencoes": {
            "falha_sistema": "System Failure", "acesso": "Access", "reclamacao": "Complaint",
            "solicitacao": "Request", "duvida": "Question", "indefinida": "Undefined",
            "rede_conectividade": "Network & Connectivity",
            "email_comunicacao": "Email & Communication",
            "hardware_perifericos": "Hardware & Peripherals",
            "dados_integracao": "Data & Integration",
        },
        "sinais": {
            "prazo": "Deadline", "recorrencia": "Recurrence", "processo_critico": "Critical process",
            "muitos_afetados": "Many affected", "bloqueio": "Blocker",
            "risco_saida": "Churn risk", "palavra_chave": "Keyword",
        },
        "origens": {
            "gemini": "Gemini (API)",
            "gpt": "GPT / OpenAI (API)",
            "bedrock": "AWS Bedrock (API)",
            "regras": "Rules engine (offline)",
            "ml_local": "Cosine vector (offline)",
            "fallback": "Rules contingency",
            "cache_semantico": "Semantic cache",
        },
        "origem_desconhecida": "Origin not identified",
        "ia_fallback_notice": (
            "Suggestion from local contingency; review the text before logging. "
            "The decision remains human."
        ),
        "ia_ner_notice": (
            "Name detection inconclusive; the text remained masked by local rules. "
            "Review the suggestion before logging."
        ),
        "ia_cache_notice": "Suggestion reused from this session's cache; review before logging.",
        "leituras": {
            "pressa_prazo": "Deadline pressure",
            "cansaco_repeticao": "Fatigue from repeated issues",
            "perda_de_confianca": "Loss of trust in the service",
            "inseguranca_solucao": "Uncertainty about the solution",
            "duvida_de_uso": "Usage question, not a defect",
        },
        "hipoteses": {
            "necessidade_nao_dita": "In addition to the fix, a temporary workaround might help meet the mentioned deadline.",
            "padrao": "This may not be an isolated case: there are {n} similar tickets in the last {dias} days.",
            "risco_recorrencia": "Repeated issues may be straining trust in the service; a standard reply may not be enough.",
        },
        "perguntas_hipotese": {
            "necessidade_nao_dita": "Is there a temporary workaround that could help meet this deadline before the permanent fix?",
            "padrao": "Could these tickets share the same root cause? Is it worth investigating the root cause instead of handling each separately?",
            "risco_recorrencia": "Does it make sense to handle this case with higher priority and acknowledge that the history was considered?",
        },
        "acoes": {
            "urgencia_alterada": "Urgency updated",
            "decisao": "Decision logged",
            "reabriu": "Ticket reopened",
        },
        "history_prefix": "History",
        "filter_label": "Filter",
        "steps_label": "Steps",
        "triage": "Triage",
        "draft": "Suggestion",
        "confidence": "Confidence",
        # Service steps
        "chip_1_done": "1 · Analysis done",
        "chip_1_alert": "1 · Analysis · priority alert",
        "chip_1_pend": "1 · Review analysis",
        "chip_2_done": "2 · Urgency set",
        "chip_2_pend": "2 · Set urgency",
        "chip_3_done": "3 · Reply ready",
        "chip_3_pend": "3 · Write reply",
        "layer_1": "1 · Analysis",
        "layer_2": "2 · Decision",
        "layer_3": "3 · Reply",
        "lgpd_badge": "LGPD / GDPR · Personal data masked",
        "evidences": "Key excerpts from the ticket",
        "no_evidences": "No literal signals found.",
        "perception": "Contextual Insight",
        "hyp_one": "supporting hypothesis",
        "hyp_many": "supporting hypotheses",
        "no_guesses": "No evidence, no hypothesis.",
        "confirm_q": "Confirm:",
        "acervo_label": "Knowledge base",
        "acervo_words": "related words",
        "acervo_solution": "described temporary workaround",
        "acervo_open_btn": "📖 View solution in Knowledge Base: {titulo} →",
        "acervo_tab_title": "Solutions Knowledge Base · Supervision Record",
        "acervo_fictional_notice": "Fictional content and time ranges. Confirm guidance with the responsible service owner before use.",
        "acervo_material_lbl": "Reference material",
        "acervo_problem_lbl": "Identified recurring problem",
        "acervo_workaround_lbl": "Recommended temporary workaround (sent to OARS suggestion)",
        "acervo_steps_lbl": "Procedure and verification steps",
        "acervo_sim_title": "Return time simulator (analyst decision support)",
        "acervo_sim_scenario": "Service scenario",
        "acervo_sim_range": "Reference range (business minutes)",
        "acervo_sim_choose": "Simulate forecast for scenario:",
        "acervo_sim_result": "Estimated return window: **{de}** to **{ate}** ({min} to {max} min)",
        "acervo_sim_caveat": "Business minutes, Mon–Fri, 09:00–18:00 (São Paulo); public holidays are not taken into account. Fictional ranges, not an SLA.",
        "acervo_sim_btn_prazo": "Use the return window for the due date",
        "acervo_sim_btn_simular": "Simulate better response with the marked steps",
        "acervo_back_btn": "← Back to previous page",
        "acervo_apply_btn": "Send workaround to OARS Suggestion and go to Reply →",
        "acervo_applied_badge": "Knowledge Base workaround applied to OARS suggestion",
        "acervo_open_btn_sup": "View solution in Knowledge Base",
        "acervo_steps_verif_lbl": "Verify the knowledge base steps",
        "rafael_msg_title": "Message delivered to customer (supervision view with @ resolved)",
        "rafael_ident_title": "Requester (supervision view)",
        "raise_warn": "Suggestion: consider raising priority.",
        "go_2": "Continue to Step 2 · Decision →",
        "back_1": "← Back to Analysis",
        "go_3": "Continue to Step 3 · Reply →",
        # Step 2: interpretation and urgency
        "reading_lbl": "Case interpretation (guides the suggested reply)",
        "reading_custom": "✎ Write my own interpretation",
        "free_reading": "Your interpretation of the case",
        "free_reading_saved": "✓ Own interpretation saved in this session — it will be recorded in the audit when Step 3 is completed.",
        "reading_evidence_title": "Key excerpts supporting this interpretation",
        "reading_no_evidence": "This interpretation has no literal excerpt in the ticket. Use with judgment.",
        "urg_lbl": "Actual urgency — the AI suggested {sug} (choose explicitly):",
        "urg_hint": "Select urgency above to complete this step.",
        # Step 3: three boxes
        "box_suggestion": "Suggested reply (OARS)",
        "box_suggestion_hint": "Editable reference. Use the button to bring the text into your reply.",
        "btn_use_suggestion": "Use in my reply",
        "box_supervision": "Supervision record",
        "box_supervision_hint": "Read-only. To change it, go back to Step 2.",
        "sup_analysis": "Contextual Insight presented",
        "sup_no_hyp": "No supporting hypothesis for this ticket.",
        "sup_reading": "Interpretation adopted",
        "sup_reading_none": "No interpretation chosen.",
        "sup_urgency": "Urgency: the AI suggested **{ia}** · set by the analyst **{humano}**",
        "sup_urgency_pending": "Urgency: the AI suggested **{ia}** · not set yet",
        "sup_urg_set": "AI: {ia} · Analyst: {humano}",
        "sup_urg_pending": "AI: {ia} · Pending",
        "box_reply": "Reply to customer",
        "box_reply_hint": "This is the reply the customer will receive. Spell check is your browser's.",
        "reply_placeholder": "Write or complete the customer reply here...",
        "btn_register": "Register reply",
        "need_urg": "set **urgency** in Step 2 · Decision",
        "need_reply": "write the **customer reply**",
        "need_brack": "fill or remove: ",
        "pending_banner": "Required to unlock: ",
        "ready_banner": "Validated — ready to log (no automatic send).",
        "toast_registered": "Ticket {id} logged in audit.",
        "audit_sync_pending": "Decision saved; its audit copy will sync automatically.",
        # Resolved
        "fin_empty": (
            "No resolved tickets yet. Once you register a reply, it will appear here "
            "with the delivered message, date, and time."
        ),
        "fin_meta": "Logged at: **{quando}** · Analyst: **{analista}** · Urgency: **{urgencia}** · Decision: **{decisao}**",
        "fin_delivered": "How the message reached the customer",
        "fin_logged": "Date and time logged",
        "fin_no_reply": "Reply logged without text (record predates final text storage).",
        "fin_customer_msg": "Message received from the customer",
        "fin_suggestion_ia": "AI suggestion (for comparison)",
        "fin_summary_expander": "Case summary (optional)",
        "fin_summary_empty": "No structured summary recorded for this ticket.",
        # Rafael
        "kpi_total": "Decisions",
        "kpi_adapted": "Adapted",
        "kpi_own": "Own",
        "kpi_recurrent": "Recurring",
        "chart_decisions": "How the analyst replied",
        "chart_by_urgency": "Decision by urgency",
        "chart_per_day": "Tickets per day",
        "chart_readings": "Interpretations adopted",
        "sim_toggle": "Use SIMULATED data (demo)",
        "sim_btn": "Generate / refresh simulated",
        "sim_warn": "INVENTED demo data only. Does not represent real operational results.",
        "no_decisions": "No decisions logged yet. Resolve a few tickets in the Service Console or enable simulated data.",
        # Operational questions (presentation only, no new calculations)
        "rafael_q_decisions": "1. How were human decisions distributed?",
        "rafael_decisions_ctx": (
            "Decisions, Adapted and Own use the current decision per ticket, after the last reopening "
            "(count and share of total). Recurring counts the triage recurrence flag over those same "
            "decisions, with no dedicated time window."
        ),
        "rafael_sample_sim": (
            "Sample: {n} current simulated decisions (invented data for demonstration)."
        ),
        "rafael_sample_real": (
            "Sample: {n} current decisions logged locally (controlled demo/acceptance testing)."
        ),
        "rafael_overview_ctx": (
            "Distribution, urgency and interpretations over the current decisions. "
            "'Tickets per day' counts event dates across all days present in the log, with no fixed window."
        ),
        "rafael_q_readings": "2. Does the interpretation list still fit?",
        "rafael_readings_ctx": (
            "Initial thresholds declared in the project, to be tuned with the team; not research-derived. "
            "The sample may be too small to propose changes."
        ),
        "rafael_q_urgency": "3. Did the suggested urgency match the decided one?",
        "rafael_urgency_ctx": (
            "Compares only decisions with confirmed, non-automatic urgency; "
            "the analyst chooses without a preselection. Sample: {n} responses. Unit: percentage and count."
        ),
        "rafael_q_audit": "4. What was recorded and can be audited?",
        "rafael_audit_ctx": (
            "Current SQLite state: resolved tickets, message sent and latest events. "
            "Requester identification comes from a fictional registry."
        ),
        "rafael_q_finops": "5. How much did this session consume and what is the estimated cost?",
        "rafael_finops_ctx": (
            "Counters accumulated in this Streamlit session; estimated cost from reference rates declared "
            "in the project, with no external source in the materials."
        ),
        "rafael_q_drift": "6. Is there a signal of change and data for curation?",
        "rafael_drift_ctx": (
            "PSI compares the first half with the second half of current decisions; limits and minimum "
            "sample are constants declared in the project, not parameters validated by an external source."
        ),
        "tab_overview": "Overview",
        "tab_readings": "Interpretation calibration",
        "tab_urgency": "Urgency calibration",
        "db_title": "Audit and traceability",
        "db_caption": "State saved in human_desk.db: survives F5 and a Streamlit restart.",
        "db_reopen_select": "Resolved ticket",
        "db_reopen_btn": "Reopen ticket (logged as Rafael)",
        "db_reopen_done": "Ticket reopened and logged in the database.",
        "db_empty": "No resolved tickets in the database.",
        "db_events": "Latest logged events",
        "col_decision": "Decision",
        "col_tickets": "Tickets",
        "col_urgency": "Urgency",
        "col_day": "Day",
        "col_handled": "Tickets handled",
        "col_reading": "Interpretation",
        "col_times": "Count",
        "col_share": "Share",
        "col_responses": "Responses",
        "col_agreed": "Agreed",
        "col_rate": "Rate",
        "readings_custom_count": "The analyst wrote a custom interpretation {n} time(s).",
        "readings_none_yet": "No interpretations logged yet.",
        "overview_caution": "Few decisions = limited data: treat these charts as signals, not conclusions.",
        "cal_progress": "{respostas} of {minimo} responses needed to propose list changes",
        "cal_share_axis": "Share of responses",
        "cal_caption": (
            "Custom interpretations written by the analyst: {livre} (above {lim_livre} the list is not reduced). "
            "An interpretation is only proposed for removal if below {lim_rara}."
        ),
        "cal_exp_insufficient": "Insufficient data: {respostas} of {minimo} responses. {faltam} more needed.",
        "cal_exp_high_custom": (
            "The analyst wrote a custom interpretation in {share} of cases (limit {lim_livre}). "
            "The list may not cover reality: do not reduce."
        ),
        "cal_exp_min_active": "The list is already at its minimum ({min_ativas} interpretations).",
        "cal_exp_candidate": "One interpretation is a candidate for removal. Manager approval required.",
        "cal_exp_none": "No interpretation below the usage threshold. Nothing to propose.",
        "cal_prop_reason": "Chosen in {uso} of {respostas} responses (threshold {lim_rara}).",
        "cal_proposal_line": "**Proposal:** remove “{leitura}”. {motivo}",
        "cal_approve_sim": "Approve (disabled with simulated data)",
        "cal_approve_btn": "Approve removal (manager)",
        "cal_active_today": "Currently active interpretations: ",
        "urg_cal_empty": "No urgencies confirmed by the analyst yet.",
        "urg_cal_agree": "AI × analyst agreement",
        "urg_cal_higher": "Analyst rated MORE urgent",
        "urg_cal_higher_help": "Most critical error: the AI underestimated.",
        "urg_cal_lower": "Analyst rated LESS urgent",
        "urg_cal_insufficient": "Insufficient data to conclude: {n} of {minimo} responses.",
        "urg_cal_by_conf": "Agreement by AI confidence",
        "urg_cal_axis": "Agreement",
        "urg_cal_matrix_title": "Matrix (AI suggested × Analyst decided)",
        "urg_cal_matrix_index": "AI suggested",
        "urg_cal_caption": (
            "The analyst chooses urgency explicitly (no pre-selection) to avoid automatic agreement."
        ),
        "finops_title": "FinOps — Token usage and estimated cost",
        "finops_caption": (
            "Accumulated in this session (offline rules and semantic cache incur no API cost). "
            "Reference rates in USD per 1 million tokens."
        ),
        "finops_origem_notice": (
            "Session-wide counts; each suggestion's effective origin is shown in the queue."
        ),
        "finops_kpi_tokens": "Tokens consumed",
        "finops_kpi_cost": "Estimated cost (USD)",
        "finops_cost_unknown": "Unknown rate",
        "finops_cost_partial": "{custo} (partial)",
        "finops_unpriced_warn": (
            "{n} call(s) used a model without a registered reference rate; "
            "actual cost is not $0 and must be checked on the provider invoice."
        ),
        "finops_kpi_savings": "Savings (cache / offline)",
        "finops_kpi_calls": "Logged calls",
        "finops_tokens_detail": "Input: {entrada} · Output: {saida}",
        "finops_savings_detail": "{hits} cache hit(s) · {fallbacks} fallback(s)",
        "finops_rates_title": "Reference rates (USD per 1M tokens)",
        "finops_col_model": "Model",
        "finops_col_in": "Input (USD / 1M)",
        "finops_col_out": "Output (USD / 1M)",
        "drift_title": "Drift Detector (PSI) & Active Curation",
        "drift_caption": (
            "Monitors intent and urgency distribution stability (PSI) and human intervention rate. "
            "JSONL export re-applies LGPD masking to every text field."
        ),
        "drift_kpi_psi_intent": "PSI · Intent",
        "drift_kpi_psi_urgency": "PSI · Urgency",
        "drift_kpi_disagree": "Urgency disagreement",
        "drift_kpi_intervention": "Reply intervention",
        "drift_status_estavel": "Stable (< 0.10)",
        "drift_status_moderado": "Moderate (0.10–0.24)",
        "drift_status_critico": "Critical (>= 0.25)",
        "drift_insufficient": (
            "Insufficient data to compute window PSI: {total} of {minimo} decisions."
        ),
        "drift_export_btn": "Download curation dataset (masked JSONL · {n} records)",
        "drift_export_empty": "No audited decisions eligible for export yet.",
        "autonomy_title": "Future vision (disabled in MVP): Autonomy Gate",
        "autonomy_info": (
            "In the MVP (v2), all decisions remain 100% human. The `src/autonomia.py` module "
            "(Clopper-Pearson statistical gate) stays stored in the repository for future phases "
            "when real ticket volume and trained models are available."
        ),
        # Client Panel (no-login simulation)
        "client_panel_title": "Client Panel (No-login simulation)",
        "client_panel_subtitle": (
            "Test the client experience in practice without a separate client login. "
            "The automatic reply never includes personal identification, email, or phone."
        ),
        "client_panel_input_label": "Simulated client message",
        "client_panel_input_placeholder": (
            "E.g.: The billing system froze this morning. I need help to finish month-end closing."
        ),
        "client_panel_after_hours_toggle": "Simulate submission outside business hours",
        "client_panel_send_btn": "Simulate client submission",
        "client_panel_empty_warn": "Enter a message before simulating the submission.",
        "client_panel_auto_reply_title": "Automatic message shown to the client",
        "client_panel_auto_reply_body": (
            "We received your message securely. For your privacy, this confirmation does not "
            "display personal identification, email, or phone details. Our human support team "
            "will review it and follow up through the official channel."
        ),
        "client_panel_after_hours_notice": (
            "Business hours notice: support operates Monday to Friday, 08:00 to 18:00 "
            "(Brasília time). Your message has been queued for the next business day."
        ),
        "client_panel_pii_redirect": (
            "Personal data detected ({tipos}): under LGPD governance, this message will be "
            "routed to the responsible department on a protected channel, outside the standard queue."
        ),
        "client_panel_preview_label": "Text protected by LGPD masking:",
        # Service modalities (Step 1), Step 2 gate, and Progressive Reply (Step 3)
        "modalidade_section_title": "Step 1 · Initial audit by service modality",
        "modalidade_section_hint": (
            "Select one of the two service modalities to audit tickets 1 by 1, "
            "confirm real urgency, and verify whether the AI routing is accurate."
        ),
        "modalidade_orientado": "1. Guided technical support",
        "modalidade_presencial": "2. On-site technical service",
        "modalidade_orientado_desc": "Remote guidance, access, software usage, and systems.",
        "modalidade_presencial_desc": "Physical hardware, printers, workstations, and local cabling.",
        "modalidade_open_btn": "Audit this modality",
        "modalidade_count_label": "{n} tickets in this queue",
        "modalidade_audit_progress": "Audit {atual} of {total}",
        "modalidade_lbl": "Real modality — AI suggested {sug} (confirm or adjust)",
        "modalidade_save_next": "Confirm & next →",
        "modalidade_need_urg": "Explicitly select real urgency (High, Medium, or Low) to continue.",
        "modalidade_done": "Audit complete for this modality. All tickets have been reviewed.",
        "modalidade_back_boxes": "← Back to modalities",
        "interp_required_warn": "Select a case interpretation (or write your own) to advance to Step 3.",
        "ctx_analysis_title": "Contextual Analysis",
        "ctx_analysis_unlock_hint": "Decide on the OARS suggestion above (incorporate or dismiss) first to unlock Contextual Analysis.",
        "btn_incorporate_suggestion": "Incorporate into reply",
        "btn_dismiss_suggestion": "Dismiss suggestion",
        "btn_incorporate_step": "Incorporate into reply",
        "btn_dismiss_step": "Dismiss",
        "suggestion_dismissed_info": "Initial suggestion dismissed. Compose your reply below or use Contextual Analysis.",
        "acervo_inline_title": "Knowledge Base · Step-by-step application",
        "acervo_step_solution": "1. Suggested workaround",
        "acervo_step_steps": "2. Guidance steps",
        "acervo_step_schedule": "3. Estimated timeframe",
        "acervo_step_dismissed": "Step dismissed for this ticket.",
        "cascade_progress": "Step {atual} of {total} · {titulo}",
        "cascade_done_notice": "Assistance steps completed. Review the organized reply below and log the response.",
        "cascade_back_btn": "‹ Back to previous step",
        "cascade_skip_ctx_btn": "Continue without Knowledge Base →",
        "cascade_step_oars": "Initial suggestion (OARS)",
        "cascade_step_ctx": "Contextual Analysis",
        "cascade_step_sol": "Workaround",
        "cascade_step_passos": "Practical steps",
        "cascade_step_horario": "Estimated timeframe",
        "adapter_readonly_caption": "Active AI engine: **{motor}** (configured by management).",
        "triage_inbox_title": "Step 1 · Unified triage inbox",
        "triage_inbox_desc": (
            "All incoming tickets arrive together in neutral order without AI priority sorting. "
            "Validate urgency and modality before grouping."
        ),
        "triage_inbox_btn": "Start triage (1 by 1)",
        "triage_inbox_pending": "{n} tickets awaiting human triage",
        "triage_done_banner": "Initial triage complete — tickets are now grouped by the modality and urgency you validated.",
        "decisao_customer_ref": "Masked customer report (reference)",
        "decisao_confirmed_badge": "Confirmed in Step 1 · Urgency: **{urg}** · Modality: **{mod}**",
        "signature_preview": "Signature appended automatically on submit: Best regards, {agente} — Support Analyst | Human + Desk",
        "oars_presencial_hint": "On-site support: objective greeting without remote troubleshooting questions or technical steps.",
        "internal_note_lbl": "Internal — Handoff note for Technical Team (never sent to the customer)",
        "internal_note_placeholder": "E.g. affected department, extra context, or instructions for the assigned technician.",
        "tech_panel_title": "Technical Team Panel (no-login simulation)",
        "tech_panel_subtitle": "Receives tickets routed by Marina ordered by validated priority and scheduled window. Internal notes are never shown to the customer.",
        "tech_panel_empty": "No tickets routed by Marina yet. Complete a triage in the Service Console to see it arrive here.",
        "tech_tab_empty": "No tickets routed to this modality yet.",
        "tech_tab_orientado": "1. Guided technical support · Lucas",
        "tech_tab_presencial": "2. On-site technical support",
        "tech_steps_title": "Suggested guidance steps (Knowledge Base — check what applies)",
        "tech_build_guidance_btn": "Build technical guidance from checked steps",
        "tech_send_client_btn": "Send guidance to customer (simulation)",
        "tech_send_client_done": "Guidance sent to the simulated conversation for {id}.",
        "tech_send_audio_btn": "Send audio to customer (simulation)",
        "tech_send_audio_done": "Simulated audio generated and sent to {id} conversation.",
        "client_panel_audio_caption": "Audio sent by Technical Support (simulation)",
        "tech_open_chat_btn": "Open customer conversation ({id})",
        "tech_audio_upload_label": "Attach support audio (simulation · mandatory human review)",
        "tech_audio_transcricao_title": "Simulated transcription for human review",
        "tech_audio_revisar_label": "Review and edit the transcription before sending to the customer",
        "tech_audio_aprovar_btn": "Approve transcription and send to customer",
        "tech_audio_enviado": "Audio transcribed, reviewed, masked, and sent to {id} conversation.",
        "tech_audio_invalido": "Invalid audio file (only valid .wav or .mp3 files up to 5 MB are accepted).",
        "tech_audio_vazio_warn": "Transcription returned empty; type the reviewed text manually before sending.",
        "tech_audio_ner_indisponivel": "NER unavailable: fail-closed mode activated (text omitted for LGPD safety).",
        "tech_layer_internal_title": "Step A — Technical execution (internal · team only)",
        "tech_layer_external_title": "Step B — Customer guidance (external communication)",
        "tech_observacao_passo": "Internal note",
        "tech_observacao_placeholder": "What was tested or verified in this step (internal)",
        "tech_linha_aberta": "Open Line with Customer",
        "tech_linha_aberta_msg": "{n} new message(s) received from customer",
        "tech_linha_aberta_marcar_lida": "Mark as read",
        "tech_queue_progress": "Active ticket {atual} of {total} in guided queue (Marina's validated urgency order)",
        "tech_next_ticket_btn": "Next ticket in queue",
        "tech_all_done_orientado": "All guided support tickets have been completed.",
        "tech_done_expander": "Completed in this modality ({n})",
        "client_panel_conversa_title": "Simulated turn-by-turn conversation · Ticket `{id}`",
        "client_panel_turno_marina": "Marina (Triage)",
        "client_panel_turno_lucas": "Lucas (Technical Support)",
        "client_panel_turno_cliente": "Customer (masked)",
        "client_panel_resolucao_confirmada": "Customer confirmed the issue is resolved.",
        "client_panel_confirm_resolucao": "I confirm my issue is resolved",
        "client_panel_resolucao_sucesso": "Thank you for confirming. Lucas can now log the technical outcome.",
        "client_panel_resolucao_ja_confirmada": "Resolution already confirmed by the customer in this simulation.",
        "tech_reply_lbl": "Technical guidance to customer (or field visit report)",
        "tech_outcome_btn": "Log technical outcome",
        "tech_outcome_done": "Technical outcome logged for {id}.",
        "tech_status_pending": "Awaiting technical action",
        "tech_status_done": "Completed by technical team",
        "nav_tecnico": "Technical Support · Lucas",
        "title_tecnico": "Guided Technical Support · Lucas",
        "eyebrow_tecnico": "HUMAN+ · TECHNICAL TEAM",
        "triage_lock_hint": "Complete the initial triage of all tickets to unlock this queue.",
        "triage_lock_banner": (
            "Required Step 1: complete the initial triage ({n} pending ticket(s) below) "
            "to unlock the Pending and High priority queues."
        ),
        "rafael_tech_title": "Technical operation · Lucas (guided and on-site queue)",
        "rafael_tech_caption": (
            "Management tracking of orders routed by Marina to Technical Support "
            "(Lucas) and on-site service."
        ),
        "rafael_tech_empty": (
            "No technical orders routed in this session yet. Once Marina completes a triage, "
            "it appears here for tracking."
        ),
        "rafael_tech_kpi_total": "Routed orders",
        "rafael_tech_kpi_pending": "In queue (Lucas)",
        "rafael_tech_kpi_done": "Completed (Lucas)",
        "rafael_tech_kpi_rate": "Technical completion rate",
        "rafael_tech_col_ticket": "Ticket",
        "rafael_tech_col_company": "Company",
        "rafael_tech_col_mod": "Modality",
        "rafael_tech_col_urg": "Urgency",
        "rafael_tech_col_window": "Scheduled window",
        "rafael_tech_col_status": "Technical status",
        "rafael_tech_col_steps": "Applied steps",
        "rafael_tech_col_owner": "Owner",
        "acervo_step_applied": "Incorporated into the customer reply.",
        "btn_new_simulation": "Create simulation / Reset",
        "toast_new_simulation": "New simulation created with {n} automated tickets and queue reset.",
        "ethics_no_client_history": (
            "Privacy & ethics: Marina never sees client identity or personal history; "
            "AI learns only from anonymous phrase patterns and urgency classifications (High/Medium/Low)."
        ),
        "schedule_fifo_caption": (
            "Dynamic urgency queue ({urg}): #{pos} in color · split across {pend} pending · "
            "exact slot: {slot}"
        ),
        # Prompt Engineering (Tone, Format & Rules)
        "prompt_eng_title": "Prompt Engineering (Tone, Format & Rules)",
        "prompt_eng_caption": (
            "Customize tone, format, and rules applied to reply suggestions "
            "(offline and APIs), while preserving [bracket] guardrails and LGPD."
        ),
        "prompt_eng_tone": "Reply tone",
        "prompt_eng_format": "Format / style",
        "prompt_eng_rules": "Operational reply rules",
        "prompt_eng_save": "Apply prompt configuration",
        "prompt_eng_saved": "Prompt configuration saved and applied to upcoming suggestions.",
        "prompt_tones": {
            "empatico": "Empathetic & warm",
            "executivo": "Executive & concise",
            "tecnico": "Technical & structured",
        },
        "prompt_formats": {
            "estruturado": "Structured (blocks)",
            "corrido": "Flowing prose",
            "curto": "Short (to the point)",
        },
    },
}
