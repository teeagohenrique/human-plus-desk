# Áudio simulado (entrada ASR + saída TTS) e fase futura de provedores reais

Status: **MVPs simulados de entrada e saída integrados na ponta do Lucas (`PR #43`, commit `69c868a` e `PR #49`, commit `224c69c`)**, com `AdaptadorTranscricao` (`src/adaptador_transcricao.py`), `AdaptadorSimulado` (`src/adaptador_simulado.py`), `AdaptadorTTS` e `AdaptadorTTSSimulado` (`src/adaptador_tts.py`). Nenhuma biblioteca externa de ASR (ex.: Whisper) ou TTS em nuvem foi adicionada ainda; a troca por provedores reais permanece como fase futura, usando os mesmos contratos abstratos.

## O que já está implementado nos MVPs simulados (`PR #43` e `PR #49`)

- **Entrada — validação segura de mídia (`validar_arquivo_audio`, `PR #43`):** valida extensão (`.wav`/`.mp3`), tamanho máximo (`5 MB`) e assinatura real de bytes (*magic bytes*: `RIFF....WAVE`, `ID3` ou frame sync MPEG), rejeitando arquivos falsos sem executar mídia nem armazenar binários.
- **Entrada — revisão humana obrigatória (`src/ui_tecnico.py`, `PR #43`):** na aba `1. Suporte técnico orientado · Lucas`, o áudio simulado é transcrito localmente pelo `AdaptadorSimulado`, exibido em campo editável para revisão do técnico e somente após aprovação passa pela máscara LGPD *fail-closed* (`PLACEHOLDER_OMITIDO` se `ner_disponivel=False`) antes de entrar como turno na conversa simulada do `chamado_id` (`src/ui_cliente.py`).
- **Saída — TTS simulado `.wav` PCM e player real (`src/adaptador_tts.py`, `PR #49`):** `AdaptadorTTSSimulado` (100% stdlib: `hashlib`, `io`, `math`, `struct`, `wave`) sintetiza bytes PCM `.wav` válidos e determinísticos a partir do hash SHA-256 do texto já mascarado em modo *fail-closed* (compatíveis com `validar_arquivo_audio`). Na Etapa B do painel do Lucas, o botão **"Enviar áudio ao cliente (simulação)"** limpa a Linha Aberta e entrega o áudio no Painel do Cliente via `st.audio(..., format="audio/wav")` (`tests/test_adaptador_tts.py`).
- **Proibição de análise emocional e de envio de áudio bruto a LLMs:** garantida por contrato em ambos os adaptadores e coberta por testes automatizados (`tests/test_audio_turnos.py` e `tests/test_adaptador_tts.py`).

## Escopo permitido

- Receber arquivos de áudio de simulação e produzir texto transcrito.
- Encaminhar somente o texto transcrito para o fluxo existente (`processar_chamado`), que aplica a máscara antes da triagem, percepção e qualquer provedor externo.
- Manter decisão, revisão e resposta final sob controle humano.

## Fora do escopo

- Inferir emoção, personalidade, intenção psicológica ou estado mental pela voz, prosódia, velocidade, volume ou características biométricas.
- Usar áudio bruto como entrada do Gemini ou de outro LLM.
- Tratar a transcrição automática como evidência perfeita ou substituir a confirmação da analista.

## Contrato proposto para uma implementação futura

Um adaptador isolado deverá receber um arquivo validado e devolver um objeto `Transcricao` com, no mínimo: texto, idioma detectado (se disponível), provedor/modelo, timestamp e avisos de baixa confiança. O adaptador não deve classificar urgência nem escrever no banco. A UI deverá mostrar a transcrição para revisão humana antes de chamar `processar_chamado`.

## Controles que precisam existir antes de implementar

1. Validar extensão, MIME real, tamanho máximo, duração e codec; rejeitar conteúdo incompatível sem executar mídia embutida.
2. Definir se o reconhecimento será local ou externo. Se externo, documentar transferência, retenção, região e controles do fornecedor antes de enviar qualquer áudio.
3. Nunca armazenar o binário por padrão. Se a simulação precisar preservá-lo, definir prazo de retenção e remoção explícita.
4. Manter o áudio fora dos logs; registrar somente metadados mínimos e o texto após a máscara.
5. Fazer a máscara rodar sobre a transcrição antes de LLMs. Se a máscara estiver incompleta, usar regras locais e não enviar o texto externamente.
6. Informar que a transcrição pode conter erros e exigir revisão humana antes da triagem ou resposta.
7. Cobrir testes para arquivo inválido, falha/baixa confiança do ASR, ausência de envio do áudio bruto, máscara da transcrição e proibição de análise emocional.

A dependência de transcrição (por exemplo, Whisper) só deverá entrar quando essa fase for aprovada e seus controles puderem ser verificados. Até lá, áudio e análise de emoção continuam explicitamente fora do produto.
