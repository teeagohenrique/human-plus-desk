"""Roda o fluxo v2 (texto): máscara -> triagem -> percepção -> redator -> auditoria.

A IA só SUGERE: toda decisão fica como "pendente" até a analista agir no painel.

Uso:  python -m src.main                                          (demonstração, padrão regras)
      python src/main.py                                          (execução direta também funciona)
      python -m src.main --avaliar                                (avalia gabarito rascunho)
      python -m src.main --avaliar caminho.json --provider regras (avalia com provedor explícito)

GEMINI_API_KEY e GEMINI_MODEL podem vir do .env na raiz (ignorado pelo git).
"""
import argparse
import hashlib
import json
import logging
import math
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

# Execução direta (python src/main.py) coloca src/ no sys.path, não a raiz.
# Em import normal (__package__ == "src") este bloco não roda.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src import auditoria
from src.config import carregar_env
from src.llm import (
    obter_contador_fallback,
    obter_contador_triagem,
    resolver_provider,
    triagem_com_llm,
    usar_contadores,
    zerar_contadores,
)
from src.mascara import mascarar
from src.pipeline import processar_chamado

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "data" / "chamados_simulados.json"
LOG = RAIZ / "data" / "auditoria.jsonl"

ORDEM = {"alta": 0, "media": 1, "baixa": 2}

# Regra explícita de colapso das 4 classes novas de TI para a taxonomia legada de 6 classes,
# permitindo comparação harmonizada e reproduzível entre subconjuntos V (6) e SYN (10).
MAPA_HARMONIZACAO_6_CLASSES: dict[str, str] = {
    "rede_conectividade": "falha_sistema",
    "email_comunicacao": "falha_sistema",
    "hardware_perifericos": "falha_sistema",
    "dados_integracao": "falha_sistema",
}


def harmonizar_classe_6(classe: str) -> str:
    """Mapeia os 4 rótulos novos de TI para `falha_sistema` na leitura harmonizada em 6 classes."""
    return MAPA_HARMONIZACAO_6_CLASSES.get(classe, classe)

logger = logging.getLogger(__name__)

def _carregar_env() -> None:
    """Wrapper mantido por compatibilidade; a lógica vive em `src.config`."""
    carregar_env(RAIZ / ".env")


def processar(
    chamado_id: str,
    texto: str,
    log: Path | None = LOG,
    provider: str | None = None,
) -> dict:
    resultado = processar_chamado(texto, provider=provider)
    if log is not None:
        m, t, p, r = resultado.mascara, resultado.triagem, resultado.palpites, resultado.rascunho
        auditoria.registrar(log, chamado_id, "mascara", {"tipos": m.tipos_encontrados, "texto": m.texto})
        auditoria.registrar(log, chamado_id, "triagem", t.model_dump())
        auditoria.registrar(log, chamado_id, "percepcao", {"palpites": [x.model_dump() for x in p]})
        auditoria.registrar(log, chamado_id, "redator", r.model_dump())
    return {"id": chamado_id, "mascara": resultado.mascara, "triagem": resultado.triagem,
            "palpites": resultado.palpites, "rascunho": resultado.rascunho}


def carregar(caminho: Path = DADOS) -> list[dict]:
    chamados: list[dict] = json.loads(Path(caminho).read_text(encoding="utf-8"))["chamados"]
    return chamados


def demonstrar(provider: str | None = None) -> None:
    ativo = resolver_provider(provider)
    resultados = [processar(c["id"], c["texto"], provider=provider) for c in carregar()]
    resultados.sort(key=lambda x: ORDEM[x["triagem"].urgencia])  # fila: mais urgentes primeiro
    for x in resultados:
        t = x["triagem"]
        print(f"\n=== {x['id']} | urgência {t.urgencia.upper()} ({t.pontuacao_urgencia} pts) | "
              f"{t.intencao} (confiança {t.confianca}) | provider={ativo}")
        print("  texto mascarado:", x["mascara"].texto)
        for mo in t.motivos_urgencia:
            print(f'  porquê [{mo.sinal}]: "{mo.trecho}"')
        for pa in x["palpites"]:
            print(f'  palpite [{pa.tipo} | {pa.confianca}]: {pa.hipotese}')
        print("  rascunho (SUGESTÃO, a analista decide):", x["rascunho"].texto)
        print("  guardrail:", "ok" if x["rascunho"].passou_guardrail else x["rascunho"].feedback_guardrail)
    print(f"\nLog gravado em {LOG}")


def _ic_wilson_95(acertos: int, total: int) -> tuple[float, float]:
    """Intervalo de confiança de Wilson (95%) para proporções binomiais."""
    if total <= 0:
        return 0.0, 0.0
    z = 1.959963984540054
    p = acertos / total
    denom = 1.0 + (z * z) / total
    centro = (p + (z * z) / (2.0 * total)) / denom
    margem = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return max(0.0, centro - margem), min(1.0, centro + margem)


def _sha256_arquivo(caminho: Path) -> str:
    """Calcula SHA256 canônico (LF) para garantir o mesmo hash em Windows, Linux e macOS."""
    try:
        dados = Path(caminho).read_bytes().replace(b"\r\n", b"\n")
        return hashlib.sha256(dados).hexdigest().upper()
    except OSError:
        return "INDISPONIVEL"


def _commit_atual() -> str:
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=RAIZ,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if not sha:
            return "desconhecido"
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=RAIZ,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        return f"{sha}-dirty (alterações ou arquivos não rastreados no checkout)" if dirty else sha
    except (OSError, subprocess.SubprocessError):
        return "desconhecido"


def gerar_relatorio_avaliacao_md(resultado: dict) -> str:
    """Gera relatório Markdown verificável com IC Wilson 95%, recall por classe e matriz de confusão."""
    n = int(resultado.get("n", 0))
    ac_i = int(resultado.get("acertos_intencao", 0))
    ac_u = int(resultado.get("acertos_urgencia", 0))
    u_tot = int(resultado.get("urgencia_alta_total", 0))
    u_ok = int(resultado.get("urgencia_alta_acertos", 0))
    sub = int(resultado.get("subestimacao_critica", 0))
    grav = int(resultado.get("subestimacao_grave", 0))
    pares: list[tuple[str, str]] = list(resultado.get("pares_intencao") or [])
    arquivo = str(resultado.get("arquivo", "(desconhecido)"))
    sha256 = str(resultado.get("sha256", "INDISPONIVEL"))
    provider = str(resultado.get("provider", "regras"))
    commit = str(resultado.get("commit") or _commit_atual())
    data_utc = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    ic_i_lo, ic_i_hi = _ic_wilson_95(ac_i, n)
    ic_u_lo, ic_u_hi = _ic_wilson_95(ac_u, n)
    ic_r_lo, ic_r_hi = _ic_wilson_95(u_ok, u_tot)

    classes = sorted({real for real, _ in pares} | {prev for _, prev in pares})
    suporte = Counter(real for real, _ in pares)
    previsto = Counter(prev for _, prev in pares)
    vp = Counter(real for real, prev in pares if real == prev)
    f1s: list[float] = []
    linhas_classe: list[str] = []
    for cls in classes:
        sup = suporte[cls]
        ac = vp[cls]
        pr_tot = previsto[cls]
        prec = ac / pr_tot if pr_tot else 0.0
        rec = ac / sup if sup else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
        if sup > 0:
            f1s.append(f1)
        linhas_classe.append(
            f"| `{cls}` | {sup} | {ac} | {prec:.1%} | {rec:.1%} | {f1:.1%} |"
        )
    f1_macro = (sum(f1s) / len(f1s)) if f1s else 0.0

    # Matriz de confusão (apenas células de erro e diagonais)
    pares_cnt = Counter(pares)
    linhas_conf: list[str] = []
    for real in classes:
        celulas = [
            f"`{prev}` ({pares_cnt[(real, prev)]})"
            for prev in classes
            if pares_cnt[(real, prev)] > 0
        ]
        linhas_conf.append(f"| `{real}` | {', '.join(celulas) if celulas else '—'} |")

    acc_i_str = f"{ac_i}/{n} ({ac_i / n:.1%})" if n else "0/0 (0,0%)"
    acc_u_str = f"{ac_u}/{n} ({ac_u / n:.1%})" if n else "0/0 (0,0%)"
    rec_str = f"{u_ok}/{u_tot} ({u_ok / u_tot:.1%})" if u_tot else "0/0 (indefinido)"

    por_origem: dict[str, dict[str, int]] = dict(resultado.get("por_origem") or {})
    ac_i_6 = int(resultado.get("acertos_intencao_6_classes", 0))
    bloco_origem: list[str] = []
    if len(por_origem) > 1:
        regra_mapa = ", ".join(f"`{k}` → `{v}`" for k, v in MAPA_HARMONIZACAO_6_CLASSES.items())
        bloco_origem.extend([
            "## Resultados por Origem e Harmonização em 6 Classes",
            "",
            "| Recorte | Casos | Intenção | Urgência | Recall `alta` |",
            "|---|---:|---:|---:|---:|",
        ])
        for orig in sorted(por_origem):
            st_o = por_origem[orig]
            no = st_o["n"]
            ai_o = st_o["acertos_intencao"]
            au_o = st_o["acertos_urgencia"]
            ut_o = st_o["urgencia_alta_total"]
            uo_o = st_o["urgencia_alta_acertos"]
            rec_o = f"{uo_o}/{ut_o} ({uo_o / ut_o:.1%})" if ut_o else "0/0 (indefinido)"
            bloco_origem.append(
                f"| Origem `{orig}` | {no} | {ai_o}/{no} ({ai_o / no:.1%}) | "
                f"{au_o}/{no} ({au_o / no:.1%}) | {rec_o} |"
            )
        if n > 0:
            bloco_origem.append(
                f"| **Harmonizado em 6 classes** | {n} | **{ac_i_6}/{n} ({ac_i_6 / n:.1%})** | "
                f"{acc_u_str} | {rec_str} |"
            )
        bloco_origem.extend([
            "",
            f"*Regra explícita de harmonização (6 classes):* {regra_mapa}.",
            "",
        ])

    linhas = [
        f"# Relatório Reproduzível de Avaliação — `{provider}`",
        "",
        f"- **Data (UTC):** `{data_utc}`",
        f"- **Commit / Estado Git:** `{commit}`",
        f"- **Arquivo avaliado:** `{arquivo}`",
        f"- **SHA256:** `{sha256}`",
        f"- **Provedor:** `{provider}`",
        "- **Natureza dos dados:** amostra sintética congelada — métricas de diagnóstico/portfólio, **não** representam produção.",
        "- **Nota sobre IC Wilson 95%:** intervalos **descritivos** sobre lote sintético/curado (não constituem inferência sobre população aleatória de produção).",
        "",
        "## Resumo Geral",
        "",
        "| Métrica | Resultado | IC Wilson 95% (descritivo) |",
        "|---|---:|---:|",
        f"| Acurácia de Intenção | {acc_i_str} | [{ic_i_lo:.1%}, {ic_i_hi:.1%}] |",
        f"| F1-macro (Intenção) | {f1_macro:.1%} | — |",
        f"| Acurácia de Urgência | {acc_u_str} | [{ic_u_lo:.1%}, {ic_u_hi:.1%}] |",
        f"| Recall Urgência `alta` | {rec_str} | [{ic_r_lo:.1%}, {ic_r_hi:.1%}] |",
        f"| Subestimações críticas (`alta` → `media`/`baixa`) | {sub} (graves: {grav}) | — |",
        "",
        *bloco_origem,
        "## Métricas por Classe de Intenção",
        "",
        "| Classe | Suporte | Acertos | Precisão | Recall | F1 |",
        "|---|---:|---:|---:|---:|---:|",
        *linhas_classe,
        "",
        "## Matriz de Confusão (Gabarito → Previsto)",
        "",
        "| Gabarito | Distribuição Prevista |",
        "|---|---|",
        *linhas_conf,
        "",
        "## Comando para Reprodução",
        "",
        "```powershell",
        f"python -m src.main --avaliar data/{arquivo} --provider {provider} --relatorio-md relatorio_{provider}.md",
        "```",
        "",
    ]
    return "\n".join(linhas)


def avaliar(
    caminho: Path = DADOS,
    provider: str | None = None,
    relatorio_md: Path | None = None,
) -> dict:
    ativo = resolver_provider(provider)
    sha256 = _sha256_arquivo(Path(caminho))
    commit = _commit_atual()
    with usar_contadores():
        zerar_contadores()
        acertos_i = acertos_u = 0
        urgencia_alta_total = urgencia_alta_acertos = 0
        subestimacao_critica = subestimacao_grave = 0
        pares_intencao: list[tuple[str, str]] = []
        por_origem: dict[str, dict[str, int]] = {}
        chamados = carregar(caminho)
        for c in chamados:
            m = mascarar(c["texto"])
            t = triagem_com_llm(
                m.texto,
                provider=provider,
                ner_disponivel=m.ner_disponivel,
            )
            g = c["gabarito"]
            pares_intencao.append((g["intencao"], t.intencao))
            ok_i, ok_u = t.intencao == g["intencao"], t.urgencia == g["urgencia"]
            acertos_i += ok_i
            acertos_u += ok_u
            orig = str(c.get("origem") or "").strip()
            if orig:
                st_o = por_origem.setdefault(
                    orig,
                    {"n": 0, "acertos_intencao": 0, "acertos_urgencia": 0,
                     "urgencia_alta_total": 0, "urgencia_alta_acertos": 0},
                )
                st_o["n"] += 1
                st_o["acertos_intencao"] += int(ok_i)
                st_o["acertos_urgencia"] += int(ok_u)
                if g["urgencia"] == "alta":
                    st_o["urgencia_alta_total"] += 1
                    st_o["urgencia_alta_acertos"] += int(t.urgencia == "alta")
            if g["urgencia"] == "alta":
                urgencia_alta_total += 1
                if t.urgencia == "alta":
                    urgencia_alta_acertos += 1
                else:
                    subestimacao_critica += 1
                    if t.urgencia == "baixa":
                        subestimacao_grave += 1
            if not (ok_i and ok_u):
                print(f'{c["id"]}: previsto {t.intencao}/{t.urgencia} | gabarito {g["intencao"]}/{g["urgencia"]}')
        n = len(chamados)
        origem = obter_contador_triagem()
        motivos = obter_contador_fallback()
        if n == 0:
            print("Origem: gemini=0 | regras=0 | fallback=0")
            print("Fallbacks: nenhum")
            print("Arquivo: (vazio) | Provider: (vazio) | Intenção: 0/0 (0%) | Urgência: 0/0 (0%)")
            print("Urgência crítica (alta): recall 0/0 (indefinido) | subestimações=0 (graves=0)")
            resultado_vazio = {
                "arquivo": Path(caminho).name, "provider": ativo, "n": 0,
                "acertos_intencao": 0, "acertos_urgencia": 0,
                "urgencia_alta_total": 0, "urgencia_alta_acertos": 0,
                "subestimacao_critica": 0, "subestimacao_grave": 0,
                "origem": origem, "fallback_motivos": motivos,
                "pares_intencao": [], "sha256": sha256, "commit": commit,
            }
            if relatorio_md is not None:
                Path(relatorio_md).write_text(gerar_relatorio_avaliacao_md(resultado_vazio), encoding="utf-8")
            return resultado_vazio
    extra_ml = f" | ml_local={origem['ml_local']}" if "ml_local" in origem else ""
    extra_bedrock = f" | bedrock={origem['bedrock']}" if "bedrock" in origem else ""
    print(
        f"Origem: gemini={origem['gemini']}{extra_ml}{extra_bedrock} "
        f"| regras={origem['regras']} | fallback={origem['fallback']}"
    )
    detalhes = ", ".join(f"{motivo}={qtd}" for motivo, qtd in motivos.items() if qtd) or "nenhum"
    print(f"Fallbacks: {detalhes}")
    print(f"Arquivo: {Path(caminho).name} | Provider: {ativo} | "
          f"Intenção: {acertos_i}/{n} ({acertos_i/n:.0%}) | "
          f"Urgência: {acertos_u}/{n} ({acertos_u/n:.0%})")
    recall_texto = (
        f"{urgencia_alta_acertos}/{urgencia_alta_total} "
        f"({urgencia_alta_acertos / urgencia_alta_total:.0%})"
        if urgencia_alta_total
        else "0/0 (indefinido)"
    )
    print(
        f"Urgência crítica (alta): recall {recall_texto} | "
        f"subestimações={subestimacao_critica} (graves={subestimacao_grave})"
    )
    acertos_i_6 = sum(
        1 for real, prev in pares_intencao if harmonizar_classe_6(real) == harmonizar_classe_6(prev)
    )
    resultado = {
        "arquivo": Path(caminho).name, "provider": ativo, "n": n,
        "acertos_intencao": acertos_i,
        "acertos_intencao_6_classes": acertos_i_6,
        "acertos_urgencia": acertos_u,
        "urgencia_alta_total": urgencia_alta_total,
        "urgencia_alta_acertos": urgencia_alta_acertos,
        "subestimacao_critica": subestimacao_critica,
        "subestimacao_grave": subestimacao_grave,
        "origem": origem, "fallback_motivos": motivos,
        "pares_intencao": pares_intencao, "por_origem": por_origem,
        "sha256": sha256, "commit": commit,
    }
    if relatorio_md is not None:
        Path(relatorio_md).write_text(gerar_relatorio_avaliacao_md(resultado), encoding="utf-8")
    return resultado


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Human + Desk CLI")
    parser.add_argument(
        "--avaliar",
        nargs="?",
        const=str(DADOS),
        default=None,
        help="Compara com o gabarito do arquivo JSON (padrão: data/chamados_simulados.json)",
    )
    parser.add_argument(
        "--provider",
        default=None,
        help="Adaptador de IA: regras (padrão), ml_local, gemini, gpt ou bedrock",
    )
    parser.add_argument(
        "--relatorio-md",
        default=None,
        help="Salva relatório Markdown verificável da avaliação no caminho informado",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Orquestra a CLI: carrega .env, interpreta os argumentos e executa a ação."""
    _carregar_env()
    args = _parse_args(argv)
    if args.avaliar is not None:
        rel_arg = getattr(args, "relatorio_md", None)
        rel = Path(rel_arg) if rel_arg else None
        if rel is not None:
            avaliar(Path(args.avaliar), provider=args.provider, relatorio_md=rel)
        else:
            avaliar(Path(args.avaliar), provider=args.provider)
    else:
        demonstrar(provider=args.provider)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        logger.info("cli: interrompido pelo usuário")
        raise SystemExit(130) from None
    except Exception:
        logger.exception("cli: falha inesperada")
        raise SystemExit(1) from None
