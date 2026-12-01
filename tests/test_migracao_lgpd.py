"""Migração de registros antigos: dry-run por padrão e backup antes de aplicar.

Dados 100% fictícios. Nenhum arquivo do repositório é tocado pelos testes.
"""
import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest

from src import repositorio
from src.mascara import PLACEHOLDER_OMITIDO
from src.migracao_lgpd import migrar

CHAMADO = "Olá Carlos Souza, CPF 123.456.789-09, tel (11) 99876-5432"
DOCUMENTO = "RG 12.345.678-9"


@pytest.fixture
def origem(tmp_path):
    caminho_db = tmp_path / "antigo.db"
    repositorio.init_db(caminho_db)
    with closing(repositorio.conectar(caminho_db)) as conn, conn:
        conn.execute(
            "UPDATE tickets SET texto_mascarado = ?, resposta_final = ? WHERE id = 'C01'",
            (CHAMADO, CHAMADO),
        )
        conn.execute(
            "INSERT INTO eventos "
            "(chamado_id, acao, agente, criado_em, detalhes, jsonl_exportado, payload_auditoria) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                "C01", "decisao", "Marina", "2026-11-29T12:00:00+00:00",
                json.dumps({"leitura_livre": CHAMADO}, ensure_ascii=False),
                1,
                json.dumps({"texto_final": DOCUMENTO}, ensure_ascii=False),
            ),
        )
    caminho_log = tmp_path / "painel_log.jsonl"
    caminho_log.write_text(json.dumps({
        "chamado_id": "C01",
        "agente": "analista",
        "saida": {"leitura_livre": CHAMADO},
        "decisao_analista": "editou",
        "texto_final": CHAMADO,
    }, ensure_ascii=False) + "\n", encoding="utf-8")
    backup = tmp_path / "_backup"
    return caminho_db, (caminho_log,), backup


def _sem_dados_cruos(valor):
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)
    assert CHAMADO not in texto
    assert DOCUMENTO not in texto


def test_dry_run_nao_altera_nada(origem):
    caminho_db, logs, backup = origem
    antes_db = caminho_db.read_bytes()
    antes_log = logs[0].read_bytes()

    relatorio = migrar(caminho_db, logs, backup, aplicar=False)

    assert relatorio.total > 0
    assert caminho_db.read_bytes() == antes_db
    assert logs[0].read_bytes() == antes_log
    assert not backup.exists()


def test_aplicar_mascara_e_cria_backup(origem):
    caminho_db, logs, backup = origem

    relatorio = migrar(caminho_db, logs, backup, aplicar=True)

    assert relatorio.total > 0
    assert len(relatorio.backups) == 2
    assert all(arquivo.exists() for arquivo in relatorio.backups)

    copia_db = next(p for p in relatorio.backups if p.suffix == ".db")
    with closing(sqlite3.connect(copia_db)) as copia:
        preservado = copia.execute(
            "SELECT texto_mascarado FROM tickets WHERE id = 'C01'"
        ).fetchone()[0]
    assert preservado == CHAMADO

    with closing(repositorio.conectar(caminho_db)) as conn, conn:
        ticket = conn.execute(
            "SELECT texto_mascarado, resposta_final, resolvido_por FROM tickets WHERE id = 'C01'"
        ).fetchone()
        evento = conn.execute("SELECT detalhes, payload_auditoria, agente FROM eventos WHERE id = 1").fetchone()
    _sem_dados_cruos(ticket["texto_mascarado"])
    _sem_dados_cruos(ticket["resposta_final"])
    _sem_dados_cruos(evento["detalhes"])
    _sem_dados_cruos(evento["payload_auditoria"])
    assert ticket["resolvido_por"] is None
    assert evento["agente"] == "Marina"

    _sem_dados_cruos(logs[0].read_text(encoding="utf-8"))


def test_segunda_aplicacao_e_sem_alteracao(origem):
    caminho_db, logs, backup = origem
    primeira = migrar(caminho_db, logs, backup, aplicar=True)
    segunda = migrar(caminho_db, logs, backup, aplicar=True)

    assert primeira.total > 0
    assert segunda.total == 0
    assert len(segunda.backups) == 0


def test_ner_indisponivel_nao_apaga_texto(origem):
    caminho_db, logs, backup = origem
    with patch("src.mascara._nomes_por_ner", return_value=([], False)):
        relatorio = migrar(caminho_db, logs, backup, aplicar=True)

    assert relatorio.total > 0
    with closing(repositorio.conectar(caminho_db)) as conn, conn:
        texto = conn.execute(
            "SELECT texto_mascarado FROM tickets WHERE id = 'C01'"
        ).fetchone()["texto_mascarado"]
    assert PLACEHOLDER_OMITIDO not in texto
    _sem_dados_cruos(texto)


def test_mascara_json_preserva_vazio_e_json_invalido():
    from src.migracao_lgpd import _mascara_json

    assert _mascara_json(None) == (None, False)
    assert _mascara_json("") == ("", False)
    assert _mascara_json("{json quebrado") == ("{json quebrado", False)


def test_planejar_jsonl_lida_com_ausente_vazio_invalido_e_nao_objeto(tmp_path):
    from src.migracao_lgpd import Relatorio, _planejar_jsonl

    relatorio = Relatorio()
    assert _planejar_jsonl(tmp_path / "inexistente.jsonl", relatorio) is None

    caminho = tmp_path / "misto.jsonl"
    caminho.write_text(
        "\n"
        "{linha invalida\n"
        '["lista", "nao", "objeto"]\n'
        + json.dumps({"chamado_id": "C01", "texto_final": CHAMADO}, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    resultado = _planejar_jsonl(caminho, relatorio)
    assert resultado is not None
    assert relatorio.linhas_jsonl == 1
    linhas = resultado.splitlines()
    assert linhas[0] == ""
    assert linhas[1] == "{linha invalida"
    assert linhas[2] == '["lista", "nao", "objeto"]'
    _sem_dados_cruos(linhas[3])


def test_cli_main_exibe_dry_run_e_aplicado_com_backups(tmp_path, monkeypatch, capsys):
    from src import migracao_lgpd
    from src.migracao_lgpd import Relatorio

    backup_falso = tmp_path / "human_desk.bak.db"
    chamadas: list[bool] = []

    def _migrar_falso(*, aplicar: bool = False) -> Relatorio:
        chamadas.append(aplicar)
        return Relatorio(
            textos_mascarados=1,
            respostas_finais=2,
            detalhes_eventos=3,
            payloads_eventos=4,
            linhas_jsonl=5,
            backups=[backup_falso] if aplicar else [],
        )

    monkeypatch.setattr(migracao_lgpd, "migrar", _migrar_falso)

    assert migracao_lgpd.main([]) == 0
    saida_dry = capsys.readouterr().out
    assert "Modo: DRY-RUN" in saida_dry
    assert "Total de alterações: 15" in saida_dry
    assert "Backup:" not in saida_dry

    assert migracao_lgpd.main(["--aplicar"]) == 0
    saida_aplicado = capsys.readouterr().out
    assert "Modo: APLICADO" in saida_aplicado
    assert f"Backup: {backup_falso}" in saida_aplicado
    assert chamadas == [False, True]
