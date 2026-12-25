"""tempestweb.ssr_kit — pages, components, forms and CSS for server-rendered HTML.

:mod:`tempestweb.html` renders a widget tree to a static HTML string. This
package holds the pieces that tree is built from when the page has no client
runtime: everything here emits **class names**, not inline styles and not
event handlers, and one typed stylesheet carries the whole look.

| Sub-package | Holds |
| --- | --- |
| :mod:`~tempestweb.ssr_kit.pages` | one class per screen |
| :mod:`~tempestweb.ssr_kit.components` | reusable pieces |
| :mod:`~tempestweb.ssr_kit.layout` | structural containers |
| :mod:`~tempestweb.ssr_kit.forms` | forms from Pydantic schemas |
| :mod:`~tempestweb.ssr_kit.css` | typed stylesheets and tokens |
| :mod:`~tempestweb.ssr_kit.attributes` | typed ``hx-*``, ``aria-*``, ``data-*`` |

For interactive apps (Modes A, B and C) use :mod:`tempestweb.components` and
:mod:`tempestweb.presets` instead: their ``Card``, ``DataTable`` and
``NavItem`` are different classes, with handlers and inline styles.

Nothing here imports FastAPI. The two functions that answer HTTP
(:func:`~tempestweb.ssr_kit.css.make_css_router` and
:func:`~tempestweb.ssr_kit.css.css_response`) load it when called and need the
``server`` extra.

Example:
    ```python
    from tempest_core import Text, Widget

    from tempestweb.html import render_document
    from tempestweb.ssr_kit import app_stylesheet
    from tempestweb.ssr_kit.components import Card, NavBar, NavItem
    from tempestweb.ssr_kit.layout import Shell
    from tempestweb.ssr_kit.pages import Page


    class HomePage(Page):
        total: int

        def shell(self, body: Widget) -> Widget:
            return Shell(
                children=[body],
                header=NavBar(items=[NavItem(label="Início", href="/")]),
            )

        def body(self) -> Widget:
            return Card(
                title="Vendas",
                children=[Text(content=f"{self.total} pedidos hoje")],
            )


    page = HomePage(title="Início", total=12)
    html: str = render_document(
        page,
        title=page.document_title(),
        head=f"<style>{app_stylesheet().to_css()}</style>",
    )
    ```
"""

from __future__ import annotations

from tempestweb.ssr_kit.stylesheet import app_stylesheet as app_stylesheet

__all__: list[str] = ["app_stylesheet"]
