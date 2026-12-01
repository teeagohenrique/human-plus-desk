"""Máscara única na gravação: SQLite, JSONL e reconciliação.

Dados 100% fictícios. O objetivo é provar que nenhum texto cru chega ao
armazenamento, inclusive quando o NER falha.
"""
import json
from contextlib import closing
from unittest.mock import patch

import pytest

from src import auditoria, repositorio
from src.mascara import PLACEHOLDER_OMITIDO

CHAMADO = "Olá Carlos Souza, CPF 123.456.789-09, tel (11) 99876-5432"
DOCUMENTO = "RG 12.345.678-9"
CREDENCIAL = "minha senha é Abc@2026"
DADOS_CRUS = (CHAMADO, DOCUMENTO, CREDENCIAL)

PAYLOAD = {
    "agente": "analista",
    "saida": {"urgencia": "media", "intencao": "acesso", "leitura_livre": CHAMADO},
    "decisao_analista": "editou",
    "texto_final": CHAMADO,
}


@pytest.fixture
def db(tmp_path):
    caminho = tmp_path / "human_desk.db"
    repositorio.init_db(caminho)
    return caminho


@pytest.fixture
def log(tmp_path):
    return tmp_path / "painel_log.jsonl"


def _sem_dados_cruos(valor):
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)
    for dado in DADOS_CRUS:
        assert dado not in texto, dado


def _colunas_texto(caminho, tabela, chamado_id):
    with closing(repositorio.conectar(caminho)) as conn, conn:
        linhas = conn.execute(
            f"SELECT * FROM {tabela} WHERE chamado_id = ?", (chamado_id,)
        ).fetchall()
    return [dict(linha) for linha in linhas]


def _detalhes_com_texto_livre():
    return {
        "leitura_livre": CHAMADO,
        "rascunho_ia": CHAMADO,
        "trechos": [{"sinal": "urgencia", "trecho": DOCUMENTO}],
        "hipoteses": [{
            "hipotese": DOCUMENTO,
            "confianca": 0.8,
            "evidencias": [{"sinal": "acesso", "trecho": CREDENCIAL}],
        }],
        "resposta_anterior": DOCUMENTO,
    }


def test_registrar_decisao_mascara_todas_as_colunas_de_texto(db):
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        repositorio.registrar_decisao(
            "C01", "editou", CHAMADO, "Marina",
            detalhes=_detalhes_com_texto_livre(),
            payload_auditoria=PAYLOAD,
            caminho=db,
        )

    ticket = repositorio.estado(caminho=db)["C01"]
    _sem_dados_cruos(ticket["resposta_final"])
    for evento in _colunas_texto(db, "eventos", "C01"):
        _sem_dados_cruos(evento["detalhes"])
        _sem_dados_cruos(evento["payload_auditoria"])


def test_reconciliar_respostas_mascara_texto_vindo_do_jsonl(tmp_path, db, monkeypatch):
    monkeypatch.setattr(repositorio, "RAIZ", tmp_path)
    caminho_log = tmp_path / "data" / "painel_log.jsonl"
    caminho_log.parent.mkdir()
    caminho_log.write_text(json.dumps({
        "chamado_id": "C01",
        "texto_final": CHAMADO,
        "quando": "2026-11-29T12:00:00+00:00",
    }, ensure_ascii=False) + "\n", encoding="utf-8")

    with closing(repositorio.conectar(db)) as conn, conn:
        conn.execute(
            "UPDATE tickets SET status = 'concluido', resposta_final = NULL WHERE id = 'C01'"
        )
    with (
        patch("src.mascara._nomes_por_ner", return_value=([], True)),
        closing(repositorio.conectar(db)) as conn,
        conn,
    ):
        repositorio._reconciliar_respostas(conn, {"C01"})

    _sem_dados_cruos(repositorio.estado(caminho=db)["C01"]["resposta_final"])


def test_auditoria_registrar_mascara_texto_final_e_saida(log):
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        auditoria.registrar(
            log, "C01", "analista",
            {"urgencia": "media", "leitura_livre": CHAMADO},
            decisao="editou", texto_final=CHAMADO,
        )
    _sem_dados_cruos(log.read_text(encoding="utf-8"))
    assert auditoria.ler(log)[0]["saida"]["urgencia"] == "media"


def test_auditoria_registrar_payload_mascara_evento(log):
    evento = {
        "quando": "2026-11-29T12:00:00+00:00",
        "chamado_id": "C01",
        "agente": "analista",
        "saida": {"urgencia": "media", "leitura_livre": CHAMADO},
        "decisao_analista": "editou",
        "texto_final": DOCUMENTO,
        "evento_db_id": 1,
    }
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        assert auditoria.registrar_payload(log, evento) is True
    _sem_dados_cruos(log.read_text(encoding="utf-8"))


def test_exportar_auditoria_pendente_mascara_payload(db, log):
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        repositorio.registrar_decisao(
            "C01", "editou", CHAMADO, "Marina",
            detalhes=_detalhes_com_texto_livre(),
            payload_auditoria=PAYLOAD,
            caminho=db,
        )
        repositorio.exportar_auditoria_pendente(log, db)

    _sem_dados_cruos(log.read_text(encoding="utf-8"))


def test_ner_indisponivel_omite_texto_em_sqlite_e_jsonl(db, log):
    with patch("src.mascara._nomes_por_ner", return_value=([], False)):
        repositorio.registrar_decisao(
            "C01", "editou", CHAMADO, "Marina",
            detalhes={"leitura_livre": CHAMADO},
            payload_auditoria=PAYLOAD,
            caminho=db,
        )
        repositorio.exportar_auditoria_pendente(log, db)
        auditoria.registrar(
            log, "C02", "analista", {"leitura_livre": CHAMADO},
            decisao="editou", texto_final=DOCUMENTO,
        )

    ticket = repositorio.estado(caminho=db)["C01"]
    assert ticket["resposta_final"] == PLACEHOLDER_OMITIDO
    for evento in _colunas_texto(db, "eventos", "C01"):
        assert PLACEHOLDER_OMITIDO in json.dumps(evento, ensure_ascii=False)
    for evento in auditoria.ler(log):
        _sem_dados_cruos(evento)
        if evento["chamado_id"] == "C02":
            assert evento["texto_final"] == PLACEHOLDER_OMITIDO


def test_idempotencia_da_mascara_na_gravacao(log):
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        for chamado_id in ("C01", "C02"):
            auditoria.registrar(
                log, chamado_id, "analista",
                {"leitura_livre": CHAMADO},
                decisao="editou", texto_final=CHAMADO,
            )
    primeiro, segundo = auditoria.ler(log)
    assert primeiro["texto_final"] != CHAMADO
    assert primeiro["texto_final"] == segundo["texto_final"]
    assert primeiro["saida"]["leitura_livre"] == segundo["saida"]["leitura_livre"]
