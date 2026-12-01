import pytest
from pydantic import ValidationError

from src.percepcao import LEITURAS, Historico, Palpite, perceber
from src.triagem import triar

CARLOS = ("Bom dia, aqui é o Carlos. O sistema de faturamento travou pela terceira vez "
          "essa semana e eu preciso fechar o mês até o meio-dia.")
HIST = [
    Historico(chamado_id="H1", texto_mascarado="O faturamento travou.", dias_atras=2),
    Historico(chamado_id="H2", texto_mascarado="O sistema travou de novo.", dias_atras=5),
    Historico(chamado_id="H3", texto_mascarado="Erro ao abrir o sistema.", dias_atras=40),  # fora da janela
]


def test_sem_sinais_sem_palpites():
    texto = "Obrigado pelo atendimento de ontem!"
    assert perceber(texto, triar(texto)) == []


def test_palpite_exige_evidencia():
    with pytest.raises(ValidationError):
        Palpite(tipo="padrao", hipotese="x", evidencias=[], confianca="baixa",
                pergunta_confirmacao="?", leituras=[])


def test_no_maximo_3_palpites_e_evidencias_do_proprio_texto():
    t = triar(CARLOS)
    ps = perceber(CARLOS, t, HIST)
    assert 1 <= len(ps) <= 3
    for p in ps:
        for e in p.evidencias:
            if not e.sinal.startswith("historico:"):
                assert e.trecho in CARLOS


def test_padrao_usa_so_historico_dentro_da_janela():
    ps = perceber(CARLOS, triar(CARLOS), HIST)
    padrao = next(p for p in ps if p.tipo == "padrao")
    ids = {e.sinal for e in padrao.evidencias}
    assert ids == {"historico:H1", "historico:H2"}  # H3 (40 dias) fica de fora


def test_sem_historico_nao_ha_palpite_de_padrao():
    ps = perceber(CARLOS, triar(CARLOS))
    assert all(p.tipo != "padrao" for p in ps)


def test_risco_recorrencia_so_sugere_nao_altera_urgencia():
    t = triar(CARLOS)
    antes = t.model_copy()
    ps = perceber(CARLOS, t, HIST)
    risco = next(p for p in ps if p.tipo == "risco_recorrencia")
    assert risco.sugere_subir_urgencia is True
    assert t == antes  # triagem intacta


def test_leituras_sao_5_ids_validos_com_prazo_em_primeiro_para_carlos():
    ps = perceber(CARLOS, triar(CARLOS), HIST)
    for p in ps:
        assert len(p.leituras) == 5 and set(p.leituras) <= set(LEITURAS)
    assert ps[0].leituras[0] in {"pressa_prazo", "cansaco_repeticao"}


def test_hipoteses_em_tom_de_duvida_e_sem_rotulo():
    for p in perceber(CARLOS, triar(CARLOS), HIST):
        assert any(w in p.hipotese.lower() for w in ("pode", "parece", "talvez"))
        assert p.pergunta_confirmacao.endswith("?")


def test_guardrail_rejeita_hipotese_com_rotulo():
    from src.painel import Palpite
    from src.percepcao import _ROTULO, _validar_hipoteses
    from src.triagem import Motivo

    hipotese_rotulada = "Você está muito nervoso e isso atrapalha."
    assert _ROTULO.search(hipotese_rotulada) is not None
    palpite = Palpite(
        tipo="padrao",
        hipotese=hipotese_rotulada,
        evidencias=[Motivo(sinal="chamado", trecho="precisamos de ajuda")],
        confianca="baixa",
        pergunta_confirmacao="Faz sentido revisar este atendimento?",
        leituras=["pressa_prazo"],
    )
    with pytest.raises(ValueError, match="rótulo"):
        _validar_hipoteses([palpite])

    palpite_limpo = palpite.model_copy(
        update={"hipotese": "Pode ser que uma solução provisória ajude antes da correção."}
    )
    _validar_hipoteses([palpite_limpo])


def test_guardrail_rejeita_rotulo_sem_acento_e_reconhece_provisoria_sem_acento():
    from src.painel import Palpite
    from src.percepcao import _validar_hipoteses
    from src.triagem import Motivo

    palpite = Palpite(
        tipo="padrao",
        hipotese="Voce esta muito nervoso com o atraso.",
        evidencias=[Motivo(sinal="chamado", trecho="atraso")],
        confianca="baixa",
        pergunta_confirmacao="Faz sentido revisar este atendimento?",
        leituras=["pressa_prazo"],
    )
    with pytest.raises(ValueError, match="rótulo"):
        _validar_hipoteses([palpite])

    texto = "O sistema travou e preciso ate meio-dia, tem alguma solucao provisoria?"
    ps = perceber(texto, triar(texto))
    assert all(p.tipo != "necessidade_nao_dita" for p in ps)


def test_leituras_fallback_sem_texto_prioriza_sinais_esperados():
    from src.percepcao import _leituras

    ordem_prazo = _leituras({"prazo", "bloqueio"}, pelo_historico=False, texto_mascarado="")
    assert ordem_prazo[0] == "pressa_prazo"
    assert len(ordem_prazo) == 5

    ordem_confianca = _leituras(
        {"risco_saida", "recorrencia"}, pelo_historico=True, texto_mascarado=""
    )
    assert ordem_confianca[0] == "perda_de_confianca"
    assert ordem_confianca[1] == "cansaco_repeticao"


def test_trechos_da_leitura_retorna_evidencias_unicas_por_tipo():
    from src.percepcao import trechos_da_leitura
    from src.triagem import Motivo

    t = triar(CARLOS)
    ps = perceber(CARLOS, t, HIST)

    trechos_prazo = trechos_da_leitura("pressa_prazo", t, ps)
    assert trechos_prazo
    assert all(m.sinal in ("prazo", "bloqueio") for m in trechos_prazo)

    trechos_cansaco = trechos_da_leitura("cansaco_repeticao", t, ps)
    sinais_cansaco = {m.sinal for m in trechos_cansaco}
    assert "historico:H1" in sinais_cansaco
    assert "historico:H2" in sinais_cansaco
    assert len(trechos_cansaco) == len({(m.sinal, m.trecho) for m in trechos_cansaco})

    assert trechos_da_leitura("inseguranca_solucao", t, ps) == []

    t_duvida = triar("Como faço para alterar a assinatura do meu e-mail no portal?")
    trechos_duvida = trechos_da_leitura("duvida_de_uso", t_duvida, [])
    assert trechos_duvida
    assert all(isinstance(m, Motivo) for m in trechos_duvida)
