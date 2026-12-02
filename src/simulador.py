"""Simulador dinâmico de chamados de TI baseados no catálogo de serviços da empresa.

Gera solicitações novas a cada clique em "Criar simulação / Reset" sem depender
de textos fixos no código e sem expor dados pessoais reais. Quando um provedor
externo está disponível e autorizado, pode enriquecer a geração; por padrão
opera 100% offline, rápido e determinístico/variável por semente.
"""
from __future__ import annotations

import random
import time

from src.empresas import envelopar_mensagem_corporativa, rastreio_corporativo

# Catálogo de contextos de serviço da empresa (modalidade orientada e presencial).
_CENARIOS_SERVICO: tuple[dict[str, str], ...] = (
    # Suporte técnico orientado (remoto: sistemas, acesso, e-mail, dúvidas, dados)
    {
        "modalidade": "suporte_orientado",
        "contexto": "faturamento",
        "abertura": "O sistema de faturamento travou ao emitir notas",
        "impacto": "e toda a equipe do financeiro está parada para o fechamento até o meio-dia.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "acesso_erp",
        "abertura": "Estou sem acesso ao ERP após a atualização de hoje",
        "impacto": "e ninguém do setor comercial consegue consultar os pedidos prioritários.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "senha_portal",
        "abertura": "Esqueci minha senha do portal corporativo e a conta bloqueou",
        "impacto": "— pode liberar um novo acesso quando der? Não é urgente.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "vpn_remota",
        "abertura": "A VPN desconecta a cada poucos minutos desde ontem",
        "impacto": "e é a segunda vez esta semana que perco o trabalho no servidor remoto.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "email_envio",
        "abertura": "O e-mail corporativo não envia anexos desde cedo",
        "impacto": "e precisamos disparar a proposta comercial até as 15h de hoje.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "duvida_portal",
        "abertura": "Como faço para exportar o relatório mensal em PDF no portal?",
        "impacto": "Fiquei com dúvida porque o botão mudou de lugar.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "duvida_assinatura",
        "abertura": "Onde fica a opção de alterar a assinatura do meu e-mail corporativo?",
        "impacto": "É possível ajustar pelo próprio portal sem abrir chamado?",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "integracao_bi",
        "abertura": "A integração entre o ERP e o painel de BI não atualizou hoje",
        "impacto": "e os indicadores de vendas continuam desatualizados desde ontem para a reunião.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "reclamacao_sla",
        "abertura": "O atendimento do suporte tem sido péssimo e ninguém resolve a lentidão",
        "impacto": "— já é a terceira vez este mês e quero falar com um responsável.",
    },
    {
        "modalidade": "suporte_orientado",
        "contexto": "solicitacao_software",
        "abertura": "Solicito a liberação de licença do editor de planilhas para o novo projeto",
        "impacto": "— sem pressa, pode ser programado para a próxima semana.",
    },
    # Atendimento técnico presencial (hardware, impressora, rede física, estação)
    {
        "modalidade": "atendimento_presencial",
        "contexto": "impressora_setor",
        "abertura": "A impressora do 3º andar parou de puxar papel",
        "impacto": "e toda a equipe do financeiro precisa imprimir documentos para a auditoria hoje.",
    },
    {
        "modalidade": "atendimento_presencial",
        "contexto": "notebook_nao_liga",
        "abertura": "Meu notebook não dá sinal de vida mesmo ligado na tomada da baia",
        "impacto": "e estou sem equipamento para continuar minhas tarefas hoje.",
    },
    {
        "modalidade": "atendimento_presencial",
        "contexto": "cabo_rede",
        "abertura": "O cabo de rede da minha estação de trabalho ficou sem sinal",
        "impacto": "— já troquei de porta na parede e continuo offline na sala.",
    },
    {
        "modalidade": "atendimento_presencial",
        "contexto": "monitor_piscando",
        "abertura": "O monitor secundário da minha máquina fica piscando e apagando",
        "impacto": "e atrapalha a conferência de relatórios, mas consigo trabalhar na tela principal.",
    },
    {
        "modalidade": "atendimento_presencial",
        "contexto": "instalacao_maquina",
        "abertura": "Solicito a instalação física do software de design na estação nova da sala 2",
        "impacto": "— pode agendar até sexta-feira, sem urgência imediata.",
    },
    {
        "modalidade": "atendimento_presencial",
        "contexto": "periferico_mouse",
        "abertura": "O teclado e o mouse da estação compartilhada pararam de responder",
        "impacto": "— conseguimos usar outro equipamento por enquanto, sem urgência.",
    },
)

_VARIACOES_ABERTURA: tuple[str, ...] = (
    "Bom dia!",
    "Boa tarde!",
    "Olá, suporte!",
    "Oi, pessoal de TI!",
    "Preciso de apoio:",
)


def gerar_chamados_simulados(
    quantidade: int = 12,
    *,
    semente: int | None = None,
) -> list[dict[str, str]]:
    """Gera uma nova leva de chamados fictícios balanceados entre as duas modalidades.

    Garante no mínimo metade em `suporte_orientado` e metade em `atendimento_presencial`
    (quando a quantidade permite), sempre com frases variadas e sem dados pessoais reais.
    """
    if quantidade < 2:
        raise ValueError("quantidade deve ser >= 2")

    rng = random.Random(semente if semente is not None else time.time_ns())
    orientados = [c for c in _CENARIOS_SERVICO if c["modalidade"] == "suporte_orientado"]
    presenciais = [c for c in _CENARIOS_SERVICO if c["modalidade"] == "atendimento_presencial"]
    rng.shuffle(orientados)
    rng.shuffle(presenciais)

    qtd_presencial = min(len(presenciais), max(1, quantidade // 2))
    qtd_orientado = min(len(orientados), quantidade - qtd_presencial)
    selecionados = orientados[:qtd_orientado] + presenciais[:qtd_presencial]
    rng.shuffle(selecionados)

    chamados: list[dict[str, str]] = []
    for idx, cen in enumerate(selecionados, start=1):
        cid = f"S{idx:02d}"
        saudacao = rng.choice(_VARIACOES_ABERTURA)
        relato = f"{saudacao} {cen['abertura']} {cen['impacto']}"
        meta = rastreio_corporativo(cid)
        chamados.append({
            "id": cid,
            "texto": envelopar_mensagem_corporativa(cid, relato),
            "modalidade_origem": cen["modalidade"],
            "empresa": meta["empresa"],
        })
    return chamados
