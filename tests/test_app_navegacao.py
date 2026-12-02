"""Navegacao do entrypoint Streamlit (app.py) com AppTest.

O arquivo de entrada executa `init_db` e carrega o .env no topo (app.py:26-30):
os dois sao patchados para o teste nao gravar no SQLite nem ler segredos reais.
A fila tambem entra controlada, para nao chamar LLM.
"""
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.auth import UsuarioAutenticado
from src.textos import I18N

APP = str(Path(__file__).resolve().parent.parent / "app.py")
TXT = I18N["PT"]


@contextmanager
def _app(itens, *, triagem_concluida: bool = True):
    """AppTest do entrypoint com as entradas externas isoladas."""
    with ExitStack() as pilha:
        mocks = {
            "init_db": pilha.enter_context(patch("src.repositorio.init_db")),
            "exportar_auditoria_pendente": pilha.enter_context(
                patch("src.repositorio.exportar_auditoria_pendente")
            ),
            "carregar_env": pilha.enter_context(patch("src.config.carregar_env")),
        }
        pilha.enter_context(patch("src.ui_marina.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_marina.repositorio.estado", return_value={}))
        pilha.enter_context(patch("src.ui_marina.repositorio.ids_concluidos", return_value=set()))
        pilha.enter_context(patch("src.ui_marina.repositorio.registrar_urgencia"))
        pilha.enter_context(patch("src.ui_marina.auditoria.ler", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
        pilha.enter_context(
            patch("src.ui_tecnico.repositorio.listar_ordens_tecnicas", return_value=[])
        )
        at = AppTest.from_file(APP)
        at.session_state["usuario_logado"] = UsuarioAutenticado("ges", "Gestor", "gerente")
        if triagem_concluida:
            at.session_state["auditoria_itens_revisados"] = {i.id for i in itens}
        yield at, mocks


def test_app_abre_sem_excecao_e_sem_gravar_db(itens_regras):
    with _app(itens_regras) as (at, mocks):
        at.run(timeout=10)

        assert not at.exception
        # A linha do app.py rodou, mas contra o mock: nada foi escrito no SQLite.
        mocks["init_db"].assert_called_once()
        mocks["exportar_auditoria_pendente"].assert_called_once()
        mocks["carregar_env"].assert_called_once()


def test_app_alterna_entre_marina_e_rafael(itens_regras):
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        assert not at.exception
        assert TXT["title_marina"] in [titulo.value for titulo in at.title]

        # O radio usa `format_func`: AppTest espera o valor cru, nao o rotulo.
        at.radio[0].set_value("rafael").run()
        assert not at.exception
        assert TXT["title_rafael"] in [titulo.value for titulo in at.title]

        at.radio[0].set_value("marina").run()
        assert not at.exception
        assert TXT["title_marina"] in [titulo.value for titulo in at.title]


def test_app_mantem_etapa_ativa_ao_sair_e_voltar_do_rafael(itens_regras):
    chamado_id = itens_regras[0].id
    chave = f"camada_{chamado_id}"
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        assert at.session_state[chave] == "decisao"

        # Com a fila aberta, o primeiro radio é o seletor de chamados; o de
        # navegação vem por último na árvore do AppTest.
        at.radio[-1].set_value("rafael").run()
        at.radio[-1].set_value("marina").run()

        assert not at.exception
        assert at.session_state["estado_chamados"][chamado_id]["camada"] == "decisao"
        assert at.session_state[chave] == "decisao"
        assert at.segmented_control(key=chave).value == "decisao"


def test_app_preserva_pagina_e_controles_ao_trocar_idioma(itens_regras):
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        assert not at.exception

        at.radio(key="nav_pagina_ui").set_value("rafael").run()
        at.toggle(key="sim_toggle_ui").set_value(True).run()
        at.selectbox(key="provider_ui").set_value("gemini").run()
        at.segmented_control(key="tema_ui").set_value("Claro").run()

        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert at.session_state["lang"] == "EN"
        assert at.session_state["nav_pagina_ui"] == "rafael"
        assert at.session_state["provider_ui"] == "gemini"
        assert at.session_state["tema_ui"] == "Claro"
        assert at.session_state["sim_toggle_ui"] is True
        assert I18N["EN"]["title_rafael"] in [titulo.value for titulo in at.title]

        at.button(key="set_lang_pt").click().run()
        assert not at.exception
        assert at.session_state["lang"] == "PT"
        assert at.session_state["nav_pagina_ui"] == "rafael"
        assert at.session_state["provider_ui"] == "gemini"
        assert at.session_state["tema_ui"] == "Claro"
        assert at.session_state["sim_toggle_ui"] is True
        assert TXT["title_rafael"] in [titulo.value for titulo in at.title]


def test_app_preserva_estado_do_chamado_ao_trocar_idioma(itens_regras):
    chamado_id = itens_regras[0].id
    chaves = [f"camada_{chamado_id}", f"leit_ui_{chamado_id}", f"urg_ui_{chamado_id}"]
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        at.segmented_control(key=f"camada_{chamado_id}").set_value("decisao").run()
        assert at.session_state[f"leit_ui_{chamado_id}"] is None
        opcoes_leit = at.pills(key=f"leit_ui_{chamado_id}").options
        at.pills(key=f"leit_ui_{chamado_id}").set_value(opcoes_leit[0]).run()
        at.pills(key=f"urg_ui_{chamado_id}").set_value("alta").run()
        assert at.session_state[f"leit_ui_{chamado_id}"] is not None

        antes = {chave: at.session_state[chave] for chave in chaves}
        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert {chave: at.session_state[chave] for chave in chaves} == antes
        assert I18N["EN"]["title_marina"] in [titulo.value for titulo in at.title]

        at.button(key="set_lang_pt").click().run()
        assert not at.exception
        assert {chave: at.session_state[chave] for chave in chaves} == antes
        assert TXT["title_marina"] in [titulo.value for titulo in at.title]


def test_app_preserva_resposta_digitada_ao_trocar_idioma(itens_regras):
    chamado_id = itens_regras[0].id
    chaves = [f"camada_{chamado_id}", f"resp_ui_{chamado_id}"]
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        at.button(key="btn_kpi_fila").click().run()
        at.button(key=f"go2_{chamado_id}").click().run()
        at.segmented_control(key=f"camada_{chamado_id}").set_value("resposta").run()
        at.text_area(key=f"resp_ui_{chamado_id}").set_value("resposta de teste").run()
        antes = {chave: at.session_state[chave] for chave in chaves}
        assert antes[f"resp_ui_{chamado_id}"] == "resposta de teste"

        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert {chave: at.session_state[chave] for chave in chaves} == antes
        assert I18N["EN"]["title_marina"] in [titulo.value for titulo in at.title]

        at.button(key="set_lang_pt").click().run()
        assert not at.exception
        assert {chave: at.session_state[chave] for chave in chaves} == antes
        assert TXT["title_marina"] in [titulo.value for titulo in at.title]


def test_app_service_console_em_ingles_recebe_identificador_de_provedor(itens_regras):
    # Regressao do relato: apos trocar para EN, abrir o Service Console nao pode
    # entregar o rotulo de exibicao (ex.: 'motor de regras (offline)') como provedor.
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        at.button(key='set_lang_en').click().run()
        assert not at.exception

        for pagina in ('rafael', 'marina', 'rafael', 'marina'):
            at.radio(key='nav_pagina_ui').set_value(pagina).run()
            assert not at.exception
            assert at.session_state['nav_pagina_ui'] == pagina
            assert at.radio(key='nav_pagina_ui').value == pagina
            assert at.session_state['provider_ui'] in ('regras', 'gemini')
        assert I18N['EN']['title_marina'] in [titulo.value for titulo in at.title]


def test_app_envia_set_value_nos_radios_e_alterna_seq_do_popover_ao_trocar_idioma(itens_regras):
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        assert at.session_state.get("_lang_seq", 0) == 0
        assert at.radio(key="nav_pagina_ui").proto.set_value is True
        assert at.radio(key="nav_pagina_ui").proto.raw_value == I18N["PT"]["nav_marina"]

        at.button(key="set_lang_en").click().run()
        assert at.session_state["_lang_seq"] == 1
        assert at.radio(key="nav_pagina_ui").proto.set_value is True
        assert at.radio(key="nav_pagina_ui").proto.raw_value == I18N["EN"]["nav_marina"]
        assert at.selectbox(key="provider_ui").proto.set_value is True
        assert at.selectbox(key="provider_ui").proto.raw_value == I18N["EN"]["rules_opt"]

        at.button(key="set_lang_pt").click().run()
        assert at.session_state["_lang_seq"] == 2
        assert at.radio(key="nav_pagina_ui").proto.set_value is True
        assert at.radio(key="nav_pagina_ui").proto.raw_value == I18N["PT"]["nav_marina"]
        assert at.selectbox(key="provider_ui").proto.set_value is True
        assert at.selectbox(key="provider_ui").proto.raw_value == I18N["PT"]["rules_opt"]


def test_app_analista_nao_recebe_opcao_de_gestao(itens_regras):
    with _app(itens_regras) as (at, _):
        at.session_state["usuario_logado"] = UsuarioAutenticado("ana", "Ana", "analista")
        at.run(timeout=10)
        assert not at.exception
        radio = at.radio(key="nav_pagina_ui")
        assert radio.options == [TXT["nav_marina"]]
        assert at.session_state["nav_pagina_ui"] == "marina"

        at.button(key="btn_kpi_critica").click().run()
        rf = at.radio(key="chamado_ativo_fila").proto
        assert rf.set_value is True
        assert rf.raw_value in list(rf.options)


def test_app_bloqueia_sem_sessao_e_recusa_login_invalido(itens_regras):
    with _app(itens_regras) as (at, _):
        del at.session_state["usuario_logado"]
        with (
            patch("src.repositorio.conectar"),
            patch("src.auth.autenticar_usuario", return_value=None),
        ):
            at.run(timeout=10)
            assert not at.exception
            assert TXT["title_marina"] not in [titulo.value for titulo in at.title]

            at.text_input(key="login_usuario").set_value("invalido")
            at.text_input(key="login_senha").set_value("errada")
            at.button[0].click().run()

            assert not at.exception
            assert "usuario_logado" not in at.session_state
            assert any("Credenciais inválidas" in erro.value for erro in at.error)


def test_app_login_pt_en_e_tema_claro(itens_regras):
    with _app(itens_regras) as (at, _):
        del at.session_state["usuario_logado"]
        at.run(timeout=10)

        assert at.segmented_control(key="login_lang").value == "PT"
        assert at.segmented_control(key="login_tema").value == "Escuro"
        assert at.text_input(key="login_usuario").label == "Usuário"

        at.segmented_control(key="login_lang").set_value("EN").run()
        at.segmented_control(key="login_tema").set_value("Claro").run()

        assert at.text_input(key="login_usuario").label == "Username"
        assert at.text_input(key="login_senha").label == "Password"


def test_app_seleciona_bedrock_e_preserva_na_troca_de_idioma(itens_regras):
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)
        at.selectbox(key="provider_ui").set_value("bedrock").run()
        assert not at.exception
        assert at.session_state["provider_ui"] == "bedrock"
        assert any("Nova Micro" in cap.value for cap in at.caption)

        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert at.session_state["provider_ui"] == "bedrock"
        assert at.selectbox(key="provider_ui").proto.raw_value == I18N["EN"]["bedrock_opt"]


def test_app_temas_claro_e_escuro_nas_duas_paginas(itens_regras):
    with _app(itens_regras) as (at, _):
        at.run(timeout=10)

        for tema in ("Escuro", "Claro"):
            for pagina in ("marina", "rafael"):
                at.segmented_control(key="tema_ui").set_value(tema).run()
                at.radio(key="nav_pagina_ui").set_value(pagina).run()

                assert not at.exception
                assert at.segmented_control(key="tema_ui").value == tema
                assert at.radio(key="nav_pagina_ui").value == pagina


def test_app_gemini_sem_chave_e_modelo_avisa_fallback(itens_regras):
    with _app(itens_regras) as (at, _), patch.dict(
        os.environ, {"GEMINI_API_KEY": "", "GEMINI_MODEL": ""}, clear=False
    ):
        at.run(timeout=10)
        at.selectbox(key="provider_ui").set_value("gemini").run()

        assert not at.exception
        assert TXT["gemini_first_load_warn"] in [info.value for info in at.info]
        avisos = [aviso.value for aviso in at.warning]
        assert TXT["gemini_missing_key"] in avisos
        assert TXT["gemini_missing_model"] in avisos


def test_app_erro_de_renderizacao_exibe_mensagem_sem_excecao(itens_regras):
    with _app(itens_regras) as (at, _), patch(
        "src.ui_marina.tela_marina", side_effect=RuntimeError("falha de teste")
    ):
        at.run(timeout=10)

        assert not at.exception
        assert any(
            "Ocorreu um erro ao renderizar esta tela." in erro.value
            for erro in at.error
        )


def test_app_logout_limpa_session_state_e_retorna_ao_login(itens_regras):
    with _app(itens_regras) as (at, _):
        at.session_state["visao_marina"] = "fila"
        at.session_state["dado_sensivel_sessao"] = "deve_sumir"
        at.run(timeout=10)
        assert not at.exception
        assert "usuario_logado" in at.session_state

        at.button(key="logout_btn").click().run()
        assert not at.exception
        assert "usuario_logado" not in at.session_state
        assert "visao_marina" not in at.session_state
        assert "dado_sensivel_sessao" not in at.session_state
        assert TXT["title_marina"] not in [titulo.value for titulo in at.title]


def test_app_rbac_barreiras_granulares_por_papel(itens_regras):
    # 1. Técnico (Lucas): apenas painel técnico; negado em marina e rafael
    with _app(itens_regras) as (at, _):
        at.session_state["usuario_logado"] = UsuarioAutenticado("lucas", "Lucas", "tecnico")
        at.run(timeout=10)
        assert not at.exception
        assert at.radio(key="nav_pagina_ui").options == [TXT["nav_tecnico"]]
        assert at.session_state["nav_pagina_ui"] == "tecnico"
        assert TXT["title_tecnico"] in [t.value for t in at.title]
        assert TXT["title_marina"] not in [t.value for t in at.title]
        assert TXT["title_rafael"] not in [t.value for t in at.title]

    # 2. Analista (Marina): apenas atendimento; negado em técnico e rafael
    with _app(itens_regras) as (at, _):
        at.session_state["usuario_logado"] = UsuarioAutenticado("marina", "Marina", "analista")
        at.run(timeout=10)
        assert not at.exception
        assert at.radio(key="nav_pagina_ui").options == [TXT["nav_marina"]]
        assert at.session_state["nav_pagina_ui"] == "marina"
        assert TXT["title_rafael"] not in [t.value for t in at.title]
        assert TXT["title_tecnico"] not in [t.value for t in at.title]

    # 3. Gerente (Rafael): liberado nos 3 painéis
    with _app(itens_regras) as (at, _):
        at.session_state["usuario_logado"] = UsuarioAutenticado("rafael", "Rafael", "gerente")
        at.run(timeout=10)
        assert not at.exception
        assert at.radio(key="nav_pagina_ui").options == [
            TXT["nav_marina"],
            TXT["nav_tecnico"],
            TXT["nav_rafael"],
        ]


def test_app_consulta_permissoes_granulares_sem_macros(itens_regras):
    """Comprova que app.py consulta `ver_fila_atendimento` e `ver_painel_gestao`, não macros."""
    consultadas: list[str] = []
    original = UsuarioAutenticado.tem_permissao

    def espiar(self, permissao: str) -> bool:
        consultadas.append(permissao)
        return original(self, permissao)

    with _app(itens_regras) as (at, _), patch.object(UsuarioAutenticado, "tem_permissao", espiar):
        at.run(timeout=10)
        at.radio(key="nav_pagina_ui").set_value("rafael").run()
        assert not at.exception

    assert "ver_fila_atendimento" in consultadas
    assert "ver_fila_tecnica" in consultadas
    assert "ver_painel_gestao" in consultadas
    assert "decidir_chamado" in consultadas
    assert "consultar_acervo" in consultadas
    assert "leitura" not in consultadas
    assert "geracao" not in consultadas


