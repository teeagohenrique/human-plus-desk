"""Formatos brasileiros que a máscara deixava passar, e proteção de assinatura/cargo.

Dados 100% fictícios. Casos vindos da análise do projeto (Passo 2).
"""
from unittest.mock import patch

from src.mascara import PLACEHOLDER_OMITIDO, mascarar, mascarar_texto_livre


# --- Formatos que vazavam ------------------------------------------------------
def test_mascara_rg_formatado():
    r = mascarar("O RG é 12.345.678-9")
    assert "12.345.678-9" not in r.texto
    assert "RG" in r.tipos_encontrados or "DOCUMENTO" in r.tipos_encontrados


def test_mascara_rg_sem_pontuacao_so_com_palavra_chave():
    r = mascarar("Meu RG 123456789 está no cadastro")
    assert "123456789" not in r.texto
    # sem a palavra-chave, número solto não é mascarado como documento
    assert "123456789" in mascarar("Protocolo interno 123456789 aberto").texto


def test_mascara_cep_formatado_e_com_palavra_chave():
    assert "13010-000" not in mascarar("CEP 13010-000").texto
    assert "13010000" not in mascarar("CEP: 13010000").texto


def test_mascara_endereco_com_logradouro():
    r = mascarar("Moro na Rua das Flores, 123, CEP 13010-000")
    assert "Flores" not in r.texto
    assert "123" not in r.texto
    assert "13010-000" not in r.texto
    assert "ENDERECO" in r.tipos_encontrados and "CEP" in r.tipos_encontrados


def test_mascara_telefone_sem_ddd():
    for tel in ["99876-5432", "3456-7890"]:
        r = mascarar(f"o telefone é {tel}")
        assert tel not in r.texto, tel
        assert "TELEFONE" in r.tipos_encontrados, tel


def test_mascara_senha_dita_em_texto():
    for frase in [
        "minha senha é Abc@2026",
        "senha: Abc@2026",
        "password=Abc@2026",
        "a senha atual é Abc@2026.",
    ]:
        r = mascarar(frase)
        assert "Abc@2026" not in r.texto, frase
        assert "SENHA" in r.tipos_encontrados, frase


def test_nao_mascara_mencao_a_senha_sem_valor():
    texto = "Esqueci minha senha, preciso resetar"
    assert mascarar(texto).texto == texto


def test_mascara_cartao_agrupado_e_contiguo_valido():
    for cartao in ["4111 1111 1111 1111", "4111-1111-1111-1111", "4111111111111111"]:
        r = mascarar(f"Cartão {cartao}")
        assert "4111" not in r.texto, cartao
        assert "CARTAO" in r.tipos_encontrados, cartao


def test_nao_confunde_telefone_e_ano_com_cartao_ou_telefone_local():
    assert "[CARTAO]" not in mascarar("ligue +55 11 98765-4321 por favor").texto
    assert "[TELEFONE]" in mascarar("ligue +55 11 98765-4321 por favor").texto
    texto = "Ano letivo 2026-2027 e chamado 4521 no 3º andar"
    assert mascarar(texto).texto == texto


# --- Nomes: saudação e assinatura ---------------------------------------------
def test_mascara_nome_apos_saudacao_e_demais_dados_da_mesma_frase():
    r = mascarar("Olá Carlos Souza, CPF 123.456.789-09, tel (11) 99876-5432")
    assert "Carlos" not in r.texto and "Souza" not in r.texto
    assert "123.456.789-09" not in r.texto
    assert "99876-5432" not in r.texto


def test_saudacao_generica_nao_vira_nome():
    for texto in ["Olá, tudo bem?", "Prezados Senhores, segue o chamado.", "Olá Equipe, bom dia."]:
        assert "[NOME]" not in mascarar(texto).texto, texto


def test_assinatura_em_linhas_preserva_o_cargo():
    r = mascarar("Atenciosamente,\nMarina\nAnalista de Suporte ao Cliente")
    assert r.texto == "Atenciosamente,\n[NOME]\nAnalista de Suporte ao Cliente"


def test_assinatura_na_mesma_linha_preserva_o_cargo():
    r = mascarar("Att. Marina Analista de Suporte ao Cliente")
    assert "Marina" not in r.texto
    assert "Analista de Suporte ao Cliente" in r.texto


def test_assinatura_em_uma_linha_com_virgula():
    r = mascarar("Atenciosamente, Marina, Analista de Suporte ao Cliente")
    assert r.texto == "Atenciosamente, [NOME], Analista de Suporte ao Cliente"


# --- Ponto único para texto livre gravado -------------------------------------
def test_texto_livre_none_e_curto_passam_sem_erro():
    assert mascarar_texto_livre(None) is None
    assert mascarar_texto_livre("ok") == "ok"


def test_texto_livre_mascara_quando_ner_completa():
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        saida = mascarar_texto_livre("Olá Carlos Souza, CPF 123.456.789-09")
    assert "Carlos" not in saida and "123.456.789-09" not in saida


def test_texto_livre_fail_closed_quando_ner_falha():
    with patch("src.mascara._nomes_por_ner", return_value=([], False)):
        assert mascarar_texto_livre("Olá Beatriz Lima") == PLACEHOLDER_OMITIDO
        parcial = mascarar_texto_livre("Olá Beatriz Lima", exigir_ner=False)
    assert "Beatriz" not in parcial  # a heurística de saudação ainda protege


def test_texto_livre_idempotente():
    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        uma = mascarar_texto_livre("Olá Carlos Souza, CPF 123.456.789-09")
        duas = mascarar_texto_livre(uma)
    assert uma == duas


def test_mascara_senha_e_nomes_sem_acento():
    for frase, segredo in [
        ("minha senha e Abc@2026", "Abc@2026"),
        ("minha senha e 123456", "123456"),
        ("minha senha e azulmarinho", "azulmarinho"),
        ("a senha provisoria e mudarsenha.", "mudarsenha"),
        ("minha senha e portal", "portal"),
        ("minha senha e login", "login"),
        ("minha senha e acesso", "acesso"),
        ("Troquei minha senha, a nova senha e portal.", "portal"),
        ("minha senha e portal não funciona", "portal"),
        ("minha senha e portal nao funciona", "portal"),
        ("minha senha e portal caiu desde ontem", "portal"),
    ]:
        r = mascarar(frase)
        assert "SENHA" in r.tipos_encontrados, frase
        assert "[SENHA]" in r.texto and segredo not in r.texto, (frase, r.texto)

    r_repetida = mascarar("minha senha e senha")
    assert r_repetida.texto == "minha senha e [SENHA]"
    assert "SENHA" in r_repetida.tipos_encontrados

    # Frases naturais sem atribuição declarativa não podem virar [SENHA]
    for frase_comum in [
        "Esqueci minha senha e preciso resetar",
        "Preciso trocar senha e login",
        "Solicito liberar senha e acesso",
        "Esqueci minha senha do portal e não consigo entrar.",
        "Troquei minha senha e 2 colegas tambem",
        "Digitei minha senha e não entrou",
        "Minha senha e meu login nao funcionam",
        "A senha e o acesso foram bloqueados",
    ]:
        assert "[SENHA]" not in mascarar(frase_comum).texto, frase_comum

    with patch("src.mascara._nomes_por_ner", return_value=([], False)):
        for texto_marco in ["Olá Marco, preciso de ajuda", "Bom dia, aqui e o Marco."]:
            r_marco = mascarar(texto_marco)
            assert "Marco" not in r_marco.texto and "[NOME]" in r_marco.texto, r_marco.texto

    with patch("src.mascara._nomes_por_ner", return_value=([], True)):
        for texto, nome in [
            ("Bom dia, aqui e o Carlos.", "Carlos"),
            ("Meu nome e Maria Clara.", "Maria Clara"),
            ("Instalar na maquina da Paula.", "Paula"),
            ("Liberar usuario do Joao.", "Joao"),
        ]:
            r = mascarar(texto)
            assert nome not in r.texto and "[NOME]" in r.texto, (texto, r.texto)

        assinatura = mascarar("Att. Carlos Tecnico de Suporte")
        assert "Carlos" not in assinatura.texto
        assert "Tecnico de Suporte" in assinatura.texto

        assert "[NOME]" not in mascarar("Reuniao marcada para Terca em Marco.").texto

