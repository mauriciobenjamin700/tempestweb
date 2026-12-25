"""Typed page base for server-side rendering.

A :class:`Page` is a ``tempest_core`` ``Component`` with an opinionated
shape for building full-stack, typed pages:

* declare data as typed fields (it is a Pydantic model),
* implement :meth:`Page.body` to return the main content widget tree,
* optionally override :meth:`Page.shell` to wrap every page in a shared
  header / nav / footer layout — inherited through normal Python class
  inheritance (a ``BasePage(Page)`` with a ``shell()`` subclassed by
  concrete pages),
* optionally set the document-level class attributes
  :attr:`Page.stylesheets`, :attr:`Page.head` and :attr:`Page.title_suffix`
  on that base page, so whatever renders the document can emit the same
  ``<link>`` tags, head markup and ``<title>`` shape for every screen
  without each route repeating them.

A page receives already-loaded data and only decides what it looks like.

The document-level attributes are declarations:
:func:`tempestweb.html.render_document` takes ``title=`` and ``head=``, so
the route reads them off the page and passes them along.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import ClassVar

from tempestweb.ssr_kit._widgets import Component, Widget


class Page(Component):
    """Typed page base.

    Subclass it, declare fields, and implement :meth:`body`. Optionally
    override :meth:`shell` to wrap every page in a shared layout. Do not
    override :meth:`render` — it is the ``Component`` hook and already
    composes ``shell(body())`` for you.

    Attributes:
        title (str): The page title. :meth:`document_title` derives the text of
            the document ``<title>`` from it.
        stylesheets (ClassVar[Sequence[str]]): Stylesheet URLs the
            document links, in order. A class attribute, not a field: set
            it once on a base page and every subclass inherits it. Turn
            it into tags with
            :func:`~tempestweb.ssr_kit.css.stylesheet_links`.
        head (ClassVar[str]): Raw markup appended to the document head
            (favicon, meta tags). Meant to be inserted **verbatim**, so
            keep it a class constant and never build it from request data.
        title_suffix (ClassVar[str]): Appended to :attr:`title` by
            :meth:`document_title` — ``" · tempest-bucket"`` turns the
            page titled ``"Buckets"`` into ``"Buckets · tempest-bucket"``.

    Example:
        ```python
        from tempest_core import Text, Widget

        from tempestweb.ssr_kit.pages import Page


        class HomePage(Page):
            user_name: str

            def body(self) -> Widget:
                return Text(content=f"Olá, {self.user_name}", tag="h1")
        ```
    """

    title: str

    stylesheets: ClassVar[Sequence[str]] = ()
    head: ClassVar[str] = ""
    title_suffix: ClassVar[str] = ""

    def document_title(self) -> str:
        """Return the text of the document ``<title>``.

        Override it when the document title needs more than a suffix
        (a counter, a prefix that depends on a field).

        Returns:
            str: :attr:`title` followed by :attr:`title_suffix`.
        """
        return f"{self.title}{self.title_suffix}"

    def body(self) -> Widget:
        """Return the page's main content widget tree.

        Subclasses must implement this.

        Returns:
            Widget: The widget tree for the page body.

        Raises:
            NotImplementedError: When a subclass does not implement it.
        """
        raise NotImplementedError(
            f"{type(self).__name__} must implement body() -> Widget.",
        )

    def shell(self, body: Widget) -> Widget:
        """Wrap the page body in a shared layout.

        The default returns ``body`` unchanged. Override in a base page
        to add chrome (header / nav / footer) inherited by every concrete
        page — :class:`~tempestweb.ssr_kit.layout.Shell` is the
        ready-made frame.

        Args:
            body (Widget): The widget tree returned by :meth:`body`.

        Returns:
            Widget: The wrapped widget tree.
        """
        return body

    def render(self) -> Widget:
        """Compose the page into a single widget tree.

        This is the ``Component`` render hook. Subclasses override
        :meth:`body` and :meth:`shell` instead of this method.

        Returns:
            Widget: ``shell(body())`` — the fully composed page.
        """
        return self.shell(self.body())


__all__: list[str] = ["Page"]
