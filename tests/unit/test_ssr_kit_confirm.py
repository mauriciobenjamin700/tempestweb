"""Confirmation of destructive actions without inline script."""

from __future__ import annotations

import pytest
from pydantic import BaseModel

from tempest_core import Button
from tempestweb.html import render_to_html
from tempestweb.ssr_kit.attributes import CONFIRM_ATTRIBUTE, confirm, htmx
from tempestweb.ssr_kit.forms import form_for


class DeleteSchema(BaseModel):
    """An empty form: the action is the whole point."""


def test_confirm_helper_returns_the_data_attribute() -> None:
    assert confirm("Remover foto.jpg?") == {"data-confirm": "Remover foto.jpg?"}
    assert CONFIRM_ATTRIBUTE == "data-confirm"


def test_confirm_helper_refuses_a_blank_message() -> None:
    with pytest.raises(ValueError, match="non-blank"):
        confirm("   ")


def test_form_for_emits_data_confirm_on_the_form() -> None:
    html = render_to_html(
        form_for(DeleteSchema, action="/buckets/a/delete", confirm="Remover a?"),
    )
    assert '<form method="post" action="/buckets/a/delete"' in html
    assert 'data-confirm="Remover a?"' in html


def test_form_for_without_confirm_emits_nothing() -> None:
    assert "data-confirm" not in render_to_html(form_for(DeleteSchema, action="/x"))


def test_explicit_attrs_win_over_confirm() -> None:
    html = render_to_html(
        form_for(
            DeleteSchema,
            action="/x",
            confirm="Pergunta A",
            attrs={"data-confirm": "Pergunta B"},
        ),
    )
    assert 'data-confirm="Pergunta B"' in html
    assert "Pergunta A" not in html


def test_form_for_refuses_a_blank_confirm() -> None:
    with pytest.raises(ValueError, match="non-blank"):
        form_for(DeleteSchema, action="/x", confirm="")


def test_message_is_escaped_as_attribute_data() -> None:
    hostile = 'x"); alert(1); ("<b>'
    html = render_to_html(
        form_for(DeleteSchema, action="/x", confirm=f"Remover {hostile}?"),
    )
    assert 'data-confirm="Remover x&quot;); alert(1); (&quot;&lt;b&gt;?"' in html


def test_button_carries_the_attribute_through_attrs() -> None:
    html = render_to_html(Button(label="Remover", attrs=confirm("Remover tudo?")))
    assert 'data-confirm="Remover tudo?"' in html


def test_hx_confirm_stays_the_htmx_attribute() -> None:
    assert htmx(post="/x", confirm="Certeza?") == {
        "hx-post": "/x",
        "hx-confirm": "Certeza?",
    }
