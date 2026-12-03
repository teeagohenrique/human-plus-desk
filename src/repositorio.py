"""Persistência SQLite do Human + Desk.

Camada de dados separada da UI: o painel não escreve SQL, chama estas funções.
Regras preservadas do pipeline auditado:

- **LGPD:** só texto já mascarado entra no banco (a máscara roda no seed).
- **Append-only:** reabrir nunca apaga `resolvido_por`, `resolvido_em` nem
  `resposta_final`. Uma nova decisão substitui o estado vigente do ticket, mas
  o evento `decisao` guarda os valores anteriores (resposta, resolvedor,
  timestamp e status) para que a troca não apague a trilha.
- **Transação:** cada ação (urgência, decisão, reabertura) atualiza o ticket e
  insere o evento na mesma transação.

O arquivo `human_desk.db` é criado na raiz do projeto na primeira execução.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src import seguranca
from src.mascara import PLACEHOLDER_OMITIDO, mascarar, mascarar_campos_livres, mascarar_texto_livre
from src.triagem import triar

RAIZ = Path(__file__).resolve().parent.parent
DB_PATH = RAIZ / "human_desk.db"
logger = logging.getLogger(__name__)

DATASET_FILA = "simulados"
DATASET_BENCHMARK = "validacao_independente"
DATASETS = (
    ("chamados_simulados.json", DATASET_FILA),
    ("chamados_validacao_independente.json", DATASET_BENCHMARK),
)

URGENCIAS = ("alta", "media", "baixa")
PONTOS_ANALISTA = {"alta": 8, "media": 4, "baixa": 2}
DECISOES = ("aprovou", "editou", "rejeitou")
MODALIDADES_ORDEM = ("suporte_orientado", "atendimento_presencial")
STATUS_ORDEM = ("pendente", "concluida")


def _agora() -> str:
    """Timestamp ISO 8601 em UTC, mesmo formato de `src/auditoria.py`."""
    return datetime.now(UTC).isoformat()


def conectar(caminho: Path = DB_PATH) -> sqlite3.Connection:
    """Conexão com WAL e busy_timeout para sobreviver aos reruns do Streamlit."""
    conn = sqlite3.connect(Path(caminho), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(caminho: Path = DB_PATH, concluidos: set[str] | None = None) -> None:
    """Cria tabelas e popula o banco se estiver vazio.

    `concluidos` reconcilia decisões já registradas no JSONL antes do SQLite
    existir. Só é aplicado no seed: depois disso o banco é a fonte da verdade.
    """
    concluidos = set(concluidos or ())
    with closing(conectar(caminho)) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                id                 TEXT PRIMARY KEY,
                dataset            TEXT NOT NULL,
                texto_mascarado    TEXT NOT NULL,
                urgencia_sugerida  TEXT,
                pontuacao_sugerida INTEGER,
                urgencia_confirmada TEXT,
                pontuacao_analista  INTEGER,
                status             TEXT NOT NULL DEFAULT 'pendente',
                resposta_final     TEXT,
                resolvido_por      TEXT,
                resolvido_em       TEXT,
                criado_em          TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS eventos (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                chamado_id TEXT NOT NULL REFERENCES tickets(id),
                acao       TEXT NOT NULL,
                agente     TEXT NOT NULL,
                criado_em  TEXT NOT NULL,
                detalhes   TEXT,
                jsonl_exportado INTEGER NOT NULL DEFAULT 1,
                payload_auditoria TEXT
            );

            -- Ordem técnica: ciclo próprio, separado do status do ticket. O ticket
            -- registra "resposta inicial da Marina"; a ordem registra "execução do
            -- Lucas". ON DELETE CASCADE é obrigatório: resetar_simulacao apaga
            -- tickets com PRAGMA foreign_keys=ON (repositorio.conectar).
            CREATE TABLE IF NOT EXISTS ordens_tecnicas (
                chamado_id          TEXT PRIMARY KEY
                                    REFERENCES tickets(id) ON DELETE CASCADE,
                modalidade          TEXT NOT NULL
                                    CHECK (modalidade IN ('suporte_orientado',
                                                          'atendimento_presencial')),
                urgencia            TEXT NOT NULL
                                    CHECK (urgencia IN ('alta', 'media', 'baixa')),
                janela_prevista     TEXT,
                leitura             TEXT,
                nota_interna        TEXT,
                topico_id           TEXT,
                passos_sugeridos    TEXT NOT NULL DEFAULT '[]',
                passos_selecionados TEXT NOT NULL DEFAULT '[]',
                status              TEXT NOT NULL DEFAULT 'pendente'
                                    CHECK (status IN ('pendente', 'concluida')),
                criado_em           TEXT NOT NULL,
                criado_por          TEXT NOT NULL,
                concluida_em        TEXT,
                concluida_por       TEXT,
                orientacao_tecnica  TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_eventos_chamado ON eventos(chamado_id);
            CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, dataset);
            CREATE INDEX IF NOT EXISTS idx_ordens_status
                ON ordens_tecnicas(status, urgencia);
            """
        )
        colunas_eventos = {linha[1] for linha in conn.execute("PRAGMA table_info(eventos)")}
        if "jsonl_exportado" not in colunas_eventos:
            conn.execute(
                "ALTER TABLE eventos ADD COLUMN jsonl_exportado INTEGER NOT NULL DEFAULT 1"
            )
        if "payload_auditoria" not in colunas_eventos:
            conn.execute("ALTER TABLE eventos ADD COLUMN payload_auditoria TEXT")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_eventos_jsonl_pendente "
            "ON eventos(jsonl_exportado, acao)"
        )
        total = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        if total == 0:
            _semear(conn, concluidos)
        if concluidos:
            _reconciliar_respostas(conn, concluidos)


def _reconciliar_respostas(conn: sqlite3.Connection, concluidos: set[str]) -> None:
    """Preenche resposta_final/resolvido_em ausentes em chamados concluídos a partir do log."""
    pendentes_texto = conn.execute(
        "SELECT id, resolvido_por, resolvido_em FROM tickets "
        "WHERE status = 'concluido' AND (resposta_final IS NULL OR TRIM(resposta_final) = '')"
    ).fetchall()
    if not pendentes_texto:
        return

    log_path = RAIZ / "data" / "painel_log.jsonl"
    por_id: dict[str, dict] = {}
    if log_path.exists():
        for numero, linha in enumerate(log_path.read_text(encoding="utf-8").splitlines(), start=1):
            if not linha.strip():
                continue
            try:
                reg = json.loads(linha)
            except json.JSONDecodeError:
                logger.warning(
                    "reconciliacao: linha %d de %s ignorada (JSON inválido)",
                    numero, log_path.name,
                )
                continue
            if not isinstance(reg, dict):
                logger.warning(
                    "reconciliacao: linha %d de %s ignorada (registro não é objeto)",
                    numero, log_path.name,
                )
                continue
            cid = reg.get("chamado_id")
            texto = mascarar_texto_livre((reg.get("texto_final") or "").strip())
            if cid in concluidos and texto:
                por_id[cid] = {**reg, "texto_final": texto}

    for row in pendentes_texto:
        cid = row["id"]
        reg = por_id.get(cid)
        if not reg:
            continue
        conn.execute(
            """UPDATE tickets
                      SET resposta_final = ?,
                          resolvido_por = COALESCE(resolvido_por, ?),
                          resolvido_em = COALESCE(resolvido_em, ?)
                    WHERE id = ?""",
            (reg["texto_final"], "Marina", reg.get("quando") or _agora(), cid),
        )


def _semear(conn: sqlite3.Connection, concluidos: set[str]) -> None:
    """Insere os 16 chamados da fila e os 50 do benchmark, já mascarados."""
    agora = _agora()
    for arquivo, dataset in DATASETS:
        dados = json.loads((RAIZ / "data" / arquivo).read_text(encoding="utf-8"))
        for chamado in dados["chamados"]:
            texto_mascarado = mascarar(chamado["texto"]).texto
            sugestao = triar(texto_mascarado)
            status = "concluido" if chamado["id"] in concluidos else "pendente"
            conn.execute(
                """
                INSERT OR IGNORE INTO tickets
                    (id, dataset, texto_mascarado, urgencia_sugerida,
                     pontuacao_sugerida, status, criado_em)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (chamado["id"], dataset, texto_mascarado, sugestao.urgencia,
                 sugestao.pontuacao_urgencia, status, agora),
            )


def _payload_auditoria_valido(payload: dict) -> bool:
    """Exige os campos mínimos do envelope `src.auditoria.Evento` no outbox."""
    return (
        isinstance(payload, dict)
        and isinstance(payload.get("agente"), str) and bool(payload["agente"].strip())
        and isinstance(payload.get("saida"), dict)
        and isinstance(payload.get("decisao_analista"), str)
        and bool(payload["decisao_analista"].strip())
    )


def _inserir_evento(
    conn: sqlite3.Connection,
    chamado_id: str,
    acao: str,
    agente: str,
    detalhes: dict | None = None,
    payload_auditoria: dict | None = None,
) -> int:
    if payload_auditoria is not None and not _payload_auditoria_valido(payload_auditoria):
        raise ValueError(
            "payload_auditoria incompleto: exigem-se agente, saida e decisao_analista"
        )
    cursor = conn.execute(
        """INSERT INTO eventos
           (chamado_id, acao, agente, criado_em, detalhes, jsonl_exportado, payload_auditoria)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (
            chamado_id,
            acao,
            agente,
            _agora(),
            json.dumps(mascarar_campos_livres(detalhes or {}), ensure_ascii=False),
            0 if payload_auditoria is not None else 1,
            json.dumps(mascarar_campos_livres(payload_auditoria), ensure_ascii=False)
            if payload_auditoria is not None else None,
        ),
    )
    return int(cursor.lastrowid or 0)


def registrar_urgencia(chamado_id: str, urgencia: str, agente: str,
                       caminho: Path = DB_PATH) -> None:
    """Grava a urgência escolhida na hora, com pontuação, agente e timestamp."""
    if urgencia not in URGENCIAS:
        raise ValueError(f"urgência inválida: {urgencia}")
    with closing(conectar(caminho)) as conn, conn:
        anterior = conn.execute(
            "SELECT urgencia_confirmada FROM tickets WHERE id = ?", (chamado_id,)
        ).fetchone()
        if anterior is None:
            raise KeyError(f"chamado não encontrado: {chamado_id}")
        conn.execute(
            """UPDATE tickets
                      SET urgencia_confirmada = ?, pontuacao_analista = ?
                    WHERE id = ?""",
            (urgencia, PONTOS_ANALISTA[urgencia], chamado_id),
        )
        _inserir_evento(conn, chamado_id, "urgencia_alterada", agente, {
            "urgencia_anterior": anterior["urgencia_confirmada"],
            "urgencia_nova": urgencia,
            "pontos_analista": PONTOS_ANALISTA[urgencia],
        })


def registrar_decisao(chamado_id: str, decisao: str, texto_final: str | None,
                      agente: str, detalhes: dict | None = None,
                      caminho: Path = DB_PATH,
                      payload_auditoria: dict | None = None) -> None:
    """Fecha o chamado e registra no evento o estado que ele substituiu.

    O ticket passa a refletir a nova decisão; os valores anteriores ficam no
    detalhe do evento, inclusive na primeira decisão (todos vazios).
    """
    if decisao not in DECISOES:
        raise ValueError(f"decisão inválida: {decisao}")
    texto_final = mascarar_texto_livre(texto_final)
    with closing(conectar(caminho)) as conn, conn:
        anterior = conn.execute(
            "SELECT status, resposta_final, resolvido_por, resolvido_em "
            "FROM tickets WHERE id = ?", (chamado_id,)
        ).fetchone()
        if anterior is None:
            raise KeyError(f"chamado não encontrado: {chamado_id}")
        agora = _agora()
        resposta_gravada = (
            texto_final
            if (texto_final is not None and texto_final.strip())
            else anterior["resposta_final"]
        )
        conn.execute(
            """UPDATE tickets
                      SET status = 'concluido', resposta_final = ?,
                          resolvido_por = ?, resolvido_em = ?
                    WHERE id = ?""",
            (resposta_gravada, agente, agora, chamado_id),
        )
        _inserir_evento(conn, chamado_id, "decisao", agente, {
            "decisao": decisao,
            "tem_resposta": bool(texto_final),
            **(detalhes or {}),
            "status_anterior": anterior["status"],
            "resposta_anterior": anterior["resposta_final"],
            "resolvido_por_anterior": anterior["resolvido_por"],
            "resolvido_em_anterior": anterior["resolvido_em"],
            "tem_resposta_anterior": bool(anterior["resposta_final"]),
        }, payload_auditoria=payload_auditoria)


def reabrir(chamado_id: str, agente: str, caminho: Path = DB_PATH) -> None:
    """Reabre sem apagar nada: o histórico de resolução permanece no ticket."""
    with closing(conectar(caminho)) as conn, conn:
        atual = conn.execute(
            "SELECT status FROM tickets WHERE id = ?", (chamado_id,)
        ).fetchone()
        if atual is None:
            raise KeyError(f"chamado não encontrado: {chamado_id}")
        conn.execute(
            "UPDATE tickets SET status = 'pendente' WHERE id = ?", (chamado_id,)
        )
        _inserir_evento(conn, chamado_id, "reabriu", agente, {
            "status_anterior": atual["status"],
        })


def _lista_json(valor: str | None) -> list[str]:
    """Converte uma coluna JSON de lista em `list[str]`, tolerando lixo legado."""
    try:
        itens = json.loads(valor or "[]")
    except json.JSONDecodeError:
        logger.warning("ordem técnica: coluna de passos com JSON inválido; ignorada")
        return []
    if not isinstance(itens, list):
        return []
    return [str(item) for item in itens]


def registrar_ordem_tecnica(
    chamado_id: str,
    *,
    modalidade: str,
    urgencia: str,
    agente: str,
    janela_prevista: str | None = None,
    leitura: str | None = None,
    nota_interna: str | None = None,
    topico_id: str | None = None,
    passos_sugeridos: list[str] | tuple[str, ...] = (),
    caminho: Path = DB_PATH,
) -> None:
    """Encaminha o chamado à equipe técnica, com a ordem em ciclo próprio.

    Reenfileirar uma ordem ainda pendente atualiza os dados de encaminhamento
    sem duplicar. Uma ordem já concluída nunca é sobrescrita por engano: a
    reabertura técnica será uma ação explícita, com evento próprio.
    """
    if modalidade not in MODALIDADES_ORDEM:
        raise ValueError(f"modalidade inválida: {modalidade}")
    if urgencia not in URGENCIAS:
        raise ValueError(f"urgência inválida: {urgencia}")
    if not str(agente).strip():
        raise ValueError("agente do encaminhamento é obrigatório")
    janela = (janela_prevista or "").strip() or None
    nota = mascarar_texto_livre(nota_interna)
    with closing(conectar(caminho)) as conn, conn:
        existe = conn.execute(
            "SELECT 1 FROM tickets WHERE id = ?", (chamado_id,)
        ).fetchone()
        if existe is None:
            raise KeyError(f"chamado não encontrado: {chamado_id}")
        conn.execute(
            """INSERT INTO ordens_tecnicas
                   (chamado_id, modalidade, urgencia, janela_prevista, leitura,
                    nota_interna, topico_id, passos_sugeridos, passos_selecionados,
                    status, criado_em, criado_por)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, '[]', 'pendente', ?, ?)
               ON CONFLICT(chamado_id) DO UPDATE SET
                   modalidade = excluded.modalidade,
                   urgencia = excluded.urgencia,
                   janela_prevista = excluded.janela_prevista,
                   leitura = excluded.leitura,
                   nota_interna = excluded.nota_interna,
                   topico_id = excluded.topico_id,
                   passos_sugeridos = excluded.passos_sugeridos
               WHERE ordens_tecnicas.status <> 'concluida'""",
            (
                chamado_id,
                modalidade,
                urgencia,
                janela,
                leitura,
                nota,
                topico_id,
                json.dumps(list(passos_sugeridos), ensure_ascii=False),
                _agora(),
                agente,
            ),
        )


_RE_ASSINATURA_INSTITUCIONAL = re.compile(
    r"(\n\n(?:Atenciosamente|Best regards),\n"
    r"[^\n]{1,60} — (?:Suporte Técnico Orientado|Guided Technical Support"
    r"|Analista de Suporte|Support Analyst) \| Human \+ Desk)\s*$"
)


def _mascarar_orientacao_preservando_assinatura(texto: str) -> str | None:
    """Mascara 100% do corpo da orientação (fail-closed) preservando a assinatura institucional."""
    bruto = str(texto or "")
    encontrado = _RE_ASSINATURA_INSTITUCIONAL.search(bruto)
    if not encontrado:
        return mascarar_texto_livre(bruto)
    corpo = bruto[: encontrado.start()].rstrip()
    assinatura = encontrado.group(1)
    corpo_mascarado = mascarar_texto_livre(corpo) if corpo else ""
    if corpo_mascarado is None:
        return None
    if corpo_mascarado == PLACEHOLDER_OMITIDO:
        return PLACEHOLDER_OMITIDO
    return f"{corpo_mascarado.rstrip()}{assinatura}" if corpo_mascarado else assinatura.lstrip()


def registrar_conclusao_tecnica(
    chamado_id: str,
    agente: str,
    orientacao_tecnica: str,
    *,
    passos_selecionados: list[str] | tuple[str, ...] = (),
    caminho: Path = DB_PATH,
) -> None:
    """Conclui a ordem técnica em uma transação: status + evento auditável.

    A segunda conclusão falha alto em vez de gerar evento duplicado. O texto é
    mascarado na escrita, antes de tocar o SQLite ou o outbox do JSONL.
    """
    agente = str(agente).strip()
    if not agente:
        raise ValueError("agente da conclusão é obrigatório")
    orientacao = _mascarar_orientacao_preservando_assinatura(orientacao_tecnica)
    if not orientacao or not orientacao.strip():
        raise ValueError("orientação técnica é obrigatória")
    with closing(conectar(caminho)) as conn, conn:
        ordem = conn.execute(
            "SELECT status, modalidade, urgencia FROM ordens_tecnicas "
            "WHERE chamado_id = ?",
            (chamado_id,),
        ).fetchone()
        if ordem is None:
            raise KeyError(f"ordem técnica não encontrada: {chamado_id}")
        if ordem["status"] == "concluida":
            raise ValueError(f"ordem técnica já concluída: {chamado_id}")
        agora = _agora()
        passos = list(passos_selecionados)
        conn.execute(
            """UPDATE ordens_tecnicas
                  SET status = 'concluida', concluida_em = ?, concluida_por = ?,
                      orientacao_tecnica = ?, passos_selecionados = ?
                WHERE chamado_id = ?""",
            (
                agora,
                agente,
                orientacao,
                json.dumps(passos, ensure_ascii=False),
                chamado_id,
            ),
        )
        _inserir_evento(
            conn,
            chamado_id,
            "conclusao_tecnica",
            agente,
            {
                "modalidade": ordem["modalidade"],
                "urgencia": ordem["urgencia"],
                "concluida_em": agora,
                "passos_validados": len(passos),
            },
            payload_auditoria={
                "agente": agente,
                "usuario": agente,
                "saida": {
                    "acao": "conclusao_tecnica",
                    "modalidade": ordem["modalidade"],
                    "urgencia": ordem["urgencia"],
                    "concluida_em": agora,
                    "tem_orientacao": True,
                    "passos_validados": len(passos),
                },
                "decisao_analista": "concluiu_tecnico",
                "texto_final": orientacao,
            },
        )


def listar_ordens_tecnicas(caminho: Path = DB_PATH) -> list[dict]:
    """Ordens técnicas com o relato mascarado do ticket, em ordem determinística.

    A ordem não duplica `texto_mascarado`: o painel do Lucas exibe o relato que
    já vive em `tickets`, fonte única do texto mascarado na entrada.
    """
    with closing(conectar(caminho)) as conn:
        linhas = conn.execute(
            """SELECT o.*, t.texto_mascarado
                 FROM ordens_tecnicas AS o
                 JOIN tickets AS t ON t.id = o.chamado_id
                ORDER BY o.criado_em, o.chamado_id"""
        ).fetchall()
    return [
        {
            **dict(linha),
            "passos_sugeridos": _lista_json(linha["passos_sugeridos"]),
            "passos_selecionados": _lista_json(linha["passos_selecionados"]),
        }
        for linha in linhas
    ]


def exportar_auditoria_pendente(
    caminho_log: Path = RAIZ / "data" / "painel_log.jsonl",
    caminho_db: Path = DB_PATH,
) -> int:
    """Publica no JSONL as decisões e conclusões confirmadas no SQLite.

    `BEGIN IMMEDIATE` serializa a varredura e a atualização do flag entre
    processos: duas instâncias do painel não podem publicar o mesmo evento.
    Sem `conclusao_tecnica` nesta varredura, a trilha append-only ficaria
    incompleta: o evento existiria no SQLite e nunca chegaria ao JSONL.
    """
    from src.auditoria import registrar_payload

    exportados = 0
    with closing(conectar(caminho_db)) as conn:
        # BEGIN IMMEDIATE serializa a varredura + flag: duas instâncias do painel
        # não podem publicar o mesmo evento. Tenta novamente se o banco estiver
        # ocupado (Streamlit, CLI em paralelo) sem perder a transação.
        tentativas = 0
        while True:
            try:
                conn.execute("BEGIN IMMEDIATE")
                break
            except sqlite3.OperationalError as exc:
                tentativas += 1
                if tentativas > 5 or "busy" not in str(exc).lower():
                    raise
                logger.warning(
                    "auditoria: BEGIN IMMEDIATE bloqueado (%s); retrial %d/5",
                    exc,
                    tentativas,
                )
                time.sleep(min(0.1 * tentativas, 1.0))
        try:
            pendentes = conn.execute(
                "SELECT id, chamado_id, criado_em, payload_auditoria FROM eventos "
                "WHERE acao IN ('decisao', 'conclusao_tecnica') "
                "AND jsonl_exportado = 0 ORDER BY id"
            ).fetchall()
            for evento in pendentes:
                try:
                    payload = mascarar_campos_livres(json.loads(evento["payload_auditoria"] or "{}"))
                    if not isinstance(payload, dict):
                        raise ValueError("payload de auditoria deve ser um objeto")
                    registro = {
                        "quando": evento["criado_em"],
                        "chamado_id": evento["chamado_id"],
                        "evento_db_id": evento["id"],
                        **payload,
                    }
                    gravado = registrar_payload(caminho_log, registro)
                except (OSError, ValueError, json.JSONDecodeError) as exc:
                    logger.error(
                        "auditoria: exportação do evento %s falhou (%s)",
                        evento["id"], type(exc).__name__,
                    )
                    continue

                conn.execute(
                    "UPDATE eventos SET jsonl_exportado = 1 WHERE id = ?",
                    (evento["id"],),
                )
                if gravado:
                    exportados += 1
                else:
                    logger.info(
                        "auditoria: evento %s já estava no JSONL; flag sincronizado",
                        evento["id"],
                    )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return exportados


def resetar_simulacao(chamados: list[dict], caminho: Path = DB_PATH) -> None:
    """Recarrega a fila de simulação com novos chamados (mascarados), preservando o benchmark."""
    agora = _agora()
    with closing(conectar(caminho)) as conn, conn:
        conn.execute(
            "DELETE FROM eventos WHERE chamado_id IN (SELECT id FROM tickets WHERE dataset = ?)",
            (DATASET_FILA,),
        )
        conn.execute("DELETE FROM tickets WHERE dataset = ?", (DATASET_FILA,))
        for chamado in chamados:
            texto_mascarado = mascarar(chamado["texto"]).texto
            sugestao = triar(texto_mascarado)
            conn.execute(
                """
                INSERT OR REPLACE INTO tickets
                    (id, dataset, texto_mascarado, urgencia_sugerida,
                     pontuacao_sugerida, status, criado_em)
                VALUES (?, ?, ?, ?, ?, 'pendente', ?)
                """,
                (
                    chamado["id"],
                    DATASET_FILA,
                    texto_mascarado,
                    sugestao.urgencia,
                    sugestao.pontuacao_urgencia,
                    agora,
                ),
            )


def estado(dataset: str | None = None, caminho: Path = DB_PATH) -> dict[str, dict]:
    """Estado atual por chamado; a UI usa para contadores e lista de concluídos."""
    sql = "SELECT * FROM tickets"
    params: tuple = ()
    if dataset is not None:
        sql += " WHERE dataset = ?"
        params = (dataset,)
    with closing(conectar(caminho)) as conn:
        return {r["id"]: dict(r) for r in conn.execute(sql, params)}


def ids_concluidos(dataset: str | None = None, caminho: Path = DB_PATH) -> set[str]:
    sql = "SELECT id FROM tickets WHERE status = 'concluido'"
    params: tuple = ()
    if dataset is not None:
        sql += " AND dataset = ?"
        params = (dataset,)
    with closing(conectar(caminho)) as conn:
        return {r[0] for r in conn.execute(sql, params)}


def eventos(caminho: Path = DB_PATH, chamado_id: str | None = None) -> list[dict]:
    """Eventos para a trilha de auditoria (detalhes já desserializados)."""
    sql = "SELECT * FROM eventos"
    params: tuple = ()
    if chamado_id is not None:
        sql += " WHERE chamado_id = ?"
        params = (chamado_id,)
    sql += " ORDER BY id"
    with closing(conectar(caminho)) as conn:
        return [
            {**dict(r), "detalhes": json.loads(r["detalhes"] or "{}")}
            for r in conn.execute(sql, params)
        ]


def expurgar_eventos_antigos(
    dias_retencao: int | None = None,
    *,
    agora: datetime | None = None,
    caminho: Path = DB_PATH,
) -> int:
    """Remove eventos já exportados mais antigos que a janela de retenção LGPD.

    Preserva sempre eventos pendentes no outbox (`jsonl_exportado = 0`) para não
    perder auditoria antes da sincronização com o JSONL.
    """
    if dias_retencao is not None:
        if dias_retencao <= 0:
            raise ValueError("dias_retencao deve ser maior que zero")
        delta = timedelta(days=dias_retencao)
    else:
        delta = timedelta(hours=seguranca.RETENCAO_HORAS_PADRAO)
    ref = agora if agora is not None else datetime.now(UTC)
    corte = (ref - delta).isoformat()
    with closing(conectar(caminho)) as conn, conn:
        existe = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='eventos'"
        ).fetchone()
        if existe is None:
            return 0
        cur = conn.execute(
            "DELETE FROM eventos WHERE jsonl_exportado = 1 AND criado_em < ?",
            (corte,),
        )
        return int(cur.rowcount)
