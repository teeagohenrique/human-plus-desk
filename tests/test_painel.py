import json
from pathlib import Path

from src import auditoria
from src.painel import (
    AGENTE_REABERTURA,
    calibracao_triagem,
    carregar_historico,
    decisoes_vigentes,
    gerar_simulado,
    ids_decididos,
    marcador_reabertura,
    metricas,
    montar_fila,
    rascunho_adaptado,
    registrar_decisao,
)
from src.redator import gerar_rascunho
from src.triagem import triar

RAIZ = Path(__file__).parent.parent
CHAMADOS = json.loads((RAIZ / "data" / "chamados_simulados.json").read_text(encoding="utf-8"))["chamados"]
HIST = carregar_historico(RAIZ / "data" / "historico_simulado.json")


def fila():
    return montar_fila(CHAMADOS, HIST)


def test_fila_ordenada_por_urgencia():
    ordem = {"alta": 0, "media": 1, "baixa": 2}
    valores = [ordem[i.triagem.urgencia] for i in fila()]
    assert valores == sorted(valores)
    assert len(valores) == len(CHAMADOS)


def test_fila_nao_expoe_dado_pessoal():
    for i in fila():
        assert "123.456.789-09" not in i.texto_mascarado and "98765" not in i.texto_mascarado


def test_registrar_decisao_e_decididos(tmp_path):
    log = tmp_path / "l.jsonl"
    item = fila()[0]
    registrar_decisao(log, item, "editou", "texto final", leitura="pressa_prazo")
    ev = auditoria.ler(log)
    assert ids_decididos(ev) == {item.id}
    assert ev[0]["decisao_analista"] == "editou"


def test_ids_decididos_exclui_decisao_anterior_a_reabertura(tmp_path):
    from src import auditoria

    log = tmp_path / "l.jsonl"
    chamado_id = "C99"

    # Decisão 1 (agente: analista)
    auditoria.registrar(log, chamado_id, "analista", {
        "acao": "registrar_decisao", "texto_final": "texto final", "leitura": "pressa_prazo"},
        decisao="editou", texto_final="texto final")
    # Decisão 2 (agente: analista)
    auditoria.registrar(log, chamado_id, "analista", {
        "acao": "registrar_decisao", "texto_final": "texto substituído", "leitura": "cansaco_repeticao"},
        decisao="editou", texto_final="texto substituído")
    # Reabertura (agente: reabertura)
    auditoria.registrar(log, chamado_id, AGENTE_REABERTURA, marcador_reabertura(chamado_id, ""), decisao="reabertura")
    # Decisão 3 (agente: analista)
    auditoria.registrar(log, chamado_id, "analista", {
        "acao": "registrar_decisao", "texto_final": "nova decisão", "leitura": "pressa_prazo"},
        decisao="editou", texto_final="nova decisão")

    ev = auditoria.ler(log)
    assert ids_decididos(ev) == {chamado_id}


def test_ids_decididos_vazio_apos_reabertura_sem_decisao_seguinte(tmp_path):
    from src import auditoria

    log = tmp_path / "l.jsonl"
    chamado_id = "C98"

    # Decisão 1 (agente: analista)
    auditoria.registrar(log, chamado_id, "analista", {
        "acao": "registrar_decisao", "texto_final": "texto final", "leitura": "pressa_prazo"},
        decisao="editou", texto_final="texto final")
    # Reabertura SEM decisão posterior
    auditoria.registrar(log, chamado_id, AGENTE_REABERTURA, marcador_reabertura(chamado_id, ""), decisao="reabertura")

    ev = auditoria.ler(log)
    assert ids_decididos(ev) == set()


def test_decisao_invalida_e_recusada(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        registrar_decisao(tmp_path / "l.jsonl", fila()[0], "talvez", None)


def test_metricas_contam_corretamente(tmp_path):
    log = tmp_path / "l.jsonl"
    itens = fila()
    registrar_decisao(log, itens[0], "aprovou", "x", leitura="pressa_prazo")
    registrar_decisao(log, itens[1], "editou", "y", leitura_livre="cansado do processo")
    registrar_decisao(log, itens[2], "rejeitou", None)
    m = metricas(auditoria.ler(log))
    assert m["total"] == 3
    assert m["decisoes"] == {"aprovou": 1, "editou": 1, "rejeitou": 1}
    assert abs(m["taxa_edicao"] - 1 / 3) < 1e-9
    assert m["leituras"] == {"pressa_prazo": 1}
    assert m["leituras_livres"] == 1


def test_metricas_sem_dados():
    m = metricas([])
    assert m["total"] == 0 and m["taxa_edicao"] == 0.0


def _ev_decisao_reaberta(cid, quando, decisao="aprovou", ia="media", analista="alta"):
    return {
        "quando": quando, "chamado_id": cid, "agente": "analista",
        "saida": {"urgencia": ia, "urgencia_analista": analista, "confianca_triagem": "media",
                  "intencao": "acesso", "recorrente": False, "leitura": None, "leitura_livre": None},
        "decisao_analista": decisao, "texto_final": None,
    }


def _sequencia_reaberta():
    return [
        _ev_decisao_reaberta("C15", "2026-11-23T15:51:43+00:00", "editou", ia="baixa", analista="alta"),
        marcador_reabertura("C15", "2026-11-23T15:51:44+00:00"),
        _ev_decisao_reaberta("C15", "2026-11-23T18:28:52+00:00", "rejeitou", ia="alta", analista="alta"),
    ]


def test_decisoes_vigentes_descarta_decisao_substituida():
    vigentes = decisoes_vigentes(_sequencia_reaberta())
    assert [e["decisao_analista"] for e in vigentes] == ["rejeitou"]


def test_decisoes_vigentes_sem_reabertura_mantem_todas():
    ev = [
        _ev_decisao_reaberta("C1", "2026-11-23T10:00:00+00:00"),
        _ev_decisao_reaberta("C1", "2026-11-23T11:00:00+00:00"),
    ]
    assert len(decisoes_vigentes(ev)) == 2  # simulado não emite marcador: nada é descartado


def test_metricas_nao_duplicam_chamado_reaberto():
    m = metricas(_sequencia_reaberta())
    assert m["total"] == 1
    assert m["decisoes"] == {"aprovou": 0, "editou": 0, "rejeitou": 1}


def test_marcador_de_reabertura_nao_conta_como_decisao():
    assert metricas([marcador_reabertura("C15", "2026-11-23T15:51:44+00:00")])["total"] == 0


def test_calibracao_usa_apenas_decisao_vigente():
    c = calibracao_triagem(_sequencia_reaberta())
    assert c["n"] == 1 and c["concordancia"] == 1.0
    assert c["subiu"] == 0 and c["desceu"] == 0
    assert c["matriz"]["alta"]["alta"] == 1
    assert c["matriz"]["baixa"]["alta"] == 0


def test_simulado_e_reprodutivel_e_marcado(tmp_path):
    a, b = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    gerar_simulado(a, fila(), n=30, semente=1)
    gerar_simulado(b, fila(), n=30, semente=1)
    ea, eb = auditoria.ler(a), auditoria.ler(b)
    assert [e["chamado_id"] for e in ea] == [e["chamado_id"] for e in eb]
    assert all(e["simulado"] is True for e in ea)
    assert metricas(ea)["total"] == 30


# --- calibração da urgência (triagem) ---


def _ev(ia, analista, conf="media"):
    return {"quando": "2026-11-22T10:00:00+00:00", "chamado_id": "X", "agente": "analista",
            "saida": {"urgencia": ia, "urgencia_analista": analista, "confianca_triagem": conf,
                      "intencao": "acesso", "recorrente": False, "leitura": None, "leitura_livre": None},
            "decisao_analista": "aprovou", "texto_final": None}


def test_calibracao_triagem_concordancia_e_direcao():
    ev = [_ev("alta", "alta"), _ev("media", "alta"), _ev("alta", "baixa"), _ev("baixa", "baixa")]
    c = calibracao_triagem(ev)
    assert c["n"] == 4 and c["concordancia"] == 0.5
    assert c["subiu"] == 1 and c["desceu"] == 1  # media->alta sobe; alta->baixa desce
    assert c["matriz"]["media"]["alta"] == 1


def test_calibracao_triagem_por_confianca():
    ev = [_ev("alta", "alta", "alta")] * 3 + [_ev("alta", "baixa", "baixa")] * 2
    c = calibracao_triagem(ev)["por_confianca"]
    assert c["alta"]["taxa"] == 1.0 and c["baixa"]["taxa"] == 0.0 and c["baixa"]["n"] == 2


def test_calibracao_triagem_ignora_eventos_sem_urgencia_da_analista():
    assert calibracao_triagem([_ev("alta", None)])["n"] == 0


def test_registrar_urgencia_da_analista(tmp_path):
    log = tmp_path / "l.jsonl"
    item = fila()[0]
    registrar_decisao(log, item, "aprovou", "x", urgencia_analista="baixa")
    e = auditoria.ler(log)[0]["saida"]
    assert e["urgencia_analista"] == "baixa" and e["confianca_triagem"] == item.triagem.confianca


def test_urgencia_invalida_e_recusada(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        registrar_decisao(tmp_path / "l.jsonl", fila()[0], "aprovou", "x", urgencia_analista="critica")


# --- origem das sugestões no painel ---

def test_montar_fila_por_regras_marca_origem_regras():
    itens = montar_fila(CHAMADOS[:2], HIST, provider="regras")
    assert all(i.origem_triagem == "regras" and i.origem_rascunho == "regras" for i in itens)


def test_montar_fila_propagada_origem_gemini_e_modelo(monkeypatch):
    from src import llm

    vistos = []

    def triagem_falsa(texto, provider=None, model=None, ner_disponivel=True):
        vistos.append(("triagem", provider, model))
        return triar(texto), "gemini"

    def rascunho_falso(texto, triagem, palpites=None, leitura=None, provider=None, model=None, ner_disponivel=True):
        vistos.append(("rascunho", provider, model))
        return gerar_rascunho(texto, triagem, palpites=palpites, leitura=leitura), "gemini"

    monkeypatch.setattr(llm, "triagem_com_origem", triagem_falsa)
    monkeypatch.setattr(llm, "rascunho_com_origem", rascunho_falso)
    itens = montar_fila(CHAMADOS[:2], HIST, provider="gemini", model="modelo_x")

    assert all(i.origem_triagem == "gemini" and i.origem_rascunho == "gemini" for i in itens)
    assert vistos[0] == ("triagem", "gemini", "modelo_x")
    assert vistos[1] == ("rascunho", "gemini", "modelo_x")


def test_rascunho_adaptado_usa_cache_por_leitura_e_provider(monkeypatch):
    from src import llm

    # Monta o item ANTES do monkeypatch: montar_fila também chama rascunho_com_origem.
    item = fila()[0]
    chamadas = []

    def rascunho_falso(texto, triagem, palpites=None, leitura=None, provider=None, model=None, ner_disponivel=False):
        chamadas.append((leitura, provider, model))
        return gerar_rascunho(texto, triagem, palpites=palpites, leitura=leitura), "gemini"

    monkeypatch.setattr(llm, "rascunho_com_origem", rascunho_falso)
    cache = {}

    primeiro = rascunho_adaptado(item, None, "gemini", "m", cache)
    segundo = rascunho_adaptado(item, None, "gemini", "m", cache)
    assert primeiro == segundo and primeiro[1] == "gemini"
    assert len(chamadas) == 1

    rascunho_adaptado(item, "leitura_alternativa", "gemini", "m", cache)
    rascunho_adaptado(item, None, "regras", "m", cache)
    assert len(chamadas) == 3


def test_rascunho_adaptado_reaproveita_leitura_inicial_sem_nova_chamada(monkeypatch):
    from src import llm

    item = next(i for i in fila() if i.leitura_inicial)
    chamadas = []

    def rascunho_falso(texto, triagem, palpites=None, leitura=None, provider=None, model=None, ner_disponivel=False):
        chamadas.append(leitura)
        return gerar_rascunho(texto, triagem, palpites=palpites, leitura=leitura), "gemini"

    monkeypatch.setattr(llm, "rascunho_com_origem", rascunho_falso)
    r, origem = rascunho_adaptado(item, item.leitura_inicial, "regras", "", {})
    assert (r, origem) == (item.rascunho, item.origem_rascunho)
    assert chamadas == []

    monkeypatch.setenv("GEMINI_API_KEY", "chave_teste")
    rascunho_adaptado(item, item.leitura_inicial, "gemini", "", {})
    assert len(chamadas) == 1  # provider diferente: não reaproveita


def test_rascunho_adaptado_repassa_ner_disponivel_do_item(monkeypatch):
    from src import llm

    # Monta o item ANTES do monkeypatch: montar_fila também chama rascunho_com_origem.
    base = fila()[0]
    vistos = []

    def rascunho_falso(texto, triagem, palpites=None, leitura=None, provider=None, model=None, ner_disponivel=False):
        vistos.append(ner_disponivel)
        return gerar_rascunho(texto, triagem, palpites=palpites, leitura=leitura), "fallback"

    monkeypatch.setattr(llm, "rascunho_com_origem", rascunho_falso)
    monkeypatch.setenv("GEMINI_API_KEY", "chave_teste")
    for flag in (False, True):
        item = base.model_copy(update={"ner_disponivel": flag})
        rascunho, origem = rascunho_adaptado(item, "leitura_alternativa", "gemini", "m", {})
        assert origem == "fallback"
        assert rascunho.texto
    assert vistos == [False, True]


def test_registrar_decisao_guarda_origem_da_sugestao(tmp_path):
    log = tmp_path / "l.jsonl"
    item = fila()[0]
    registrar_decisao(log, item, "aprovou", "x")
    saida = auditoria.ler(log)[0]["saida"]
    assert saida["origem_triagem"] == item.origem_triagem
    assert saida["origem_rascunho"] == item.origem_rascunho


# ---- Resposta da analista: classificação, supervisão e interpretação com evidência ----

SUGESTAO = ("Olá! Entendo o desgaste de reportar de novo. Vou analisar o seu caso e te dar um retorno "
            "[PRAZO DE RETORNO: a analista preenche]. [SOLUÇÃO PROVISÓRIA, se houver: a analista preenche]")


def test_classificar_resposta_aprovou_quando_so_remove_marcadores():
    from src.painel import classificar_resposta
    sem_marcadores = "Olá! Entendo o desgaste de reportar de novo. Vou analisar o seu caso e te dar um retorno."
    assert classificar_resposta(SUGESTAO, sem_marcadores) == "aprovou"
    assert classificar_resposta(SUGESTAO, "  " + sem_marcadores.upper() + "  ") == "aprovou"


def test_classificar_resposta_editou_quando_adapta_a_sugestao():
    from src.painel import classificar_resposta
    adaptada = ("Olá! Entendo o desgaste de reportar de novo. Vou analisar o seu caso e te dar um retorno "
                "até as 11h. Enquanto isso, tente reiniciar o módulo.")
    assert classificar_resposta(SUGESTAO, adaptada) == "editou"


def test_classificar_resposta_rejeitou_quando_escreve_do_zero():
    from src.painel import classificar_resposta
    propria = "Bom dia. Já escalei o servidor de banco de dados para a infraestrutura e acompanho pessoalmente."
    assert classificar_resposta(SUGESTAO, propria) == "rejeitou"


def test_classificar_resposta_vazia_e_erro():
    import pytest

    from src.painel import classificar_resposta
    for vazia in ("", "   ", "[PRAZO DE RETORNO: a analista preenche]"):
        with pytest.raises(ValueError):
            classificar_resposta(SUGESTAO, vazia)


def test_detalhes_supervisao_e_serializavel_e_sem_dado_pessoal():
    import json as _json

    from src.painel import detalhes_supervisao
    item = fila()[0]
    d = detalhes_supervisao(item, "pressa_prazo", None, "alta", item.rascunho.texto, "regras")
    assert _json.loads(_json.dumps(d, ensure_ascii=False)) == d
    assert d["urgencia_ia"] == item.triagem.urgencia and d["urgencia_analista"] == "alta"
    assert d["leitura"] == "pressa_prazo" and d["rascunho_ia"] == item.rascunho.texto
    assert all({"sinal", "trecho"} <= set(t) for t in d["trechos"])
    texto = _json.dumps(d, ensure_ascii=False)
    assert "123.456.789-09" not in texto and "98765" not in texto


def test_trechos_da_leitura_so_traz_evidencia_literal_do_chamado():
    from src.percepcao import perceber, trechos_da_leitura
    item = next(i for i in fila() if i.id == "C01")
    palpites = perceber(item.texto_mascarado, item.triagem, HIST.get("C01", []))
    prazo = trechos_da_leitura("pressa_prazo", item.triagem, palpites)
    assert prazo, "C01 tem prazo explícito: a interpretação deve ter trecho de apoio"
    for m in prazo:
        assert m.trecho in item.texto_mascarado or m.sinal.startswith("historico:")
    assert trechos_da_leitura("inseguranca_solucao", item.triagem, palpites) == []
    assert trechos_da_leitura("leitura_inexistente", item.triagem, palpites) == []


def test_montar_fila_emite_progresso_incremental_por_etapa():
    eventos = []
    itens = montar_fila(
        CHAMADOS[:2],
        HIST,
        provider="regras",
        ao_avancar=lambda passo, total, etapa: eventos.append((passo, total, etapa)),
    )
    assert len(itens) == 2
    assert len(eventos) == 4
    assert [e[0] for e in eventos] == [1, 2, 3, 4]
    assert all(e[1] == 4 for e in eventos)
    assert eventos[0][2].endswith(":triagem")
    assert eventos[1][2].endswith(":rascunho")
    assert eventos[2][2].endswith(":triagem")
    assert eventos[3][2].endswith(":rascunho")


def test_registrar_decisao_repassa_usuario_ao_evento_jsonl(tmp_path):
    """Regressão do helper: o `usuario` do payload precisa chegar ao evento JSONL."""
    log = tmp_path / "l.jsonl"
    item = fila()[0]
    registrar_decisao(log, item, "aprovou", "texto final", usuario="amarca")

    evento = auditoria.ler(log)[0]
    assert evento["agente"] == "analista"
    assert evento["usuario"] == "amarca"


def test_payload_e_exportacao_guardam_usuario_sem_alterar_agente(tmp_path):
    """Regressão do PR #10: `usuario` identifica quem decidiu; `agente` é o papel do evento."""
    from src import repositorio
    from src.painel import payload_decisao

    item = fila()[0]
    payload = payload_decisao(item, "aprovou", "texto final", usuario="amarca")
    assert payload["agente"] == "analista"
    assert payload["usuario"] == "amarca"

    # Caminho de produção: ui_marina.py:882-890 envia este payload ao outbox SQLite.
    db, log = tmp_path / "outbox.db", tmp_path / "l.jsonl"
    repositorio.init_db(db)
    repositorio.registrar_decisao(
        item.id, "aprovou", "texto final", "amarca",
        payload_auditoria=payload, caminho=db,
    )
    assert repositorio.exportar_auditoria_pendente(log, db)

    evento = auditoria.ler(log)[0]
    assert evento["agente"] == "analista"
    assert evento["usuario"] == "amarca"
