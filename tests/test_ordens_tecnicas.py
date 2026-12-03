"""Persistência, LGPD e auditoria das ordens técnicas (PR A).

A ordem técnica tem ciclo próprio (`pendente`/`concluida`), separado do status
do ticket. Estes testes provam que ela sobrevive ao restart, que reenfileirar
não sobrescreve uma ordem concluída e que a máscara roda antes da gravação.
"""
from __future__ import annotations

import json
from contextlib import closing
from unittest.mock import patch

import pytest

from src import repositorio
from src.calibracao import avaliar
from src.drift_curadoria import avaliar_drift
from src.painel import metricas
from src.percepcao import LEITURAS
from src.ui_rafael import resumo_operacao_tecnica

CHAMADO = "Olá Carlos Souza, CPF 123.456.789-09, tel (11) 99876-5432"
DADOS_CRUS = ("Carlos Souza", "123.456.789-09", "(11) 99876-5432")


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "human_desk.db"
    repositorio.init_db(caminho)
    return caminho


def _encaminhar(caminho, chamado_id: str = "C01", **campos):
    dados = {
        "modalidade": "suporte_orientado",
        "urgencia": "alta",
        "agente": "marina",
        "janela_prevista": "10:00 até 10:30",
        "leitura": "pressa_prazo",
        "nota_interna": "Financeiro aguardando retorno",
        "topico_id": "T01",
        "passos_sugeridos": ["Confirmar andar", "Gerar PDF alternativo"],
    }
    dados.update(campos)
    repositorio.registrar_ordem_tecnica(chamado_id, caminho=caminho, **dados)


def _contar(caminho, tabela: str) -> int:
    with closing(repositorio.conectar(caminho)) as conn:
        return int(conn.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0])


def test_ordem_persiste_para_nova_conexao_e_traz_relato_do_ticket(db):
    _encaminhar(db)

    ordens = repositorio.listar_ordens_tecnicas(db)

    assert len(ordens) == 1
    ordem = ordens[0]
    assert ordem["chamado_id"] == "C01"
    assert ordem["status"] == "pendente"
    assert ordem["modalidade"] == "suporte_orientado"
    assert ordem["passos_sugeridos"] == ["Confirmar andar", "Gerar PDF alternativo"]
    assert ordem["passos_selecionados"] == []
    assert ordem["criado_por"] == "marina"
    # O relato não é duplicado na tabela de ordens: vem do JOIN com tickets.
    assert ordem["texto_mascarado"] == repositorio.estado(caminho=db)["C01"]["texto_mascarado"]


def test_reenfileirar_ordem_pendente_atualiza_sem_duplicar(db):
    _encaminhar(db, urgencia="baixa")
    criado_em = repositorio.listar_ordens_tecnicas(db)[0]["criado_em"]

    _encaminhar(db, urgencia="media", janela_prevista="14:00 até 14:30")

    ordens = repositorio.listar_ordens_tecnicas(db)
    assert len(ordens) == 1
    assert ordens[0]["urgencia"] == "media"
    assert ordens[0]["janela_prevista"] == "14:00 até 14:30"
    assert ordens[0]["criado_em"] == criado_em


def test_reenfileirar_ordem_concluida_nao_sobrescreve(db):
    _encaminhar(db)
    repositorio.registrar_conclusao_tecnica(
        "C01", "lucas", "Orientação validada.", caminho=db
    )

    _encaminhar(db, urgencia="baixa", nota_interna="tentativa de reenfileirar")

    ordem = repositorio.listar_ordens_tecnicas(db)[0]
    assert ordem["status"] == "concluida"
    assert ordem["urgencia"] == "alta"
    assert ordem["concluida_por"] == "lucas"
    assert ordem["orientacao_tecnica"] == "Orientação validada."


def test_conclusao_grava_status_autoria_timestamp_e_passos(db):
    _encaminhar(db)

    repositorio.registrar_conclusao_tecnica(
        "C01",
        "lucas",
        "Passos de orientação técnica validados.",
        passos_selecionados=["Confirmar andar"],
        caminho=db,
    )

    ordem = repositorio.listar_ordens_tecnicas(db)[0]
    assert ordem["status"] == "concluida"
    assert ordem["concluida_por"] == "lucas"
    assert ordem["concluida_em"]
    assert ordem["orientacao_tecnica"] == "Passos de orientação técnica validados."
    assert ordem["passos_selecionados"] == ["Confirmar andar"]


def test_conclusao_exige_ordem_existente_agente_e_texto(db):
    with pytest.raises(KeyError, match="ordem técnica não encontrada"):
        repositorio.registrar_conclusao_tecnica("C99", "lucas", "Texto.", caminho=db)

    with pytest.raises(ValueError, match="agente"):
        repositorio.registrar_conclusao_tecnica("C99", "   ", "Texto.", caminho=db)

    _encaminhar(db)
    with pytest.raises(ValueError, match="orientação técnica"):
        repositorio.registrar_conclusao_tecnica("C01", "lucas", "   ", caminho=db)


def test_segunda_conclusao_falha_sem_evento_duplicado(db):
    _encaminhar(db)
    repositorio.registrar_conclusao_tecnica("C01", "lucas", "Primeira.", caminho=db)

    with pytest.raises(ValueError, match="já concluída"):
        repositorio.registrar_conclusao_tecnica("C01", "lucas", "Segunda.", caminho=db)

    eventos = [e for e in repositorio.eventos(db, "C01") if e["acao"] == "conclusao_tecnica"]
    assert len(eventos) == 1
    assert repositorio.listar_ordens_tecnicas(db)[0]["orientacao_tecnica"] == "Primeira."


def test_evento_de_conclusao_sai_no_jsonl_pelo_outbox(db, tmp_path):
    log = tmp_path / "painel_log.jsonl"
    _encaminhar(db)
    repositorio.registrar_conclusao_tecnica(
        "C01", "lucas", "Orientação para o cliente.", caminho=db
    )

    assert repositorio.exportar_auditoria_pendente(log, db) == 1
    assert repositorio.exportar_auditoria_pendente(log, db) == 0

    registros = [json.loads(linha) for linha in log.read_text(encoding="utf-8").splitlines()]
    assert len(registros) == 1
    assert registros[0]["saida"]["acao"] == "conclusao_tecnica"
    assert registros[0]["decisao_analista"] == "concluiu_tecnico"
    assert registros[0]["agente"] == "lucas"
    assert registros[0]["texto_final"] == "Orientação para o cliente."


def test_nota_e_orientacao_nao_chegam_cruas_ao_sqlite_nem_ao_jsonl(db, tmp_path):
    log = tmp_path / "painel_log.jsonl"
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        _encaminhar(db, nota_interna=CHAMADO)
        repositorio.registrar_conclusao_tecnica("C01", "lucas", CHAMADO, caminho=db)
        repositorio.exportar_auditoria_pendente(log, db)

    with closing(repositorio.conectar(db)) as conn:
        ordens = [dict(r) for r in conn.execute("SELECT * FROM ordens_tecnicas")]
        eventos = [dict(r) for r in conn.execute("SELECT * FROM eventos")]
    armazenado = json.dumps([ordens, eventos], ensure_ascii=False, default=str)
    exportado = log.read_text(encoding="utf-8")
    for dado in DADOS_CRUS:
        assert dado not in armazenado, dado
        assert dado not in exportado, dado


def test_kpi_do_rafael_reflete_conclusao_lida_do_banco(db):
    _encaminhar(db, chamado_id="C01", urgencia="alta")
    _encaminhar(db, chamado_id="C02", urgencia="baixa", modalidade="atendimento_presencial")
    repositorio.registrar_conclusao_tecnica("C02", "lucas", "Visita concluída.", caminho=db)

    resumo = resumo_operacao_tecnica(repositorio.listar_ordens_tecnicas(db))

    assert resumo["total"] == 2
    assert resumo["pendentes"] == 1
    assert resumo["concluidas"] == 1
    assert resumo["criticas_pendentes"] == 1
    assert resumo["presenciais"] == 1
    assert resumo["taxa_conclusao"] == 0.5
    assert resumo["ordens"][-1]["concluida_por"] == "lucas"


def test_resetar_simulacao_remove_ordens_pelo_cascade(db):
    chamado_id = next(iter(repositorio.estado(repositorio.DATASET_FILA, db)))
    _encaminhar(db, chamado_id=chamado_id)
    assert _contar(db, "ordens_tecnicas") == 1

    repositorio.resetar_simulacao(
        [{"id": "NOVO1", "texto": "Impressora sem papel no terceiro andar."}], db
    )

    # COUNT direto prova o CASCADE: o JOIN do listar esconderia uma ordem órfã.
    assert _contar(db, "ordens_tecnicas") == 0
    assert repositorio.listar_ordens_tecnicas(db) == []


def test_conclusao_tecnica_nao_altera_metricas_calibracao_nem_drift(db, tmp_path):
    log = tmp_path / "painel_log.jsonl"
    payload_decisao = {
        "agente": "analista",
        "usuario": "marina",
        "saida": {"urgencia": "media", "intencao": "acesso", "leitura": "pressa_prazo"},
        "decisao_analista": "aprovou",
        "texto_final": "Resposta inicial ao cliente.",
    }
    repositorio.registrar_decisao(
        "C01", "aprovou", "Resposta inicial ao cliente.", "marina",
        payload_auditoria=payload_decisao, caminho=db,
    )
    _encaminhar(db)
    repositorio.registrar_conclusao_tecnica("C01", "lucas", "Orientação técnica.", caminho=db)
    repositorio.exportar_auditoria_pendente(log, db)

    from src.auditoria import ler

    eventos = ler(log)
    assert len(eventos) == 2

    # A conclusão tem agente "lucas": não entra na conta da analista.
    met = metricas(eventos)
    assert met["total"] == 1
    assert met["decisoes"]["aprovou"] == 1
    assert avaliar(eventos, LEITURAS)["respostas"] == 1
    assert avaliar_drift(eventos).total_decisoes == 1


def test_conclusao_tecnica_mascara_pii_no_corpo_e_preserva_assinatura_institucional(db):
    _encaminhar(db)
    texto_com_pii_e_assinatura = (
        "Passos validados para o caso do CPF 123.456.789-00 (joao@empresa.com).\n"
        "- Reiniciar o equipamento.\n\n"
        "Atenciosamente,\nLucas — Suporte Técnico Orientado | Human + Desk"
    )
    repositorio.registrar_conclusao_tecnica("C01", "lucas", texto_com_pii_e_assinatura, caminho=db)

    ordens = repositorio.listar_ordens_tecnicas(db)
    gravada = ordens[0]["orientacao_tecnica"]
    assert "123.456.789-00" not in gravada
    assert "joao@empresa.com" not in gravada
    assert "Atenciosamente,\nLucas — Suporte Técnico Orientado | Human + Desk" in gravada
