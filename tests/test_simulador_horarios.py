"""Testes do simulador dinâmico de chamados, reset de simulação e BancoHorarios FIFO."""
from __future__ import annotations

from datetime import datetime

import pytest

from src import repositorio
from src.horarios import FUSO_LOCAL, BancoHorarios, formatar_slot_horario
from src.simulador import gerar_chamados_simulados


def test_gerar_chamados_simulados_balanceia_modalidades_e_varia_com_semente():
    with pytest.raises(ValueError, match="quantidade"):
        gerar_chamados_simulados(1)

    lote_a = gerar_chamados_simulados(12, semente=10)
    lote_b = gerar_chamados_simulados(12, semente=99)

    assert len(lote_a) == 12
    assert len({c["id"] for c in lote_a}) == 12
    modalidades = [c["modalidade_origem"] for c in lote_a]
    assert modalidades.count("suporte_orientado") == 6
    assert modalidades.count("atendimento_presencial") == 6
    assert [c["texto"] for c in lote_a] != [c["texto"] for c in lote_b]


def test_resetar_simulacao_recarrega_fila_e_preserva_benchmark(tmp_path):
    caminho = tmp_path / "sim.db"
    repositorio.init_db(caminho)
    repositorio.registrar_decisao("C01", "aprovou", "OK", "Marina", caminho=caminho)
    assert "C01" in repositorio.ids_concluidos(repositorio.DATASET_FILA, caminho=caminho)

    novos = gerar_chamados_simulados(6, semente=42)
    repositorio.resetar_simulacao(novos, caminho=caminho)

    fila = repositorio.estado(repositorio.DATASET_FILA, caminho=caminho)
    bench = repositorio.estado(repositorio.DATASET_BENCHMARK, caminho=caminho)
    assert set(fila) == {f"S{i:02d}" for i in range(1, 7)}
    assert all(t["status"] == "pendente" for t in fila.values())
    assert len(bench) == 50  # V01..V50 preservado intacto


def test_banco_horarios_fifo_preserva_primeiro_encadeia_segundo_e_recalcula_ao_atender():
    ref = datetime(2026, 12, 1, 9, 0, tzinfo=FUSO_LOCAL)
    banco = BancoHorarios(referencia=ref)

    # 6 pendentes no total; S01 entra primeiro em amarelo (media = 180 min / 6 = 30 min)
    s1 = banco.registrar_classificacao("S01", "media", pendentes_totais=6)
    assert s1.posicao_na_cor == 1
    assert s1.duracao_min == 30
    assert s1.inicio == ref
    assert s1.fim == datetime(2026, 12, 1, 9, 30, tzinfo=FUSO_LOCAL)

    # S02 entra segundo em amarelo -> começa exatamente onde S01 terminou
    s2 = banco.registrar_classificacao("S02", "media", pendentes_totais=6)
    assert s2.posicao_na_cor == 2
    assert s2.inicio == s1.fim
    assert s2.duracao_min == 30
    assert s2.fim == datetime(2026, 12, 1, 10, 0, tzinfo=FUSO_LOCAL)

    # S03 entra em alta (vermelho) e é atendido primeiro -> restam 3 pendentes na fila geral
    banco.registrar_classificacao("S03", "alta", pendentes_totais=6)
    banco.marcar_atendido("S03", pendentes_restantes=3)

    # S01 (1º da cor amarela) mantém sua reserva original gravada; S02 recalcula para 180 / 3 = 60 min
    s1_pos = banco.obter_slot("S01", "media", pendentes_totais=3)
    s2_pos = banco.obter_slot("S02", "media", pendentes_totais=3)
    assert s1_pos == s1
    assert s2_pos.inicio == s1.fim
    assert s2_pos.duracao_min == 60
    assert s2_pos.fim == datetime(2026, 12, 1, 10, 30, tzinfo=FUSO_LOCAL)

    assert "09:00 até 09:30" in formatar_slot_horario(s1_pos, "PT")
    assert "09:00 to 09:30" in formatar_slot_horario(s1_pos, "EN")

    # Reset limpa tudo
    banco.resetar(referencia=ref)
    s_novo = banco.registrar_classificacao("S09", "alta", pendentes_totais=2)
    assert s_novo.posicao_na_cor == 1
    assert s_novo.duracao_min == 30


def test_todos_cenarios_do_simulador_passam_por_montar_fila_sem_erro():
    from src.painel import montar_fila

    todos = gerar_chamados_simulados(16, semente=7)
    fila = montar_fila(todos, {}, provider="regras", model="")
    assert len(fila) == 16
    assert all(item.texto_mascarado for item in fila)
