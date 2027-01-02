"""The presets compile into Mode C and build the tree the core builds.

``tempestweb.presets`` is compiled from its own Python source with the app, so
the port cannot drift from the source, only the compiler can get it wrong. Every
scene in ``tests/fixtures/preset_app`` is built twice, by the real core and by
the emitted JS under node, in light and dark, and the two trees are compared.
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
from collections.abc import Callable
from inspect import isfunction
from pathlib import Path
from typing import Any

import pytest

from tempest_core import Theme, ThemeMode, Widget, build, use_theme
from tempestweb import presets
from tempestweb.runtime.wasm import serialize_node
from tempestweb.transpile import transpile_project

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "tests" / "fixtures" / "preset_app"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="node is required to run the emitted JS"
)

_RUNNER = """
import { setCurrentTheme, Theme } from "./theme.js";
import { SCENES } from "./app.gen.js";
const out = {};
for (const mode of ["light", "dark"]) {
  setCurrentTheme(new Theme({ mode }));
  for (const [name, scene] of Object.entries(SCENES)) out[`${name}:${mode}`] = scene();
}
console.log(JSON.stringify(out));
"""


def _scenes() -> dict[str, Callable[[], Widget]]:
    """Import the scenes module.

    Returns:
        Scene name to builder.
    """
    spec = importlib.util.spec_from_file_location("scenes", APP / "scenes.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    scenes: dict[str, Callable[[], Widget]] = module.SCENES
    return scenes


def _differences(actual: object, expected: object, path: str = "") -> list[str]:
    """List where two trees differ, one line per leaf.

    Args:
        actual: What the emitted JS built.
        expected: What the core built.
        path: Where in the tree the values sit.

    Returns:
        The differences; empty when the trees are equal.
    """
    if isinstance(actual, dict) and isinstance(expected, dict):
        found: list[str] = []
        for key in sorted({*actual, *expected} - {"__handlers", "__ownProps"}):
            left, right = actual.get(key, "<absent>"), expected.get(key, "<absent>")
            found += _differences(left, right, f"{path}.{key}")
        return found
    if isinstance(actual, list) and isinstance(expected, list):
        if len(actual) != len(expected):
            return [f"{path}: {len(actual)} items, expected {len(expected)}"]
        return [
            line
            for index, pair in enumerate(zip(actual, expected, strict=True))
            for line in _differences(*pair, f"{path}[{index}]")
        ]
    return [] if actual == expected else [f"{path}: {actual!r}, expected {expected!r}"]


@pytest.fixture(scope="module")
def emitted(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Compile the scenes and build them under node.

    Returns:
        ``scene:mode`` to the tree the emitted JS built.
    """
    client = tmp_path_factory.mktemp("modo-c") / "client"
    shutil.copytree(ROOT / "client", client)
    target = client / "transpile"
    for name, source in transpile_project(APP / "scenes.py", APP).items():
        (target / name).write_text(source, encoding="utf-8")
    (target / "run.mjs").write_text(_RUNNER, encoding="utf-8")
    (client / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    result = subprocess.run(
        ["node", str(target / "run.mjs")], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    trees: dict[str, Any] = json.loads(result.stdout)
    return trees


@pytest.mark.parametrize("mode", [ThemeMode.LIGHT, ThemeMode.DARK])
@pytest.mark.parametrize("name", sorted(_scenes()))
def test_the_emitted_tree_is_the_core_tree(
    name: str, mode: ThemeMode, emitted: dict[str, Any]
) -> None:
    with use_theme(Theme(mode=mode)):
        expected = serialize_node(build(_scenes()[name]()))
    actual = emitted[f"{name}:{mode.value}"]
    assert _differences(actual, json.loads(json.dumps(expected))) == []


def test_the_scenes_cover_every_preset() -> None:
    source = (APP / "scenes.py").read_text(encoding="utf-8")
    nested = {"kpi_grid", "section_grid", "form_section"}
    builders = {n for n in presets.__all__ if isfunction(getattr(presets, n))}
    assert {n for n in builders - nested if f"{n}(" not in source} == set()
