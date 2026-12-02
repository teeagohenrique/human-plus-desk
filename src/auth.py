"""Autenticação local e RBAC sobre o SQLite do projeto.

Sem dependências externas: PBKDF2-HMAC-SHA256 da biblioteca padrão, com salt
aleatório por usuário e comparação em tempo constante. Os papéis e as
permissões são os mesmos de `src/seguranca.py`; este módulo não cria um
vocabulário paralelo e chama `verificar_permissao` na checagem.

As contas iniciais vêm de `AUTH_SEED_USUARIOS` (JSON no ambiente). Não há
senha fixa no código nem exibição de credenciais na interface. Sem esse
ambiente, nenhuma conta é criada e o login permanece fechado (fail-closed).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
from dataclasses import dataclass
from typing import cast

from src import seguranca

logger = logging.getLogger(__name__)

SEED_ENV = "AUTH_SEED_USUARIOS"
ITERACOES_PBKDF2 = 120_000
PAPEL_VALIDO = ("analista", "tecnico", "gerente", "admin")
_APELIDOS_PAPEL = {"gestor": "gerente"}

# Permissões granulares alinhadas à matriz de `src/seguranca.py`.
PERMISSAO_ATENDIMENTO = "ver_fila_atendimento"
PERMISSAO_DECISAO = "decidir_chamado"
PERMISSAO_GESTAO = "ver_painel_gestao"
PERMISSAO_TECNICO = "ver_fila_tecnica"


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Sessão autenticada; `papel` é um dos papéis de `src/seguranca.py:19`."""

    username: str
    nome_exibicao: str
    papel: seguranca.Role

    def tem_permissao(self, permissao: str) -> bool:
        """Delega a decisão a `seguranca.verificar_permissao` (macro ou granular)."""
        try:
            seguranca.verificar_permissao(self.papel, self.papel, {permissao})
        except PermissionError:
            return False
        return True


def _gerar_hash_senha(senha: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Devolve ``(hash_hex, salt_hex)`` com PBKDF2-HMAC-SHA256."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    derivada = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES_PBKDF2)
    return derivada.hex(), salt.hex()


# Salt e hash fixos para o PBKDF2 dummy: mesma carga das 120.000 iterações
# quando o usuário não existe ou está inativo, fechando enumeração por tempo.
_SALT_DUMMY = "00" * 16
_HASH_DUMMY, _ = _gerar_hash_senha("senha-dummy", salt_hex=_SALT_DUMMY)


def _usuarios_seed() -> list[dict[str, str]]:
    """Lê e valida `AUTH_SEED_USUARIOS`; nunca registra senhas em log."""
    bruto = os.getenv(SEED_ENV, "").strip()
    if not bruto:
        return []
    try:
        dados = json.loads(bruto)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{SEED_ENV} nao contem JSON valido") from exc
    if not isinstance(dados, list):
        raise ValueError(f"{SEED_ENV} deve ser uma lista de usuarios")

    usuarios: list[dict[str, str]] = []
    for item in dados:
        if not isinstance(item, dict):
            raise ValueError(f"{SEED_ENV}: item de usuario invalido")
        username = str(item.get("username", "")).strip().lower()
        nome_exibicao = str(item.get("nome_exibicao", "")).strip()
        papel_bruto = str(item.get("papel", "")).strip().lower()
        papel = _APELIDOS_PAPEL.get(papel_bruto, papel_bruto)
        senha = str(item.get("senha", ""))
        if not username or not nome_exibicao or papel not in PAPEL_VALIDO or not senha:
            raise ValueError(f"{SEED_ENV}: usuario com campos obrigatorios invalidos")
        usuarios.append(
            {"username": username, "nome_exibicao": nome_exibicao, "papel": papel, "senha": senha}
        )
    return usuarios


def _migrar_check_papel_tecnico(conn: sqlite3.Connection) -> None:
    """Atualiza o CHECK constraint de `usuarios` em bancos antigos para aceitar `tecnico`."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='usuarios'"
    ).fetchone()
    ddl = str(row[0]) if row and row[0] else ""
    if ddl and "'tecnico'" not in ddl:
        conn.execute("DROP TABLE IF EXISTS usuarios_novo")
        conn.execute(
            """
            CREATE TABLE usuarios_novo (
                username TEXT PRIMARY KEY,
                nome_exibicao TEXT NOT NULL,
                papel TEXT NOT NULL CHECK (papel IN ('analista', 'tecnico', 'gerente', 'admin')),
                senha_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                ativo INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            INSERT INTO usuarios_novo (username, nome_exibicao, papel, senha_hash, salt, ativo)
            SELECT username, nome_exibicao, papel, senha_hash, salt, ativo FROM usuarios
            """
        )
        conn.execute("DROP TABLE usuarios")
        conn.execute("ALTER TABLE usuarios_novo RENAME TO usuarios")


def garantir_schema_auth(conn: sqlite3.Connection) -> None:
    """Cria a tabela de usuários e semeia novas contas do `AUTH_SEED_USUARIOS` sem sobrescrever existentes."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            username TEXT PRIMARY KEY,
            nome_exibicao TEXT NOT NULL,
            papel TEXT NOT NULL CHECK (papel IN ('analista', 'tecnico', 'gerente', 'admin')),
            senha_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    _migrar_check_papel_tecnico(conn)

    for usuario in _usuarios_seed():
        existe = conn.execute(
            "SELECT 1 FROM usuarios WHERE username = ?", (usuario["username"],)
        ).fetchone()
        if existe:
            continue
        senha_hash, salt = _gerar_hash_senha(usuario["senha"])
        conn.execute(
            """
            INSERT OR IGNORE INTO usuarios
                (username, nome_exibicao, papel, senha_hash, salt, ativo)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (usuario["username"], usuario["nome_exibicao"], usuario["papel"], senha_hash, salt),
        )
    conn.commit()


def autenticar_usuario(
    conn: sqlite3.Connection, username: str, senha: str
) -> UsuarioAutenticado | None:
    """Valida credenciais e devolve a sessão, ou ``None`` quando inválidas."""
    garantir_schema_auth(conn)
    usuario = username.strip().lower()
    if not usuario or not senha:
        return None

    row = conn.execute(
        """
        SELECT username, nome_exibicao, papel, senha_hash, salt, ativo
        FROM usuarios WHERE username = ?
        """,
        (usuario,),
    ).fetchone()
    if row is None:
        hash_calculado, _ = _gerar_hash_senha(senha, salt_hex=_SALT_DUMMY)
        hmac.compare_digest(hash_calculado, _HASH_DUMMY)
        return None
    db_user, nome_exibicao, papel, db_hash, db_salt, ativo = row

    hash_calculado, _ = _gerar_hash_senha(senha, salt_hex=db_salt)
    if not hmac.compare_digest(hash_calculado, db_hash):
        return None
    if not ativo:
        return None

    return UsuarioAutenticado(
        username=db_user,
        nome_exibicao=nome_exibicao,
        papel=cast(seguranca.Role, papel),
    )
