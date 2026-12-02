"""Item 6: o idioma da sugestão do Acervo acompanha PT/EN sem apagar edição humana."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.auth import UsuarioAutenticado
from src.textos import I18N

APP = str(Path(__file__).resolve().parent.parent / "app.py")
IDIOMA_EN = I18N["EN"]


@contextmanager
def _app(itens):
    """Entrypoint com banco, .env e fila isolados; sem chamada externa."""
    with ExitStack() as pilha:
        pilha.enter_context(patch("src.repositorio.init_db"))
        pilha.enter_context(patch("src.repositorio.exportar_auditoria_pendente"))
        pilha.enter_context(patch("src.config.carregar_env"))
        pilha.enter_context(patch("src.ui_marina.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_rafael.fila_base", return_value=itens))
        pilha.enter_context(patch("src.ui_marina.repositorio.estado", return_value={}))
        pilha.enter_context(patch("src.ui_marina.repositorio.ids_concluidos", return_value=set()))
        pilha.enter_context(patch("src.ui_marina.repositorio.registrar_urgencia"))
        pilha.enter_context(patch("src.ui_marina.auditoria.ler", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.auditoria.ler", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.repositorio.eventos", return_value=[]))
        pilha.enter_context(patch("src.ui_rafael.repositorio.estado", return_value={}))
        at = AppTest.from_file(APP)
        at.session_state["usuario_logado"] = UsuarioAutenticado("ges", "Gestor", "gerente")
        at.session_state["auditoria_itens_revisados"] = {i.id for i in itens}
        yield at


def _abrir_acervo_na_resposta(at, chamado_id):
    at.run(timeout=10)
    at.button(key="btn_kpi_fila").click().run()
    at.button(key=f"go2_{chamado_id}").click().run()
    opcoes = at.pills(key=f"leit_ui_{chamado_id}").options
    at.pills(key=f"leit_ui_{chamado_id}").set_value(opcoes[0]).run()
    at.pills(key=f"urg_ui_{chamado_id}").set_value("alta").run()
    at.button(key=f"go3_{chamado_id}").click().run()
    at.button(key=f"usar_{chamado_id}").click().run()
    at.button(key=f"abrir_acervo_3_{chamado_id}").click().run()
    assert not at.exception


def _chave_sugestao(at, chamado_id):
    estado = at.session_state["estado_chamados"][chamado_id]
    return f"sug_ui_{chamado_id}_{estado.get('leitura') or 'base'}"


def test_sugestao_do_acervo_segue_a_troca_de_idioma(itens_regras):
    chamado_id = itens_regras[0].id
    with _app(itens_regras) as at:
        _abrir_acervo_na_resposta(at, chamado_id)
        assert at.session_state["estado_chamados"][chamado_id]["passo_cascata"] == "solucao"

        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert at.session_state["lang"] == "EN"
        assert IDIOMA_EN["title_marina"] in [titulo.value for titulo in at.title]
        assert any(IDIOMA_EN["acervo_step_solution"] in m.value for m in at.markdown)

        at.button(key="set_lang_pt").click().run()
        assert not at.exception
        assert at.session_state["lang"] == "PT"


def test_troca_de_idioma_preserva_edicao_da_analista(itens_regras):
    chamado_id = itens_regras[0].id
    with _app(itens_regras) as at:
        _abrir_acervo_na_resposta(at, chamado_id)
        chave = f"resp_ui_{chamado_id}"
        editado = "Sugestão revisada manualmente pela analista."
        at.text_area(key=chave).set_value(editado).run()

        at.button(key="set_lang_en").click().run()
        assert not at.exception
        assert at.text_area(key=chave).value == editado
