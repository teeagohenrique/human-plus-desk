"""Detector de Drift (PSI) e Curadoria Ativa com garantia LGPD.

Usa apenas biblioteca padrão (`collections`, `dataclasses`, `json`, `math`) para
calcular o Population Stability Index (PSI) e a taxa de discordância humano-IA,
além de exportar datasets JSONL de curadoria duplamente mascarados por
`src.mascara.mascarar_texto_livre` com `exigir_ner=True`.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from src.mascara import mascarar_texto_livre
from src.painel import decisoes_vigentes

StatusDrift = Literal["estavel", "moderado", "critico"]

LIMIAR_PSI_MODERADO = 0.10
LIMIAR_PSI_CRITICO = 0.25
MINIMO_AMOSTRA_DRIFT = 10
EPSILON_PSI = 1e-4


@dataclass(frozen=True)
class RelatorioDrift:
    """Resumo imutável de estabilidade estatística e intervenção humana."""

    total_decisoes: int
    amostra_insuficiente: bool
    psi_intencao: float
    status_intencao: StatusDrift
    psi_urgencia: float
    status_urgencia: StatusDrift
    psi_geral: float
    status_geral: StatusDrift
    taxa_discordancia_urgencia: float
    taxa_intervencao_resposta: float
    comparacoes_urgencia: int


def classificar_psi(psi: float) -> StatusDrift:
    """Classifica o PSI conforme faixas clássicas (<0.10 estável, <0.25 moderado, >=0.25 crítico)."""
    if psi >= LIMIAR_PSI_CRITICO:
        return "critico"
    if psi >= LIMIAR_PSI_MODERADO:
        return "moderado"
    return "estavel"


def calcular_psi(
    distribuicao_baseline: Mapping[str, int | float],
    distribuicao_atual: Mapping[str, int | float],
    epsilon: float = EPSILON_PSI,
) -> float:
    """Calcula o Population Stability Index (PSI) entre duas distribuições categóricas.

    Aplica suavização `epsilon` para evitar divisão por zero ou `log(0)` quando
    uma categoria está ausente em uma das janelas.
    """
    if epsilon <= 0:
        raise ValueError("epsilon deve ser positivo.")
    categorias = set(distribuicao_baseline) | set(distribuicao_atual)
    if not categorias:
        return 0.0

    total_base = float(sum(max(0.0, float(v)) for v in distribuicao_baseline.values()))
    total_atual = float(sum(max(0.0, float(v)) for v in distribuicao_atual.values()))
    if total_base == 0.0 or total_atual == 0.0:
        return 0.0

    psi = 0.0
    for categoria in sorted(categorias):
        p_base = max(0.0, float(distribuicao_baseline.get(categoria, 0.0))) / total_base
        p_atual = max(0.0, float(distribuicao_atual.get(categoria, 0.0))) / total_atual
        p_base_suave = max(p_base, epsilon)
        p_atual_suave = max(p_atual, epsilon)
        psi += (p_atual_suave - p_base_suave) * math.log(p_atual_suave / p_base_suave)
    return round(max(0.0, psi), 6)


def _contar_campo_saida(eventos: list[dict], campo: str) -> Counter[str]:
    contagem: Counter[str] = Counter()
    for evento in eventos:
        saida = evento.get("saida")
        if isinstance(saida, dict):
            valor = saida.get(campo)
            if isinstance(valor, str) and valor.strip():
                contagem[valor.strip()] += 1
    return contagem


def avaliar_drift(
    eventos: list[dict],
    baseline_intencoes: Mapping[str, int | float] | None = None,
    baseline_urgencias: Mapping[str, int | float] | None = None,
    minimo_amostra: int = MINIMO_AMOSTRA_DRIFT,
) -> RelatorioDrift:
    """Avalia drift (PSI de intenções/urgências) e discordância humano-IA nas decisões vigentes."""
    vigentes = sorted(decisoes_vigentes(eventos), key=lambda e: str(e.get("quando", "")))
    total = len(vigentes)

    intervencoes = sum(
        1 for e in vigentes if e.get("decisao_analista") in ("editou", "rejeitou")
    )
    taxa_intervencao = round(intervencoes / total, 4) if total else 0.0

    comparacoes = 0
    discordancias = 0
    for e in vigentes:
        saida = e.get("saida")
        if not isinstance(saida, dict):
            continue
        urg_ia = saida.get("urgencia")
        urg_humana = saida.get("urgencia_analista")
        if urg_ia and urg_humana and not saida.get("urgencia_automatica"):
            comparacoes += 1
            if urg_humana != urg_ia:
                discordancias += 1
    taxa_discordancia = round(discordancias / comparacoes, 4) if comparacoes else 0.0

    tem_baseline_externa = (
        baseline_intencoes is not None and baseline_urgencias is not None
    )
    if not tem_baseline_externa and total < minimo_amostra:
        return RelatorioDrift(
            total_decisoes=total,
            amostra_insuficiente=True,
            psi_intencao=0.0,
            status_intencao="estavel",
            psi_urgencia=0.0,
            status_urgencia="estavel",
            psi_geral=0.0,
            status_geral="estavel",
            taxa_discordancia_urgencia=taxa_discordancia,
            taxa_intervencao_resposta=taxa_intervencao,
            comparacoes_urgencia=comparacoes,
        )

    if tem_baseline_externa:
        assert baseline_intencoes is not None and baseline_urgencias is not None
        base_int = baseline_intencoes
        base_urg = baseline_urgencias
        atuais = vigentes
    else:
        meio = total // 2
        janela_base = vigentes[:meio]
        atuais = vigentes[meio:]
        base_int = _contar_campo_saida(janela_base, "intencao")
        base_urg = _contar_campo_saida(janela_base, "urgencia")

    atual_int = _contar_campo_saida(atuais, "intencao")
    atual_urg = _contar_campo_saida(atuais, "urgencia")

    psi_int = calcular_psi(base_int, atual_int)
    psi_urg = calcular_psi(base_urg, atual_urg)
    psi_geral = max(psi_int, psi_urg)

    return RelatorioDrift(
        total_decisoes=total,
        amostra_insuficiente=False,
        psi_intencao=psi_int,
        status_intencao=classificar_psi(psi_int),
        psi_urgencia=psi_urg,
        status_urgencia=classificar_psi(psi_urg),
        psi_geral=psi_geral,
        status_geral=classificar_psi(psi_geral),
        taxa_discordancia_urgencia=taxa_discordancia,
        taxa_intervencao_resposta=taxa_intervencao,
        comparacoes_urgencia=comparacoes,
    )


def _mascarar_texto_opcional(texto: str | None) -> str | None:
    """Mascara texto livre com trava fail-closed do NER.

    Sem NER, `mascarar_texto_livre` devolve `PLACEHOLDER_OMITIDO`;
    nenhum nome próprio segue para o JSONL.
    """
    return mascarar_texto_livre(texto, exigir_ner=True)


def exportar_dataset_curadoria(
    eventos: list[dict],
    textos_por_chamado: Mapping[str, str] | None = None,
    *,
    incluir_simulados: bool = False,
) -> tuple[str, int]:
    """Exporta decisões vigentes em JSONL garantindo re-mascaramento LGPD em todos os textos.

    Por padrão, exclui registros marcados com `simulado=True` para impedir que
    dados fictícios de demonstração contaminem datasets reais de curadoria.
    """
    vigentes = decisoes_vigentes(eventos)
    linhas: list[str] = []
    textos = textos_por_chamado or {}

    for evento in vigentes:
        if not incluir_simulados and bool(evento.get("simulado", False)):
            continue
        chamado_id = str(evento.get("chamado_id", "")).strip()
        bruta = evento.get("saida")
        saida: dict[str, Any] = bruta if isinstance(bruta, dict) else {}

        texto_bruto = textos.get(chamado_id, "")
        texto_chamado_seguro = _mascarar_texto_opcional(texto_bruto) or ""
        resposta_final_segura = _mascarar_texto_opcional(
            evento.get("texto_final") if isinstance(evento.get("texto_final"), str) else None
        )
        leitura_livre_segura = _mascarar_texto_opcional(
            saida.get("leitura_livre") if isinstance(saida.get("leitura_livre"), str) else None
        )

        registro = {
            "chamado_id": chamado_id,
            "quando": str(evento.get("quando", "")),
            "texto_mascarado": texto_chamado_seguro,
            "intencao_ia": saida.get("intencao"),
            "urgencia_ia": saida.get("urgencia"),
            "urgencia_analista": saida.get("urgencia_analista"),
            "decisao_analista": evento.get("decisao_analista"),
            "leitura": saida.get("leitura"),
            "leitura_livre": leitura_livre_segura,
            "origem_triagem": saida.get("origem_triagem"),
            "origem_rascunho": saida.get("origem_rascunho"),
            "resposta_final_mascarada": resposta_final_segura,
            "simulado": bool(evento.get("simulado", False)),
        }
        linhas.append(json.dumps(registro, ensure_ascii=False))

    conteudo = ("\n".join(linhas) + "\n") if linhas else ""
    return conteudo, len(linhas)
