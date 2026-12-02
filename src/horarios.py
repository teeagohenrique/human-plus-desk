"""Banco dinâmico de horários por urgência (FIFO + redistribuição pelos pendentes).

Regras de negócio:
- Cada urgência (`alta`, `media`, `baixa`) tem uma janela base de atendimento
  (em minutos) a partir do momento de referência.
- O primeiro chamado classificado por Marina em uma cor (ex.: `media`/amarelo)
  fica gravado na posição 1 dessa fila e recebe o primeiro bloco de horário.
- O segundo classificado na mesma cor recebe o segundo bloco, iniciando exatamente
  onde o primeiro terminou (encadeamento FIFO).
- A duração de cada slot é dividida dinamicamente pelo número de chamados ainda
  não atendidos (`pendentes`). Quando qualquer chamado é concluído (mesmo em
  outra cor), o tempo disponível é redistribuído automaticamente para os
  restantes, enquanto o horário já reservado do primeiro permanece registrado.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")

# Janela total (em minutos) reservada por nível de urgência para dividir entre os pendentes.
JANELA_TOTAL_MINUTOS: dict[str, int] = {
    "alta": 60,
    "media": 180,
    "baixa": 360,
}

# Piso mínimo (em minutos) para um slot individual não ficar irreal.
MINIMO_SLOT_MINUTOS = 10


@dataclass(frozen=True)
class SlotHorario:
    """Horário exato reservado para um chamado em sua fila de urgência."""

    chamado_id: str
    urgencia: str
    posicao_na_cor: int
    total_na_cor: int
    pendentes_totais: int
    inicio: datetime
    fim: datetime
    duracao_min: int


class BancoHorarios:
    """Mantém a fila FIFO de horários por urgência em memória/sessão."""

    def __init__(self, referencia: datetime | None = None) -> None:
        self._referencia = referencia or datetime.now(FUSO_LOCAL)
        self._ordem_por_cor: dict[str, list[str]] = {
            "alta": [],
            "media": [],
            "baixa": [],
        }
        self._slots_gravados: dict[str, SlotHorario] = {}
        self._atendidos: set[str] = set()

    def resetar(self, referencia: datetime | None = None) -> None:
        """Zera filas e reservas ao iniciar nova simulação."""
        self._referencia = referencia or datetime.now(FUSO_LOCAL)
        for cor in self._ordem_por_cor:
            self._ordem_por_cor[cor].clear()
        self._slots_gravados.clear()
        self._atendidos.clear()

    def registrar_classificacao(
        self,
        chamado_id: str,
        urgencia: str,
        *,
        pendentes_totais: int,
    ) -> SlotHorario:
        """Registra a classificação da Marina (FIFO por cor) e devolve o slot calculado."""
        cor = urgencia if urgencia in JANELA_TOTAL_MINUTOS else "media"
        # Se o chamado mudou de cor, remove da fila antiga
        for c, fila in self._ordem_por_cor.items():
            if c != cor and chamado_id in fila:
                fila.remove(chamado_id)
                self._slots_gravados.pop(chamado_id, None)

        fila_cor = self._ordem_por_cor[cor]
        if chamado_id not in fila_cor:
            fila_cor.append(chamado_id)
        self._atendidos.discard(chamado_id)

        # Se for o primeiro da cor e já tiver slot gravado, preserva a reserva original
        if fila_cor[0] == chamado_id and chamado_id in self._slots_gravados:
            return self._slots_gravados[chamado_id]

        slot = self._calcular_slot(chamado_id, cor, pendentes_totais=pendentes_totais)
        self._slots_gravados[chamado_id] = slot
        return slot

    def marcar_atendido(self, chamado_id: str, *, pendentes_restantes: int) -> None:
        """Remove o chamado atendido e recalcula os slots dos próximos pendentes."""
        self._atendidos.add(chamado_id)
        for fila in self._ordem_por_cor.values():
            if chamado_id in fila:
                fila.remove(chamado_id)
        self._slots_gravados.pop(chamado_id, None)

        # Recalcula dinamicamente os slots dos chamados que continuam aguardando
        for cor, fila in self._ordem_por_cor.items():
            for cid in fila:
                if fila[0] == cid and cid in self._slots_gravados:
                    continue
                self._slots_gravados[cid] = self._calcular_slot(
                    cid, cor, pendentes_totais=max(1, pendentes_restantes)
                )

    def obter_slot(
        self,
        chamado_id: str,
        urgencia: str,
        *,
        pendentes_totais: int,
    ) -> SlotHorario:
        """Obtém o slot atual do chamado (registrando-o caso ainda não esteja na fila)."""
        return self.registrar_classificacao(
            chamado_id, urgencia, pendentes_totais=max(1, pendentes_totais)
        )

    def _calcular_slot(
        self,
        chamado_id: str,
        cor: str,
        *,
        pendentes_totais: int,
    ) -> SlotHorario:
        fila_cor = self._ordem_por_cor[cor]
        pos_idx = fila_cor.index(chamado_id)
        divisor = max(1, pendentes_totais, len(fila_cor))
        janela_total = JANELA_TOTAL_MINUTOS[cor]
        duracao = max(MINIMO_SLOT_MINUTOS, janela_total // divisor)

        if pos_idx == 0:
            inicio = self._referencia
        else:
            anterior_id = fila_cor[pos_idx - 1]
            anterior_slot = self._slots_gravados.get(anterior_id)
            inicio = (
                anterior_slot.fim
                if anterior_slot is not None
                else self._referencia + timedelta(minutes=duracao * pos_idx)
            )
        fim = inicio + timedelta(minutes=duracao)
        return SlotHorario(
            chamado_id=chamado_id,
            urgencia=cor,
            posicao_na_cor=pos_idx + 1,
            total_na_cor=len(fila_cor),
            pendentes_totais=divisor,
            inicio=inicio,
            fim=fim,
            duracao_min=duracao,
        )


def formatar_slot_horario(slot: SlotHorario, lang: str = "PT") -> str:
    """Formata o slot exato para exibição e inserção na resposta ao cliente."""
    h_ini = slot.inicio.strftime("%H:%M")
    h_fim = slot.fim.strftime("%H:%M")
    if lang.upper() == "EN":
        return f"{h_ini} to {h_fim} ({slot.duracao_min} min · #{slot.posicao_na_cor} in queue)"
    return f"{h_ini} até {h_fim} ({slot.duracao_min} min · {slot.posicao_na_cor}º da fila)"
