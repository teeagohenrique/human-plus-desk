"""Testes unitários do Painel Simulado da Equipe Técnica (src/ui_tecnico.py)."""
from __future__ import annotations

from unittest.mock import MagicMock

from src import ui_tecnico
from src.textos import I18N

TXT_PT = I18N["PT"]


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_ordenar_ordens_respeita_pendentes_e_prioridade_confirmada_por_marina():
    ordens = [
        {"chamado_id": "S03", "urgencia": "baixa", "status": "pendente"},
        {"chamado_id": "S01", "urgencia": "alta", "status": "pendente"},
        {"chamado_id": "S02", "urgencia": "media", "status": "pendente"},
        {"chamado_id": "S04", "urgencia": "alta", "status": "concluida"},
    ]
    ordenadas = ui_tecnico.ordenar_ordens_tecnicas(ordens)
    assert [o["chamado_id"] for o in ordenadas] == ["S01", "S02", "S03", "S04"]


def test_montar_orientacao_tecnica_separa_orientado_e_presencial_pt_en():
    or_pt = ui_tecnico.montar_orientacao_tecnica(
        ["Limpar cache", "Reiniciar sessão"], modalidade="suporte_orientado", lang="PT"
    )
    assert "Passos de orientação técnica validados" in or_pt
    assert "- Limpar cache" in or_pt
    assert "Lucas — Suporte Técnico Orientado | Human + Desk" in or_pt

    pr_pt = ui_tecnico.montar_orientacao_tecnica(
        ["Confirmar andar e modelo"], modalidade="atendimento_presencial", lang="PT"
    )
    assert "Checklist de campo verificado" in pr_pt

    or_en = ui_tecnico.montar_orientacao_tecnica(
        ["Clear browser cache"], modalidade="suporte_orientado", lang="EN", agente="carlos"
    )
    assert "Guided technical steps validated" in or_en
    assert "Carlos — Guided Technical Support | Human + Desk" in or_en
    assert ui_tecnico.montar_orientacao_tecnica([], modalidade="suporte_orientado") == ""


def test_tela_tecnico_vazia_e_fluxo_real_de_conclusao(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    st_fake.columns = MagicMock(side_effect=lambda spec, **kw: [_Ctx() for _ in range(spec if isinstance(spec, int) else len(spec))])
    st_fake.container = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.tabs = MagicMock(side_effect=lambda labels: [_Ctx() for _ in labels])
    st_fake.checkbox = MagicMock(return_value=True)
    st_fake.button = MagicMock(return_value=False)
    st_fake.text_area = MagicMock(return_value="Orientação validada.")
    listar = MagicMock(return_value=[])
    registrar = MagicMock()
    monkeypatch.setattr(ui_tecnico, "st", st_fake)
    monkeypatch.setattr(ui_tecnico.repositorio, "listar_ordens_tecnicas", listar)
    monkeypatch.setattr(ui_tecnico.repositorio, "registrar_conclusao_tecnica", registrar)
    render_cliente = MagicMock()
    enviar_turno = MagicMock()
    monkeypatch.setattr(ui_tecnico, "render_painel_cliente", render_cliente)
    monkeypatch.setattr(ui_tecnico, "registrar_turno_tecnico", enviar_turno)

    # 1. Estado vazio lê do banco (não de session_state) e mantém o painel do cliente
    ui_tecnico.tela_tecnico(TXT_PT, agente="lucas")
    listar.assert_called_once_with()
    render_cliente.assert_called_once_with(TXT_PT, chave_prefixo="lucas")

    # 2. Ordem pendente vinda do banco: montar orientação e concluir persistem no repositório
    st_fake.button = MagicMock(return_value=True)
    listar.return_value = [
        {
            "chamado_id": "S05",
            "texto_mascarado": "Impressora do 3º andar parou.",
            "urgencia": "alta",
            "modalidade": "suporte_orientado",
            "janela_prevista": "10:00 até 10:30",
            "nota_interna": "Financeiro aguardando",
            "passos_sugeridos": ["Confirmar andar e modelo", "Gerar PDF alternativo"],
            "passos_selecionados": [],
            "orientacao_tecnica": "",
            "status": "pendente",
        }
    ]
    ui_tecnico.tela_tecnico(TXT_PT, agente="lucas")
    st_fake.tabs.assert_called_with([
        f"{TXT_PT['tech_tab_orientado']} (1)",
        f"{TXT_PT['tech_tab_presencial']} (0)",
    ])
    assert any(
        TXT_PT["tech_tab_empty"] in str(c.args[0])
        for c in st_fake.caption.call_args_list
        if c.args
    )
    assert "Lucas — Suporte Técnico Orientado | Human + Desk" in st_fake.session_state["tec_resp_S05"]
    registrar.assert_called_once_with(
        "S05",
        "lucas",
        "Orientação validada.",
        passos_selecionados=["Confirmar andar e modelo", "Gerar PDF alternativo"],
    )
    st_fake.rerun.assert_called_once()


def test_tela_tecnico_ordem_concluida_nao_oferece_nova_conclusao(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    st_fake.columns = MagicMock(side_effect=lambda spec, **kw: [_Ctx() for _ in range(spec if isinstance(spec, int) else len(spec))])
    st_fake.container = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.tabs = MagicMock(side_effect=lambda labels: [_Ctx() for _ in labels])
    st_fake.button = MagicMock(return_value=True)
    registrar = MagicMock()
    monkeypatch.setattr(ui_tecnico, "st", st_fake)
    monkeypatch.setattr(ui_tecnico.repositorio, "listar_ordens_tecnicas", MagicMock(return_value=[
        {
            "chamado_id": "S06",
            "texto_mascarado": "Rede caiu.",
            "urgencia": "media",
            "modalidade": "atendimento_presencial",
            "status": "concluida",
            "concluida_por": "lucas",
            "concluida_em": "2026-12-02T21:00:00+00:00",
            "orientacao_tecnica": "Checklist de campo verificado.",
            "passos_sugeridos": ["Reiniciar switch"],
            "passos_selecionados": ["Reiniciar switch"],
        }
    ]))
    monkeypatch.setattr(ui_tecnico.repositorio, "registrar_conclusao_tecnica", registrar)
    monkeypatch.setattr(ui_tecnico, "render_painel_cliente", MagicMock())

    ui_tecnico.tela_tecnico(TXT_PT, agente="lucas")

    registrar.assert_not_called()
    st_fake.rerun.assert_not_called()
    assert st_fake.text_area.call_count == 0


def test_rbac_papel_tecnico_lucas_tem_menor_privilegio():
    from src.auth import UsuarioAutenticado

    lucas = UsuarioAutenticado("lucas", "Lucas", "tecnico")
    assert lucas.tem_permissao("ver_fila_tecnica") is True
    assert lucas.tem_permissao("consultar_acervo") is True
    assert lucas.tem_permissao("ver_fila_atendimento") is False
    assert lucas.tem_permissao("ver_painel_gestao") is False
    assert lucas.tem_permissao("calibrar_ia") is False
    assert lucas.tem_permissao("ver_finops") is False


def test_seed_incremental_e_migracao_check_papel_tecnico_em_banco_existente(monkeypatch):
    import json
    import sqlite3

    from src import auth

    conn = sqlite3.connect(":memory:")
    # Simula banco legado com CHECK antigo (sem 'tecnico') e Marina já cadastrada
    conn.execute(
        """
        CREATE TABLE usuarios (
            username TEXT PRIMARY KEY,
            nome_exibicao TEXT NOT NULL,
            papel TEXT NOT NULL CHECK (papel IN ('analista', 'gerente', 'admin')),
            senha_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            ativo INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    h, s = auth._gerar_hash_senha("senha_marina")
    conn.execute(
        "INSERT INTO usuarios VALUES ('marina', 'Marina', 'analista', ?, ?, 1)", (h, s)
    )
    conn.commit()

    monkeypatch.setenv(
        auth.SEED_ENV,
        json.dumps([
            {"username": "marina", "nome_exibicao": "Marina", "papel": "analista", "senha": "outra"},
            {"username": "lucas", "nome_exibicao": "Lucas", "papel": "tecnico", "senha": "senha_lucas"},
        ]),
    )
    u_lucas = auth.autenticar_usuario(conn, "lucas", "senha_lucas")
    u_marina = auth.autenticar_usuario(conn, "marina", "senha_marina")
    assert u_lucas is not None and u_lucas.papel == "tecnico"
    assert u_marina is not None and u_marina.papel == "analista"
    conn.close()


def test_resumo_operacao_tecnica_para_rafael():
    from src.ui_rafael import resumo_operacao_tecnica

    vazio = resumo_operacao_tecnica([])
    assert vazio["total"] == 0
    assert vazio["taxa_conclusao"] == 0.0

    ordens = [
        {"chamado_id": "S02", "urgencia": "media", "modalidade": "suporte_orientado", "status": "pendente"},
        {"chamado_id": "S01", "urgencia": "alta", "modalidade": "atendimento_presencial", "status": "pendente"},
        {
            "chamado_id": "S03",
            "urgencia": "alta",
            "modalidade": "suporte_orientado",
            "status": "concluida",
            "concluido_por": "Lucas",
        },
    ]
    res = resumo_operacao_tecnica(ordens)
    assert res["total"] == 3
    assert res["pendentes"] == 2
    assert res["concluidas"] == 1
    assert res["criticas_pendentes"] == 1
    assert res["orientadas"] == 2
    assert res["presenciais"] == 1
    assert abs(res["taxa_conclusao"] - (1 / 3)) < 1e-9
    assert [o["chamado_id"] for o in res["ordens"]] == ["S01", "S02", "S03"]


