"""Permissões mínimas e retenção de logs: fail-closed em produção."""
from datetime import UTC, datetime, timedelta

import pytest

from src import seguranca


def test_externo_e_negado(monkeypatch):
    monkeypatch.delenv("SUPPORT_ALLOW_ALL", raising=False)
    with pytest.raises(PermissionError):
        seguranca.verificar_permissao("externo", "admin", {"leitura"})


def test_allow_all_e_recusado_em_producao(monkeypatch):
    monkeypatch.setenv("SUPPORT_ALLOW_ALL", "true")
    monkeypatch.setenv("APP_ENV", "producao")
    with pytest.raises(RuntimeError, match="SUPPORT_ALLOW_ALL"):
        seguranca.verificar_permissao("analista", "analista", {"leitura"})


def test_allow_all_funciona_fora_de_producao(monkeypatch):
    monkeypatch.setenv("SUPPORT_ALLOW_ALL", "true")
    monkeypatch.setenv("APP_ENV", "homologacao")
    seguranca.verificar_permissao("analista", "analista", {"leitura"})


def test_reter_logs_remove_antigas_e_preserva_recentes(tmp_path):
    log = tmp_path / "auditoria.jsonl"
    agora = datetime.now(UTC)
    antiga = (agora - timedelta(hours=48)).isoformat()
    recente = agora.isoformat()
    log.write_text(
        '{"quando": "' + antiga + '", "chamado_id": "antigo"}\n'
        + '{"quando": "' + recente + '", "chamado_id": "recente"}\n',
        encoding="utf-8",
    )

    removidas = seguranca.reter_logs(log, horas=24)

    assert removidas == 1
    linhas = [linha for linha in log.read_text(encoding="utf-8").splitlines() if linha]
    assert len(linhas) == 1
    assert "recente" in linhas[0]


def _log_com_tres_idades(tmp_path):
    log = tmp_path / "auditoria.jsonl"
    agora = datetime.now(UTC)
    idades = [48, 2, 0]
    log.write_text(
        "".join(
            '{"quando": "' + (agora - timedelta(hours=idade)).isoformat()
            + '", "chamado_id": "h' + str(idade) + '"}\n'
            for idade in idades
        ),
        encoding="utf-8",
    )
    return log


def test_reter_logs_aceita_nome_corrigido(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPPORT_RETAENCIAO_HORAS", raising=False)
    monkeypatch.setenv("SUPPORT_RETENCAO_HORAS", "1")

    assert seguranca.reter_logs(_log_com_tres_idades(tmp_path)) == 2


def test_reter_logs_aceita_nome_antigo_temporariamente(monkeypatch, tmp_path):
    monkeypatch.delenv("SUPPORT_RETENCAO_HORAS", raising=False)
    monkeypatch.setenv("SUPPORT_RETAENCIAO_HORAS", "1")

    assert seguranca.reter_logs(_log_com_tres_idades(tmp_path)) == 2


def test_reter_logs_prefere_nome_corrigido_quando_ambos_existem(monkeypatch, tmp_path):
    monkeypatch.setenv("SUPPORT_RETENCAO_HORAS", "1")
    monkeypatch.setenv("SUPPORT_RETAENCIAO_HORAS", "24")

    assert seguranca.reter_logs(_log_com_tres_idades(tmp_path)) == 2


def test_verificar_permissao_granular_por_permissao(monkeypatch):
    """Regressão do PR #8: ver_finops/reabrir_chamado não colapsam no macro 'geração'."""
    monkeypatch.delenv("SUPPORT_ALLOW_ALL", raising=False)
    for perm in ("ver_fila_atendimento", "consultar_acervo", "decidir_chamado"):
        seguranca.verificar_permissao("ana", "analista", {perm})
    for perm in ("ver_finops", "reabrir_chamado", "calibrar_ia", "ver_painel_gestao"):
        with pytest.raises(PermissionError, match=perm):
            seguranca.verificar_permissao("ana", "analista", {perm})
        seguranca.verificar_permissao("ges", "gerente", {perm})
    with pytest.raises(PermissionError, match="ver_finops"):
        seguranca.verificar_permissao("ana", "analista", {"ver_fila_atendimento", "ver_finops"})
