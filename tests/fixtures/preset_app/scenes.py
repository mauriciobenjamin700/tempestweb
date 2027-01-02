"""Every layout preset, composed the way an app composes it.

Both halves of ``tests/transpile/test_presets.py`` build these: the real core in
Python, and the Mode C client after ``transpile_project``. The branches matter: a
scene per preset alone would leave the optional pieces unchecked.
"""

from __future__ import annotations

from collections.abc import Callable

from tempest_core import Button, Input, Text, Widget
from tempestweb.presets import (
    FormField,
    FormSection,
    Kpi,
    NavItem,
    Section,
    TableColumn,
    admin_shell,
    auth_page,
    dashboard_page,
    data_table,
    form_page,
    list_page,
    page_header,
    roles,
    settings_page,
)
from tempestweb.presets.layout import box, heading, muted


def _noop() -> None:
    """Do nothing."""


def _take(value: str) -> None:
    """Ignore a value."""


def _turn(page: int) -> None:
    """Ignore a page."""


def _button(label: str) -> Widget:
    """Build a button."""
    return Button(label=label, on_click=_noop, key=f"b-{label}")


def blocks() -> Widget:
    """Compose the building blocks."""
    return box(
        roles.PAGE,
        [
            heading("Seção", key="h"),
            muted(key="m", text="apoio"),
            page_header(title="Só título", key="ph"),
        ],
        key="blocks",
        attrs={"data-x": "1"},
    )


def shell() -> Widget:
    """Compose a full shell around a searched, paged list."""
    return admin_shell(
        title="Painel",
        brand="ACME",
        nav=[NavItem("Visão geral", "overview"), NavItem("Usuários", "users", "3")],
        active="users",
        on_navigate=_take,
        sidebar_open=True,
        on_toggle_sidebar=_noop,
        actions=[_button("Sair")],
        footer=Text(content="ana", key="who"),
        body=list_page(
            title="Usuários",
            subtitle="12 ativos",
            actions=[_button("Novo")],
            columns=[TableColumn("Nome"), TableColumn("Saldo", align="end")],
            rows=[["Ana", "R$ 10"], ["Bo", _button("Ver")]],
            search="a",
            on_search=_take,
            filters=[_button("Filtro")],
            page=2,
            page_count=3,
            on_page=_turn,
        ),
    )


def shell_bare() -> Widget:
    """Compose the smallest shell around an empty list."""
    return admin_shell(
        title="Painel",
        nav=[],
        active="",
        on_navigate=_take,
        body=list_page(
            title="Vazio",
            columns=[],
            rows=[],
            empty_subtitle="Crie o primeiro",
            empty_action=_button("Criar"),
        ),
    )


def table() -> Widget:
    """Compose a table with a row longer than its header."""
    return data_table(columns=[TableColumn(label="A")], rows=[["1", "2"]])


def auth() -> Widget:
    """Compose a sign-in page."""
    return auth_page(
        title="Entrar",
        brand="ACME",
        subtitle="Bem-vindo",
        body=Input(value="", key="email"),
        footer=[_button("Esqueci")],
    )


def auth_bare() -> Widget:
    """Compose the smallest sign-in page."""
    return auth_page(title="Entrar", body=Text(content="x", key="x"))


def dashboard() -> Widget:
    """Compose a dashboard with every tone and span."""
    return dashboard_page(
        title="Resumo",
        subtitle="hoje",
        actions=[_button("Exportar")],
        kpis=[
            Kpi("Receita", "R$ 82k", "+12%", tone="success"),
            Kpi("Churn", "1,8%", delta="-2%", up=False, tone="danger"),
            Kpi("Fila", "3", tone="warning"),
            Kpi("Nós", "4"),
        ],
        sections=[
            Section("Gráfico", Text(content="g", key="g"), "mensal", "full"),
            Section("Lista", Text(content="l", key="l")),
        ],
    )


def dashboard_bare() -> Widget:
    """Compose an empty dashboard."""
    return dashboard_page(title="Resumo")


def form() -> Widget:
    """Compose a form with loose and grouped fields."""
    return form_page(
        title="Conta",
        subtitle="dados",
        fields=[
            FormField("Nome", Input(value="", key="n"), help="completo"),
            FormField("E-mail", Input(value="", key="e"), "ajuda", "inválido", "full"),
        ],
        sections=[
            FormSection("Avisos", [FormField("Push", Text(content="p", key="p"))]),
            FormSection("Vazia", subtitle="nada"),
        ],
        actions=[_button("Cancelar"), _button("Salvar")],
    )


def settings() -> Widget:
    """Compose a settings page."""
    return settings_page(title="Ajustes", sections=[FormSection("Geral")])


SCENES: dict[str, Callable[[], Widget]] = {
    "auth": auth,
    "auth_bare": auth_bare,
    "blocks": blocks,
    "dashboard": dashboard,
    "dashboard_bare": dashboard_bare,
    "form": form,
    "settings": settings,
    "shell": shell,
    "shell_bare": shell_bare,
    "table": table,
}
