# Human + Desk: proposta de escopo (APROVADO em 2026-11-29)

## Propósito
Simulação de estudo de um service desk de TI prestado por uma equipe externa aos
funcionários de empresas fictícias. A IA sugere, com evidência literal; a analista
(Marina) confere, corrige e decide. Sem vínculo oficial com a DXC.

## Quem é quem
- Solicitante: funcionário de uma empresa cliente fictícia.
- Analista (Marina): atende e decide.
- Gestor (Rafael): acompanha o conjunto.

## Dentro do escopo
Acesso e senhas; equipamentos; programas; rede e e-mail; sistemas da empresa.

## Fora do escopo
Contratos, cobrança, dúvida fiscal e outros assuntos que não sejam recurso de TI.
Aviação é outro projeto, separado.

## Empresas e identificação
- Três empresas fictícias.
- O canal de origem identifica `empresa`, nome e função; o solicitante não precisa dizer.
- Identificador: matrícula fictícia. Não coletar CPF (não há finalidade definida para ele).
- Marina não vê empresa nem nome (mantém o `@`). Rafael vê empresa, nome e função.
- Acervos por empresa ficam para uma versão futura.
  Na primeira versão, o acervo é o mesmo para as três empresas.
- A empresa não altera a urgência.
- O texto do chamado e o acervo não devem revelar a empresa a Marina. A máscara atual
  não foi verificada para nomes de empresa.
- Na simulação, a identificação vem de um cadastro fictício, não de autenticação real.

## Chamados a ajustar (mesmos ids)
- C09: "O atendimento do suporte tem sido péssimo e ninguém resolve a minha VPN. Quero cancelar o chamado e falar com um responsável."
- C10: "Onde fica a opção de alterar a assinatura do meu e-mail? É possível mudar pelo próprio portal?"
- Os demais permanecem.

## O que depende disso
- `data/acervo_simulado.json` e `data/acervo_simulado_en.json`: temas de cobrança e cancelamento.
- `data/historico_simulado.json` e `data/supervisao_simulada.json`: conferir coerência.
- `tests/test_ui_marina_tela.py` usa C01 e C09; `tests/test_ui_comum.py` usa C01 e C02.

## Regras para a IA que implementar
1. Só começar depois da publicação atual.
2. Branch própria. Sem push ou merge sem autorização.
3. Não sobrescrever originais sem aprovação do diff.
4. Não alterar testes sem pedido. Se um teste falhar, parar e explicar.
5. Não alterar `data/chamados_validacao_independente.json` nem gabaritos.
6. Dados 100% fictícios; nomes de empresas inventados.
7. Mostrar o diff antes de aplicar e a saída literal de pytest, ruff e mypy.
