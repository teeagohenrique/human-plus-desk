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
PAPEL_VALIDO = ("analista", "gerente", "admin")
_APELIDOS_PAPEL = {"gestor": "gerente"}

# Nomes de permissão reusados de `src/seguranca.py:55-59`.
PERMISSAO_ATENDIMENTO = "leitura"
PERMISSAO_DECISAO = "edicao"
PERMISSAO_GESTAO = "geracao"

# Permissões granulares de negócio mapeadas sobre os níveis canônicos de `src/seguranca.py`.
PERMISSOES_GRANULARES: dict[str, str] = {
    "ver_fila_atendimento": PERMISSAO_ATENDIMENTO,
    "consultar_acervo": PERMISSAO_ATENDIMENTO,
    "decidir_chamado": PERMISSAO_DECISAO,
    "ver_painel_gestao": PERMISSAO_GESTAO,
    "calibrar_ia": PERMISSAO_GESTAO,
    "reabrir_chamado": PERMISSAO_GESTAO,
    "ver_finops": PERMISSAO_GESTAO,
}


@dataclass(frozen=True)
class UsuarioAutenticado:
    """Sessão autenticada; `papel` é um dos papéis de `src/seguranca.py:19`."""

    username: str
    nome_exibicao: str
    papel: seguranca.Role

    def tem_permissao(self, permissao: str) -> bool:
        """Delega a decisão a `seguranca.verificar_permissao` (macro ou granular)."""
        permissao_canonica = PERMISSOES_GRANULARES.get(permissao, permissao)
        try:
            seguranca.verificar_permissao(self.papel, self.papel, {permissao_canonica})
        except PermissionError:
            return False
        return True


def _gerar_hash_senha(senha: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Devolve ``(hash_hex, salt_hex)`` com PBKDF2-HMAC-SHA256."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    derivada = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES_PBKDF2)
    return derivada.hex(), salt.hex()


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


def garantir_schema_auth(conn: sqlite3.Connection) -> None:
    """Cria a tabela de usuários e semeia contas quando ela está vazia."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            username TEXT PRIMARY KEY,
            nome_exibicao TEXT NOT NULL,
            papel TEXT NOT NULL CHECK (papel IN ('analista', 'gerente', 'admin')),
            senha_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    total = conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]
    if total:
        conn.commit()
        return

    for usuario in _usuarios_seed():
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
        return None
    db_user, nome_exibicao, papel, db_hash, db_salt, ativo = row
    if not ativo:
        return None

    hash_calculado, _ = _gerar_hash_senha(senha, salt_hex=db_salt)
    if not hmac.compare_digest(hash_calculado, db_hash):
        return None

    return UsuarioAutenticado(
        username=db_user,
        nome_exibicao=nome_exibicao,
        papel=cast(seguranca.Role, papel),
    )
