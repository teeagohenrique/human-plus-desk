"""Testes do espaço vetorial local (cosseno, softmax, leituras e triagem híbrida)."""

import json
from pathlib import Path

import pytest

from src.llm import resolver_provider, triagem_com_origem, validar_triagem_trechos
from src.mascara import mascarar
from src.percepcao import LEITURAS
from src.triagem import triar
from src.vetor_local import (
    ranquear_leituras_vetorial,
    similaridade_cosseno,
    softmax_scores,
    triar_vetorial,
)


def test_similaridade_cosseno_identicos_ortogonais_nulos_e_regiao():
    assert similaridade_cosseno({"a": 1.0, "b": 2.0}, {"a": 1.0, "b": 2.0}) == pytest.approx(1.0)
    assert similaridade_cosseno({"a": 1.0}, {"b": 1.0}) == 0.0
    assert similaridade_cosseno({}, {"a": 1.0}) == 0.0

    # Exemplo conceitual: termos da mesma região têm cosseno maior que termo distante
    v_java = {"compilar": 0.9, "codigo": 0.8, "fruta": 0.1}
    v_cpp = {"compilar": 0.8, "codigo": 0.9, "fruta": 0.05}
    v_banana = {"compilar": 0.05, "codigo": 0.1, "fruta": 0.95}
    assert similaridade_cosseno(v_java, v_cpp) > 0.95
    assert similaridade_cosseno(v_java, v_cpp) > similaridade_cosseno(v_java, v_banana)


def test_softmax_scores_soma_um_e_responde_a_temperatura():
    logits = {"Artificial": 2.0, "Cognitiva": 1.0, "Emocional": 0.1}
    p_fria = softmax_scores(logits, temperatura=0.5)
    p_quente = softmax_scores(logits, temperatura=2.0)

    assert sum(p_fria.values()) == pytest.approx(1.0)
    assert sum(p_quente.values()) == pytest.approx(1.0)
    assert p_fria["Artificial"] > p_quente["Artificial"]
    assert p_fria["Emocional"] < p_quente["Emocional"]

    with pytest.raises(ValueError, match="temperatura"):
        softmax_scores(logits, temperatura=0.0)


def test_ranquear_leituras_vetorial_eleva_inseguranca_e_duvida_de_uso():
    r_inseg = ranquear_leituras_vetorial(
        "Tenho receio de rodar essa atualizacao e perder os dados da planilha, e seguro?"
    )
    assert r_inseg.ordem[0] == "inseguranca_solucao"
    assert set(r_inseg.ordem) == set(LEITURAS)
    assert sum(r_inseg.probabilidades.values()) == pytest.approx(1.0, abs=1e-2)

    r_duvida = ranquear_leituras_vetorial(
        "Onde fica a opcao no menu para configurar minha assinatura passo a passo?"
    )
    assert r_duvida.ordem[0] == "duvida_de_uso"


def test_exemplos_validados_ajustam_regiao_vetorial_de_leitura():
    texto_amb = "Preciso alinhar o certificado digital no navegador corporativo"
    sem_feedback = ranquear_leituras_vetorial(texto_amb)
    com_feedback = ranquear_leituras_vetorial(
        texto_amb,
        exemplos_validados={
            "inseguranca_solucao": [
                "Receio ao ajustar certificado digital no navegador corporativo"
            ]
        },
    )
    assert (
        com_feedback.similaridades["inseguranca_solucao"]
        > sem_feedback.similaridades["inseguranca_solucao"]
    )


def test_triar_vetorial_e_ml_local_mantem_trecho_literal_e_superam_regras():
    assert resolver_provider("Vetor cosseno (offline)") == "ml_local"

    caminho = (
        Path(__file__).resolve().parent.parent
        / "data"
        / "chamados_validacao_independente.json"
    )
    chamados = json.loads(caminho.read_text(encoding="utf-8"))["chamados"]

    acertos_regras = 0
    acertos_vetor = 0
    for c in chamados:
        m = mascarar(c["texto"])
        t_reg = triar(m.texto)
        t_vec, origem = triagem_com_origem(
            m.texto, provider="ml_local", ner_disponivel=m.ner_disponivel
        )
        assert origem == "ml_local"
        ok, invalidos = validar_triagem_trechos(t_vec, m.texto)
        assert ok, (c["id"], invalidos)

        gabarito_i = c["gabarito"]["intencao"]
        acertos_regras += int(t_reg.intencao == gabarito_i)
        acertos_vetor += int(t_vec.intencao == gabarito_i)

    assert acertos_vetor > acertos_regras

    # Negação local continua respeitada no modo vetorial
    t_neg = triar_vetorial("O sistema nao esta lento, mas preciso de ajuda no relatorio")
    for motivo in t_neg.motivos_intencao:
        assert motivo.trecho.lower() != "lento"
