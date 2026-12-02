"""Máscara de dados pessoais (LGPD): roda ANTES de qualquer agente ver o texto.

Camadas aplicadas nesta ordem, sempre offline:
- credenciais ditas em texto livre ("minha senha é ...");
- padrões com formato fixo: e-mail, CNPJ, CPF, telefone BR (com e sem DDD),
  cartão de pagamento, RG/CNH, CEP e endereço com logradouro;
- heurística local de nomes com prefixos explícitos (Sr./Sra./Dr., saudações,
  "aqui é o", "meu nome é", "para a", "máquina da", assinaturas etc.);
- NER local (Presidio + spaCy em português) para nomes fora desses prefixos,
  pela mesma interface `mascarar()`. Se o modelo falhar, a heurística anterior
  continua valendo.

NÃO valida os dígitos verificadores do CPF/CNPJ: mascara por formato (prefere
mascarar demais a vazar).

Para TEXTO LIVRE que será gravado (resposta final, leitura da analista), use
`mascarar_texto_livre()`: ela é fail-closed quando o NER não completa.
"""
import logging
import re
from typing import Any

from pydantic import BaseModel

from src.empresas import remover_envelope_corporativo

logger = logging.getLogger(__name__)

# Mantido como estava: outros módulos podem importar PADROES.
# A ordem importa: CNPJ (14 dígitos) antes de CPF (11), e CPF antes de telefone.
PADROES = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("CNPJ", re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")),
    ("CPF", re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")),
    ("TELEFONE", re.compile(r"(?<!\d)(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}(?!\d)")),
]

PLACEHOLDER_OMITIDO = "[TEXTO OMITIDO: máscara incompleta]"

# --- Formatos adicionais -----------------------------------------------------
# Credencial dita em texto livre: "minha senha é X", "senha: X", "password=X".
# Com "e" sem acento e valor alfabético, analisa o contexto sintático da cláusula
# em vez de manter lista global de substantivos excluídos (evita vazar "minha senha e portal").
_QUALIFICADOR_SENHA = (
    r"(?:atual|nova|antiga|provis[óo]ria|tempor[áa]ria|inicial|padr[ãa]o|corporativa"
    r"|de[ \t]+[a-zà-ú0-9_-]{2,15})"
)
_SENHA_EXPLICITA = re.compile(
    r"(?i:\b(?:senha|password|pwd|pin)\b)"
    r"(?:[ \t]+[a-zà-ú]{2,12}){0,2}[ \t]*(?:(?:é|eh|:|=)[ \t]*)+"
    r"(?P<valor>[^\s,;]+?)(?=[.,;!?]*(?:\s|$))"
)
_SENHA_SEM_ACENTO = re.compile(
    r"(?P<det>\b(?i:a|o|minha|meu|sua|seu|nossa|nosso)(?:[ \t]+(?i:nova|atual|antiga))?[ \t]+"
    r"|(?:^|(?<=[.,;:!?\n]))[ \t]*)"
    r"(?i:\b(?:senha|password|pwd|pin)\b)"
    rf"(?:[ \t]+(?i:{_QUALIFICADOR_SENHA}))?[ \t]+(?i:e)[ \t]+"
    r"(?P<valor>[^\s,;]+?)(?=[.,;!?]*(?:\s|$))",
    re.MULTILINE,
)
_VERBO_OBJETO_SENHA = re.compile(
    r"\b(?:esquec\w*|perd\w*|err\w*|bloque\w*|troqu\w*|mud\w*|alter\w*|troc\w*|"
    r"reset\w*|redefin\w*|recuper\w*|liber\w*|cri\w*|cadastr\w*|solicit\w*|ped\w*|"
    r"digit\w*|us\w*|test\w*|inform\w*|coloc\w*|pus|botei)\s*$",
    re.IGNORECASE,
)
# Quando a atribuição "minha senha e <valor>" é clara, mascara por padrão; só preserva
# se <valor> for partícula de coordenação (início de outra oração ou outro substantivo).
_INICIO_COORDENACAO_SENHA = re.compile(
    r"^(?:nao|n[ãa]o|nem|precis\w*|quer\w*|gostar\w*|consig\w*|tent\w*|estou|fui|tenho|tive|"
    r"o|a|os|as|um|uma|meu|minha|meus|minhas|seu|sua|seus|suas|nosso|nossa)$",
    re.IGNORECASE,
)
_TEM_DIGITO_OU_SIMBOLO = re.compile(r"(?:\d|[@#$%&*!_+=~^/-])")

# RG com pontuação (12.345.678-9) vale sozinho; sem pontuação, só com a palavra-chave.
_RG_FORMATADO = re.compile(r"(?<![\d.])\d{1,2}\.\d{3}\.\d{3}-[\dXx](?!\d)")
_DOC_CONTEXTO = re.compile(
    r"(?P<chave>(?i:\b(?:RG|CNH|identidade|passaporte)\b)[^\d\n]{0,20}?)"
    r"(?P<numero>\d[\d.\- ]{4,14}[\dXx])(?!\d)"
)

_CEP_FORMATADO = re.compile(r"(?<![\d-])\d{5}-\d{3}(?!\d)")
_CEP_CONTEXTO = re.compile(r"(?P<chave>(?i:\bCEP\b)[^\d\n]{0,5}?)(?P<numero>\d{8})(?!\d)")

_PAL_END = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][\wÀ-ÿ'-]*"
_PART_END = rf"(?:d[aeo]s?[ \t]+)?{_PAL_END}"
_ENDERECO = re.compile(
    r"(?i:\b(?:rua|avenida|av\.?|alameda|travessa|pra[çc]a|estrada|rodovia|largo))"
    rf"[ \t]+{_PART_END}(?:[ \t]+{_PART_END}){{0,3}}"
    r"(?:,?[ \t]*(?:n[ºo°.]?[ \t]*)?\d{1,5}\b)?"
)

# Telefone sem DDD: exige hífen (99876-5432 / 3456-7890) e ignora intervalos de ano.
_TELEFONE_LOCAL = re.compile(
    r"(?<![\d-])(?!(?:19|20)\d{2}-(?:19|20)\d{2})9?\d{4}-\d{4}(?![\d-])"
)

# Cartão: candidato de 13 a 19 dígitos; mascara se vier agrupado como cartão
# (4-4-4-4 ou 4-6-5) ou, sem separadores, se passar no algoritmo de Luhn.
_CARTAO_CANDIDATO = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_CARTAO_AGRUPADO = re.compile(r"\d{4}(?:[ -]\d{4}){3}|\d{4}[ -]\d{6}[ -]\d{5}")


def _luhn_ok(digitos: str) -> bool:
    soma = 0
    for i, c in enumerate(reversed(digitos)):
        d = int(c)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        soma += d
    return soma % 10 == 0


def _substituir_valor(m: re.Match[str]) -> str:
    bruto = m.group(0)
    ini = m.start("valor") - m.start(0)
    fim = m.end("valor") - m.start(0)
    return f"{bruto[:ini]}[SENHA]{bruto[fim:]}"


def _mascarar_senhas(texto: str) -> tuple[str, int]:
    total = 0

    def _sub_explicito(m: re.Match[str]) -> str:
        nonlocal total
        total += 1
        return _substituir_valor(m)

    texto = _SENHA_EXPLICITA.sub(_sub_explicito, texto)

    def _sub_sem_acento(m: re.Match[str]) -> str:
        nonlocal total
        valor = m.group("valor")
        depois = texto[m.end() :]
        if _TEM_DIGITO_OU_SIMBOLO.search(valor):
            if re.fullmatch(r"\d{1,3}", valor) and re.match(
                r"^[ \t]+[a-zà-ú]", depois, re.IGNORECASE
            ):
                return m.group(0)
        else:
            antes = re.split(r"[,.;:!?\n]", texto[max(0, m.start() - 35) : m.start()])[-1]
            if _VERBO_OBJETO_SENHA.search(antes):
                return m.group(0)
            if _INICIO_COORDENACAO_SENHA.fullmatch(valor) and re.match(r"^[ \t]+\S", depois):
                return m.group(0)
        total += 1
        return _substituir_valor(m)

    texto = _SENHA_SEM_ACENTO.sub(_sub_sem_acento, texto)
    return texto, total


def _mascarar_documentos(texto: str) -> tuple[str, int]:
    texto, n1 = _RG_FORMATADO.subn("[RG]", texto)
    texto, n2 = _DOC_CONTEXTO.subn(lambda m: f"{m.group('chave')}[DOCUMENTO]", texto)
    return texto, n1 + n2


def _mascarar_cep(texto: str) -> tuple[str, int]:
    texto, n1 = _CEP_FORMATADO.subn("[CEP]", texto)
    texto, n2 = _CEP_CONTEXTO.subn(lambda m: f"{m.group('chave')}[CEP]", texto)
    return texto, n1 + n2


def _mascarar_cartoes(texto: str) -> tuple[str, int]:
    total = 0

    def _sub(m: re.Match[str]) -> str:
        nonlocal total
        bruto = m.group(0)
        digitos = re.sub(r"\D", "", bruto)
        if not 13 <= len(digitos) <= 19:
            return bruto
        if _CARTAO_AGRUPADO.fullmatch(bruto) or _luhn_ok(digitos):
            total += 1
            return "[CARTAO]"
        return bruto

    return _CARTAO_CANDIDATO.sub(_sub, texto), total


def _sub_simples(padrao: re.Pattern[str], tipo: str):
    def _aplicar(texto: str) -> tuple[str, int]:
        return padrao.subn(f"[{tipo}]", texto)

    return _aplicar


# Ordem das etapas de formato (cada uma devolve texto e quantidade mascarada).
# Telefone com DDD antes de cartão; telefone local por último (exige hífen).
_ETAPAS_FORMATO = [
    ("SENHA", _mascarar_senhas),
    ("EMAIL", _sub_simples(PADROES[0][1], "EMAIL")),
    ("CNPJ", _sub_simples(PADROES[1][1], "CNPJ")),
    ("CPF", _sub_simples(PADROES[2][1], "CPF")),
    ("TELEFONE", _sub_simples(PADROES[3][1], "TELEFONE")),
    ("CARTAO", _mascarar_cartoes),
    ("DOCUMENTO", _mascarar_documentos),
    ("CEP", _mascarar_cep),
    ("ENDERECO", _sub_simples(_ENDERECO, "ENDERECO")),
    ("TELEFONE", _sub_simples(_TELEFONE_LOCAL, "TELEFONE")),
]

# --- Nomes -------------------------------------------------------------------
# Nome próprio simples ou composto (ex.: "Carlos", "Maria Clara", "João da Silva").
# Entre as palavras do nome só vale espaço/tab (nunca quebra de linha): um nome
# não atravessa linhas, o que preserva cargos escritos na linha seguinte.
_PALAVRA_NOME = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{1,}"
_NOME_GRUPO = (
    rf"({_PALAVRA_NOME}(?:[ \t]+(?:(?:da|de|do|dos|das)[ \t]+)?{_PALAVRA_NOME}){{0,2}})"
)

# Contextos explícitos onde um nome próprio de pessoa aparece em chamados de service desk.
# (?i:...) fica apenas no prefixo para que _NOME_GRUPO continue exigindo inicial maiúscula.
_PADROES_NOME = [
    re.compile(rf"\b((?:Sr\.?|Sra\.?|Srta\.?|Dr\.?|Dra\.?)\s+){_NOME_GRUPO}"),
    re.compile(rf"\b((?i:(?:aqui\s+[ée]|sou|quem\s+fala\s+[ée])\s+(?:o|a))\s+){_NOME_GRUPO}"),
    re.compile(rf"\b((?i:(?:meu\s+nome\s+[ée]|me\s+chamo|chamo-me))\s+){_NOME_GRUPO}"),
    re.compile(rf"\b((?i:(?:para\s+(?:o|a)|m[áa]quina\s+(?:do|da)|computador\s+(?:do|da)|usu[áa]rio\s+(?:do|da)|conta\s+(?:do|da)))\s+){_NOME_GRUPO}"),
    re.compile(rf"\b((?i:(?:atenciosamente|att\.?|obrigad[oa]|abs\.?)),?\s+){_NOME_GRUPO}"),
    # Saudações: "Olá Carlos Souza", "Prezada Ana", "Bom dia Marina".
    re.compile(
        rf"\b((?i:(?:ol[áa]|oi|bom\s+dia|boa\s+tarde|boa\s+noite|prezad[oa]s?|cari?[oa]|querid[oa]))"
        rf"[ \t]*,?[ \t]+){_NOME_GRUPO}"
    ),
]

# Termos capitalizados comuns em TI/negócio que não são nomes de pessoas.
_NAO_NOMES = {
    "Excel", "Word", "Outlook", "Teams", "Power", "Windows", "Linux", "Mac",
    "Google", "Microsoft", "Oracle", "Salesforce", "ServiceNow", "Zendesk",
    "Campinas", "Brasil", "Segunda", "Terça", "Terca", "Quarta", "Quinta", "Sexta",
    "Sábado", "Sabado", "Domingo", "Janeiro", "Fevereiro", "Março", "Abril", "Maio",
    "Junho", "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro",
    "Senhor", "Senhora", "Senhores", "Senhoras", "Equipe", "Time", "Pessoal", "Todos",
}

# Palavras de cargo/área: encerram o nome (ex.: assinatura "Marina Analista de Suporte").
_PALAVRAS_CARGO = {
    "Analista", "Suporte", "Atendimento", "Atendente", "Gerente", "Coordenador",
    "Coordenadora", "Diretor", "Diretora", "Técnico", "Tecnico", "Técnica", "Tecnica",
    "Supervisor", "Supervisora", "Assistente", "Especialista", "Cliente", "Clientes",
    "Helpdesk", "Service", "Desk",
}
_LIGACOES = {"da", "de", "do", "dos", "das"}


class ResultadoMascara(BaseModel):
    texto: str
    tipos_encontrados: list[str]
    ner_disponivel: bool = False


def _dividir_nome(candidato: str) -> tuple[str, str]:
    """Separa o nome do que vem depois dele quando aparece uma palavra de cargo."""
    partes = re.split(r"([ \t]+)", candidato)  # índices pares = palavras
    corte = len(partes)
    for i in range(0, len(partes), 2):
        if partes[i] in _PALAVRAS_CARGO:
            corte = i - 1 if i > 0 else 0
            break
    # Uma ligação solta ("de") no fim do nome pertence ao que vem depois.
    while corte >= 3 and partes[corte - 1] in _LIGACOES:
        corte -= 2
    return "".join(partes[:corte]), "".join(partes[corte:])


def _mascarar_nomes(texto: str) -> tuple[str, int]:
    total = 0

    def _substituir(m: re.Match[str]) -> str:
        nonlocal total
        prefixo, candidato = m.group(1), m.group(2)
        nome, resto = _dividir_nome(candidato)
        palavras = [p for p in nome.split() if p not in _LIGACOES]
        if not palavras or all(p in _NAO_NOMES for p in palavras):
            return m.group(0)
        total += 1
        return f"{prefixo}[NOME]{resto}"

    for padrao in _PADROES_NOME:
        texto = padrao.sub(_substituir, texto)
    return texto, total


def _nomes_por_ner(texto: str) -> tuple[list[tuple[int, int]], bool]:
    """Importa o NER sob demanda e devolve se a análise realmente completou."""
    try:
        from src.ner_local import nomes_encontrados_com_estado
    except Exception:
        return [], False
    return nomes_encontrados_com_estado(texto)


def mascarar(texto: str) -> ResultadoMascara:
    """Mascara um chamado, aplicando todas as camadas offline.

    O texto de entrada pode conter dados pessoais; apenas o texto mascarado e
    os tipos encontrados devem circular pelos adaptadores e pela auditoria.

    Raises:
        ValueError: se o texto for vazio ou não for uma string.
    """
    if not texto or not isinstance(texto, str):
        raise ValueError("texto deve ser uma string não vazia")

    texto = remover_envelope_corporativo(texto)
    if len(texto.strip()) < 3:
        logger.warning("mascarar: texto muito curto (%d chars)", len(texto))
        return ResultadoMascara(
            texto=texto.strip(),
            tipos_encontrados=[],
            ner_disponivel=False,
        )

    encontrados: list[str] = []
    for tipo, etapa in _ETAPAS_FORMATO:
        texto, n = etapa(texto)
        encontrados.extend([tipo] * n)

    texto, n_nomes = _mascarar_nomes(texto)
    encontrados.extend(["NOME"] * n_nomes)

    spans, ner_ok = _nomes_por_ner(texto)
    for inicio, fim in reversed(spans):
        trecho = texto[inicio:fim]
        if not trecho or all(palavra in _NAO_NOMES for palavra in trecho.split()):
            continue
        texto = texto[:inicio] + "[NOME]" + texto[fim:]
        encontrados.append("NOME")

    return ResultadoMascara(
        texto=texto,
        tipos_encontrados=encontrados,
        ner_disponivel=ner_ok,
    )


def mascarar_texto_livre(texto: str | None, *, exigir_ner: bool = True) -> str | None:
    """Ponto único de máscara para texto livre que será GRAVADO (resposta final etc.).

    - `None` volta `None`; texto vazio ou de 1-2 caracteres volta como veio.
    - Fail-closed: se o NER não completou e `exigir_ner` é True, o texto NÃO é
      devolvido: vira `PLACEHOLDER_OMITIDO`, para nenhum nome vazar pelo
      armazenamento. Passe `exigir_ner=False` só se o dono do projeto aceitar
      gravar o texto com a máscara parcial (regex e heurísticas).
    """
    if texto is None:
        return None
    if not isinstance(texto, str):
        raise TypeError("texto livre deve ser str ou None")
    if len(texto.strip()) < 3:
        return texto
    resultado = mascarar(texto)
    if exigir_ner and not resultado.ner_disponivel:
        logger.warning("mascarar_texto_livre: NER indisponível; texto omitido")
        return PLACEHOLDER_OMITIDO
    return resultado.texto 


# Campos de texto livre conhecidos em eventos e payloads. Enums, ids e rótulos
# (agente, leitura, urgencia, decisao, origem_*, confianca) ficam de fora de
# propósito: mascará-los corromperia a trilha e a triagem.
_CAMPOS_LIVRES = {
    "texto_final",
    "resposta_final",
    "resposta_anterior",
    "leitura_livre",
    "rascunho_ia",
    "trecho",
    "hipotese",
    "nota_interna",
    "orientacao_tecnica",
}


def mascarar_campos_livres(valor: Any, *, exigir_ner: bool = True) -> Any:
    """Mascara somente os campos livres conhecidos de um evento/payload.

    Percorre dicionários e listas preservando a estrutura. Qualquer chave fora
    de `_CAMPOS_LIVRES` e qualquer valor que não seja texto volta como veio.
    `exigir_ner=False` é reservado à migração de registros antigos: preserva o
    texto quando o NER falha, aplicando apenas regex e heurísticas.
    """
    if isinstance(valor, dict):
        mascarado: dict[Any, Any] = {}
        for chave, item in valor.items():
            if chave in _CAMPOS_LIVRES and (item is None or isinstance(item, str)):
                mascarado[chave] = mascarar_texto_livre(item, exigir_ner=exigir_ner)
            else:
                mascarado[chave] = mascarar_campos_livres(item, exigir_ner=exigir_ner)
        return mascarado
    if isinstance(valor, list):
        return [mascarar_campos_livres(item, exigir_ner=exigir_ner) for item in valor]
    return valor

