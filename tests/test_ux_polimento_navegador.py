"""Testes de polimento de UX identificados no teste ponta a ponta no navegador."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.mascara import PLACEHOLDER_OMITIDO, ResultadoMascara
from src.textos import I18N
from src.ui_cliente import chave_turnos_chamado
from src.ui_rafael import _expander_operacao_tecnica
from src.ui_tecnico import enviar_audio_simulado_ao_cliente


def test_enviar_audio_preserva_assinatura_institucional_e_mascara_pii() -> None:
    """Corpo com CPF e mascarado, mas a assinatura institucional do Lucas e preservada."""
    sessao: dict = {}
    texto = (
        "Passos validados para CPF 123.456.789-00.\n\n"
        "Atenciosamente,\n"
        "Lucas — Suporte Técnico Orientado | Human + Desk"
    )
    with (
        patch("src.ui_tecnico.st") as mock_st_tec,
        patch("src.ui_cliente.st") as mock_st_cli,
    ):
        mock_st_tec.session_state = sessao
        mock_st_cli.session_state = sessao
        audio, ner_ok = enviar_audio_simulado_ao_cliente("lucas", "S11", texto)

    assert ner_ok is True
    assert audio[:4] == b"RIFF"
    turnos = sessao[chave_turnos_chamado("lucas", "S11")]
    ultimo = turnos[-1]["texto"]
    assert "123.456.789-00" not in ultimo
    assert "[CPF]" in ultimo
    assert "Lucas — Suporte Técnico Orientado | Human + Desk" in ultimo


def test_enviar_audio_com_assinatura_mantem_fail_closed_sem_ner() -> None:
    """Sem NER, mesmo com assinatura institucional, texto inteiro degrada para PLACEHOLDER_OMITIDO."""
    sessao: dict = {}
    texto = (
        "Orientacao tecnica.\n\n"
        "Atenciosamente,\n"
        "Lucas — Suporte Técnico Orientado | Human + Desk"
    )
    falso_res = ResultadoMascara(
        texto="Orientacao tecnica.",
        tipos_encontrados=[],
        ner_disponivel=False,
    )
    with (
        patch("src.ui_tecnico.mascarar", return_value=falso_res),
        patch("src.ui_tecnico.st") as mock_st_tec,
        patch("src.ui_cliente.st") as mock_st_cli,
    ):
        mock_st_tec.session_state = sessao
        mock_st_cli.session_state = sessao
        _, ner_ok = enviar_audio_simulado_ao_cliente("lucas", "S11", texto)

    assert ner_ok is False
    turnos = sessao[chave_turnos_chamado("lucas", "S11")]
    assert turnos[-1]["texto"] == PLACEHOLDER_OMITIDO


def test_rafael_operacao_tecnica_capitaliza_responsavel() -> None:
    """Coluna Responsavel exibe 'Lucas' capitalizado mesmo quando concluida_por vem minusculo."""
    ordens = [
        {
            "chamado_id": "C01",
            "modalidade": "suporte_orientado",
            "urgencia": "alta",
            "janela_prevista": "Hoje 15h",
            "status": "concluida",
            "passos_selecionados": ["Passo 1"],
            "concluida_por": "lucas",
        }
    ]
    txt = I18N["PT"]
    with (
        patch("src.ui_rafael.repositorio.listar_ordens_tecnicas", return_value=ordens),
        patch("src.ui_rafael.st") as mock_st,
    ):
        mock_st.expander.return_value.__enter__ = MagicMock()
        mock_st.expander.return_value.__exit__ = MagicMock(return_value=False)
        mock_st.columns.return_value = [MagicMock(), MagicMock(), MagicMock(), MagicMock()]
        _expander_operacao_tecnica(txt)

    linhas = mock_st.table.call_args.args[0]
    assert linhas[0][txt["rafael_tech_col_owner"]] == "Lucas"


def test_intencoes_ti_mapeadas_em_pt_e_en() -> None:
    """Todas as 4 novas intencoes de TI possuem rotulo legivel em PT e EN."""
    novas = (
        "rede_conectividade",
        "email_comunicacao",
        "hardware_perifericos",
        "dados_integracao",
    )
    for idioma in ("PT", "EN"):
        mapa = I18N[idioma]["intencoes"]
        for chave in novas:
            assert chave in mapa
            assert "_" not in mapa[chave]
            assert mapa[chave].strip()
