"""Autenticação local e RBAC alinhados a `src/seguranca.py`.

As senhas dos testes são geradas no próprio teste: nenhuma credencial fixa
fica no código e nada é impresso na saída.
"""
import json
import secrets
import sqlite3
from contextlib import closing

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
    with closing(sqlite3.connect(":memory:")) as conn, conn:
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
    with closing(sqlite3.connect(":memory:")) as conn, conn:
        garantir_schema_auth(conn)
        total = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
        assert total == 0
        assert autenticar_usuario(conn, "qualquer", "qualquer") is None


def test_seed_invalido_e_recusado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_SEED_USUARIOS", '[{"username": "x"}]')
    with closing(sqlite3.connect(":memory:")) as conn, conn, pytest.raises(ValueError, match="AUTH_SEED_USUARIOS"):
        garantir_schema_auth(conn)


def test_usuario_inativo_e_bloqueado_no_login(monkeypatch: pytest.MonkeyPatch) -> None:
    usuario, senha = _semear(monkeypatch, papel="analista")
    with closing(sqlite3.connect(":memory:")) as conn, conn:
        garantir_schema_auth(conn)
        conn.execute("UPDATE usuarios SET ativo = 0 WHERE username = ?", (usuario,))
        conn.commit()
        assert autenticar_usuario(conn, usuario, senha) is None


def test_permissoes_granulares_e_apelido_gestor(monkeypatch: pytest.MonkeyPatch) -> None:
    usuario, senha = _semear(monkeypatch, papel="gestor")
    with closing(sqlite3.connect(":memory:")) as conn, conn:
        sessao = autenticar_usuario(conn, usuario, senha)
        assert sessao is not None
        assert sessao.papel == "gerente"

    analista = UsuarioAutenticado("ana", "Ana", "analista")
    for perm in ("ver_fila_atendimento", "consultar_acervo", "decidir_chamado"):
        assert analista.tem_permissao(perm) is True
    for perm in ("ver_painel_gestao", "calibrar_ia", "reabrir_chamado", "ver_finops"):
        assert analista.tem_permissao(perm) is False
        assert sessao.tem_permissao(perm) is True


def test_pbkdf2_roda_para_usuario_inexistente_e_inativo(monkeypatch: pytest.MonkeyPatch) -> None:
    """Regressão do PR #9: ausência e inatividade não podem encurtar o PBKDF2."""
    from src import auth

    usuario, senha = _semear(monkeypatch)
    with closing(sqlite3.connect(":memory:")) as conn, conn:
        garantir_schema_auth(conn)  # semeia fora da contabilização
        salts_vistos: list[str | None] = []
        hash_original = auth._gerar_hash_senha

        def contabilizar(senha_informada: str, salt_hex: str | None = None):
            salts_vistos.append(salt_hex)
            return hash_original(senha_informada, salt_hex=salt_hex)

        monkeypatch.setattr(auth, "_gerar_hash_senha", contabilizar)

        assert autenticar_usuario(conn, "inexistente", senha) is None
        assert salts_vistos == [auth._SALT_DUMMY]

        conn.execute("UPDATE usuarios SET ativo = 0 WHERE username = ?", (usuario,))
        conn.commit()
        salts_vistos.clear()
        assert autenticar_usuario(conn, usuario, senha) is None
        assert len(salts_vistos) == 1
        salt_db = conn.execute(
            "SELECT salt FROM usuarios WHERE username = ?", (usuario,)
        ).fetchone()[0]
        assert salts_vistos == [salt_db]
