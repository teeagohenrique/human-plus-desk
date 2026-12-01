"""Espaço vetorial local em Python puro (TF-IDF + subpalavras + cosseno + softmax).

Apoia duas decisões mantendo execução 100% offline (sem custo de API) e o
Escopo Ético (analisa apenas sinais textuais da situação, nunca rotula pessoas):

1. Ranquear as 5 leituras de `src/percepcao.py` por proximidade vetorial com a
   situação descrita no chamado, calibrável com exemplos validados pela analista.
2. Fallback de intenção quando `src/triagem.py` retorna `"indefinida"`, exigindo
   evidência literal positiva no próprio chamado; nunca sobrescreve classificações
   já definidas pelas regras literais nem recalcula urgência.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from src.triagem import (
    Intencao,
    Motivo,
    Triagem,
    _dobrar_com_mapa,
    _negado_no_contexto,
    _sem_acentos,
    _trecho_original,
    triar,
)

RAIZ = Path(__file__).resolve().parent.parent
CAMINHO_SIMULADOS = RAIZ / "data" / "chamados_simulados.json"
CAMINHO_ACERVO = RAIZ / "data" / "acervo_simulado.json"

LIMIAR_COSSENO_INTENCAO = 0.06

# Conectores funcionais + advérbios de negação: sintomas negados são filtrados
# seletivamente antes da expansão de subpalavras, enquanto verbos e substantivos
# de incapacidade (ex.: "consigo", "acessar") permanecem no vetor; "sem" fica para
# preservar sinais de ausência ("sem retorno", "sem conseguir").
STOPWORDS_PT: frozenset[str] = frozenset({
    "o", "a", "os", "as", "um", "uma", "uns", "umas",
    "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
    "por", "para", "pra", "com", "que", "se", "ao", "aos", "ou",
    "eu", "meu", "minha", "aqui", "bom", "dia", "boa", "tarde", "noite",
    "ola", "oi", "e", "eh", "esta", "estao", "isso", "este", "nao", "nem",
})

RADICAIS_SINTOMA_NEGAVEL: tuple[str, ...] = (
    "lent", "trav", "caiu", "qued", "erro", "falh", "parad", "bloque",
    "urgent", "urgenc", "pressa", "prazo", "atras", "demor",
    "absurd", "pessim", "inaceit", "cancel", "desist", "recorr", "novament",
)
TERMOS_PRAZO_NEGAVEIS: frozenset[str] = frozenset({"hoje", "amanha", "fora"})

# Protótipos textuais apenas de sinais da situação operacional (zero rótulos pessoais).
PROTOTIPOS_LEITURA: dict[str, str] = {
    "pressa_prazo": (
        "urgente prazo limite hoje meio-dia fechar mes atraso parado bloqueado "
        "entrega imediata reuniao cliente esperando"
    ),
    "cansaco_repeticao": (
        "terceira vez de novo novamente toda semana todo dia repeticao recorrente "
        "mais uma vez mesmo erro voltou acontecer"
    ),
    "perda_de_confianca": (
        "ninguem resolve pessimo absurdo cancelar trocar fornecedor sem retorno "
        "insatisfacao desistir promessa nao cumprida"
    ),
    "inseguranca_solucao": (
        "medo perder dados risco quebrar sera que funciona seguro confirmar "
        "receio atualizar backup alteracao impacto"
    ),
    "duvida_de_uso": (
        "como faco onde fica duvida configurar menu opcao passo a passo "
        "tutorial aprender alterar assinatura portal"
    ),
}

# Protótipos apenas das quatro intenções de TI que não existem nos arquivos de
# treino antigos. Assim o fallback pode escolher esses rótulos sem precisar ler
# o conjunto de desenvolvimento.
PROTOTIPOS_INTENCAO_TI: dict[str, str] = {
    "rede_conectividade": (
        "internet rede cabeada vpn conectividade cabo de porta link caiu "
        "sem internet acesso remoto"
    ),
    "email_comunicacao": (
        "e-mail email correio eletronico outlook caixa de saida "
        "mensagens externas servidor de email"
    ),
    "hardware_perifericos": (
        "impressora leitor de codigo de barras teclado tecla nao liga "
        "folhas em branco paginas em branco"
    ),
    "dados_integracao": (
        "integracao crm erp sincronizacao divergencia saldo estoque "
        "importacao arquivo de rotina duplicou"
    ),
}

_MARCADOR_MASCARA = re.compile(r"\[[^\]]*\]")
_PALAVRA_DOBRADA = re.compile(r"(?<!\w)[a-z0-9]{2,}(?!\w)")
_PALAVRA_EVIDENCIA = re.compile(r"(?<!\w)[a-z0-9]{3,}(?!\w)")


def _mascarar_marcadores_com_espacos(texto: str) -> str:
    """Substitui marcadores `[NOME]` por espaços mantendo os índices dos caracteres."""
    return _MARCADOR_MASCARA.sub(lambda m: " " * len(m.group(0)), texto)


def _subpalavras_de(palavra: str) -> list[str]:
    """Gera n-gramas de 4 e 5 caracteres para capturar raízes e variações."""
    if len(palavra) < 4:
        return []
    return [
        f"#{palavra[i : i + k]}"
        for k in (4, 5)
        for i in range(len(palavra) - k + 1)
    ]


def _sintoma_negado(dobrado: str, inicio: int, palavra: str) -> bool:
    """Identifica sintoma/urgência negado sem remover expressões de incapacidade real."""
    alvo = palavra.lower()
    eh_sintoma = any(r in alvo for r in RADICAIS_SINTOMA_NEGAVEL) or alvo in TERMOS_PRAZO_NEGAVEIS
    return eh_sintoma and _negado_no_contexto(dobrado, inicio, alvo)


_SUJEITOS_NEUTROS_NEG = (
    r"(?:sistema|portal|modulo|relatorio|painel|aplicativo|app|tela|pagina|"
    r"chamado|servico|site|ferramenta|ambiente|plataforma)"
)
_AUXILIARES_SPAN_NEG = (
    r"(?:(?:e|eh|era|eram|esta|estao|estava|estavam|estou|foi|ficou|parece|"
    r"tem|tenho|temos|ha|houve|quero|preciso|precisa|vou|vai)\s+)?"
    r"(?:(?:ser|sair|ficar|estar)\s+)?"
    r"(?:(?:muito|tao|nada|mais|bem|realmente|mesmo|para|pra|ate|de|com|em)\s+){0,2}"
)
_SPAN_NEGADO_CANDIDATO = re.compile(
    rf"(?:\b(?:o|a|este|esse|meu|nosso)\s+)?(?:\b{_SUJEITOS_NEUTROS_NEG}\s+)?"
    rf"\b(?:nao|nem)(?!\s+(?:so|apenas)\b)\s+{_AUXILIARES_SPAN_NEG}(?:fora\s+do\s+ar|[a-z0-9]+)",
    re.IGNORECASE,
)


def _limpar_spans_negados(dobrado: str) -> str:
    """Apaga (com espaços, preservando índices) só a locução de sintoma negado.

    Remove o sintoma/prazo negado e o sujeito neutro imediatamente acoplado a ele
    (ex.: "o sistema nao esta lento"), sem tocar em sintomas afirmados antes da
    negação ("o sistema travou e nao esta lento") nem em "nao so/apenas".
    """

    def _sub(m: re.Match[str]) -> str:
        trecho = m.group(0)
        m_neg = re.search(r"\b(?:nao|nem)\b", trecho)
        if not m_neg:
            return trecho
        a_partir_da_negacao = trecho[m_neg.start() :]
        tem_alvo = any(
            _sintoma_negado(a_partir_da_negacao, w.start(), w.group(0))
            for w in _PALAVRA_DOBRADA.finditer(a_partir_da_negacao)
        )
        return " " * len(trecho) if tem_alvo else trecho

    anterior = None
    atual = dobrado
    while atual != anterior:
        anterior = atual
        atual = _SPAN_NEGADO_CANDIDATO.sub(_sub, atual)
    return atual


def tokenizar_subpalavras(texto: str) -> list[str]:
    """Normaliza acentos, remove sintomas negados e expande com subpalavras."""
    limpo = _MARCADOR_MASCARA.sub(" ", texto)
    dobrado = _limpar_spans_negados(_sem_acentos(limpo).lower())
    palavras = [
        m.group(0)
        for m in _PALAVRA_DOBRADA.finditer(dobrado)
        if m.group(0) not in STOPWORDS_PT
    ]
    tokens = list(palavras)
    for palavra in palavras:
        tokens.extend(_subpalavras_de(palavra))
    return tokens


def similaridade_cosseno(vetor_a: dict[str, float], vetor_b: dict[str, float]) -> float:
    """Calcula a similaridade de cosseno em [0.0, 1.0] para vetores esparsos."""
    if not vetor_a or not vetor_b:
        return 0.0
    if len(vetor_a) > len(vetor_b):
        vetor_a, vetor_b = vetor_b, vetor_a
    dot = sum(val * vetor_b.get(chave, 0.0) for chave, val in vetor_a.items())
    if dot <= 0.0:
        return 0.0
    norma_a = math.sqrt(sum(v * v for v in vetor_a.values()))
    norma_b = math.sqrt(sum(v * v for v in vetor_b.values()))
    if norma_a == 0.0 or norma_b == 0.0:
        return 0.0
    return min(1.0, dot / (norma_a * norma_b))


def softmax_scores(scores: dict[str, float], temperatura: float = 0.15) -> dict[str, float]:
    """Converte notas brutas em escores relativos normalizados (soma 1.0).

    Produz distribuição relativa entre as classes avaliadas usando `temperatura`;
    não representa probabilidades estatisticamente calibradas.
    """
    if temperatura <= 0:
        raise ValueError("temperatura deve ser maior que zero")
    if not scores:
        return {}
    maximo = max(scores.values())
    exps = {chave: math.exp((valor - maximo) / temperatura) for chave, valor in scores.items()}
    soma = sum(exps.values())
    return {chave: valor / soma for chave, valor in exps.items()}


def _normalizar_l2(vetor: dict[str, float]) -> dict[str, float]:
    norma = math.sqrt(sum(v * v for v in vetor.values()))
    if norma == 0.0:
        return {}
    return {k: v / norma for k, v in vetor.items()}


class _EspacoVetorial:
    """Índice TF-IDF esparso com um centroide L2-normalizado por classe."""

    def __init__(self, docs_por_classe: dict[str, list[str]]) -> None:
        tokenizados: dict[str, list[list[str]]] = {
            classe: [toks for texto in textos if (toks := tokenizar_subpalavras(texto))]
            for classe, textos in docs_por_classe.items()
        }
        todos = [toks for lista in tokenizados.values() for toks in lista]
        total_docs = len(todos)
        df: Counter[str] = Counter(termo for doc in todos for termo in set(doc))
        self.idf: dict[str, float] = {
            termo: math.log((total_docs + 1) / (freq + 1)) + 1.0
            for termo, freq in df.items()
        }
        self.centroides: dict[str, dict[str, float]] = {}
        for classe, lista in tokenizados.items():
            acumulado: dict[str, float] = {}
            for doc in lista:
                for termo, peso in self.vetorizar_tokens(doc).items():
                    acumulado[termo] = acumulado.get(termo, 0.0) + peso
            self.centroides[classe] = _normalizar_l2(acumulado)

    def vetorizar_tokens(self, tokens: list[str]) -> dict[str, float]:
        if not tokens:
            return {}
        tf = Counter(tokens)
        total = len(tokens)
        bruto = {
            termo: (freq / total) * self.idf[termo]
            for termo, freq in tf.items()
            if termo in self.idf
        }
        return _normalizar_l2(bruto)

    def vetorizar(self, texto: str) -> dict[str, float]:
        return self.vetorizar_tokens(tokenizar_subpalavras(texto))


@dataclass(frozen=True)
class RankingLeituras:
    """Resultado do ranqueamento vetorial de leituras (`probabilidades` = escores relativos)."""

    ordem: list[str]
    similaridades: dict[str, float]
    probabilidades: dict[str, float]


def _pesos_sinais(sinais: set[str], pelo_historico: bool) -> dict[str, float]:
    pesos = {chave: 0.0 for chave in PROTOTIPOS_LEITURA}
    if "prazo" in sinais:
        pesos["pressa_prazo"] += 0.35
    if "bloqueio" in sinais:
        pesos["pressa_prazo"] += 0.15
    if "recorrencia" in sinais or pelo_historico:
        pesos["cansaco_repeticao"] += 0.35
        pesos["perda_de_confianca"] += 0.15
    if "risco_saida" in sinais:
        pesos["perda_de_confianca"] += 0.35
    return pesos


def ranquear_leituras_vetorial(
    texto_mascarado: str,
    sinais: set[str] | None = None,
    pelo_historico: bool = False,
    exemplos_validados: dict[str, list[str]] | None = None,
    temperatura: float = 0.15,
) -> RankingLeituras:
    """Ranqueia as 5 leituras combinando similaridade de cosseno e sinais da triagem."""
    docs: dict[str, list[str]] = {
        chave: [prototipo] + list((exemplos_validados or {}).get(chave, ()))
        for chave, prototipo in PROTOTIPOS_LEITURA.items()
    }
    espaco = _EspacoVetorial(docs)
    vetor_chamado = espaco.vetorizar(texto_mascarado)
    pesos = _pesos_sinais(sinais or set(), pelo_historico)

    similaridades: dict[str, float] = {}
    combinados: dict[str, float] = {}
    for chave in PROTOTIPOS_LEITURA:
        cos = similaridade_cosseno(vetor_chamado, espaco.centroides.get(chave, {}))
        similaridades[chave] = round(cos, 4)
        combinados[chave] = cos + pesos[chave]

    probabilidades = softmax_scores(combinados, temperatura=temperatura)
    # Ordenação estável: empate exato preserva a ordem fixa de PROTOTIPOS_LEITURA.
    ordem = sorted(PROTOTIPOS_LEITURA, key=lambda k: -combinados[k])
    return RankingLeituras(
        ordem=ordem,
        similaridades=similaridades,
        probabilidades={k: round(v, 4) for k, v in probabilidades.items()},
    )


@lru_cache(maxsize=1)
def _espaco_intencoes_padrao() -> _EspacoVetorial:
    """Constrói o espaço de intenções usando apenas `chamados_simulados` e `acervo`.

    Nunca lê `chamados_validacao_independente.json` para evitar vazamento de avaliação.
    """
    docs: dict[str, list[str]] = {}
    if CAMINHO_SIMULADOS.exists():
        dados_sim = json.loads(CAMINHO_SIMULADOS.read_text(encoding="utf-8"))
        for chamado in dados_sim.get("chamados", []):
            intencao = chamado.get("gabarito", {}).get("intencao")
            texto = chamado.get("texto", "")
            if intencao and texto:
                docs.setdefault(intencao, []).append(texto)

    if CAMINHO_ACERVO.exists():
        dados_acervo = json.loads(CAMINHO_ACERVO.read_text(encoding="utf-8"))
        for material in dados_acervo.get("materiais", []):
            for topico in material.get("topicos", []):
                trecho = " ".join([
                    topico.get("titulo", ""),
                    topico.get("problema", ""),
                    " ".join(topico.get("palavras_chave", [])),
                ])
                for intencao in topico.get("intencoes", []):
                    if intencao:
                        docs.setdefault(intencao, []).append(trecho)

    for classe, prototipo in PROTOTIPOS_INTENCAO_TI.items():
        docs.setdefault(classe, []).append(prototipo)

    return _EspacoVetorial(docs)


def _melhor_evidencia_literal(
    texto_mascarado: str,
    vetor_chamado: dict[str, float],
    centroide: dict[str, float],
) -> str | None:
    """Localiza a palavra literal não negada que mais contribuiu para o cosseno."""
    sem_marcadores = _mascarar_marcadores_com_espacos(texto_mascarado)
    dobrado_raw, mapa = _dobrar_com_mapa(sem_marcadores)
    dobrado = _limpar_spans_negados(dobrado_raw.lower())

    melhor_trecho: str | None = None
    melhor_score = 0.0
    for m in _PALAVRA_EVIDENCIA.finditer(dobrado):
        palavra = m.group(0)
        if palavra in STOPWORDS_PT or _sintoma_negado(dobrado, m.start(), palavra):
            continue
        termos = [palavra, *_subpalavras_de(palavra)]
        contribuicao = sum(
            vetor_chamado.get(t, 0.0) * centroide.get(t, 0.0) for t in set(termos)
        )
        if contribuicao > melhor_score:
            melhor_score = contribuicao
            melhor_trecho = _trecho_original(texto_mascarado, mapa, m.start(), m.end())
    return melhor_trecho


def triar_vetorial(texto_mascarado: str) -> Triagem:
    """Fallback vetorial offline de intenção para casos `indefinida` nas regras.

    Quando `triar()` já define uma intenção, preserva o resultado literal exato
    (não corrige eventuais erros das regras nem recalcula urgência). Quando
    retorna `"indefinida"`, consulta o espaço vetorial por similaridade de cosseno
    e exige um trecho literal positivo não negado no chamado.
    """
    base = triar(texto_mascarado)
    if base.intencao != "indefinida":
        return base

    espaco = _espaco_intencoes_padrao()
    if not espaco.centroides:
        return base

    vetor = espaco.vetorizar(texto_mascarado)
    if not vetor:
        return base

    melhor_intencao: Intencao = "indefinida"
    melhor_cos = 0.0
    for classe, centroide in espaco.centroides.items():
        cos = similaridade_cosseno(vetor, centroide)
        if cos > melhor_cos:
            melhor_cos = cos
            melhor_intencao = classe  # type: ignore[assignment]

    if melhor_intencao == "indefinida" or melhor_cos < LIMIAR_COSSENO_INTENCAO:
        return base

    trecho = _melhor_evidencia_literal(
        texto_mascarado, vetor, espaco.centroides[melhor_intencao]
    )
    if not trecho:
        return base

    confianca: Literal["baixa", "media", "alta"] = "media" if melhor_cos >= 0.18 else "baixa"
    atualizado = base.model_copy(
        update={
            "intencao": melhor_intencao,
            "motivos_intencao": [Motivo(sinal="regiao_vetorial", trecho=trecho)],
            "confianca": confianca,
        }
    )
    return Triagem.model_validate(atualizado)
