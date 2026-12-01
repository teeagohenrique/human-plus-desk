"""Triagem insensível a acentos: chamados reais costumam ser digitados sem acentuação."""

import unicodedata

import pytest

from src.llm import validar_triagem_trechos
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

    # Negação com "estava" e conjunção adversativa "mas" (com e sem vírgula)
    assert triar("Antes não estava lento, só tenho uma dúvida").intencao == "duvida"
    for frase_mas in [
        "O sistema não está lento, mas travou.",
        "O sistema não está lento mas travou.",
    ]:
        t_mas = triar(frase_mas)
        assert t_mas.intencao == "falha_sistema"
        assert [m.trecho for m in t_mas.motivos_intencao] == ["travou"]


def test_entrada_decomposta_nfd_preserva_diacritico_final_no_trecho():
    texto_nfd = unicodedata.normalize("NFD", "Preciso até amanhã")
    t = triar(texto_nfd)
    prazos = [m.trecho for m in t.motivos_urgencia if m.sinal == "prazo"]
    assert prazos == [unicodedata.normalize("NFD", "até amanhã")]
    ok, invalidos = validar_triagem_trechos(t, texto_nfd)
    assert ok, invalidos


def test_negacao_em_urgencia_e_contraste_com_falta_de_acesso():
    for frase_nao_urg in [
        "Não é urgente, pode ver quando puder",
        "Não é muito urgente, pode ver quando puder",
        "Isso não é para hoje, pode ficar para a próxima semana",
    ]:
        t_urg = triar(frase_nao_urg)
        assert t_urg.urgencia == "baixa", frase_nao_urg
        assert t_urg.motivos_urgencia == [], frase_nao_urg

    # Negação de incapacidade ("não consigo trabalhar") e sintomas afirmados seguem válidos
    t_bloq = triar("Não consigo trabalhar ainda hoje por causa do bloqueio")
    assert t_bloq.urgencia == "alta"

    t_fora = triar("O portal está fora do ar desde cedo")
    assert t_fora.intencao == "falha_sistema"
    assert [m.trecho for m in t_fora.motivos_intencao] == ["fora do ar"]

    # Mudança de cláusula após conjunção adversativa preserva o sintoma/prazo afirmado
    t_mas_fora = triar("O sistema não está lento, mas está fora do ar")
    assert t_mas_fora.intencao == "falha_sistema"
    assert [m.trecho for m in t_mas_fora.motivos_intencao] == ["fora do ar"]

    t_mas_prazo = triar("Não é para hoje, mas precisa sair até amanhã")
    assert t_mas_prazo.urgencia == "media"
    assert [m.trecho for m in t_mas_prazo.motivos_urgencia] == ["até amanhã"]

    # Ausência real de acesso ("não tem acesso" / "nao tenho acesso") permanece positiva
    assert triar("O usuário não tem acesso ao ERP").intencao == "acesso"
    assert triar("Nao tenho acesso ao portal").intencao == "acesso"
    assert triar("O sistema não está lento").intencao == "indefinida"
    assert triar("O sistema não está fora do ar").intencao == "indefinida"

    # Sintoma afirmado antes da negação e "não só/apenas" não são descartados
    t_antes = triar("O sistema travou e não está lento")
    assert t_antes.intencao == "falha_sistema"
    assert [m.trecho for m in t_antes.motivos_intencao] == ["travou"]

    t_nao_so = triar("Não só está lento como também travou")
    assert t_nao_so.intencao == "falha_sistema"
    assert {m.trecho for m in t_nao_so.motivos_intencao} >= {"travou", "lento"}
