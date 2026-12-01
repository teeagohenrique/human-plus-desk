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


@pytest.mark.parametrize(
    "texto, intencao_esperada",
    [
        (
            "O modulo de faturamento fechou sozinho durante a emissao da nota fiscal",
            "falha_sistema",
        ),
        (
            "Minha conta corporativa nao entra na pasta compartilhada do RH",
            "acesso",
        ),
        (
            "Alguem sabe explicar como configurar a assinatura do webmail corporativo",
            "duvida",
        ),
        (
            "O atendimento demorou demais e ninguem resolveu minha situacao ainda",
            "reclamacao",
        ),
    ],
)
def test_triar_vetorial_recupera_casos_indefinidos_nas_regras(texto, intencao_esperada):
    assert triar(texto).intencao == "indefinida"

    t_vec, origem = triagem_com_origem(texto, provider="ml_local", ner_disponivel=True)
    assert origem == "ml_local"
    assert t_vec.intencao == intencao_esperada
    assert any(m.sinal == "regiao_vetorial" for m in t_vec.motivos_intencao)
    ok, invalidos = validar_triagem_trechos(t_vec, texto)
    assert ok, invalidos


def test_ml_local_regressao_in_sample_nos_simulados():
    """Guarda de regressão in-sample sobre `chamados_simulados.json`.

    Como `chamados_simulados.json` também alimenta os centroides do espaço vetorial,
    este teste verifica ausência de regressão nos 16 casos de referência — não é
    métrica de precisão nem evidência de generalização fora da amostra.
    """
    assert resolver_provider("Vetor cosseno (offline)") == "ml_local"

    caminho = Path(__file__).resolve().parent.parent / "data" / "chamados_simulados.json"
    chamados = json.loads(caminho.read_text(encoding="utf-8"))["chamados"]

    for c in chamados:
        m = mascarar(c["texto"])
        t_vec, origem = triagem_com_origem(
            m.texto, provider="ml_local", ner_disponivel=m.ner_disponivel
        )
        assert origem == "ml_local"
        assert t_vec.intencao == c["gabarito"]["intencao"], c["id"]
        assert t_vec.urgencia == c["gabarito"]["urgencia"], c["id"]
        ok, invalidos = validar_triagem_trechos(t_vec, m.texto)
        assert ok, (c["id"], invalidos)


def test_negacao_seletiva_contrasta_sintoma_negado_e_incapacidade_real():
    # 1. Sintoma negado ("nao esta lento") não puxa vetor nem motivo para falha_sistema
    texto_duvida = "O modulo nao esta lento, como configurar o filtro do painel?"
    assert triar(texto_duvida).intencao == "indefinida"  # garante caminho vetorial
    t_duvida = triar_vetorial(texto_duvida)
    assert t_duvida.intencao == "duvida"
    assert t_duvida.urgencia == "baixa"
    assert all(m.trecho.lower() != "lento" for m in t_duvida.motivos_intencao)

    # 2. Sintoma + urgência negados (incl. modificadores) não elevam urgência nem pressa_prazo
    texto_nao_urg = "O relatorio nao esta lento e nao e muito urgente e nem e para hoje"
    assert triar(texto_nao_urg).intencao == "indefinida"
    t_nao_urg = triar_vetorial(texto_nao_urg)
    assert t_nao_urg.intencao != "falha_sistema"
    assert t_nao_urg.urgencia == "baixa"
    assert t_nao_urg.motivos_urgencia == []
    assert ranquear_leituras_vetorial(texto_nao_urg).similaridades["pressa_prazo"] == 0.0

    # 2b. "nao esta fora do ar" filtra "fora" e não empurra para falha_sistema
    texto_nao_fora = "O sistema nao esta fora do ar, onde configuro minha assinatura?"
    assert triar(texto_nao_fora).intencao == "indefinida"
    t_nao_fora = triar_vetorial(texto_nao_fora)
    assert t_nao_fora.intencao == "duvida"

    # 2c. Mudança de cláusula após "mas" preserva falha afirmada na rota vetorial
    texto_mas_falha = "Nao e muito urgente, mas houve falha no modulo de faturamento"
    assert triar(texto_mas_falha).intencao == "indefinida"
    t_mas_falha = triar_vetorial(texto_mas_falha)
    assert t_mas_falha.intencao == "falha_sistema"
    assert [m.sinal for m in t_mas_falha.motivos_urgencia] == ["processo_critico"]

    # 3. Negação de incapacidade real ("nao consigo acessar") NÃO é descartada
    texto_acesso = "Nao consigo acessar o portal corporativo"
    assert triar(texto_acesso).intencao == "indefinida"
    t_acesso = triar_vetorial(texto_acesso)
    assert t_acesso.intencao == "acesso"
    assert any(
        m.sinal == "regiao_vetorial" and m.trecho.lower() == "acessar"
        for m in t_acesso.motivos_intencao
    )


@pytest.mark.parametrize(
    "texto",
    [
        "O sistema nao esta fora do ar",
        "O sistema nao esta lento",
        "O portal nao esta fora do ar",
    ],
)
def test_frase_negada_isolada_nao_vira_falha_no_vetor(texto):
    """Sem outra cláusula para 'salvar' o resultado, o vetor sozinho não deve classificar."""
    assert triar(texto).intencao == "indefinida"
    t = triar_vetorial(texto)
    assert t.intencao == "indefinida"
    assert t.urgencia == "baixa"


@pytest.mark.parametrize(
    "texto",
    [
        "O sistema travou e nao esta lento",
        "O modulo de faturamento fechou sozinho e nao esta lento",
        "Nao apenas fechou sozinho no faturamento como sumiu a nota fiscal",
        "Nao so esta lento como tambem travou",
    ],
)
def test_sintoma_afirmado_antes_da_negacao_ou_em_nao_so_e_preservado(texto):
    t = triar_vetorial(texto)
    assert t.intencao == "falha_sistema"
    assert all(m.trecho.lower() != "lento" or "so" in texto for m in t.motivos_intencao)


def test_modulo_fechou_sozinho_exercita_a_rota_vetorial():
    texto = "O modulo de faturamento fechou sozinho e nao esta lento"
    assert triar(texto).intencao == "indefinida"
    t = triar_vetorial(texto)
    assert t.intencao == "falha_sistema"
    assert all(m.trecho.lower() != "lento" for m in t.motivos_intencao)
