"""Catálogo das 3 empresas fictícias e envelope corporativo padronizado.

Regras de privacidade:
- Toda mensagem de entrada recebe um envelope padronizado com Nome do usuário,
  Empresa, CNPJ, Telefone e E-mail corporativo (mesmo quando o solicitante não
  escreve esses dados no texto livre).
- Para a Marina (analista), o bloco `[ORIGEM CORPORATIVA]` é removido antes da
  exibição e antes de qualquer envio à IA (LGPD fail-closed).
- Para o Rafael (gestão), os dados corporativos rastreados aparecem organizados
  na supervisão.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class EmpresaFicticia:
    codigo: str
    nome: str
    cnpj: str
    telefone: str
    email: str


EMPRESAS_FICTICIAS: tuple[EmpresaFicticia, ...] = (
    EmpresaFicticia(
        codigo="ASTER",
        nome="Aster Comércio (fictícia)",
        cnpj="11.222.333/0001-81",
        telefone="(11) 3001-1001",
        email="suporte@astercomercio.exemplo",
    ),
    EmpresaFicticia(
        codigo="BOREAL",
        nome="Boreal Serviços (fictícia)",
        cnpj="22.333.444/0001-72",
        telefone="(11) 3002-2002",
        email="contato@borealservicos.exemplo",
    ),
    EmpresaFicticia(
        codigo="CIANO",
        nome="Ciano Educação (fictícia)",
        cnpj="33.444.555/0001-63",
        telefone="(11) 3003-3003",
        email="atendimento@cianoeducacao.exemplo",
    ),
)

_USUARIOS_FICTICIOS: tuple[str, ...] = (
    "Carlos Silva",
    "Ana Souza",
    "Roberto Almeida",
    "Fernanda Lima",
    "Lucas Mendes",
    "Marcos Vieira",
    "Marcelo Dias",
    "Eduardo Santos",
    "Patrícia Gomes",
    "Helena Ribeiro",
    "Ricardo Oliveira",
    "Bruno Carvalho",
)

_RE_ENVELOPE = re.compile(
    r"\[ORIGEM CORPORATIVA\].*?---\s*",
    re.DOTALL,
)


def empresa_por_nome(nome: str) -> EmpresaFicticia:
    for emp in EMPRESAS_FICTICIAS:
        if emp.nome == nome:
            return emp
    return EMPRESAS_FICTICIAS[0]


def rastreio_corporativo(chamado_id: str, nome_empresa: str | None = None) -> dict[str, str]:
    """Devolve metadados corporativos fictícios determinísticos para um chamado."""
    digitos = "".join(c for c in chamado_id if c.isdigit())
    idx = (int(digitos) - 1) if digitos else 0
    emp = (
        empresa_por_nome(nome_empresa)
        if nome_empresa
        else EMPRESAS_FICTICIAS[idx % len(EMPRESAS_FICTICIAS)]
    )
    usuario = _USUARIOS_FICTICIOS[idx % len(_USUARIOS_FICTICIOS)]
    return {
        "usuario": usuario,
        "empresa": emp.nome,
        "cnpj": emp.cnpj,
        "telefone": emp.telefone,
        "email": emp.email,
    }


def envelopar_mensagem_corporativa(
    chamado_id: str,
    texto_usuario: str,
    *,
    nome_usuario: str | None = None,
    nome_empresa: str | None = None,
) -> str:
    """Empacota a mensagem do cliente com o cabeçalho padronizado da empresa."""
    dados = rastreio_corporativo(chamado_id, nome_empresa=nome_empresa)
    usuario = (nome_usuario or dados["usuario"]).strip()
    cabecalho = (
        "[ORIGEM CORPORATIVA]\n"
        f"Usuário: {usuario}\n"
        f"Empresa: {dados['empresa']}\n"
        f"CNPJ: {dados['cnpj']}\n"
        f"Telefone: {dados['telefone']}\n"
        f"E-mail: {dados['email']}\n"
        "---\n"
    )
    corpo = remover_envelope_corporativo(texto_usuario).strip()
    return f"{cabecalho}{corpo}"


def remover_envelope_corporativo(texto: str) -> str:
    """Remove o bloco `[ORIGEM CORPORATIVA]` para preservar sigilo na visão da Marina."""
    return _RE_ENVELOPE.sub("", texto or "").strip()
