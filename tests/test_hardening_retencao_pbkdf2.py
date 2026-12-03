"""Testes de hardening: retenção LGPD na tabela eventos (SQLite) e PBKDF2 versionado 600k."""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta

import pytest

from src import auth, repositorio


def test_pbkdf2_versionado_600k_e_rehash_transparente_de_hash_legado(monkeypatch):
    senha_marina = secrets.token_urlsafe(12)
    senha_lucas = secrets.token_urlsafe(12)
    salt_legado = secrets.token_bytes(16)
    hash_legado = hashlib.pbkdf2_hmac(
        "sha256", senha_marina.encode("utf-8"), salt_legado, auth.ITERACOES_PBKDF2_LEGADO
    ).hex()

    monkeypatch.setenv(
        auth.SEED_ENV,
        json.dumps([
            {"username": "lucas", "nome_exibicao": "Lucas", "papel": "tecnico", "senha": senha_lucas},
        ]),
    )

    with closing(sqlite3.connect(":memory:")) as conn:
        auth.garantir_schema_auth(conn)
        # 1. Novo usuário nasce no padrão OWASP 600k versionado
        row_lucas = conn.execute(
            "SELECT senha_hash FROM usuarios WHERE username = 'lucas'"
        ).fetchone()
        assert row_lucas[0].startswith("pbkdf2_sha256$600000$")

        # 2. Insere conta legada (120k sem prefixo) e testa senha errada (não faz rehash)
        conn.execute(
            "INSERT INTO usuarios VALUES ('marina', 'Marina', 'analista', ?, ?, 1)",
            (hash_legado, salt_legado.hex()),
        )
        conn.commit()
        assert auth.autenticar_usuario(conn, "marina", "senha-errada") is None
        row_antes = conn.execute(
            "SELECT senha_hash FROM usuarios WHERE username = 'marina'"
        ).fetchone()
        assert row_antes[0] == hash_legado

        # 3. Login válido com hash legado autentica e faz rehash transparente para 600k
        sessao = auth.autenticar_usuario(conn, "marina", senha_marina)
        assert sessao is not None and sessao.username == "marina"
        row_depois = conn.execute(
            "SELECT senha_hash FROM usuarios WHERE username = 'marina'"
        ).fetchone()
        assert row_depois[0].startswith("pbkdf2_sha256$600000$")

        # 4. Login seguinte já usa o novo hash 600k com sucesso
        sessao2 = auth.autenticar_usuario(conn, "marina", senha_marina)
        assert sessao2 is not None and sessao2.username == "marina"


def test_expurgar_eventos_antigos_respeita_janela_e_preserva_outbox_pendente(tmp_path):
    db = tmp_path / "retencao.db"
    repositorio.init_db(db)
    agora = datetime(2026, 12, 3, 18, 0, tzinfo=UTC)
    antigo = (agora - timedelta(days=120)).isoformat()
    recente = (agora - timedelta(days=5)).isoformat()

    with closing(repositorio.conectar(db)) as conn, conn:
        conn.execute(
            "INSERT INTO eventos (chamado_id, acao, agente, criado_em, detalhes, jsonl_exportado) "
            "VALUES ('C01', 'decisao', 'marina', ?, '{}', 1)",
            (antigo,),
        )
        conn.execute(
            "INSERT INTO eventos (chamado_id, acao, agente, criado_em, detalhes, jsonl_exportado) "
            "VALUES ('C01', 'decisao', 'marina', ?, '{}', 0)",
            (antigo,),
        )
        conn.execute(
            "INSERT INTO eventos (chamado_id, acao, agente, criado_em, detalhes, jsonl_exportado) "
            "VALUES ('C01', 'decisao', 'marina', ?, '{}', 1)",
            (recente,),
        )

    removidos = repositorio.expurgar_eventos_antigos(dias_retencao=90, agora=agora, caminho=db)
    assert removidos == 1
    restantes = repositorio.eventos(db, chamado_id="C01")
    assert len(restantes) == 2
    assert any(e["jsonl_exportado"] == 0 for e in restantes)
    assert any(e["criado_em"] == recente for e in restantes)

    with pytest.raises(ValueError):
        repositorio.expurgar_eventos_antigos(dias_retencao=0, agora=agora, caminho=db)
