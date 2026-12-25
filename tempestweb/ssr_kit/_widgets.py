"""The ``tempest_core`` primitives the kit builds its trees out of.

Container choice, measured against :mod:`tempestweb.html`:

* ``Column`` / ``Row`` are flex containers — the renderer injects
  ``display: flex`` by widget type even with no explicit style, so the kit
  leaves them to the caller.
* :class:`Stack` renders as a bare element with **no** injected style, which
  is what semantic elements (``<select>``, ``<table>``, ``<form>``) need.
  ``tests/unit/test_ssr_kit_core_contract.py`` pins that behaviour.
"""

from __future__ import annotations

from typing import Any, TypeAlias

from tempest_core import Component as Component
from tempest_core import Stack as Stack
from tempest_core import Text as Text

Widget: TypeAlias = Any
"""A ``tempest_core`` widget, deliberately not checked.

The kit's slots and hooks accept more than a ``Widget``: a table cell
renderer may return a ``str``, ``None`` or a list of widgets, and a caller may
read the attributes of the concrete widget a builder returned. Naming the
alias keeps those signatures readable without rejecting code that works.
"""

__all__: list[str] = ["Component", "Stack", "Text", "Widget"]
