"""Testes da entrada simulada por áudio/transcrição no painel do Lucas (PR 3)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src import ui_cliente, ui_tecnico
from src.adaptador_simulado import AdaptadorSimulado
from src.adaptador_transcricao import TAMANHO_MAX_AUDIO_BYTES, validar_arquivo_audio
from src.mascara import PLACEHOLDER_OMITIDO, ResultadoMascara
from src.textos import I18N

TXT_PT = I18N["PT"]

WAV_VALIDO = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
MP3_ID3_VALIDO = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 16
MP3_SYNC_VALIDO = b"\xff\xfb\x90\x00" + b"\x00" * 16


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_validar_arquivo_audio_aceita_wav_mp3_e_rejeita_invalidos():
    assert validar_arquivo_audio("suporte.wav", WAV_VALIDO) == (True, "wav")
    assert validar_arquivo_audio("suporte.mp3", MP3_ID3_VALIDO) == (True, "mp3")
    assert validar_arquivo_audio("frame.mp3", MP3_SYNC_VALIDO) == (True, "mp3")

    # Extensão não suportada
    assert validar_arquivo_audio("script.exe", WAV_VALIDO) == (False, "extensao_invalida")
    assert validar_arquivo_audio("sem_extensao", WAV_VALIDO) == (False, "extensao_invalida")
    # Vazio e tamanho excedido
    assert validar_arquivo_audio("vazio.wav", b"") == (False, "arquivo_vazio")
    assert validar_arquivo_audio(
        "grande.wav", WAV_VALIDO, tamanho_max_bytes=10
    ) == (False, "tamanho_excedido")
    assert TAMANHO_MAX_AUDIO_BYTES == 5 * 1024 * 1024
    # Magic bytes falsos (arquivo texto renomeado para .wav/.mp3)
    assert validar_arquivo_audio("falso.wav", b"nao sou wav de verdade") == (False, "assinatura_invalida")
    assert validar_arquivo_audio("falso.mp3", b"<html>fake</html>") == (False, "assinatura_invalida")


def test_adaptador_simulado_deterministico_e_sem_analise_emocional():
    asr = AdaptadorSimulado(taxa_erro=0.0)
    assert asr.nome == "simulado"
    texto = asr.transcrever(WAV_VALIDO, "wav")
    assert isinstance(texto, str) and len(texto) > 5
    assert asr.transcrever(b"", "wav") == ""
    # Proibição de análise emocional: apenas string de texto puro, sem sentimento/emoção
    assert not hasattr(asr, "emocao")
    assert not hasattr(asr, "sentimento")


def test_processar_transcricao_aprovada_mascara_pii_e_isola_por_chamado(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])

    texto_seguro, ner_ok = ui_tecnico.processar_transcricao_aprovada(
        "lucas",
        "S07",
        "Orientei o titular do CPF 123.456.789-00 a reiniciar a VPN.",
    )
    assert ner_ok is True
    assert "123.456.789-00" not in texto_seguro
    assert "[CPF]" in texto_seguro

    # Isolamento por chamado_id: S07 tem turno, S09 não tem nada
    chave_s07 = ui_cliente.chave_turnos_chamado("lucas", "S07")
    chave_s09 = ui_cliente.chave_turnos_chamado("lucas", "S09")
    assert len(st_fake.session_state[chave_s07]) == 1
    assert st_fake.session_state[chave_s07][0]["quem"] == "lucas"
    assert chave_s09 not in st_fake.session_state
    # Proibição de análise emocional no turno gravado
    assert "emocao" not in st_fake.session_state[chave_s07][0]
    assert "sentimento" not in st_fake.session_state[chave_s07][0]

    with pytest.raises(ValueError):
        ui_tecnico.processar_transcricao_aprovada("lucas", "S07", "   ")


def test_processar_transcricao_fail_closed_quando_ner_indisponivel(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])
    monkeypatch.setattr(
        ui_tecnico,
        "mascarar",
        lambda _: ResultadoMascara(texto="cru", tipos_encontrados=[], ner_disponivel=False),
    )

    texto_seguro, ner_ok = ui_tecnico.processar_transcricao_aprovada(
        "lucas", "S07", "Texto sensível sem NER."
    )
    assert ner_ok is False
    assert texto_seguro == PLACEHOLDER_OMITIDO


def test_render_bloco_audio_suporte_fluxo_valido_e_invalido(monkeypatch):
    st_fake = MagicMock()
    st_fake.session_state = {}
    st_fake.expander = MagicMock(side_effect=lambda *a, **kw: _Ctx())
    estados: list[tuple[str, str]] = []
    monkeypatch.setattr(ui_tecnico, "st", st_fake)
    monkeypatch.setattr(ui_cliente, "st", st_fake)
    monkeypatch.setattr(ui_cliente.repositorio, "estado", lambda: {})
    monkeypatch.setattr(ui_cliente.repositorio, "listar_ordens_tecnicas", lambda: [])
    monkeypatch.setattr(
        ui_tecnico, "render_estado", lambda tipo, msg, **kw: estados.append((tipo, msg))
    )

    # 1. Arquivo inválido -> erro sem transcrever
    st_fake.file_uploader.return_value = SimpleNamespace(name="fake.wav", getvalue=lambda: b"lixo")
    ui_tecnico._render_bloco_audio_suporte("S07", TXT_PT)
    assert any(tipo == "erro" for tipo, _ in estados)

    # 2. Arquivo válido -> transcreve, revisa, mascara e envia para a conversa do S07
    estados.clear()
    st_fake.file_uploader.return_value = SimpleNamespace(name="ok.wav", getvalue=lambda: WAV_VALIDO)
    st_fake.text_area.return_value = "Passos revisados pelo Lucas para a rede."
    st_fake.button.return_value = True
    ui_tecnico._render_bloco_audio_suporte("S07", TXT_PT, adaptador=AdaptadorSimulado(taxa_erro=0.0))
    assert any(tipo == "sucesso" for tipo, _ in estados)
    assert st_fake.session_state["ordem_ativa_cliente_lucas"] == "S07"
