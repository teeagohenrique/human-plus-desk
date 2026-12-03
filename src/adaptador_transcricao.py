"""Adaptador de áudio -> texto (transcrição) e validação segura de mídia.

Responsabilidade:
- Definir o contrato mínimo que todo provedor de ASR deve seguir.
- Validar extensão, tamanho máximo e assinatura real de bytes (magic bytes)
  antes de qualquer processamento, sem armazenar o binário nem executar mídia.
- Proibição explícita (docs/audio-transcricao-futura.md): nenhuma inferência
  de emoção, personalidade ou estado mental a partir da voz.

Fluxo no painel técnico do Lucas (`src/ui_tecnico.py`):
    áudio -> validação -> transcrição -> revisão humana obrigatória
    -> máscara LGPD fail-closed -> turno na conversa simulada do cliente
"""
from __future__ import annotations

from abc import ABC, abstractmethod

EXTENSOES_AUDIO_VALIDAS = frozenset({"wav", "mp3"})
TAMANHO_MAX_AUDIO_BYTES = 5 * 1024 * 1024  # 5 MB


def validar_arquivo_audio(
    nome: str,
    conteudo: bytes,
    *,
    tamanho_max_bytes: int = TAMANHO_MAX_AUDIO_BYTES,
) -> tuple[bool, str]:
    """Valida extensão, tamanho e magic bytes reais (.wav / .mp3) sem executar mídia."""
    nome_limpo = (nome or "").strip()
    if "." not in nome_limpo:
        return False, "extensao_invalida"
    ext = nome_limpo.rsplit(".", 1)[-1].lower()
    if ext not in EXTENSOES_AUDIO_VALIDAS:
        return False, "extensao_invalida"
    if not conteudo:
        return False, "arquivo_vazio"
    if len(conteudo) > tamanho_max_bytes:
        return False, "tamanho_excedido"
    if ext == "wav":
        if len(conteudo) < 12 or conteudo[:4] != b"RIFF" or conteudo[8:12] != b"WAVE":
            return False, "assinatura_invalida"
        return True, "wav"
    # MP3: cabeçalho ID3 ou frame sync MPEG (0xFF + 3 bits altos ligados)
    eh_id3 = len(conteudo) >= 3 and conteudo[:3] == b"ID3"
    eh_sync = len(conteudo) >= 2 and conteudo[0] == 0xFF and (conteudo[1] & 0xE0) == 0xE0
    if not (eh_id3 or eh_sync):
        return False, "assinatura_invalida"
    return True, "mp3"


class AdaptadorTranscricao(ABC):
    """Contrato abstrato de um adaptador de ASR / STT."""

    @property
    @abstractmethod
    def nome(self) -> str:
        """Identificador legível do adaptador (ex.: `simulado`)."""

    @abstractmethod
    def transcrever(self, audio: bytes, formato: str) -> str:
        """Transcreve áudio para texto puro (sem análise emocional).

        A máscara LGPD e a revisão humana atuam depois, nunca dentro do ASR.
        Em falha/baixa confiança, retorna string vazia para fallback manual.
        """
