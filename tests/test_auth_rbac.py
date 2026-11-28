"""Autenticação local e RBAC alinhados a `src/seguranca.py`.

As senhas dos testes são geradas no próprio teste: nenhuma credencial fixa
fica no código e nada é impresso na saída.
"""
import json
import secrets
import sqlite3

import pytest

from src.auth import (
    PERMISSAO_ATENDIMENTO,
    PERMISSAO_DECISAO,
    PERMISSAO_GESTAO,
    UsuarioAutenticado,
    autenticar_usuario,
    garantir_schema_auth,
)


def _semear(monkeypatch: pytest.MonkeyPatch, papel: str = "analista") -> tuple[str, str]:
    senha = secrets.token_urlsafe(12)
    monkeypatch.setenv(
        "AUTH_SEED_USUARIOS",
        json.dumps(
            [{
                "username": "usuario_teste",
                "nome_exibicao": "Usuario de teste",
                "papel": papel,
                "senha": senha,
            }]
        ),
    )
    return "usuario_teste", senha


def test_autenticacao_valida_e_senha_errada(monkeypatch: pytest.MonkeyPatch) -> None:
    usuario, senha = _semear(monkeypatch)
    with sqlite3.connect(":memory:") as conn:
        sessao = autenticar_usuario(conn, usuario, senha)
        assert sessao is not None
        assert sessao.username == usuario
        assert sessao.papel == "analista"
        assert autenticar_usuario(conn, usuario, secrets.token_urlsafe(12)) is None
        assert autenticar_usuario(conn, "inexistente", senha) is None


def test_rbc_separacao_por_papel() -> None:
    analista = UsuarioAutenticado("ana", "Ana", "analista")
    gerente = UsuarioAutenticado("ges", "Gestor", "gerente")

    assert analista.tem_permissao(PERMISSAO_ATENDIMENTO) is True
    assert analista.tem_permissao(PERMISSAO_DECISAO) is True
    assert analista.tem_permissao(PERMISSAO_GESTAO) is False
    assert gerente.tem_permissao(PERMISSAO_GESTAO) is True


def test_sem_seed_nao_cria_conta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTH_SEED_USUARIOS", raising=False)
    with sqlite3.connect(":memory:") as conn:
        garantir_schema_auth(conn)
        total = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
        assert total == 0
        assert autenticar_usuario(conn, "qualquer", "qualquer") is None


def test_seed_invalido_e_recusado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_SEED_USUARIOS", '[{"username": "x"}]')
    with sqlite3.connect(":memory:") as conn, pytest.raises(ValueError, match="AUTH_SEED_USUARIOS"):
        garantir_schema_auth(conn)
