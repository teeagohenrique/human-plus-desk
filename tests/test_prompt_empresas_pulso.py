"""Testes de regressão para:
1. Prompt Engineering (tom, formato/estilo e regras de resposta) no redator e no LLM.
2. 3 empresas fictícias com envelope corporativo padronizado oculto à Marina (LGPD)
   e visível na tela do Rafael.
3. Sinalização visual (pulso suave) dos chamados não clicados na fila da Marina.
"""
from __future__ import annotations

from pathlib import Path

from src import (
    empresas,
    llm,
    mascara,
    prompt_config,
    redator,
    simulador,
    tema_dxc,
    triagem,
    ui_comum,
)


def test_tres_empresas_ficticias_possuem_campos_corporativos_completos():
    assert len(empresas.EMPRESAS_FICTICIAS) == 3
    for emp in empresas.EMPRESAS_FICTICIAS:
        assert emp.nome
        assert emp.cnpj
        assert emp.telefone
        assert "@" in emp.email


def test_envelope_corporativo_padronizado_e_removido_na_mascara_da_marina():
    relato = "Sistema de emissão de notas travou para a equipe do financeiro."
    envelopado = empresas.envelopar_mensagem_corporativa("S01", relato)

    assert "[ORIGEM CORPORATIVA]" in envelopado
    assert "Usuário:" in envelopado
    assert "Empresa:" in envelopado
    assert "CNPJ:" in envelopado
    assert "Telefone:" in envelopado
    assert "E-mail:" in envelopado
    assert relato in envelopado

    resultado = mascara.mascarar(envelopado)
    dados = empresas.rastreio_corporativo("S01")
    assert "[ORIGEM CORPORATIVA]" not in resultado.texto
    assert dados["empresa"] not in resultado.texto
    assert dados["cnpj"] not in resultado.texto
    assert dados["telefone"] not in resultado.texto
    assert dados["email"] not in resultado.texto
    assert dados["usuario"] not in resultado.texto
    assert "notas" in resultado.texto


def test_simulador_gera_mensagens_com_envelope_e_rafael_visualiza_metadados():
    chamados = simulador.gerar_chamados_simulados(quantidade=6, semente=42)
    assert len(chamados) == 6
    for ch in chamados:
        assert "[ORIGEM CORPORATIVA]" in ch["texto"]
        assert "CNPJ:" in ch["texto"]
        assert ch["empresa"] in {e.nome for e in empresas.EMPRESAS_FICTICIAS}

    sup_c = ui_comum.dados_simulados_supervisao("C01")
    sup_s = ui_comum.dados_simulados_supervisao("S02")
    for sup in (sup_c, sup_s):
        assert sup["nome"]
        assert sup["empresa"]
        assert sup["cnpj"]
        assert sup["telefone"]
        assert "@" in sup["email"]


def test_prompt_config_salva_carrega_e_valida_valores(tmp_path: Path, monkeypatch):
    arquivo = tmp_path / "prompt_config.json"
    monkeypatch.setattr(prompt_config, "CAMINHO_PROMPT_CONFIG", arquivo)

    cfg = prompt_config.ConfigPrompt(
        tom="executivo",
        formato="curto",
        regras="Responder em no máximo 3 frases diretas.",
    )
    prompt_config.salvar_prompt_config(cfg)
    lido = prompt_config.carregar_prompt_config()
    assert lido == cfg

    # Valores inválidos em disco caem para padrão seguro
    arquivo.write_text('{"tom": "inexistente", "formato": "invalido", "regras": "  "}', encoding="utf-8")
    fallback = prompt_config.carregar_prompt_config()
    assert fallback.tom in prompt_config.TONS_VALIDOS
    assert fallback.formato in prompt_config.FORMATOS_VALIDOS
    assert fallback.regras == prompt_config.REGRAS_PADRAO


def test_redator_adapta_tom_e_formato_mantendo_colchetes_de_guardrail():
    texto_chamado = "Meu acesso ao ERP está bloqueado desde cedo."
    t = triagem.triar(texto_chamado)
    r_emp = redator.gerar_rascunho(
        texto_chamado,
        t,
        config_prompt=prompt_config.ConfigPrompt(tom="empatico", formato="estruturado", regras=""),
    )
    r_exec = redator.gerar_rascunho(
        texto_chamado,
        t,
        config_prompt=prompt_config.ConfigPrompt(tom="executivo", formato="curto", regras=""),
    )
    r_tec = redator.gerar_rascunho(
        texto_chamado,
        t,
        config_prompt=prompt_config.ConfigPrompt(tom="tecnico", formato="corrido", regras=""),
    )

    assert r_emp.texto != r_exec.texto
    assert r_exec.texto != r_tec.texto
    assert "\n" in r_emp.texto
    assert "\n" not in r_tec.texto
    for rascunho in (r_emp, r_exec, r_tec):
        assert "[" in rascunho.texto and "]" in rascunho.texto
        assert rascunho.passou_guardrail


def test_prompt_llm_injeta_configuracao_e_mascara_pii_nas_regras(tmp_path: Path, monkeypatch):
    arquivo = tmp_path / "prompt_config.json"
    monkeypatch.setattr(prompt_config, "CAMINHO_PROMPT_CONFIG", arquivo)
    prompt_config.salvar_prompt_config(
        prompt_config.ConfigPrompt(
            tom="tecnico",
            formato="estruturado",
            regras="Nunca prometer prazo fixo; contato interno joao@empresa.com.",
        )
    )
    t = triagem.triar("Erro 500 ao integrar o estoque.")
    prompt = llm._prompt_rascunho("Erro 500 ao integrar o estoque.", t)
    assert "técnico" in prompt.lower() or "tecnico" in prompt.lower()
    assert "Nunca prometer prazo fixo" in prompt
    assert "joao@empresa.com" not in prompt


def test_tema_dxc_inclui_pulso_suave_para_chamados_nao_clicados(monkeypatch):
    capturado: list[str] = []
    monkeypatch.setattr(tema_dxc.st, "markdown", lambda corpo, **kwargs: capturado.append(str(corpo)))
    tema_dxc.render_tema(dark_mode=True)
    css = "\n".join(capturado)
    assert "@keyframes hpdTicketPulse" in css
    assert "hpdTicketPulse" in css
    assert "prefers-reduced-motion: reduce" in css


def test_cascata_limpa_resumo_e_monta_complementos_coesos_por_modalidade():
    from src import ui_marina

    bruto = (
        "Olá!\n"
        "Agradeço por ter nos avisado.\n"
        "Resumindo: entendi que se trata de uma falha no sistema.\n"
        "Você notou alguma mensagem de erro?\n"
        f"Vou analisar o seu caso e te dar um retorno {redator.PEND_PRAZO}. {redator.PEND_PROVISORIA}"
    )
    limpo = ui_marina._limpar_sugestao_para_resposta(bruto)
    assert "Resumindo:" not in limpo
    assert "Olá!" in limpo
    assert "mensagem de erro" in limpo

    sol = ui_marina._montar_complemento_solucao("usar o portal web alternativo")
    com_sol = ui_marina._aplicar_complemento_na_resposta(limpo, sol, tipo="solucao")
    assert redator.PEND_PROVISORIA not in com_sol
    assert "Como medida provisória" in com_sol

    passos = ui_marina._montar_complemento_passos(["Limpar cache", "Acessar portal web"])
    com_passos = ui_marina._aplicar_complemento_na_resposta(com_sol, passos, tipo="passos")
    assert "Para facilitar os próximos passos, orientamos:" in com_passos
    assert "- Limpar cache" in com_passos

    frase_remoto = ui_marina._montar_complemento_horario(
        "10:15 até 10:45", "suporte_orientado", lang="PT"
    )
    assert "previsão de solução do seu caso" in frase_remoto
    assert "10:15 até 10:45" in frase_remoto

    frase_presencial = ui_marina._montar_complemento_horario(
        "10:15 até 10:45", "atendimento_presencial", lang="PT"
    )
    assert "previsão de chegada do técnico até você" in frase_presencial
    assert "10:15 até 10:45" in frase_presencial

    final = ui_marina._aplicar_complemento_na_resposta(com_passos, frase_presencial, tipo="prazo")
    assert redator.PEND_PRAZO not in final
    assert "[" not in final and "]" not in final
    assert frase_presencial in final

