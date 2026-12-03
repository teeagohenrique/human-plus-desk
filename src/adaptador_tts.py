"""Adaptador de texto -> áudio (TTS simulado) para saída ao cliente.

Responsabilidade:
- Definir o contrato mínimo que todo provedor de TTS deve seguir.
- Manter o app desacoplado de qualquer serviço externo de síntese de fala.
- O MVP usa `AdaptadorTTSSimulado`, gerando um arquivo WAV PCM válido e
  determinístico (100% stdlib, sem dependências externas) para que o cliente
  simulado possa reproduzir o áudio diretamente no navegador via `st.audio`.

Não há análise emocional nem envio de dados pessoais a serviços externos: o
texto já chega revisado pelo técnico e mascarado em modo fail-closed (LGPD).
"""
from __future__ import annotations

import hashlib
import io
import math
import struct
import wave
from abc import ABC, abstractmethod

FORMATOS_TTS_VALIDOS = frozenset({"wav"})


class AdaptadorTTS(ABC):
    """Contrato abstrato de um adaptador de TTS (Text-to-Speech)."""

    @property
    @abstractmethod
    def nome(self) -> str:
        """Identificador legível do adaptador (ex.: `simulado`)."""

    @abstractmethod
    def sintetizar(self, texto: str, formato: str = "wav") -> bytes:
        """Converte texto já revisado e mascarado em bytes de áudio."""


class AdaptadorTTSSimulado(AdaptadorTTS):
    """Simulador de TTS 100% stdlib que produz um WAV PCM válido e determinístico."""

    def __init__(self, nome: str = "simulado") -> None:
        self._nome = nome

    @property
    def nome(self) -> str:
        return self._nome

    def sintetizar(self, texto: str, formato: str = "wav") -> bytes:
        limpo = (texto or "").strip()
        if not limpo:
            raise ValueError("Informe um texto revisado para sintetizar o áudio.")
        fmt = (formato or "wav").strip().lower()
        if fmt not in FORMATOS_TTS_VALIDOS:
            raise ValueError(f"Formato TTS não suportado: {formato}")

        digest = hashlib.sha256(limpo.encode("utf-8")).digest()
        # Frequência suave determinística (440 Hz a 660 Hz) baseada no hash do texto
        freq_hz = 440.0 + (digest[0] / 255.0) * 220.0
        taxa_amostragem = 8000
        duracao_s = 0.35
        total_amostras = int(taxa_amostragem * duracao_s)

        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(taxa_amostragem)
            amostras = bytearray()
            for i in range(total_amostras):
                # Envelope suave de fade-in/fade-out para evitar clique audível
                env = min(1.0, i / 200.0, (total_amostras - i) / 200.0)
                valor = int(9000 * env * math.sin(2.0 * math.pi * freq_hz * i / taxa_amostragem))
                amostras.extend(struct.pack("<h", valor))
            wav.writeframes(bytes(amostras))
        return buffer.getvalue()
