"""Testes do adaptador TTS simulado e do envio de áudio ao cliente no painel do Lucas (PR #49)."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src import ui_cliente, ui_tecnico
from src.adaptador_transcricao import validar_arquivo_audio
from src.adaptador_tts import AdaptadorTTSSimulado
from src.mascara import PLACEHOLDER_OMITIDO, ResultadoMascara
from src.textos import I18N

TXT_PT = I18N["PT"]


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_adaptador_tts_simulado_gera_wav_pcm_valido_e_deterministico():
    tts = AdaptadorTTSSimulado()
    assert tts.nome == "simulado"
    wav1 = tts.sintetizar("Reinicie o equipamento e teste o acesso.", formato="wav")
    wav2 = tts.sintetizar("Reinicie o equipamento e teste o acesso.", formato="wav")
    assert wav1 == wav2
    assert validar_arquivo_audio("saida.wav", wav1) == (True, "wav")
    assert not hasattr(tts, "emocao")

    with pytest.raises(ValueError):
        tts.sintetizar("   ")
    with pytest.raises(ValueError):
        tts.sintetizar("Texto válido", formato="ogg")


def test_enviar_audio_simulado_mascara_pii_zera_linha_aberta_e_renderiza_player(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {ui_cliente.chave_nao_lidas_chamado("S07"): 2}
    st_fake.expander = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    st_fake.columns = MagicMock(side_effect=lambda spec, **kw: [_Ctx() for _ in range(len(spec))])
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_tecnico, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])

    audio_wav, ner_ok = ui_tecnico.enviar_audio_simulado_ao_cliente(
        "lucas", "S07", "Confirme o acesso do CPF 123.456.789-00 no portal."
    )
    assert ner_ok is True
    assert validar_arquivo_audio("resposta.wav", audio_wav) == (True, "wav")
    assert st_fake.session_state[ui_cliente.chave_nao_lidas_chamado("S07")] == 0

    turnos = st_fake.session_state[ui_cliente.chave_turnos_chamado("lucas", "S07")]
    assert len(turnos) == 1
    assert "123.456.789-00" not in turnos[0]["texto"]
    assert "[CPF]" in turnos[0]["texto"]
    assert turnos[0]["audio_wav"] == audio_wav

    # Painel do Cliente renderiza o player st.audio com o WAV gerado
    ui_cliente.render_painel_cliente(TXT_PT, chave_prefixo="lucas", chamado_id="S07", expandido=True)
    st_fake.audio.assert_called_once_with(audio_wav, format="audio/wav")

    with pytest.raises(ValueError):
        ui_tecnico.enviar_audio_simulado_ao_cliente("lucas", "S07", "   ")


def test_enviar_audio_simulado_fail_closed_quando_ner_indisponivel(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_tecnico, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])
    monkeypatch.setattr(
        ui_tecnico,
        "mascarar",
        lambda _: ResultadoMascara(texto="cru", tipos_encontrados=[], ner_disponivel=False),
    )

    audio_wav, ner_ok = ui_tecnico.enviar_audio_simulado_ao_cliente(
        "lucas", "S08", "Texto sensível sem NER."
    )
    assert ner_ok is False
    assert validar_arquivo_audio("failclosed.wav", audio_wav) == (True, "wav")
    turnos = st_fake.session_state[ui_cliente.chave_turnos_chamado("lucas", "S08")]
    assert turnos[0]["texto"] == PLACEHOLDER_OMITIDO
