"""Testes unitários do Detector de Drift (PSI) e Curadoria Ativa com garantia LGPD."""

import json

import pytest

from src.drift_curadoria import (
    avaliar_drift,
    calcular_psi,
    classificar_psi,
    exportar_dataset_curadoria,
)


def _evento(
    cid: str,
    quando: str,
    intencao: str,
    urgencia: str,
    urgencia_analista: str,
    decisao: str = "aprovou",
    texto_final: str | None = "Resposta padrão.",
    leitura_livre: str | None = None,
    simulado: bool = False,
) -> dict:
    return {
        "quando": quando,
        "chamado_id": cid,
        "agente": "analista",
        "saida": {
            "intencao": intencao,
            "urgencia": urgencia,
            "urgencia_analista": urgencia_analista,
            "urgencia_automatica": False,
            "leitura": "pressa_prazo",
            "leitura_livre": leitura_livre,
            "origem_triagem": "bedrock",
            "origem_rascunho": "bedrock",
        },
        "decisao_analista": decisao,
        "texto_final": texto_final,
        "simulado": simulado,
    }


def test_psi_classifica_estavel_moderado_e_critico():
    # Estável: distribuições idênticas -> PSI == 0.0
    psi_estavel = calcular_psi({"acesso": 50, "falha_sistema": 50}, {"acesso": 50, "falha_sistema": 50})
    assert psi_estavel == 0.0
    assert classificar_psi(psi_estavel) == "estavel"

    # Moderado: deslocamento entre 0.10 e 0.25
    psi_moderado = calcular_psi(
        {"acesso": 60, "falha_sistema": 40},
        {"acesso": 42, "falha_sistema": 58},
    )
    assert 0.10 <= psi_moderado < 0.25
    assert classificar_psi(psi_moderado) == "moderado"

    # Crítico: mudança acentuada >= 0.25 (incluindo categoria nova ausente na baseline)
    psi_critico = calcular_psi(
        {"acesso": 80, "falha_sistema": 20},
        {"acesso": 20, "falha_sistema": 50, "reclamacao": 30},
    )
    assert psi_critico >= 0.25
    assert classificar_psi(psi_critico) == "critico"


def test_calcular_psi_trata_vazios_e_rejeita_epsilon_invalido():
    assert calcular_psi({}, {}) == 0.0
    assert calcular_psi({"acesso": 0}, {"acesso": 10}) == 0.0
    with pytest.raises(ValueError, match="epsilon"):
        calcular_psi({"acesso": 1}, {"acesso": 1}, epsilon=0.0)


def test_avaliar_drift_divide_janelas_e_calcula_discordancia_humano_ia():
    # 5 eventos baseline ("acesso"/"baixa") + 5 eventos recentes ("falha_sistema"/"alta")
    eventos = [
        _evento(
            f"C{i}",
            f"2026-11-2{i}T10:00:00+00:00",
            intencao="acesso",
            urgencia="baixa",
            urgencia_analista="baixa",
            decisao="aprovou",
        )
        for i in range(1, 6)
    ] + [
        _evento(
            f"C{i}",
            f"2026-11-2{i}T10:00:00+00:00",
            intencao="falha_sistema",
            urgencia="alta",
            urgencia_analista="media",  # analista discordou da IA nos 5 recentes
            decisao="editou",
        )
        for i in range(6, 11)
    ]

    relatorio = avaliar_drift(eventos, minimo_amostra=10)
    assert relatorio.amostra_insuficiente is False
    assert relatorio.total_decisoes == 10
    assert relatorio.status_intencao == "critico"
    assert relatorio.status_urgencia == "critico"
    assert relatorio.status_geral == "critico"
    assert relatorio.taxa_discordancia_urgencia == pytest.approx(0.5)
    assert relatorio.taxa_intervencao_resposta == pytest.approx(0.5)
    assert relatorio.comparacoes_urgencia == 10


def test_avaliar_drift_sinaliza_amostra_insuficiente_com_poucas_decisoes():
    eventos = [
        _evento("C1", "2026-11-28T10:00:00+00:00", "acesso", "baixa", "alta", decisao="rejeitou")
    ]
    relatorio = avaliar_drift(eventos, minimo_amostra=10)
    assert relatorio.amostra_insuficiente is True
    assert relatorio.psi_geral == 0.0
    assert relatorio.taxa_discordancia_urgencia == 1.0
    assert relatorio.taxa_intervencao_resposta == 1.0


def test_exportar_dataset_curadoria_remove_pii_e_ignora_simulados_por_padrao():
    eventos = [
        _evento(
            "C1",
            "2026-11-28T10:00:00+00:00",
            intencao="acesso",
            urgencia="alta",
            urgencia_analista="alta",
            decisao="editou",
            texto_final="Olá Carlos Silva, ligue para (11) 98765-4321 ou escreva para carlos@empresa.com.br.",
            leitura_livre="Cliente informou CPF 123.456.789-09 na conversa.",
            simulado=False,
        ),
        _evento(
            "C2",
            "2026-11-28T11:00:00+00:00",
            intencao="duvida",
            urgencia="baixa",
            urgencia_analista="baixa",
            simulado=True,
        ),
    ]
    textos = {
        "C1": "Sou Maria Oliveira, CPF 123.456.789-09, email maria@teste.com, sistema fora do ar.",
        "C2": "Texto simulado.",
    }

    jsonl_real, qtd_real = exportar_dataset_curadoria(eventos, textos_por_chamado=textos)
    assert qtd_real == 1
    assert "123.456.789-09" not in jsonl_real
    assert "carlos@empresa.com.br" not in jsonl_real
    assert "maria@teste.com" not in jsonl_real
    assert "98765-4321" not in jsonl_real
    assert "[CPF]" in jsonl_real
    assert "[EMAIL]" in jsonl_real
    assert "[TELEFONE]" in jsonl_real

    registro = json.loads(jsonl_real.strip())
    assert registro["chamado_id"] == "C1"
    assert registro["urgencia_analista"] == "alta"
    assert registro["simulado"] is False

    # Com incluir_simulados=True (modo demonstração), ambos entram
    _, qtd_todos = exportar_dataset_curadoria(
        eventos, textos_por_chamado=textos, incluir_simulados=True
    )
    assert qtd_todos == 2


def test_exportar_dataset_curadoria_omite_texto_quando_ner_indisponivel(monkeypatch):
    """Regressão do PR #5: sem NER, nenhum texto livre segue para o JSONL."""
    from src import mascara
    from src.mascara import PLACEHOLDER_OMITIDO, ResultadoMascara

    monkeypatch.setattr(
        mascara,
        "mascarar",
        lambda texto: ResultadoMascara(
            texto=texto, tipos_encontrados=[], ner_disponivel=False
        ),
    )
    eventos = [
        _evento(
            "C1",
            "2026-11-28T10:00:00+00:00",
            "acesso",
            "alta",
            "alta",
            texto_final="Olá Carlos Silva, ligue para (11) 98765-4321.",
            leitura_livre="A cliente Maria Oliveira informou CPF 123.456.789-09.",
        )
    ]

    jsonl, qtd = exportar_dataset_curadoria(
        eventos, textos_por_chamado={"C1": "Sou João Pereira, CPF 123.456.789-09."}
    )

    assert qtd == 1
    registro = json.loads(jsonl.strip())
    assert registro["texto_mascarado"] == PLACEHOLDER_OMITIDO
    assert registro["resposta_final_mascarada"] == PLACEHOLDER_OMITIDO
    assert registro["leitura_livre"] == PLACEHOLDER_OMITIDO
    assert "Carlos Silva" not in jsonl
    assert "Maria Oliveira" not in jsonl
    assert "João Pereira" not in jsonl
