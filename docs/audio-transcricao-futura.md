# Entrada por transcrição de áudio (MVP simulado + fase futura de ASR real)

Status: **MVP simulado integrado na ponta do Lucas (`PR #43`, commit `69c868a`)** com `AdaptadorTranscricao` (`src/adaptador_transcricao.py`) e `AdaptadorSimulado` (`src/adaptador_simulado.py`). Nenhuma biblioteca externa de ASR (ex.: Whisper) foi adicionada ainda; a troca por ASR real permanece como fase futura, usando o mesmo contrato abstrato.

## O que já está implementado no MVP simulado (`PR #43`)

- **Validação segura de mídia (`validar_arquivo_audio`):** valida extensão (`.wav`/`.mp3`), tamanho máximo (`5 MB`) e assinatura real de bytes (*magic bytes*: `RIFF....WAVE`, `ID3` ou frame sync MPEG), rejeitando arquivos falsos sem executar mídia nem armazenar binários.
- **Revisão humana obrigatória (`src/ui_tecnico.py`):** na aba `1. Suporte técnico orientado · Lucas`, o áudio simulado é transcrito localmente pelo `AdaptadorSimulado`, exibido em campo editável para revisão do técnico e somente após aprovação passa pela máscara LGPD *fail-closed* (`PLACEHOLDER_OMITIDO` se `ner_disponivel=False`) antes de entrar como turno na conversa simulada do `chamado_id` (`src/ui_cliente.py`).
- **Proibição de análise emocional e de envio de áudio bruto a LLMs:** garantida por contrato e coberta por testes automatizados (`tests/test_audio_turnos.py`).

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
