"""Components: the reusable pieces pages are built from.

Each one is a typed ``tempest_core`` ``Component`` that renders plain,
accessible HTML through class names rather than inline styles — so the
whole look lives in one :class:`~tempestweb.ssr_kit.css.StyleSheet`
and a service can retarget it by passing its own
:class:`ComponentClasses`.

:func:`component_stylesheet` builds the matching rules from design
tokens, so the bundled look works out of the box in light and dark.

Example:
    ```python
    from tempestweb.ssr_kit.components import (
        Alert,
        Card,
        DataTable,
        EmptyState,
        NavBar,
        NavItem,
        Pagination,
        component_stylesheet,
    )

    nav = NavBar(items=[NavItem(label="Início", href="/")], active_href="/")
    card = Card(title="Resumo", children=[Alert(message="Tudo certo.")])
    table = DataTable(rows=[{"nome": "Ana"}])
    pages = Pagination(page=1, pages=3, url="/users")
    empty = EmptyState(title="Nada por aqui")
    sheet = component_stylesheet()
    ```
"""

from __future__ import annotations

from tempestweb.ssr_kit.components.alert import Alert as Alert
from tempestweb.ssr_kit.components.alert import AlertVariant as AlertVariant
from tempestweb.ssr_kit.components.card import Card as Card
from tempestweb.ssr_kit.components.classes import (
    DEFAULT_CLASSES as DEFAULT_CLASSES,
)
from tempestweb.ssr_kit.components.classes import (
    ComponentClasses as ComponentClasses,
)
from tempestweb.ssr_kit.components.empty import EmptyState as EmptyState
from tempestweb.ssr_kit.components.flash import FlashMessage as FlashMessage
from tempestweb.ssr_kit.components.flash import FlashMessages as FlashMessages
from tempestweb.ssr_kit.components.nav import NavBar as NavBar
from tempestweb.ssr_kit.components.nav import NavItem as NavItem
from tempestweb.ssr_kit.components.pagination import Pagination as Pagination
from tempestweb.ssr_kit.components.pagination import (
    PaginationEnvelopeLike as PaginationEnvelopeLike,
)
from tempestweb.ssr_kit.components.pagination import (
    pagination_for as pagination_for,
)
from tempestweb.ssr_kit.components.styles import (
    component_stylesheet as component_stylesheet,
)
from tempestweb.ssr_kit.components.table import CellAlign as CellAlign
from tempestweb.ssr_kit.components.table import CellRenderer as CellRenderer
from tempestweb.ssr_kit.components.table import DataTable as DataTable
from tempestweb.ssr_kit.components.table import TableColumn as TableColumn

__all__: list[str] = [
    "DEFAULT_CLASSES",
    "Alert",
    "AlertVariant",
    "Card",
    "CellAlign",
    "CellRenderer",
    "ComponentClasses",
    "DataTable",
    "EmptyState",
    "FlashMessage",
    "FlashMessages",
    "NavBar",
    "NavItem",
    "Pagination",
    "PaginationEnvelopeLike",
    "TableColumn",
    "component_stylesheet",
    "pagination_for",
]
