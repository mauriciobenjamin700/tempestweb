"""``tempestweb.ssr_kit`` works on the base install, without FastAPI.

Each check runs in a fresh interpreter: FastAPI already imported by another test
would hide an eager import.
"""

from __future__ import annotations

import subprocess
import sys

_USE_EVERYTHING = """
import importlib, pkgutil, sys
import tempestweb.ssr_kit as kit
for info in pkgutil.walk_packages(kit.__path__, kit.__name__ + "."):
    importlib.import_module(info.name)
from pydantic import BaseModel
from tempestweb.html import render_to_html
from tempestweb.ssr_kit import app_stylesheet
from tempestweb.ssr_kit.css import stylesheet_links
from tempestweb.ssr_kit.forms import form_for
class Login(BaseModel):
    email: str
assert 'name="email"' in render_to_html(form_for(Login, action="/x"))
assert ".tui-card" in app_stylesheet().to_css()
assert stylesheet_links("/a.css")
names = ("fastapi", "starlette", "sqlalchemy", "tempest_fastapi_sdk")
print([name for name in names if name in sys.modules])
"""

_WITHOUT_FASTAPI = """
import sys
sys.modules["fastapi"] = None
from tempestweb.ssr_kit.css import StyleSheet, css_response, make_css_router
for call in (css_response, make_css_router):
    try:
        call(StyleSheet())
    except ImportError as error:
        print(error)
"""

_UPLOAD_LOADED_LATER = """
import tempestweb.ssr_kit.forms as forms
from pydantic import BaseModel
from starlette.datastructures import UploadFile
class Avatar(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    image: UploadFile
    more: list[UploadFile] | None = None
print([(spec.control, spec.multiple) for spec in forms.fields_for(Avatar)])
"""


def _run(code: str) -> str:
    completed = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout


def test_rendering_loads_no_web_framework() -> None:
    assert _run(_USE_EVERYTHING).strip() == "[]"


def test_serving_css_without_the_extra_names_what_to_install() -> None:
    lines = _run(_WITHOUT_FASTAPI).splitlines()
    assert len(lines) == 2
    assert all('pip install "tempestweb[server]"' in line for line in lines)


def test_upload_file_is_recognised_without_importing_it() -> None:
    """The class is found among loaded modules, whatever the import order."""
    assert _run(_UPLOAD_LOADED_LATER).strip() == "[('file', False), ('file', True)]"
