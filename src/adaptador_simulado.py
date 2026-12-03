"""Simulador determinístico de transcrição (ASR) para MVP e testes em CI.

Não envia áudio real a provedores externos nem armazena binários: gera
transcrições sintéticas determinísticas por SHA-256 dos bytes, com taxa de
erro configurável para validar:
- revisão humana obrigatória antes de enviar ao cliente;
- máscara LGPD fail-closed sobre o texto revisado;
- fallback manual quando a transcrição retorna vazia.
"""
from __future__ import annotations

import hashlib
import random

from src.adaptador_transcricao import AdaptadorTranscricao


class AdaptadorSimulado(AdaptadorTranscricao):
    """Simulador de transcrição para MVP e testes."""

    CASOS: dict[str, str] = {
        "solic": "solicita redefinição de senha e verificação de acesso.",
        "bloqu": "acesso da conta temporariamente bloqueado após tentativas.",
        "rede": "rede reiniciada com sucesso e conexão validada.",
        "atenc": "conta ativa e recursos liberados para teste.",
    }

    def __init__(self, taxa_erro: float = 0.12) -> None:
        self.taxa_erro = taxa_erro
        self._nome = "simulado"
        self._r = random.Random(0)

    @property
    def nome(self) -> str:
        return self._nome

    @nome.setter
    def nome(self, valor: str) -> None:
        self._nome = valor

    def transcrever(self, audio: bytes, formato: str) -> str:
        if not audio:
            return ""
        digest = hashlib.sha256(audio).hexdigest()
        seed = int(digest[:8], 16) % len(self.CASOS)
        chave = list(self.CASOS.values())[seed] if self.CASOS else ""

        if self._r.random() < self.taxa_erro:
            if self._r.random() < 0.3:
                return ""
            return self._injeta_erro(chave or "texto ausente")
        return chave or "não identificamos o conteúdo do áudio."

    def _injeta_erro(self, texto: str) -> str:
        if not texto or len(texto) < 4:
            return texto
        if self._r.random() < 0.4:
            palavras = texto.split()
            if len(palavras) >= 3:
                i, j = self._r.sample(range(len(palavras)), 2)
                palavras[i], palavras[j] = palavras[j], palavras[i]
                return " ".join(palavras)
        if self._r.random() < 0.4:
            return " ".join(reversed(texto.split()))
        return texto
