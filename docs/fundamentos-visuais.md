# Fundamentos Visuais — Human + Desk

Identidade visual própria do projeto **Human + Desk** (simulação de estudo, sem vínculo oficial com a DXC ou terceiros), centralizada em `src/tema_dxc.py`.

## Onde vivem os tokens

Todos os fundamentos ficam em dataclasses imutáveis em `src/tema_dxc.py` e são obtidos por `obter_tokens_tema(dark_mode: bool)`:

- **Cores de superfície e texto:** `fundo_app`, `fundo_sidebar`, `fundo_card`, `fundo_widget`, `texto_principal`, `texto_secundario`, `texto_sutil`, `borda_padrao`, `borda_ativa`.
- **Marca própria:** `marca_escura`, `marca_primaria`, `marca_secundaria`, `marca_acento`, `marca_gradiente` e `cta_intermediario`.
- **Estados semânticos distintos (Claro e Escuro):** `sucesso`, `aviso`, `erro` e `info` — cada um com `fundo`, `borda`, `texto` (contraste WCAG AA `>= 4.5:1` sobre `fundo`) e `destaque` (apenas para indicadores gráficos/elementos não textuais, contraste WCAG AA `>= 3.0:1` sobre `fundo_card`).
- **Tipografia (`tipografia`):** `familia_corpo` (`Inter`), `familia_titulo` (`Space Grotesk`), tamanhos (`tam_xs` a `tam_kpi`), pesos e `altura_linha`.
- **Espaçamento (`espacamento`):** `xs` (`4px`), `sm` (`8px`), `md` (`12px`), `lg` (`16px`), `xl` (`20px`).
- **Bordas e sombras (`borda`):** `raio_sm`, `raio_md`, `raio_lg`, `raio_pill`, larguras e `sombra_card`.
- **Gráficos (`grafico`):** cores de eixos, grade, domínio e séries de decisão usadas por `src/ui_comum.py` e `src/ui_rafael.py`.

## Como reutilizar

### Em Python (gráficos Altair e componentes)
```python
from src.tema_dxc import obter_tokens_tema

tokens = obter_tokens_tema(dark_mode=escuro)
cor_texto_sucesso = tokens.sucesso.texto          # texto (WCAG AA >= 4.5:1)
cor_indicador_sucesso = tokens.sucesso.destaque   # apenas indicadores não textuais (>= 3.0:1)
cor_eixo = tokens.grafico.eixo_rotulo
```

### Em CSS/HTML dos componentes existentes
`render_tema(dark_mode)` injeta variáveis CSS `--hpd-*` em `:root` automaticamente:

- Superfícies e texto: `var(--hpd-bg-card)`, `var(--hpd-text-main)`, `var(--hpd-border-default)`
- Espaçamento e raios: `var(--hpd-space-sm)`, `var(--hpd-space-md)`, `var(--hpd-radius-md)`
- Estados semânticos: `--hpd-state-{success|warning|error|info}-{bg|bd|fg|dot}` e classes utilitárias `.hpd-state-success`, `.hpd-state-warning`, `.hpd-state-error`, `.hpd-state-info`.

## Compatibilidade

`render_dxc_theme` e `render_dxc_logo` permanecem como aliases de `render_tema` e `render_marca` para manter compatibilidade com chamadores e testes existentes.
