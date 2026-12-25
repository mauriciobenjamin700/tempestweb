"""Pages: one class per screen, composed of components.

A page is the top of the ``ui`` layer. It declares the data it needs as
typed fields, builds its content in :meth:`~Page.body`, and inherits its
chrome from a base page's :meth:`~Page.shell`. Routes stay thin: load
the data, construct the page, hand it to
:func:`tempestweb.html.render_document`.

:class:`ErrorPage` is the ready-made screen for a failed request.
"""

from __future__ import annotations

from tempestweb.ssr_kit.pages.error import ErrorPage as ErrorPage
from tempestweb.ssr_kit.pages.page import Page as Page

__all__: list[str] = ["ErrorPage", "Page"]
