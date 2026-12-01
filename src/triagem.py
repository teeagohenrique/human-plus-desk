"""Agente 1: Triagem (intenção + urgência), versão por regras, sem LLM.

Princípios:
- Toda classificação vem com o TRECHO LITERAL do chamado que a motivou.
- Regra "sem trecho, sem campo": urgência acima de baixa exige motivo; intenção
  definida exige motivo.
- A confiança é uma heurística simples, AINDA NÃO calibrada com dados reais.
- A empresa define as regras de urgência de verdade; aqui são um ponto de partida.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, model_validator

logger = logging.getLogger(__name__)


Intencao = Literal[
    "falha_sistema", "acesso", "reclamacao", "solicitacao", "duvida",
    "rede_conectividade", "email_comunicacao", "hardware_perifericos",
    "dados_integracao", "indefinida",
]


def _sem_acentos(texto: str) -> str:
    """Remove diacríticos (decomposição NFD), mantendo as letras base."""
    nfd = unicodedata.normalize("NFD", texto)
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn")


def _dobrar_com_mapa(texto: str) -> tuple[str, list[int]]:
    """Devolve o texto sem acentos e, para cada caractere dele, o índice no original.

    Permite casar regras com ou sem acento ("até meio-dia" e "ate meio-dia") e ainda
    citar o TRECHO LITERAL do chamado original, preservando "sem trecho, sem campo".
    """
    dobrado: list[str] = []
    mapa: list[int] = []
    for i, c in enumerate(texto):
        for base in _sem_acentos(c):
            dobrado.append(base)
            mapa.append(i)
    return "".join(dobrado), mapa


def _trecho_original(texto: str, mapa: list[int], inicio: int, fim: int) -> str:
    """Converte o intervalo [inicio, fim) do texto dobrado no trecho do original.

    Inclui marcas combinantes ('Mn') após a última letra base para preservar
    entradas já decompostas em NFD (ex.: 'amanha\\u0303').
    """
    pos_inicio = mapa[inicio]
    pos_fim = mapa[fim - 1] + 1
    while pos_fim < len(texto) and unicodedata.category(texto[pos_fim]) == "Mn":
        pos_fim += 1
    return texto[pos_inicio:pos_fim]


_CACHE_REGEX_DOBRADO: dict[re.Pattern, re.Pattern] = {}


def _regex_sem_acentos(regex: re.Pattern) -> re.Pattern:
    """Versão do padrão sem acentos (compilada uma vez), para casar no texto dobrado."""
    dobrado = _CACHE_REGEX_DOBRADO.get(regex)
    if dobrado is None:
        dobrado = re.compile(_sem_acentos(regex.pattern), regex.flags)
        _CACHE_REGEX_DOBRADO[regex] = dobrado
    return dobrado

# Ordem = desempate quando duas intenções têm o mesmo número de palavras.
PALAVRAS_INTENCAO: dict[Intencao, list[str]] = {
    "falha_sistema": ["travou", "travando", "travamento", "fora do ar", "caiu", "erro",
                      "não abre", "nao abre", "lento", "parou de funcionar", "não funciona"],
    "acesso": ["senha", "acesso", "login", "bloqueado", "não consigo entrar", "nao consigo entrar"],
    "reclamacao": ["absurdo", "inaceitável", "inaceitavel", "péssimo", "pessimo", "cancelar"],
    "solicitacao": ["instalar", "instalação", "instalacao", "liberar", "solicito", "solicitação"],
    "duvida": ["como faço", "como faco", "dúvida", "duvida", "onde fica", "é possível", "e possivel"],
    # Rótulos de TI adicionados depois dos genéricos: em empate, a regra antiga
    # continua vencendo (preserva a regressão in-sample de chamados_simulados).
    "rede_conectividade": [
        "internet", "rede cabeada", "cabo de rede", "sem rede", "vpn",
        "conectividade", "acesso remoto", "link caiu", "wi-fi", "wifi",
        "conexão de rede", "conexao de rede", "lentidão na rede", "lentidao na rede",
    ],
    # "e-mail" sozinho é dado de contato/cabeçalho em chamados antigos; só conta
    # como intenção quando acompanha um sintoma de comunicação.
    "email_comunicacao": [
        r"\be-mail\b(?=.*(?:envia|receb|caixa de sa|agenda|sincroniz|travado na caixa))",
        r"\bemail\b(?=.*(?:envia|receb|caixa de sa|agenda|sincroniz|travado na caixa))",
        r"correio eletrônico", r"correio eletronico", "outlook",
        r"caixa de saída", r"caixa de saida", "mensagens externas",
        r"servidor de email", r"servidor de e-mail", "e-mail corporativo",
        r"sincroniza minha agenda", r"sincroniza a agenda",
        "receber e-mails", "recebe e-mails", "recebo e-mails",
        "não recebo e-mails", "nao recebo e-mails", "pararam de receber",
        "não envia nenhum", "nao envia nenhum",
        "não dispara mensagens", "nao dispara mensagens",
    ],
    "hardware_perifericos": [
        "impressora", "leitor de código de barras", "leitor de codigo de barras",
        "leitor do caixa", "teclado", "tecla", "não liga", "nao liga",
        "não dá sinal", "nao da sinal", "folhas em branco", "páginas em branco",
        "paginas em branco", "papel em branco", "bipa",
        "leitor falhou", "periférico leitor", "periferico leitor",
    ],
    "dados_integracao": [
        "integração", "integracao", "crm-erp", "sincroniza os dados",
        "divergência", "divergencia", "saldo do estoque", "importação",
        "importacao", "importar", "arquivo de rotina", "duplicou", "duplica",
        "layout inválido", "layout invalido",
        "saldo do estoque diverge", "divergência entre o saldo", "divergencia entre o saldo",
    ],
}

# sinal -> (regex, peso). Cada sinal conta uma vez.
SINAIS_URGENCIA: dict[str, tuple[re.Pattern, int]] = {
    "prazo": (re.compile(
        r"até\s+(?:o\s+)?meio[- ]dia|até\s+o\s+fim\s+do\s+dia"
        r"|\b(?:até\s+(?:as\s+|às\s+)?|às\s+|as\s+|das\s+)\d{1,2}\s?(?:h|:)\d{0,2}"
        r"|até\s+(?:amanhã|segunda|terça|quarta|quinta|sexta)"
        r"|(?:até|ainda|para|pra)\s+hoje|hoje\s+ainda|urgente|urgência"
        r"|prioridade|emergência|socorro|prazo\s+vence|prazo\s+está\s+estourando"
        r"|prazo\s+está\s+em\s+cima", re.IGNORECASE), 2),
    "recorrencia": (re.compile(
        r"(?:segunda|terceira|quarta|quinta)\s+vez|de\s+novo|novamente|outra\s+vez"
        r"|mais\s+uma\s+vez|toda\s+semana|todo\s+dia", re.IGNORECASE), 1),
    "processo_critico": (re.compile(
        r"fechamento|fechar\s+o\s+mês|faturamento|folha\s+de\s+pagamento|nota\s+fiscal|auditoria"
        r"|processo\s+principal|operação\s+principal|atividade\s+principal"
        r"|comunicação\s+operacional|fluxo\s+comercial"
        r"|pedidos\s+acumulando|lançamentos\s+acumulando|clientes\s+acumulando", re.IGNORECASE), 1),
    "muitos_afetados": (re.compile(
        r"\btod[oa]s?\s+(?:a|o|as|os)\s+(?:equipe|time|setor|área|departamento)|\btodos\b(?!\s+os\s+dias)"
        r"|vários\s+usuários|todo\s+mundo", re.IGNORECASE), 2),
    "bloqueio": (re.compile(
        r"sem\s+conseguir\s+trabalhar|não\s+consigo\s+trabalhar|sem\s+poder\s+trabalhar|parad[oa]s?\b"
        r"|parou|pararam|travou|travaram|travado|bloqueou|impede|impediu", re.IGNORECASE), 1),
    "risco_saida": (re.compile(r"cancelar|trocar\s+de\s+fornecedor|desistir", re.IGNORECASE), 1),
}

LIMIAR_ALTA = 3
LIMIAR_MEDIA = 1


class Motivo(BaseModel):
    sinal: str   # ex.: "prazo", "recorrencia", "palavra_chave"
    trecho: str  # trecho LITERAL do chamado


class Triagem(BaseModel):
    intencao: Intencao
    urgencia: Literal["baixa", "media", "alta"]
    recorrente: bool
    motivos_intencao: list[Motivo]
    motivos_urgencia: list[Motivo]
    pontuacao_urgencia: int
    confianca: Literal["baixa", "media", "alta"]

    @model_validator(mode="after")
    def _sem_trecho_sem_campo(self):
        if self.urgencia != "baixa" and not self.motivos_urgencia:
            raise ValueError("urgência acima de baixa exige ao menos um trecho de motivo")
        if self.intencao != "indefinida" and not self.motivos_intencao:
            raise ValueError("intenção definida exige ao menos um trecho de motivo")
        return self


_NEGACAO_DIRETA = re.compile(
    r"\b(?:nao|nem)(?!\s+(?:so|apenas)\b)\s+"
    r"(?:(?:e|eh|era|eram|esta|estao|estava|estavam|estou|foi|ficou|parece|"
    r"tem|tenho|temos|ha|houve|quero|preciso|precisa|vou|vai)\s+)?"
    r"(?:(?:ser|sair|ficar|estar)\s+)?"
    r"(?:(?:muito|tao|nada|mais|bem|realmente|mesmo|para|pra|ate|de|com|em)\s+){0,2}$",
    re.IGNORECASE,
)
_FALTA_DE_RECURSO = frozenset({"acesso", "senha", "login", "permissao", "retorno"})
_AUXILIAR_FALTA = re.compile(r"\b(?:nao|nem)\s+(?:tem|tenho|temos|ha)\s+$", re.IGNORECASE)


def _negado_no_contexto(dobrado: str, inicio: int, termo: str = "") -> bool:
    """Detecta negação em janela local de cláusula (preserva 'não tem acesso').

    Atua por janela de até 40 caracteres delimitada por pontuação e conjunções
    adversativas (heurística local, sem análise sintática de longa distância).
    """
    janela = dobrado[max(0, inicio - 40) : inicio]
    clausula = re.split(r"[,.;:!?]|\b(?:mas|porem|contudo|entretanto)\b", janela)[-1]
    if not _NEGACAO_DIRETA.search(clausula):
        return False
    return not (termo.strip().lower() in _FALTA_DE_RECURSO and _AUXILIAR_FALTA.search(clausula))


def _achar_palavras(texto: str, palavras: list[str]) -> list[Motivo]:
    """Acha palavras-chave ignorando acentos; o trecho devolvido é o do texto original.

    Variantes com e sem acento da lista colapsam em uma só (sem duplicar motivos).
    Para expressões que não começam por negação, ignora ocorrências negadas
    diretamente na mesma cláusula (ex.: "não está lento").
    """
    dobrado, mapa = _dobrar_com_mapa(texto)
    achados = []
    vistas: set[str] = set()
    for p in palavras:
        chave = _sem_acentos(p).lower()
        if chave in vistas:
            continue
        vistas.add(chave)
        checar_negacao = not chave.startswith("nao ")
        padrao = r"(?:" + chave + r")" if "?=" in chave else rf"\b{re.escape(chave)}\w*"
        for m in re.finditer(padrao, dobrado, re.IGNORECASE):
            if checar_negacao and _negado_no_contexto(dobrado, m.start(), chave):
                continue
            trecho = _trecho_original(texto, mapa, m.start(), m.end())
            achados.append(Motivo(sinal="palavra_chave", trecho=trecho))
            break
    return achados


def triar(texto_mascarado: str) -> Triagem:
    """Classifica o chamado em intenção e urgência.

    Aplica as regras de PALAVRAS_INTENCAO e SINAIS_URGENCIA sobre o texto já mascarado.
    Retorna um objeto Triagem completo com os trechos literais que justificam cada campo.

    Raises:
        ValueError: se o texto estiver vazio ou não for uma string.
    """
    if not texto_mascarado or not isinstance(texto_mascarado, str):
        raise ValueError("texto_mascarado deve ser uma string não vazia")
    logger.info("triagem: classificar chamado de %d caracteres", len(texto_mascarado))
    # Intenção: vence quem tiver mais palavras-chave; empate = ordem do dicionário.
    melhor: Intencao = "indefinida"
    melhores_motivos: list[Motivo] = []
    for intencao, palavras in PALAVRAS_INTENCAO.items():
        motivos = _achar_palavras(texto_mascarado, palavras)
        if len(motivos) > len(melhores_motivos):
            melhor, melhores_motivos = intencao, motivos

    # Urgência: soma dos pesos dos sinais encontrados, ignorando ocorrências negadas.
    motivos_urg, pontos, recorrente = [], 0, False
    dobrado, mapa = _dobrar_com_mapa(texto_mascarado)
    for sinal, (regex, peso) in SINAIS_URGENCIA.items():
        for m in _regex_sem_acentos(regex).finditer(dobrado):
            if not m.group(0).lower().startswith(("nao ", "sem ")) and _negado_no_contexto(
                dobrado, m.start(), m.group(0)
            ):
                continue
            trecho = _trecho_original(texto_mascarado, mapa, m.start(), m.end())
            motivos_urg.append(Motivo(sinal=sinal, trecho=trecho))
            pontos += peso
            recorrente = recorrente or sinal == "recorrencia"
            break

    urgencia: Literal["baixa", "media", "alta"] = (
        "alta" if pontos >= LIMIAR_ALTA else "media" if pontos >= LIMIAR_MEDIA else "baixa"
    )

    confianca: Literal["baixa", "media", "alta"]
    if melhor == "indefinida":
        confianca = "baixa"
    elif len(melhores_motivos) >= 2:
        confianca = "alta"
    else:
        confianca = "media"

    return Triagem(
        intencao=melhor, urgencia=urgencia, recorrente=recorrente,
        motivos_intencao=melhores_motivos, motivos_urgencia=motivos_urg,
        pontuacao_urgencia=pontos, confianca=confianca,
    )
