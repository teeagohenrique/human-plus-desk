"""Migração pontual de registros antigos para a máscara única do projeto.

O modo padrão é `dry-run`: o SQLite é aberto em `mode=ro` e nada é escrito.
Com `--aplicar`, os originais são preservados em `data/_backup` antes de
qualquer alteração (o banco via API do SQLite, para incluir transações no WAL).

Escopo deliberado:
- SQLite: `tickets.texto_mascarado`, `tickets.resposta_final`,
  `eventos.detalhes` e `eventos.payload_auditoria`;
- JSONL: chaves de texto livre conhecidas, preservando linhas inválidas;
- fora do escopo: ids, enums, `agente`, `resolvido_por` e `origem_*`.

A migração usa `exigir_ner=False`: ela acrescenta máscaras ao texto histórico
sem apagar registros quando o NER está indisponível. A gravação corrente
continua fail-closed (`exigir_ner=True`).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import shutil
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from src import repositorio
from src.mascara import mascarar_campos_livres, mascarar_texto_livre

RAIZ = Path(__file__).resolve().parent.parent
DB_PATH = RAIZ / "human_desk.db"
LOG_PATHS = (RAIZ / "data" / "painel_log.jsonl", RAIZ / "data" / "auditoria.jsonl")
BACKUP_DIR = RAIZ / "data" / "_backup"

logger = logging.getLogger(__name__)


@dataclass
class Relatorio:
    """Contagem do que mudaria ou mudou, por origem."""

    textos_mascarados: int = 0
    respostas_finais: int = 0
    detalhes_eventos: int = 0
    payloads_eventos: int = 0
    linhas_jsonl: int = 0
    backups: list[Path] = field(default_factory=list)

    @property
    def total(self) -> int:
        return (
            self.textos_mascarados + self.respostas_finais
            + self.detalhes_eventos + self.payloads_eventos
            + self.linhas_jsonl
        )


def _mascara_json(texto: str | None) -> tuple[str | None, bool]:
    """Mascara um campo JSON serializado; devolve `(valor, mudou)`."""
    if not texto:
        return texto, False
    try:
        original = json.loads(texto)
    except json.JSONDecodeError:
        return texto, False
    mascarado = mascarar_campos_livres(original, exigir_ner=False)
    if mascarado == original:
        return texto, False
    return json.dumps(mascarado, ensure_ascii=False), True


def _planejar_db(conn: sqlite3.Connection, relatorio: Relatorio) -> list[tuple[str, tuple]]:
    """Lê o banco e devolve os UPDATEs necessários, sem escrever nada."""
    conn.row_factory = sqlite3.Row
    alteracoes: list[tuple[str, tuple]] = []

    for linha in conn.execute("SELECT id, texto_mascarado, resposta_final FROM tickets").fetchall():
        texto = mascarar_texto_livre(linha["texto_mascarado"], exigir_ner=False)
        resposta = mascarar_texto_livre(linha["resposta_final"], exigir_ner=False)
        if texto == linha["texto_mascarado"] and resposta == linha["resposta_final"]:
            continue
        relatorio.textos_mascarados += int(texto != linha["texto_mascarado"])
        relatorio.respostas_finais += int(resposta != linha["resposta_final"])
        alteracoes.append((
            "UPDATE tickets SET texto_mascarado = ?, resposta_final = ? WHERE id = ?",
            (texto, resposta, linha["id"]),
        ))

    for linha in conn.execute(
        "SELECT id, detalhes, payload_auditoria FROM eventos"
    ).fetchall():
        detalhes, mudou_detalhes = _mascara_json(linha["detalhes"])
        payload, mudou_payload = _mascara_json(linha["payload_auditoria"])
        if not mudou_detalhes and not mudou_payload:
            continue
        relatorio.detalhes_eventos += int(mudou_detalhes)
        relatorio.payloads_eventos += int(mudou_payload)
        alteracoes.append((
            "UPDATE eventos SET detalhes = ?, payload_auditoria = ? WHERE id = ?",
            (detalhes, payload, linha["id"]),
        ))

    return alteracoes


def _planejar_jsonl(caminho: Path, relatorio: Relatorio) -> str | None:
    """Devolve o conteúdo mascarado quando há mudança; `None` quando não há."""
    if not caminho.exists():
        return None
    original = caminho.read_text(encoding="utf-8", errors="replace")
    linhas = original.splitlines(keepends=True)
    resultado: list[str] = []
    mudou = False
    for linha in linhas:
        conteudo = linha.rstrip("\r\n")
        if not conteudo.strip():
            resultado.append(linha)
            continue
        try:
            registro = json.loads(conteudo)
        except json.JSONDecodeError:
            resultado.append(linha)
            continue
        if not isinstance(registro, dict):
            resultado.append(linha)
            continue
        mascarado = mascarar_campos_livres(registro, exigir_ner=False)
        if mascarado == registro:
            resultado.append(linha)
            continue
        resultado.append(json.dumps(mascarado, ensure_ascii=False) + "\n")
        relatorio.linhas_jsonl += 1
        mudou = True
    return "".join(resultado) if mudou else None


def _destino_backup(caminho: Path, backup_dir: Path, selo: str) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    return backup_dir / f"{caminho.stem}.{selo}{caminho.suffix}"


def _criar_backup(caminho: Path, backup_dir: Path, selo: str) -> Path:
    destino = _destino_backup(caminho, backup_dir, selo)
    shutil.copy2(caminho, destino)
    return destino


def _backup_sqlite(caminho: Path, backup_dir: Path, selo: str) -> Path:
    """Cópia consistente via API do SQLite, incluindo transações pendentes no WAL."""
    destino = _destino_backup(caminho, backup_dir, selo)
    with closing(repositorio.conectar(caminho)) as origem, closing(sqlite3.connect(destino)) as copia:
        origem.backup(copia)
    return destino


def _conectar(caminho: Path, *, somente_leitura: bool) -> sqlite3.Connection:
    """No dry-run a conexão é `mode=ro`: nem um UPDATE acidental altera o original."""
    if somente_leitura:
        return sqlite3.connect(f"file:{caminho.as_posix()}?mode=ro", uri=True, timeout=30)
    return repositorio.conectar(caminho)


def migrar(
    caminho_db: Path = DB_PATH,
    caminhos_log: tuple[Path, ...] = LOG_PATHS,
    backup_dir: Path = BACKUP_DIR,
    aplicar: bool = False,
) -> Relatorio:
    """Planeja a migração e, só com `aplicar=True`, grava após criar backups."""
    relatorio = Relatorio()

    with closing(_conectar(caminho_db, somente_leitura=not aplicar)) as conn:
        alteracoes = _planejar_db(conn, relatorio)
    conteudos = [
        (caminho, conteudo)
        for caminho in caminhos_log
        if (conteudo := _planejar_jsonl(caminho, relatorio)) is not None
    ]

    if not aplicar or relatorio.total == 0:
        return relatorio

    selo = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    if alteracoes:
        relatorio.backups.append(_backup_sqlite(caminho_db, backup_dir, selo))
        with closing(_conectar(caminho_db, somente_leitura=False)) as conn, conn:
            for sql, parametros in alteracoes:
                conn.execute(sql, parametros)

    for caminho, conteudo in conteudos:
        relatorio.backups.append(_criar_backup(caminho, backup_dir, selo))
        temporario = caminho.with_suffix(caminho.suffix + ".tmp")
        temporario.write_text(conteudo, encoding="utf-8")
        os.replace(temporario, caminho)

    logger.info("migracao: %d alterações aplicadas", relatorio.total)
    return relatorio


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Migra registros antigos para a máscara única (dry-run por padrão)."
    )
    parser.add_argument(
        "--aplicar", action="store_true",
        help="Aplica as alterações após copiar os originais para data/_backup",
    )
    args = parser.parse_args(argv)

    relatorio = migrar(aplicar=args.aplicar)
    print(f"Modo: {'APLICADO' if args.aplicar else 'DRY-RUN'}")
    print(f"  tickets.texto_mascarado: {relatorio.textos_mascarados}")
    print(f"  tickets.resposta_final:  {relatorio.respostas_finais}")
    print(f"  eventos.detalhes:        {relatorio.detalhes_eventos}")
    print(f"  eventos.payload_auditoria: {relatorio.payloads_eventos}")
    print(f"  linhas JSONL:            {relatorio.linhas_jsonl}")
    print(f"Total de alterações: {relatorio.total}")
    for arquivo in relatorio.backups:
        print(f"Backup: {arquivo}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
