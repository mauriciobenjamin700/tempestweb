"""End to end: a small server-rendered app built from ``tempestweb.ssr_kit``."""

from __future__ import annotations

import re

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel, EmailStr, Field, ValidationError

from tempest_core import Widget
from tempestweb.html import render_document
from tempestweb.ssr_kit import app_stylesheet
from tempestweb.ssr_kit.components import Card, NavBar, NavItem
from tempestweb.ssr_kit.css import make_css_router, stylesheet_links
from tempestweb.ssr_kit.forms import form_for
from tempestweb.ssr_kit.layout import Shell
from tempestweb.ssr_kit.pages import Page

CSS_PATH = "/static/app.css"


class SignupSchema(BaseModel):
    """The signup payload, shared by the form and the route."""

    email: EmailStr
    password: str = Field(min_length=8)


class BasePage(Page):
    """Chrome shared by every page of the test app."""

    title_suffix = " · app"
    stylesheets = (CSS_PATH,)

    def shell(self, body: Widget) -> Widget:
        return Shell(
            children=[body],
            header=NavBar(items=[NavItem(label="Início", href="/")], active_href="/"),
        )


class SignupPage(BasePage):
    """The signup screen, rendering a generated form."""

    values: dict[str, str] = Field(default_factory=dict)
    errors: dict[str, list[str]] = Field(default_factory=dict)

    def body(self) -> Widget:
        return Card(
            title="Cadastro",
            children=[
                form_for(
                    SignupSchema,
                    action="/signup",
                    values=self.values,
                    errors=self.errors,
                ),
            ],
        )


def _respond(page: Page, status_code: int = 200) -> HTMLResponse:
    return HTMLResponse(
        render_document(
            page,
            title=page.document_title(),
            head=stylesheet_links(*page.stylesheets) + page.head,
        ),
        status_code=status_code,
    )


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(make_css_router(app_stylesheet(), path=CSS_PATH))

    @app.get("/signup")
    async def signup_form() -> HTMLResponse:
        return _respond(SignupPage(title="Cadastro"))

    @app.post("/signup")
    async def signup(values: dict[str, str]) -> HTMLResponse:
        errors: dict[str, list[str]] = {}
        try:
            SignupSchema.model_validate(values)
        except ValidationError as exc:
            for error in exc.errors():
                errors.setdefault(str(error["loc"][0]), []).append(error["msg"])
        page = SignupPage(title="Cadastro", values=values, errors=errors)
        return _respond(page, status_code=422 if errors else 200)

    return TestClient(app)


def test_get_renders_a_full_document_linking_the_stylesheet() -> None:
    body = _client().get("/signup").text
    assert body.startswith("<!doctype html>")
    assert f'<link rel="stylesheet" href="{CSS_PATH}">' in body
    assert "<title>Cadastro · app</title>" in body
    assert '<form method="post" action="/signup"' in body
    assert 'name="email"' in body and 'name="password"' in body


def test_invalid_submission_re_renders_with_errors_and_input_kept() -> None:
    response = _client().post("/signup", json={"email": "nope", "password": "123"})
    assert response.status_code == 422
    assert 'aria-invalid="true"' in response.text
    assert 'value="nope"' in response.text
    assert "at least 8 characters" in response.text


def test_stylesheet_defines_every_class_the_page_uses() -> None:
    page = _client().get("/signup").text
    defined = app_stylesheet().class_names()
    used = {
        name
        for attribute in re.findall(r'class="([^"]+)"', page)
        for name in attribute.split()
    }
    assert used
    assert used <= defined, f"unstyled classes: {sorted(used - defined)}"
