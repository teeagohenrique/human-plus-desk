"""Triagem insensível a acentos: chamados reais costumam ser digitados sem acentuação."""

import pytest

from src.triagem import triar

COM_ACENTO = (
    "Pela terceira vez o sistema travou e o fechamento do mês precisa sair até meio-dia"
)
SEM_ACENTO = (
    "Pela terceira vez o sistema travou e o fechamento do mes precisa sair ate meio-dia"
)


def test_urgencia_igual_com_e_sem_acento():
    a, b = triar(COM_ACENTO), triar(SEM_ACENTO)
    assert a.urgencia == b.urgencia == "alta"
    assert a.pontuacao_urgencia == b.pontuacao_urgencia
    assert {m.sinal for m in a.motivos_urgencia} == {m.sinal for m in b.motivos_urgencia}


@pytest.mark.parametrize("texto", [COM_ACENTO, SEM_ACENTO, "ATÉ O MEIO-DIA, URGÊNCIA!"])
def test_trechos_continuam_literais_do_original(texto):
    t = triar(texto)
    for m in t.motivos_urgencia + t.motivos_intencao:
        assert m.trecho in texto


def test_trecho_preserva_acento_digitado_pelo_usuario():
    t = triar("Preciso disso até meio-dia, é urgente")
    prazos = [m.trecho for m in t.motivos_urgencia if m.sinal == "prazo"]
    assert prazos and prazos[0].startswith("até")


@pytest.mark.parametrize(
    "com, sem, intencao",
    [
        ("Não consigo entrar, senha bloqueada", "Nao consigo entrar, senha bloqueada", "acesso"),
        ("Tenho uma dúvida: é possível trocar?", "Tenho uma duvida: e possivel trocar?", "duvida"),
        ("Isso é um absurdo, péssimo", "Isso e um absurdo, pessimo", "reclamacao"),
    ],
)
def test_intencao_igual_com_e_sem_acento(com, sem, intencao):
    a, b = triar(com), triar(sem)
    assert a.intencao == b.intencao == intencao
    assert len(a.motivos_intencao) == len(b.motivos_intencao)


def test_variantes_da_lista_nao_duplicam_motivos():
    t = triar("O sistema não abre e não funciona")
    trechos = [m.trecho.lower() for m in t.motivos_intencao]
    assert len(trechos) == len(set(trechos))


def test_negacao_local_evita_falso_positivo_de_falha():
    t = triar("O sistema não está lento, só tenho uma dúvida sobre o relatório")
    assert t.intencao == "duvida"

    # Expressões já negativas continuam funcionando e mantendo confiança alta
    t2 = triar("O sistema não abre e não funciona")
    assert t2.intencao == "falha_sistema"
    assert t2.confianca == "alta"

    # Se negar primeiro e afirmar depois, a segunda ocorrência ainda conta
    t3 = triar("Antes não estava lento, mas agora travou de vez")
    assert t3.intencao == "falha_sistema"

    # "sem acesso" significa ausência de acesso (positivo para acesso), nunca negação
    t4 = triar("Estou sem acesso ao ERP desde cedo")
    assert t4.intencao == "acesso"
