"""Unit tests for the Mode C codegen mappings (Python construct → JS)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tempestweb.transpile import TranspileError, transpile_project, transpile_source

BARE = ""  # empty banner keeps assertions focused on the body


def gen(source: str) -> str:
    """Transpile `source` with an empty banner, returning the JS body."""
    return transpile_source(source, banner=BARE).strip()


def test_dataclass_becomes_state_subclass() -> None:
    """A defaulted dataclass field becomes a constructor assignment."""
    js = gen("@dataclass\nclass S:\n    value: int = 0\n")
    assert "export class S extends State {" in js
    assert "constructor(opts = {}) {" in js
    assert "super(opts);" in js
    # The field takes an override from opts, falling back to its default.
    assert "this.value = opts.value !== undefined ? opts.value : 0;" in js
    assert 'import { State } from "./runtime.js";' in js


def test_dataclass_constructs_with_field_overrides() -> None:
    """`Foo(x=5)` -> `new Foo({ x: 5 })`, and the ctor honors the override."""
    js = gen(
        "@dataclass\nclass Foo:\n    x: int = 0\n\n"
        "def make_state() -> Foo:\n    return Foo(x=5)\n"
    )
    assert "return new Foo({ x: 5 });" in js
    assert "this.x = opts.x !== undefined ? opts.x : 0;" in js


def test_make_state_and_new_class() -> None:
    """`make_state` renames to `makeState`; a class call gets `new`."""
    js = gen("class S:\n    x: int = 1\n\ndef make_state() -> S:\n    return S()\n")
    assert "export function makeState() {" in js
    assert "return new S();" in js


def test_set_state_lambda_setattr_to_assignment() -> None:
    """`set_state(lambda s: setattr(s, 'v', s.v + 1))` → block arrow assignment."""
    js = gen(
        "def view(app):\n"
        "    def inc() -> None:\n"
        '        app.set_state(lambda s: setattr(s, "value", s.value + 1))\n'
    )
    assert "const inc = () => {" in js
    assert "app.setState((s) => {" in js
    assert "s.value = (s.value + 1);" in js


def test_fstring_becomes_template_literal() -> None:
    """An f-string becomes a JS template literal."""
    js = gen('def view(app):\n    return Text(content=f"Count: {app.state.value}")\n')
    assert "Text({ content: `Count: ${app.state.value}` })" in js


def test_kwargs_become_object_arg_and_on_click_renames() -> None:
    """Keyword-only widget calls become an object arg; `on_click` → `onClick`."""
    js = gen('def view(app):\n    return Button(label="+", on_click=inc, key="inc")\n')
    assert 'Button({ label: "+", onClick: inc, key: "inc" })' in js


def test_unsupported_import_raises_with_location() -> None:
    """An import outside tempest_core is a compile error with file:line."""
    with pytest.raises(TranspileError) as exc:
        transpile_source("import os\n", filename="app.py")
    assert "app.py:1:" in str(exc.value)


def test_a_python_only_package_is_refused_naming_the_modules_it_serves() -> None:
    """The package refusal lists the allowed modules; it does **not** name a mode.

    Naming the mode is what the *capability* refusal does
    (``test_a_capability_the_facade_lacks_says_which_mode_has_it``), and the
    tabular guide quoted this message as if it did the same. The docs now quote it
    verbatim, so this pins the wording on the compiler's side.
    """
    with pytest.raises(TranspileError) as exc:
        transpile_source(
            "from tempestweb.tabular import CompactPredictor\n", filename="app.py"
        )
    message = str(exc.value)
    assert "app.py:1: import from 'tempestweb.tabular' is not supported" in message
    assert "only tempest_core, `tempestweb.components`, `tempestweb.presets`" in message
    assert "Mode A" not in message and "Mode B" not in message


def test_arithmetic_operators() -> None:
    """`*`, `/`, `%` transpile (parenthesized) alongside `+`/`-`."""
    js = gen("def f(a, b):\n    return a * b % 2\n")
    assert "((a * b) % 2)" in js


def test_comparison_and_boolean_and_unary() -> None:
    """Comparisons, boolean and unary operators map to JS forms."""
    js = gen("def f(a, b):\n    return a >= b and not a\n")
    assert "(a >= b && !truthy$(a))" in js


def test_ternary_conditional_expression() -> None:
    """`a if c else b` becomes a JS conditional expression."""
    js = gen('def f(x):\n    return "hi" if x else "bye"\n')
    assert '(truthy$(x) ? "hi" : "bye")' in js


def test_list_comprehension_becomes_map() -> None:
    """A list comprehension becomes a chained `.filter().map()`."""
    js = gen("def f(xs):\n    return [Text(content=x) for x in xs if x]\n")
    assert "[...xs].filter((x) => x).map((x) => Text({ content: x }))" in js


def test_membership_uses_includes() -> None:
    """`x in xs` becomes `xs.includes(x)`."""
    js = gen("def f(x, xs):\n    return x in xs\n")
    assert "contains$(xs, x)" in js


def test_if_elif_else_statement() -> None:
    """`if`/`elif`/`else` chains map to JS `if`/`else if`/`else`."""
    js = gen(
        "def f(x):\n"
        "    if x > 0:\n        y = 1\n"
        "    elif x < 0:\n        y = 2\n"
        "    else:\n        y = 3\n"
    )
    assert "if (x > 0) {" in js
    assert "} else if (x < 0) {" in js
    assert "} else {" in js


def test_for_loop_and_augmented_assignment() -> None:
    """`for x in it:` becomes `for (const x of it)`, `+=` stays `+=`."""
    js = gen(
        "def f(items):\n    total = 0\n    for item in items:\n        total += item\n"
    )
    assert "for (const item of items) {" in js
    assert "total += item;" in js
    # `total` is augmented, so it hoists to a `let` — a `const` would throw on
    # the first `+=` (assignment to a constant).
    assert "let total;" in js
    assert "total = 0;" in js
    assert "const total" not in js


def test_subscript_index() -> None:
    """`xs[i]` transpiles to `xs[i]`."""
    js = gen("def f(xs, i):\n    return xs[i]\n")
    assert "return xs[i];" in js


def test_dataclass_method_becomes_js_method() -> None:
    """A dataclass method becomes a JS class method (self -> this, dropped param)."""
    js = gen(
        "@dataclass\n"
        "class Counter:\n"
        "    value: int = 0\n"
        "    def increment(self) -> None:\n"
        "        self.value += 1\n"
    )
    assert "increment() {" in js
    assert "this.value += 1;" in js
    assert "(self)" not in js  # the receiver is dropped


def test_expression_lambda_calls_state_method() -> None:
    """A non-setattr lambda body becomes a concise expression arrow."""
    js = gen(
        "def view(app):\n"
        "    def inc() -> None:\n"
        "        app.set_state(lambda s: s.increment())\n"
    )
    assert "app.setState((s) => s.increment());" in js


def test_async_def_and_await() -> None:
    """`async def` → `async` arrow; `await` → `await`."""
    js = gen(
        "def view(app):\n    async def go() -> None:\n        x = await fetch_it()\n"
    )
    assert "const go = async () => {" in js
    assert "const x = await fetch_it();" in js


def test_native_import_maps_to_facade() -> None:
    """`from tempestweb import native` imports the Mode C native facade."""
    js = gen(
        "from tempestweb import native\n\n"
        "def view(app):\n"
        "    async def go() -> None:\n"
        '        await native.storage.put("k", "v")\n'
    )
    assert 'import { native } from "./native.js";' in js
    assert 'await native.storage.put("k", "v");' in js


def test_mixed_positional_and_keyword_call() -> None:
    """Positional + keyword args → positional args then a trailing options object."""
    js = gen(
        "from tempestweb import native\n\n"
        "def view(app):\n"
        "    async def go() -> None:\n"
        '        await native.http.request("GET", "/x", json=None, headers={})\n'
    )
    assert 'native.http.request("GET", "/x", { json: null, headers: {} })' in js


def test_dict_literal_becomes_object() -> None:
    """A dict literal with string keys becomes a JS object."""
    js = gen('def view(app):\n    return f({"a": 1, "b": app.state.x})\n')
    assert 'f({ "a": 1, "b": app.state.x })' in js


def test_validators_import_maps_to_validators_module() -> None:
    """`from tempest_core.validators import ...` routes to ./validators.js."""
    js = gen(
        "from tempest_core.validators import validate_email\n\n"
        "def view(app):\n"
        "    return validate_email(app.state.x)\n"
    )
    assert 'import { validate_email } from "./validators.js";' in js
    assert "return validate_email(app.state.x);" in js


def test_validator_fixture_matches_core() -> None:
    """The validator-parity fixture byte-matches a fresh core render."""
    from tests.conformance import _transpile_validators as gen_v

    on_disk = gen_v.VALIDATORS_FIXTURE.read_text(encoding="utf-8")
    assert on_disk == gen_v.render_fixture_text()


def test_navigation_imports_map_to_nav_module() -> None:
    """`Route`/`NavStack` route to ./nav.js; nav calls transpile."""
    js = gen(
        "from tempest_core import App, Route, Widget\n\n"
        "def view(app):\n"
        '    app.push(Route(name="/about"))\n'
        "    return app.nav.top.name\n"
    )
    assert 'import { Route } from "./nav.js";' in js
    assert 'app.push(new Route({ name: "/about" }));' in js
    assert "return app.nav.top.name;" in js


def test_builtins_map_to_js_idioms() -> None:
    """`len`/`str`/`abs` map to JS idioms."""
    assert "pyLen$(x)" in gen("def f(x):\n    return len(x)\n")
    assert "String(x)" in gen("def f(x):\n    return str(x)\n")
    assert "Math.abs(x)" in gen("def f(x):\n    return abs(x)\n")


def test_i18n_imports_and_module_const() -> None:
    """`t`/`Locale` route to ./i18n.js; a module-level table becomes a const."""
    js = gen(
        "from tempest_core import Locale, t\n\n"
        'MESSAGES = {"pt": {"hi": "Olá"}}\n\n'
        "def view(app):\n"
        '    loc = Locale(language="pt")\n'
        '    return t("hi", locale=loc, translations=MESSAGES)\n'
    )
    assert 'import { Locale, t } from "./i18n.js";' in js
    assert 'const MESSAGES = { "pt": { "hi":' in js
    assert 'const loc = new Locale({ language: "pt" });' in js
    assert 't("hi", { locale: loc, translations: MESSAGES })' in js


def test_i18n_fixture_matches_core() -> None:
    """The i18n parity fixture byte-matches a fresh core render."""
    from tests.conformance import _transpile_i18n as gen_i

    on_disk = gen_i.I18N_FIXTURE.read_text(encoding="utf-8")
    assert on_disk == gen_i.render_fixture_text()


def test_theme_imports_map_to_theme_module() -> None:
    """`Theme`/`ThemeMode`/`MediaQueryData` route to ./theme.js; class calls new."""
    js = gen(
        "from tempest_core import Theme, ThemeMode\n\n"
        "def view(app):\n"
        "    t = Theme(mode=ThemeMode.DARK)\n"
        "    return app.theme.is_dark("
        "platform_dark_mode=app.media.platform_dark_mode)\n"
    )
    assert 'from "./theme.js"' in js
    assert "new Theme({ mode: ThemeMode.DARK })" in js
    assert "app.theme.is_dark({ platform_dark_mode:" in js


def test_motion_imports_map_to_motion_module() -> None:
    """`Transition`/`Curve` route to ./motion.js (no `new` — a Style value)."""
    js = gen(
        "from tempest_core.style import Curve, Transition\n\n"
        "def view(app):\n"
        "    return Transition(duration_ms=300, curve=Curve.EASE)\n"
    )
    assert 'from "./motion.js"' in js
    assert "Transition({ duration_ms: 300, curve: Curve.EASE })" in js


def test_animation_imports_map_to_animation_module() -> None:
    """`AnimationController`/`Tween` route to ./animation.js; class calls new."""
    js = gen(
        "from tempest_core import AnimationController, Tween\n"
        "from tempest_core.style import Curve\n\n"
        "def view(app):\n"
        "    c = AnimationController(0.4, curve=Curve.EASE_OUT)\n"
        "    return Tween(begin=0.0, end=1.0).at(c.value)\n"
    )
    assert 'from "./animation.js"' in js
    assert "new AnimationController(0.4, { curve: Curve.EASE_OUT })" in js
    assert "new Tween({ begin: 0.0, end: 1.0 }).at(c.value)" in js


def test_route_fixture_matches_core() -> None:
    """The routes_from_path parity fixture byte-matches a fresh core render."""
    from tests.conformance import _transpile_routes as gen_r

    on_disk = gen_r.ROUTES_FIXTURE.read_text(encoding="utf-8")
    assert on_disk == gen_r.render_fixture_text()


def test_native_import_rejects_non_native_symbol() -> None:
    """`from tempestweb import` only allows `native`."""
    with pytest.raises(TranspileError, match="only `native`"):
        transpile_source("from tempestweb import server\n", filename="app.py")


def test_set_literal() -> None:
    """A set literal becomes `new Set([...])`."""
    assert "new Set([" in gen("def f():\n    return {1, 2, 3}\n")


def test_tuple_literal_becomes_array() -> None:
    """A tuple literal becomes a JS array (no tuple type in JS)."""
    js = gen("def f():\n    return (1, 2)\n")
    assert "return [" in js and "1," in js and "2," in js


def test_dict_comprehension() -> None:
    """A dict comprehension becomes `Object.fromEntries(...map(...))`."""
    js = gen("def f(it):\n    return {k: k * 2 for k in it if k}\n")
    assert "Object.fromEntries(" in js
    assert ".filter((k) => k)" in js
    assert ".map((k) => [k, (k * 2)])" in js


def test_fstring_fixed_point_spec() -> None:
    """`f'{x:.2f}'` maps to `(x).toFixed(2)`."""
    js = gen("def f(x):\n    return f'{x:.2f}'\n")
    assert "${(x).toFixed(2)}" in js


def test_fstring_conversions() -> None:
    """`!s`/`!r` map to `String(...)`/`JSON.stringify(...)`."""
    assert "${String(x)}" in gen("def f(x):\n    return f'{x!s}'\n")
    assert "${JSON.stringify(x)}" in gen("def f(x):\n    return f'{x!r}'\n")


def test_fstring_grouped_and_percent_specs() -> None:
    """Thousands `,`, grouped `,.Nf` and percent `.N%` specs map to JS."""
    assert 'toLocaleString("en-US")' in gen("def f(x):\n    return f'{x:,}'\n")
    grouped = gen("def f(x):\n    return f'{x:,.2f}'\n")
    assert "minimumFractionDigits: 2" in grouped
    assert '((x) * 100).toFixed(1) + "%"' in gen("def f(x):\n    return f'{x:.1%}'\n")


def test_while_loop_with_counter() -> None:
    """`while` transpiles; a re-bound / augmented counter hoists to `let`."""
    js = gen("def f(n):\n    i = 0\n    while i < n:\n        i += 1\n    return i\n")
    assert "let i;" in js
    assert "i = 0;" in js  # plain (hoisted), not `const i = 0`
    assert "while (i < n) {" in js
    assert "i += 1;" in js


def test_break_and_continue() -> None:
    """`break` / `continue` map straight through."""
    js = gen(
        "def f(xs):\n    for x in xs:\n        if x:\n            continue\n"
        "        break\n"
    )
    assert "continue;" in js
    assert "break;" in js


def test_try_except_finally() -> None:
    """`try`/`except`/`finally` maps to JS try/catch/finally.

    A typed `except` matches by class name and re-raises otherwise (Python's
    selectivity, preserved for A/B/C parity); its bound name aliases the error.
    """
    js = gen(
        "def f():\n    try:\n        go()\n    except ValueError as e:\n"
        "        log(e)\n    finally:\n        done()\n"
    )
    assert "try {" in js
    assert "} catch (_err) {" in js
    assert 'if (_err.name === "ValueError") {' in js
    assert "const e = _err;" in js
    assert "throw _err;" in js
    assert "} finally {" in js


def test_single_broad_except_catches_all() -> None:
    """A lone `except Exception` catches everything (no type check)."""
    js = gen(
        "def f():\n    try:\n        go()\n    except Exception as e:\n        h(e)\n"
    )
    assert "} catch (e) {" in js
    assert "_err" not in js


def test_try_bare_except_binds_placeholder() -> None:
    """A bare `except:` binds a `_err` placeholder (JS needs a binding)."""
    js = gen("def f():\n    try:\n        go()\n    except Exception:\n        pass\n")
    assert "} catch (_err) {" in js


def test_string_and_list_method_renames() -> None:
    """Common string/list methods map to their JS equivalents."""
    assert "s.toUpperCase()" in gen("def f(s):\n    return s.upper()\n")
    assert "s.toLowerCase()" in gen("def f(s):\n    return s.lower()\n")
    assert "s.trim()" in gen("def f(s):\n    return s.strip()\n")
    assert 's.startsWith("x")' in gen("def f(s):\n    return s.startswith('x')\n")
    assert "xs.push(1)" in gen("def f(xs):\n    xs.append(1)\n")


def test_dict_view_methods() -> None:
    """`.items()`/`.keys()`/`.values()` become `Object.entries/keys/values`."""
    entries = gen("def f(d):\n    return [k for k, v in d.items()]\n")
    assert "Object.entries(d)" in entries
    assert "Object.keys(d)" in gen("def f(d):\n    return d.keys()\n")
    assert "Object.values(d)" in gen("def f(d):\n    return d.values()\n")


def test_join_swaps_receiver_and_argument() -> None:
    """`sep.join(it)` becomes `it.join(sep)`."""
    assert 'xs.join(", ")' in gen("def f(xs):\n    return ', '.join(xs)\n")


def test_runtime_methods_pass_through_unmapped() -> None:
    """Runtime/facade methods are emitted unchanged (no false mapping)."""
    # `app.replace` is the nav method, NOT string.replace.
    assert "app.replace(" in gen("def view(app):\n    app.replace(r)\n")
    # `native.storage.get` is the storage capability, NOT dict.get — and the
    # facade is recognized by what the module imported, not by the bare name.
    js = gen(
        "from tempestweb import native\n\n"
        "def f():\n    return native.storage.get('k')\n"
    )
    assert "native.storage.get(" in js


def test_tuple_unpacking_assignment() -> None:
    """`a, b = pair` becomes array destructuring."""
    assert "const [a, b] = p;" in gen("def f(p):\n    a, b = p\n    return a\n")


def test_for_tuple_target() -> None:
    """`for k, v in items:` destructures each element."""
    js = gen("def f(items):\n    for k, v in items:\n        use(k, v)\n")
    assert "for (const [k, v] of items) {" in js


def test_enumerate_and_zip() -> None:
    """`enumerate`/`zip` pair elements for tuple-target iteration."""
    en = gen("def f(xs):\n    return [i for i, x in enumerate(xs)]\n")
    assert "map((_v, _i) => [_i, _v])" in en
    assert "map(([i, x]) =>" in en
    zp = gen("def f(a, b):\n    return [x for x, y in zip(a, b)]\n")
    assert "map((_v, _i) => [_v, b[_i]])" in zp


def test_power_and_floor_division() -> None:
    """`**` maps to JS `**`; `//` to `Math.floor(a / b)`."""
    assert "(n ** 2)" in gen("def f(n):\n    return n ** 2\n")
    assert "Math.floor(n / 2)" in gen("def f(n):\n    return n // 2\n")


def test_slices() -> None:
    """`x[a:b]`/`x[a:]` map to `.slice(...)`; a step is rejected."""
    assert "x.slice(1, 3)" in gen("def f(x):\n    return x[1:3]\n")
    assert "x.slice(2)" in gen("def f(x):\n    return x[2:]\n")
    assert "x.slice(0, 3)" in gen("def f(x):\n    return x[:3]\n")


def test_assert_throws_assertion_error() -> None:
    """`assert cond, msg` throws an AssertionError when the condition is false."""
    js = gen("def f(x):\n    assert x > 0, 'must be positive'\n")
    assert "if (!(x > 0)) {" in js
    assert '{ name: "AssertionError" }' in js


def test_raise_throws_named_error() -> None:
    """`raise Exc(msg)` throws an Error with .message and .name = the class."""
    js = gen("def f(x):\n    raise ValueError('bad')\n")
    assert 'throw Object.assign(new Error("bad"), { name: "ValueError" });' in js


def test_raise_class_without_args() -> None:
    """`raise Exc` (no call) throws a named Error with an empty message."""
    js = gen("def f():\n    raise StopError\n")
    assert 'throw Object.assign(new Error(""), { name: "StopError" });' in js


def test_bare_raise_reraises_caught_error() -> None:
    """A bare `raise` inside `except` re-throws the caught error."""
    js = gen(
        "def f():\n    try:\n        go()\n    except Exception:\n        cleanup()\n"
        "        raise\n"
    )
    # The lone catch-all binds `_err`; bare raise re-throws it.
    assert "throw _err;" in js


def test_raise_then_except_matches_by_name() -> None:
    """A raised exception's name is what a later `except` dispatches on."""
    js = gen(
        "def f():\n    try:\n        raise KeyError('k')\n"
        "    except KeyError:\n        h()\n    except Exception:\n        other()\n"
    )
    assert '{ name: "KeyError" }' in js
    assert 'if (_err.name === "KeyError") {' in js


def test_multiple_except_dispatches_by_name() -> None:
    """Several `except` clauses dispatch by exception class name, else re-raise."""
    js = gen(
        "def f():\n    try:\n        go()\n"
        "    except ValueError as e:\n        h1(e)\n"
        "    except (KeyError, IndexError):\n        h2()\n"
    )
    assert 'if (_err.name === "ValueError") {' in js
    assert "const e = _err;" in js
    assert '["KeyError", "IndexError"].includes(_err.name)' in js
    assert "throw _err;" in js  # no catch-all -> re-raise


def test_multiple_except_with_broad_fallback() -> None:
    """A trailing `except Exception` becomes the `else` (no re-raise)."""
    js = gen(
        "def f():\n    try:\n        go()\n"
        "    except ValueError:\n        h1()\n"
        "    except Exception:\n        h2()\n"
    )
    assert "} else {" in js
    assert "throw _err;" not in js


def test_dataclass_inheritance() -> None:
    """A dataclass inheriting another extends it; super() chains the base ctor."""
    js = gen(
        "@dataclass\nclass Base:\n    a: int = 1\n\n"
        "@dataclass\nclass Derived(Base):\n    b: int = 2\n"
    )
    assert "export class Base extends State {" in js
    assert "export class Derived extends Base {" in js
    assert js.count("super(opts);") == 2
    assert "this.b = opts.b !== undefined ? opts.b : 2;" in js


def test_with_uses_enter_exit_protocol() -> None:
    """`with cm as x:` calls __enter__/__exit__ and hoists the leaked target."""
    js = gen("def view(app):\n    with cm() as h:\n        use(h)\n    return h\n")
    assert "let h;" in js  # leaks to function scope like Python
    assert "const _cm = cm();" in js
    assert "h = _cm.__enter__();" in js
    assert "} finally {" in js
    assert "_cm.__exit__(null, null, null);" in js


def test_range_materializes_to_array() -> None:
    """`range(...)` becomes an `Array.from(...)` (JS has no lazy range)."""
    assert "Array.from({ length: 3 }, (_, i) => i)" in gen(
        "def f():\n    return range(3)\n"
    )
    two = gen("def f():\n    return range(1, 5)\n")
    assert "Array.from({ length: Math.max(0, Math.ceil((5 - 1) / 1)) }" in two


def test_numeric_builtins() -> None:
    """`round`/`min`/`max`/`sum` map to their JS idioms."""
    assert "Math.round(x)" in gen("def f(x):\n    return round(x)\n")
    assert "Number((x).toFixed(2))" in gen("def f(x):\n    return round(x, 2)\n")
    assert "Math.min(1, x)" in gen("def f(x):\n    return min(1, x)\n")
    assert "Math.max(...it)" in gen("def f(it):\n    return max(it)\n")
    assert "reduce((a, b) => a + b, 0)" in gen("def f(it):\n    return sum(it)\n")


# Every out-of-subset construct must fail loud with a TranspileError (file:line),
# never silently mis-transpile or crash — the graduation-quality guarantee.
_UNSUPPORTED: dict[str, str] = {
    "while_else": "def f(x):\n    while x:\n        pass\n    else:\n        pass\n",
    "try_else": (
        "def f():\n    try:\n        go()\n    except Exception:\n        pass\n"
        "    else:\n        ok()\n"
    ),
    "with_multiple_items": "def f():\n    with a() as x, b() as y:\n        pass\n",
    "with_non_name_target": "def f():\n    with a() as obj.attr:\n        pass\n",
    "dataclass_multiple_bases": (
        "@dataclass\nclass A:\n    x: int = 0\n\n"
        "@dataclass\nclass B:\n    y: int = 0\n\n"
        "@dataclass\nclass C(A, B):\n    z: int = 0\n"
    ),
    "dataclass_unknown_base": "@dataclass\nclass C(Unknown):\n    z: int = 0\n",
    "global": "def f():\n    global g\n",
    "yield": "def f():\n    yield 1\n",
    "walrus": "def f(x):\n    return (y := x)\n",
    "raise_from": "def f():\n    raise ValueError('x') from KeyError()\n",
    "bare_raise_outside_except": "def f():\n    raise\n",
    "slice_step": "def f(x):\n    return x[::2]\n",
    "starred_unpack": "def f(p):\n    a, *rest = p\n    return a\n",
    "del": "def f(x):\n    del x\n",
    "starargs": "def f(*args):\n    return args\n",
    "kwargs": "def f(**kw):\n    return kw\n",
    "fn_decorator": "@deco\ndef f():\n    pass\n",
    "class_decorator": "@deco\nclass C:\n    x: int = 0\n",
    "fstring_align_spec": "def f(x):\n    return f'{x:>5}'\n",
    "fstring_sign_zero_pad": "def f(x):\n    return f'{x:+05d}'\n",
    "fstring_hex_spec": "def f(x):\n    return f'{x:x}'\n",
    "fstring_precision_no_type": "def f(x):\n    return f'{x:.3}'\n",
    "fstring_dynamic_spec": "def f(x, n):\n    return f'{x:.{n}f}'\n",
    "fstring_ascii_conv": "def f(x):\n    return f'{x!a}'\n",
    "multiloop_comp": "def f(a, b):\n    return [x for x in a for y in b]\n",
    "plain_import": "import os\n",
}


@pytest.mark.parametrize("name", sorted(_UNSUPPORTED))
def test_out_of_subset_fails_loud(name: str) -> None:
    """Each unsupported construct raises a located TranspileError (no crash)."""
    with pytest.raises(TranspileError) as exc:
        transpile_source(_UNSUPPORTED[name], filename="app.py")
    assert "app.py:" in str(exc.value), name


def test_annotated_local_keeps_its_value() -> None:
    """A typed local emits its assignment (regression: it emitted nothing).

    ``ast.AnnAssign`` was grouped with ``pass``, so a local written the way this
    repo's style rules ask for — annotated — vanished from the generated module.
    Nothing failed at transpile time; the browser raised
    ``ReferenceError: <name> is not defined`` when the view ran.
    """
    js = gen("def view(app):\n    total: int = 1 + 2\n    return total\n")
    assert "const total = (1 + 2);" in js


def test_annotated_local_holding_a_conditional() -> None:
    """The shape that exposed the bug: a typed local built by a ternary."""
    js = gen(
        "def view(app):\n"
        "    wide: bool = app.media.width >= 700\n"
        "    layout: str = 'row' if wide else 'column'\n"
        "    return layout\n"
    )
    assert "const wide = app.media.width >= 700;" in js
    assert 'const layout = (wide ? "row" : "column");' in js


def test_annotated_attribute_assignment() -> None:
    """An annotated attribute target assigns, like its unannotated twin."""
    js = gen("def view(app):\n    app.state.count: int = 3\n    return app\n")
    assert "app.state.count = 3;" in js


def test_bare_annotation_emits_nothing() -> None:
    """A declaration with no value is a type statement; there is nothing to run."""
    js = gen("def view(app):\n    total: int\n    return 0\n")
    assert "total" not in js


def test_dataclass_named_state_aliases_the_runtime_base() -> None:
    """A state class named ``State`` transpiles to a module that parses.

    Regression: the base was hard-coded to the bare name ``State``, so a module
    declaring its own ``State`` emitted both ``import { State }`` and
    ``export class State extends State`` — two declarations of one identifier,
    which is a ``SyntaxError`` that takes the whole module down. Nothing failed
    at transpile time; the browser logged ``Identifier 'State' has already been
    declared`` and the app never mounted. ``tempestweb new`` scaffolds its state
    dataclass under exactly this name, so Mode C was broken out of the box.
    """
    js = gen("@dataclass\nclass State:\n    value: int = 0\n")
    assert 'import { State as State$ } from "./runtime.js";' in js
    assert "export class State extends State$ {" in js
    assert 'import { State } from "./runtime.js";' not in js


def test_state_alias_is_unreachable_from_python() -> None:
    """The alias holds a ``$``, which no Python identifier can contain.

    That is what makes the alias collision-proof rather than merely unlikely:
    the transpiler cannot be handed a class whose name shadows it.
    """
    js = gen("@dataclass\nclass State:\n    value: int = 0\n")
    assert "State$" in js
    with pytest.raises(SyntaxError):
        compile("class State$:\n    pass\n", "<test>", "exec")


def test_dataclass_named_state_still_takes_field_overrides() -> None:
    """Aliasing the base leaves the constructor contract untouched."""
    js = gen("@dataclass\nclass State:\n    value: int = 3\n")
    assert "super(opts);" in js
    assert "this.value = opts.value !== undefined ? opts.value : 3;" in js


def test_a_class_shadowing_a_widget_drops_the_widget_import() -> None:
    """A local class wins over the import of the same name, as in Python.

    Emitting both would be the same double declaration as the ``State`` case,
    for any name the module happens to reuse.
    """
    js = gen("@dataclass\nclass Text:\n    value: int = 0\n")
    assert "export class Text extends State {" in js
    assert 'from "./widgets.js"' not in js


def test_dataclass_inheriting_a_state_named_base_uses_the_local_class() -> None:
    """Explicit inheritance still names the transpiled class, not the alias."""
    js = gen(
        "@dataclass\nclass State:\n    value: int = 0\n\n\n"
        "@dataclass\nclass Extra(State):\n    other: int = 1\n"
    )
    assert "export class State extends State$ {" in js
    assert "export class Extra extends State {" in js


def test_a_widget_refuses_a_kwarg_the_core_does_not_declare() -> None:
    """Mode C answers what the core would answer, at build time.

    Nothing revalidates the call at runtime — the generated builder destructures
    the object and ignores what it does not name — so an undeclared kwarg would
    be silence in Mode C and a ``ValidationError`` in Modes A and B.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempest_core import Container, Text\n\n\n"
            "def panel() -> Container:\n"
            '    return Container(key="box", children=[Text(content="x")])\n'
        )
    message = str(excinfo.value)
    assert "does not accept `children`" in message
    assert "its child slot is `child`" in message


def test_the_child_slot_transpiles_and_reaches_the_builder() -> None:
    """The form the core demands is the form that survives to the JS call."""
    js = gen(
        "from tempest_core import Container, Text\n\n\n"
        "def panel() -> Container:\n"
        '    return Container(key="box", child=Text(content="x"))\n'
    )
    assert 'Container({ key: "box", child: Text({ content: "x" }) })' in js


def test_a_value_object_is_checked_too() -> None:
    """The check is about core models, not only widgets."""
    with pytest.raises(TranspileError, match="`Style` does not accept `padding_x`"):
        gen(
            "from tempest_core import Style\n\n\n"
            "def style() -> Style:\n    return Style(padding_x=8.0)\n"
        )


def test_an_aliased_import_is_still_checked() -> None:
    """The model is resolved by its core name, not by the local alias."""
    with pytest.raises(TranspileError, match="`Box` does not accept `children`"):
        gen(
            "from tempest_core import Container as Box, Text\n\n\n"
            "def panel() -> Box:\n"
            '    return Box(children=[Text(content="x")])\n'
        )


def test_a_local_class_shadowing_a_widget_keeps_its_own_fields() -> None:
    """A module that declares ``Container`` means its own, so nothing is checked."""
    js = gen(
        '@dataclass\nclass Container:\n    label: str = ""\n\n\n'
        'def make() -> Container:\n    return Container(label="x")\n'
    )
    assert 'new Container({ label: "x" })' in js


def test_a_core_helper_call_is_left_alone() -> None:
    """Only a model with declared fields is checked; a function is not."""
    js = gen(
        "from tempest_core import t\n\n\n"
        "def label() -> str:\n"
        '    return t("hello", locale="pt-BR", translations={})\n'
    )
    assert 'return t("hello", { locale: "pt-BR", translations: {} });' in js


def test_a_renamed_list_slot_passes_the_check() -> None:
    """``Form`` declares ``fields``, and the builder now takes that name.

    The builder used to have no child parameter at all, so every field of a
    transpiled form was dropped on the floor.
    """
    js = gen(
        "from tempest_core import Form, FormField\n\n\n"
        "def signup() -> Form:\n"
        '    return Form(key="signup", fields=[FormField(name="email")])\n'
    )
    assert "fields: [" in js
    assert 'FormField({ name: "email" }),' in js


def test_a_widget_prop_is_camelized_by_rule_not_by_table() -> None:
    """Every multi-word widget field has to reach its builder's parameter.

    A hand-kept rename table covered ``on_click``/``on_change`` and silently
    dropped the rest: ``on_drop``, ``on_submit``, ``drag_data``, ``min_value``
    and 30-odd more were emitted as snake_case into an object whose builder
    destructures camelCase, so the prop simply did not exist at runtime.
    """
    js = gen(
        "from tempest_core import Draggable, Text\n\n\n"
        "def card() -> Draggable:\n"
        '    return Draggable(key="c", drag_data="c7", child=Text(content="x"))\n'
    )
    assert 'dragData: "c7"' in js
    assert "drag_data" not in js


def test_a_style_keeps_the_wire_snake_case_keys() -> None:
    """``Style`` is the wire shape itself, so its keys must not be camelized."""
    js = gen(
        "from tempest_core import Style\n\n\n"
        "def styled() -> Style:\n    return Style(font_size=14.0, max_width=200.0)\n"
    )
    assert "font_size: 14.0" in js
    assert "max_width: 200.0" in js
    assert "fontSize" not in js


def test_a_name_the_client_cannot_serve_is_refused() -> None:
    """A component outside the subset must fail the build, not the page load.

    ``DataTable`` composes its tree from the rows it is handed, so there is no
    fixed composition to port to a Python-free runtime — unlike ``Card`` and the
    other structural components, which are ported. The transpiler used to emit
    the import anyway — one the browser cannot resolve, so the module never
    evaluates and the page stays blank with nothing in the build log.
    """
    with pytest.raises(TranspileError, match="`DataTable` is not available in Mode C"):
        gen(
            "from tempest_core import DataTable\n\n\n"
            "def grid() -> DataTable:\n"
            "    return DataTable(columns=[], data=[])\n"
        )


def test_an_enum_and_a_value_object_now_reach_the_client() -> None:
    """The core's enums and wire fragments are served, so they may be used."""
    js = gen(
        "from tempest_core import Semantics, Style, Text, TextAlign\n\n\n"
        "def label() -> Text:\n"
        "    return Text(\n"
        '        content="x",\n'
        "        style=Style(text_align=TextAlign.CENTER),\n"
        '        semantics=Semantics(label="titulo"),\n'
        "    )\n"
    )
    assert "TextAlign.CENTER" in js
    assert 'Semantics({ label: "titulo" })' in js
    assert 'from "./widgets.js"' in js


def test_a_type_only_import_is_never_emitted() -> None:
    """An event type used in an annotation costs no import.

    Annotations are dropped, so the name is never referenced and the
    availability check never sees it — which is what keeps typing a handler
    free.
    """
    js = gen(
        "from tempest_core import DragEvent, Text\n\n\n"
        "def handle(event: DragEvent) -> Text:\n"
        '    return Text(content="x")\n'
    )
    assert "DragEvent" not in js
    assert 'import { Text } from "./widgets.js";' in js


def test_a_stdlib_annotation_source_costs_no_import() -> None:
    """`collections.abc`/`typing` names annotate handlers and emit nothing.

    Eleven example apps stopped at this import while the name they wanted was
    only ever written in an annotation — which the emitter drops.
    """
    js = gen(
        "from collections.abc import Awaitable, Callable\n"
        "from typing import Any\n"
        "from tempest_core import Text\n\n\n"
        "def handle(fetch: Callable[[], Awaitable[str]], extra: Any) -> Text:\n"
        '    return Text(content="x")\n'
    )
    assert "Callable" not in js
    assert "Awaitable" not in js
    assert "Any" not in js
    assert "collections" not in js
    assert 'import { Text } from "./widgets.js";' in js


def test_a_module_level_type_alias_is_dropped() -> None:
    """`Fetcher = Callable[...]` is an alias, not a constant, so nothing is emitted.

    It reads as an assignment, so emitting it would declare a `const` whose value
    references identifiers nothing imports — a `ReferenceError` at load.
    """
    js = gen(
        "from collections.abc import Awaitable, Callable\n"
        "from tempest_core import Text\n\n"
        "Fetcher = Callable[[], Awaitable[list[str]]]\n"
        "LIMIT = 3\n\n\n"
        "def handle(fetch: Fetcher) -> Text:\n"
        "    return Text(content=str(LIMIT))\n"
    )
    assert "Fetcher" not in js
    assert "const LIMIT = 3;" in js


def test_a_type_only_name_used_as_a_value_is_refused() -> None:
    """Using an annotation-only name as a value is an error, not a dead identifier.

    Without the guard the emitter wrote a bare `Any` with no import, so the module
    loaded and died on the line that ran it. A module-level `X = Any` is not this
    case: that reads as a type alias in Python too, so it is dropped.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from typing import Any\nfrom tempest_core import Text\n\n\n"
            "def describe() -> str:\n"
            "    return str(Any)\n"
        )
    assert "type-only name" in str(excinfo.value)


def test_a_constant_built_from_a_runtime_name_is_still_emitted() -> None:
    """A `const` whose value carries a real term is not mistaken for an alias."""
    js = gen(
        "from typing import Any\n\n"
        "BASE = 10\n"
        "LIMIT = BASE\n\n\n"
        "def read(x: Any) -> int:\n"
        "    return LIMIT\n"
    )
    assert "const LIMIT = BASE;" in js


def test_the_component_facade_routes_like_the_core() -> None:
    """`from tempestweb.components import Card` reaches the same served builder.

    Of the 77 names the facade exports, 63 are the core object itself, and it is
    the import the tutorial teaches — while Mode C used to refuse the module
    outright.
    """
    js = gen(
        "from tempestweb.components import Card, Text\n\n\n"
        "def view(app):\n"
        '    return Card(children=[Text(content="x", key="t")], key="c")\n'
    )
    assert 'import { Card, Text } from "./widgets.js";' in js


def test_a_facade_name_the_client_cannot_serve_is_refused_by_name() -> None:
    """A component the facade re-exports but the client lacks is refused by name.

    The distinction matters: the module is legal, the name is what is missing, so
    the diagnostic points at the component instead of the import path.
    ``DataTable`` is the standing example — its tree shape depends on the rows it
    is handed, so it is deliberately not ported.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempestweb.components import DataTable\n\n\n"
            "def view(app):\n"
            '    return DataTable(key="t")\n'
        )
    message = str(excinfo.value)
    assert "DataTable" in message
    assert "is not available in Mode C" in message


def test_the_repos_own_field_layer_is_served() -> None:
    """`tempestweb.components`' own fields and forms route to the client."""
    js = gen(
        "from tempestweb.components import EmailField, LoginForm\n\n\n"
        "def view(app):\n"
        "    return Column(\n"
        '        children=[EmailField(key="e"), LoginForm(key="l")], key="c"\n'
        "    )\n"
    )
    assert 'import { EmailField, LoginForm } from "./widgets.js";' in js


def test_a_parameter_default_survives_into_the_arrow() -> None:
    """The loop-capture idiom needs its default, and the default was dropped.

    `def make_toggle(i: int = index)` compiled to `(i) => …` — the capture gone —
    so every closure in the loop answered with an undefined index. Measured in
    `examples/faq-accordion`.

    Emitting it also restores the arity the runtime reads: JS counts parameters
    *before* the first default, so this closure reports zero and is called bare,
    exactly as Python calls it.
    """
    js = gen(
        "def view(app):\n"
        "    out = []\n"
        "    for index in range(3):\n"
        "        def toggle(i: int = index) -> None:\n"
        "            out.append(i)\n"
        "        out.append(toggle)\n"
        "    return out\n"
    )
    assert "const toggle = (i = index) =>" in js


def test_a_top_level_default_survives_too() -> None:
    """A module-level `def` with a default keeps it."""
    js = gen('def greet(name: str = "world") -> str:\n    return name\n')
    assert 'export function greet(name = "world")' in js


def test_an_empty_container_is_falsy_the_way_python_says() -> None:
    """`if s.errors:` entered its branch on a fresh state.

    `""`, `0`, `None` and `False` agree between the languages; the containers do
    not — an empty list, dict or set is falsy in Python and truthy in JS. Measured
    in `examples/br-cadastro`, which rendered `undefined campo(s) com erro` before
    a single submit.
    """
    js = gen("def f(s):\n    if s.errors:\n        return 1\n    return 0\n")
    assert "if (truthy$(s.errors))" in js


def test_a_comparison_is_not_wrapped_because_it_is_already_boolean() -> None:
    """Only what Python would run `bool()` over is wrapped; a test that already
    produces a boolean stays readable."""
    js = gen(
        "def f(s):\n"
        "    if s.count > 0:\n"
        "        return 1\n"
        "    if s.mode is None:\n"
        "        return 2\n"
        "    return 0\n"
    )
    assert "if (s.count > 0)" in js
    assert "if (s.mode == null)" in js
    assert "truthy$" not in js


def test_not_and_the_ternary_get_the_same_truthiness() -> None:
    """`not xs` and `a if xs else b` are boolean contexts too."""
    js = gen(
        "def f(xs, a, b):\n"
        "    first = not xs\n"
        "    second = a if xs else b\n"
        "    return [first, second]\n"
    )
    assert "!truthy$(xs)" in js
    assert "(truthy$(xs) ? a : b)" in js


def test_a_boolean_operator_in_a_test_wraps_each_operand() -> None:
    """`if a and b:` runs `bool()` over both, so both need the same treatment."""
    js = gen("def f(a, b):\n    if a and b:\n        return 1\n    return 0\n")
    assert "if (truthy$(a) && truthy$(b))" in js


def test_len_of_a_mapping_counts_its_keys() -> None:
    """`len(d)` emitted `d.length` and answered `undefined`."""
    js = gen("def f(errors):\n    return len(errors)\n")
    assert "pyLen$(errors)" in js
    assert "errors.length" not in js


def test_in_on_a_mapping_reads_a_key_instead_of_calling_includes() -> None:
    """`"k" in d` emitted `d.includes("k")` — an Array method a dict lacks."""
    js = gen(
        "def f(errors):\n"
        '    a = "email" in errors\n'
        '    b = "email" not in errors\n'
        "    return [a, b]\n"
    )
    assert 'contains$(errors, "email")' in js
    assert '!contains$(errors, "email")' in js
    assert ".includes(" not in js


def test_setattr_with_a_computed_name_becomes_an_indexed_write() -> None:
    """`setattr(obj, name, value)` outside a lambda emitted a call to nothing.

    Only the `lambda s: setattr(s, "field", v)` shape with a *constant* name was
    handled, so a dynamic name inside a `def mutate(...)` compiled into a call to
    an undefined `setattr` and threw `setattr is not defined` on the first edit.
    Measured in `examples/br-cadastro`, whose whole address block was inert.
    """
    js = gen(
        "def f(state, field_name, value):\n"
        "    setattr(state.address, field_name, value)\n"
    )
    assert "state.address[field_name] = value;" in js
    assert "setattr(" not in js


def test_getattr_with_a_default_reads_through_the_same_indexing() -> None:
    """`getattr(obj, name, default)` is the read side of the same hole."""
    js = gen('def f(obj, name):\n    return getattr(obj, name, "")\n')
    assert 'obj[name] ?? ""' in js


def test_a_dataclass_default_factory_of_a_dataclass_is_constructed() -> None:
    """`field(default_factory=Nested)` builds the nested state with `new`.

    A dataclass compiles to a JS class, and calling a class without `new` is a
    hard `TypeError` at construction — so a nested state default compiled, loaded
    and died on the very first `makeState()` with a blank page. Measured in
    `examples/br-cadastro`.
    """
    js = gen(
        "from dataclasses import dataclass, field\n\n\n"
        "@dataclass\n"
        "class Address:\n"
        '    city: str = ""\n\n\n'
        "@dataclass\n"
        "class Form:\n"
        "    address: Address = field(default_factory=Address)\n"
    )
    assert "new Address()" in js
    assert "(Address)()" not in js


def test_a_facade_only_component_still_gets_camelcase_props() -> None:
    """A component that lives only in `tempestweb.components` is renamed too.

    The prop rename is driven by resolving the called name on the core, so a
    component the core does not re-export (`LoginForm`, `TextField`) fell through
    to the wire's snake_case — and the generated builder, which destructures
    camelCase, dropped every handler in silence. Measured in
    `examples/login_demo`: the form rendered, typing worked, and submit did
    nothing at all.
    """
    js = gen(
        "from tempestweb.components import LoginForm\n\n\n"
        "def view(app):\n"
        "    return LoginForm(\n"
        "        on_email_change=app.set_email,\n"
        "        on_password_change=app.set_password,\n"
        "        on_submit=app.submit,\n"
        '        email_error="bad",\n'
        '        key="login",\n'
        "    )\n"
    )
    assert "onEmailChange:" in js
    assert "onSubmit:" in js
    assert "emailError:" in js
    assert "on_submit:" not in js


def test_a_facade_only_component_refuses_an_unknown_kwarg() -> None:
    """Resolving the facade component also restores the core's kwarg check."""
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempestweb.components import LoginForm\n\n\n"
            "def view(app):\n"
            '    return LoginForm(on_submit=app.go, subtitle="x", key="l")\n'
        )
    assert "does not accept `subtitle`" in str(excinfo.value)


def test_a_whole_slice_assignment_replaces_in_place() -> None:
    """`xs[:] = [...]` is the in-place replace, and it compiled to garbage.

    A slice *reads* as `.slice(...)`, so the assignment came out as
    `xs.slice(0) = [...]` — which parses, so `node --check` passed, and threw
    `Invalid left-hand side in assignment` on the first click. Measured in
    `examples/router-drawer`, whose drawer navigation did nothing.
    """
    js = gen('def f(s, label):\n    s.history_labels[:] = ["Home", label]\n')
    assert ".slice(0) =" not in js
    assert "s.history_labels.splice(0, s.history_labels.length," in js


def test_a_partial_slice_assignment_is_refused() -> None:
    """`xs[1:3] = [...]` can grow or shrink the list, which `splice` alone does
    not express faithfully here — refusing beats a subtly wrong list."""
    with pytest.raises(TranspileError) as excinfo:
        gen("def f(xs):\n    xs[1:3] = [0]\n")
    assert "slice assignment" in str(excinfo.value)


def test_the_case_predicates_need_a_cased_character() -> None:
    """`isupper`/`islower` were missing, so they threw as an unknown method.

    Measured in `examples/signup-wizard`, whose password rule counts uppercase
    characters: `c.isupper is not a function`, inside a validator, on the click
    that should have advanced the wizard.

    The pattern is not `[A-Z]*`: Python answers False for `"1".isupper()`, so at
    least one cased character is required and none of the other case allowed.
    """
    js = gen("def f(c):\n    return c.isupper() or c.islower()\n")
    assert '"[^a-z]*[A-Z][^a-z]*"' in js
    assert '"[^A-Z]*[a-z][^A-Z]*"' in js
    assert "c.isupper()" not in js


def test_an_annotated_binding_is_tracked_like_a_bare_one() -> None:
    """A typed local still tells the compiler what it holds.

    Only `x = re.compile(...)` was noted, never
    `x: re.Pattern[str] = re.compile(...)` — the annotated form this repo's own
    style rules ask for. So `_pattern.match(v)` emitted a raw `.match` on a
    `RegExp`, which has none, and threw `_pattern.match is not a function` inside
    a validator. Measured in `examples/signup-wizard`.
    """
    js = gen(
        "import re\n\n\n"
        "def f(value):\n"
        '    pattern: re.Pattern[str] = re.compile("^a+$")\n'
        "    return pattern.match(value)\n"
    )
    assert "reMatch$(pattern, value)" in js
    assert "pattern.match(value)" not in js


def test_dict_of_a_mapping_copies_it_instead_of_iterating_pairs() -> None:
    """`dict(other)` is a copy; `dict(pairs)` builds from pairs.

    The compiler cannot tell which one it holds, and emitting
    `Object.fromEntries(x)` for both threw `object is not iterable` on a mapping.
    Measured in `examples/form`, whose submit died on `dict(result.errors)` with
    the page rendered and the form inert.
    """
    js = gen("def f(errors):\n    return dict(errors)\n")
    assert "toDict$(errors)" in js
    assert "Object.fromEntries(errors)" not in js


def test_dict_pop_removes_the_key_instead_of_calling_array_pop() -> None:
    """A dict is a plain object, which has no `pop` — the call resolved to
    nothing and threw."""
    js = gen("def f(errors, name):\n    return errors.pop(name, None)\n")
    assert "dictPop$(errors, name, null)" in js


def test_form_validate_routes_to_the_client_helper() -> None:
    """`form.validate(values)` is the one widget method the client carries.

    Every other method stays refused — the client ports each widget's *builder*
    and none of its class's Python methods. `validate` is the exception because
    its input survives: `validators` never crosses a wire in Mode C, so the live
    functions are on the node when the helper runs.
    """
    js = gen(
        "from tempest_core import Form, FormField\n\n\n"
        "def view(app):\n"
        '    form = Form(key="f", fields=[FormField(name="email")])\n'
        '    result = form.validate({"email": app.state.email})\n'
        "    return form\n"
    )
    assert 'import { formValidate as formValidate$ } from "./runtime.js";' in js
    assert "formValidate$(form, " in js


def test_form_validate_routes_even_when_the_binding_is_out_of_sight() -> None:
    """The routing does not depend on the compiler having seen the assignment.

    The old refusal keyed off a local the module bound to a `Form(...)` call, so a
    form built in another scope slipped through and compiled into
    `form1.validate is not a function`. Measured in `examples/signup-wizard`,
    which passed the build and threw three times per click.
    """
    js = gen("def view(app):\n    result = app.form1.validate({})\n    return result\n")
    assert "formValidate$(app.form1, {})" in js


def test_another_widget_method_is_still_refused() -> None:
    """The exception is one table entry, not an open door."""
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempest_core import Form\n\n\n"
            "def view(app):\n"
            '    form = Form(key="f", fields=[])\n'
            "    return form.model_dump()\n"
        )
    assert "Form.model_dump()" in str(excinfo.value)


def test_a_core_member_the_client_lacks_is_refused_by_name() -> None:
    """`Theme.from_seed(...)` compiled, loaded, and died at mount.

    `_served.py` answers "does the client export this name?" — it cannot answer
    "does that name have this method?". `Theme` is served (Mode C's carries the
    mode), but the seeded Material 3 palette is not ported: the base stylesheet
    paints the tokens. Measured in `examples/theme-switcher`: a blank page and
    one console line, with a build that passed.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempest_core import Color, Theme\n\n\n"
            "def f():\n"
            '    return Theme.from_seed(Color.from_hex("#123456"))\n'
        )
    message = str(excinfo.value)
    assert "Theme.from_seed" in message
    assert "carries no such member" in message


@pytest.mark.parametrize(
    "kwarg",
    [
        'primary=Color.from_hex("#123456")',
        'surface=Color.from_hex("#fafafa")',
        "tokens=default_tokens()",
    ],
)
def test_a_theme_with_a_custom_palette_is_refused(kwarg: str) -> None:
    """`Theme(primary=...)` compiled and rendered the baseline palette (#221).

    The core declares the field, so the kwarg check let it through; the client's
    `Theme` destructures `mode` alone and dropped the rest. `from_seed` was
    already refused by the member check — this was the path that lied.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempest_core import Color, Theme, default_tokens\n\n\n"
            "def f():\n"
            f"    return Theme({kwarg})\n"
        )
    message = str(excinfo.value)
    name = kwarg.split("=", 1)[0]
    assert f"Theme({name}=...)" in message
    assert "carries only `mode`" in message


def test_a_theme_that_only_picks_the_mode_still_compiles() -> None:
    """`mode` is the field Mode C carries, so the #206 path keeps working."""
    js = gen(
        "from tempest_core import Theme, ThemeMode\n\n\n"
        "def f():\n"
        "    return Theme(mode=ThemeMode.DARK)\n"
    )
    assert "new Theme({ mode: ThemeMode.DARK })" in js


def test_the_core_members_the_client_does_carry_still_pass() -> None:
    """`Color.from_hex` and the two `Edge` helpers are ported, so they compile."""
    js = gen(
        "from tempest_core import Color, Edge\n\n\n"
        "def f():\n"
        "    return [\n"
        '        Color.from_hex("#123456"),\n'
        "        Edge.all(4.0),\n"
        "        Edge.symmetric(vertical=2.0),\n"
        "    ]\n"
    )
    assert "Color.from_hex" in js
    assert "Edge.all(4.0)" in js
    assert "Edge.symmetric(" in js


def test_a_main_guard_is_skipped_not_refused() -> None:
    """`if __name__ == "__main__":` is a script guard, dead in a module.

    Real apps keep a local smoke test behind it (`examples/router-drawer` does).
    Mode C compiles the file *as a module*, where Python would never run the
    block either — so skipping it is the faithful reading, and refusing it barred
    a file whose runtime behaviour was already identical.
    """
    js = gen(
        "def view(app):\n"
        "    return app\n"
        "\n\n"
        'if __name__ == "__main__":\n'
        "    print(view(None))\n"
    )
    assert "export function view" in js
    assert "__main__" not in js
    assert "print" not in js


def test_a_main_guard_with_an_else_is_still_refused() -> None:
    """An `else` on the guard *does* run on import, so dropping it would lie."""
    with pytest.raises(TranspileError) as excinfo:
        gen('if __name__ == "__main__":\n    x = 1\nelse:\n    x = 2\n')
    assert "else" in str(excinfo.value)


def test_another_top_level_if_is_still_refused() -> None:
    """Only the main guard is skipped; a real top-level branch is not."""
    with pytest.raises(TranspileError) as excinfo:
        gen("import math\n\nif math.pi > 3:\n    x = 1\n")
    assert "top-level If" in str(excinfo.value)


def test_a_double_starred_key_spreads_in_a_dict_literal() -> None:
    """`{**old, k: v}` is the immutable-dict idiom, and JS spreads the same way.

    The sibling of `[a, *rest]` for a mapping: it is how an app replaces one key
    without mutating the dict its state still holds. Order matters in both
    languages — a later key wins — and the spread keeps that position.
    """
    js = gen("def f(state, k, v):\n    return {**state.answers, k: v}\n")
    assert "{ ...state.answers, [k]: v }" in js


def test_a_double_starred_key_spreads_in_any_position() -> None:
    """A spread can precede, follow or sit between literal pairs."""
    js = gen('def f(a, b):\n    return {"x": 1, **a, "y": 2, **b}\n')
    assert '{ "x": 1, ...a, "y": 2, ...b }' in js


def test_a_starred_element_spreads_in_a_literal() -> None:
    """`[a, *rest]` is the immutable-state idiom, and JS spreads the same way."""
    js = gen("def f(state):\n    return [state.head, *state.tail]\n")
    assert "...state.tail," in js


def test_a_nested_loop_target_destructures() -> None:
    """`for i, (q, a) in enumerate(pairs)` binds the nested pair."""
    js = gen(
        "def f(pairs):\n"
        "    for idx, (question, answer) in enumerate(pairs):\n"
        "        print(idx, question, answer)\n"
    )
    assert "for (const [idx, [question, answer]] of" in js


def test_a_nested_assignment_target_destructures() -> None:
    """`first, (second, third) = value` binds every leaf."""
    js = gen("def f(value):\n    first, (second, third) = value\n    return first\n")
    assert "const [first, [second, third]] = value;" in js


def test_is_none_uses_loose_equality_and_identity_otherwise() -> None:
    """`is None` answers "no value"; `is` on anything else is identity.

    `== null` is the one correct use of loose equality here: a field a JS object
    never assigned is `undefined`, and Python's `is None` has to answer True for
    it just as it does for an explicit `None`.
    """
    js = gen(
        "def f(state):\n"
        "    a = state.dialog is not None\n"
        "    b = state.other is None\n"
        "    c = state.x is state.y\n"
        "    d = state.x is not state.y\n"
        "    return a\n"
    )
    assert "state.dialog != null" in js
    assert "state.other == null" in js
    assert "state.x === state.y" in js
    assert "state.x !== state.y" in js


def test_a_zero_padded_int_keeps_the_sign_outside_the_padding() -> None:
    """`f"{n:05d}"` matches Python for negatives, which `padStart` alone does not.

    `String(-42).padStart(5, "0")` is `"00-42"`; Python's is `"-0042"`. The
    emitted arrow also takes its argument once, so an interpolated call is not
    evaluated twice.
    """
    js = gen('def f(n):\n    return f"{n:05d}"\n')
    assert 'String(-v).padStart(4, "0")' in js
    assert 'String(v).padStart(5, "0")' in js
    # Applied once: the value is not re-evaluated by the sign branch.
    assert js.count(")(n)") == 1


def test_a_forced_sign_spec_shows_the_plus_python_shows() -> None:
    """`f"{x:+.1f}"` is how a delta reads, and Mode C refused it outright.

    Python's `+` forces the sign on a positive and leaves a negative alone, so
    the emitted code formats first and only then decides the prefix — prepending
    `"+"` before formatting would produce `"+-3.0"`.
    """
    js = gen('def f(x):\n    return f"{x:+.1f}"\n')
    assert "(1)" in js or "toFixed(1)" in js
    assert '"-"' in js and '"+"' in js
    # Applied once: the sign branch must not re-evaluate the interpolated value.
    assert js.count(")(x)") == 1


def test_a_forced_sign_spec_composes_with_the_other_numeric_specs() -> None:
    """`+` layers over the grouped, percent and integer specs alike."""
    grouped = gen('def f(x):\n    return f"{x:+,.2f}"\n')
    assert "minimumFractionDigits: 2" in grouped
    percent = gen('def f(x):\n    return f"{x:+.0%}"\n')
    assert "* 100" in percent
    integer = gen('def f(x):\n    return f"{x:+d}"\n')
    assert "Math.trunc" in integer


def test_a_forced_sign_on_a_zero_padded_int_is_refused() -> None:
    """`+05d` counts the sign inside the width, which the pad arrow does not.

    Python renders `f"{42:+05d}"` as `"+0042"` — five characters including the
    sign. Layering the sign over the pad would give six. Refusing beats a silent
    off-by-one in a scoreboard.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen('def f(n):\n    return f"{n:+05d}"\n')
    assert "+" in str(excinfo.value)


def test_an_unsupported_format_spec_still_names_what_is_supported() -> None:
    """The diagnostic lists the specs that work, `0Nd` included."""
    with pytest.raises(TranspileError) as excinfo:
        gen('def f(n):\n    return f"{n:>5}"\n')
    assert "`0Nd`" in str(excinfo.value)


def test_a_field_without_a_default_is_undefined_not_an_error() -> None:
    """A required field is `undefined` until `make_state` fills it.

    Four examples stopped here, and the emitted class has no notion of a
    required field: the constructor takes overrides, so the honest translation
    of "no default" is `undefined`.
    """
    js = gen("@dataclass\nclass S:\n    items: list[int]\n")
    assert "this.items = opts.items !== undefined ? opts.items : undefined;" in js


def test_a_parameterized_dataclass_decorator_is_accepted() -> None:
    """`@dataclass(frozen=True)` emits the same class as a bare `@dataclass`.

    `frozen`/`slots`/`eq` describe Python-side behaviour the generated JS class
    does not have, so accepting and ignoring them is faithful; three examples in
    this repo are written that way.
    """
    js = gen("@dataclass(frozen=True, slots=True)\nclass S:\n    value: int = 0\n")
    assert "export class S extends State {" in js
    assert "this.value = opts.value !== undefined ? opts.value : 0;" in js


def test_an_unknown_dataclass_option_is_refused_by_name() -> None:
    """An option that is not a known no-op is refused, not dropped in silence."""
    with pytest.raises(TranspileError) as excinfo:
        gen("@dataclass(weird=True)\nclass S:\n    value: int = 0\n")
    assert "'weird'" in str(excinfo.value)


def test_a_custom_default_factory_is_called() -> None:
    """`field(default_factory=fresh)` calls the factory, like the dataclass does."""
    js = gen(
        "@dataclass\nclass S:\n"
        "    log: list[str] = field(default_factory=fresh)\n"
        "    tags: list[str] = field(default_factory=list)\n"
    )
    assert "opts.log !== undefined ? opts.log : (fresh)();" in js
    assert "opts.tags !== undefined ? opts.tags : [];" in js


def test_a_field_option_that_shapes_python_only_is_ignored() -> None:
    """`repr`/`compare`/`init` shape behaviour the emitted constructor lacks."""
    js = gen(
        "@dataclass\nclass S:\n"
        '    note: str = field(default="", repr=False)\n'
        "    seq: int = field(init=False)\n"
    )
    assert 'opts.note !== undefined ? opts.note : "";' in js
    assert "opts.seq !== undefined ? opts.seq : undefined;" in js


def test_an_unknown_field_option_is_refused_by_name() -> None:
    """A `field(...)` option that could change the value is refused."""
    with pytest.raises(TranspileError) as excinfo:
        gen("@dataclass\nclass S:\n    value: int = field(converter=int)\n")
    assert "'converter'" in str(excinfo.value)


def test_a_lambda_default_factory_is_applied_not_stored() -> None:
    """`field(default_factory=lambda: list(SEED))` holds the list, not the arrow.

    Measured in Chrome before the parentheses: `core-app-shell` compiled, the
    page loaded, and the first render died on `state.items.map is not a
    function`, because the field held the function.
    """
    js = gen(
        "@dataclass\nclass S:\n"
        "    items: list[int] = field(default_factory=lambda: list(SEED))\n"
    )
    assert "(() => [...SEED])()" in js


def test_container_builtins_convert_instead_of_calling_a_missing_name() -> None:
    """`list(xs)` emitted a call to an undefined `list` — a blank page.

    `node --check` parses it and the golden compares text, so nothing caught it
    until a browser ran the line.
    """
    js = gen(
        "def f(xs, pairs):\n"
        "    a = list(xs)\n"
        "    b = tuple(xs)\n"
        "    c = set(xs)\n"
        "    d = dict(pairs)\n"
        "    e = list()\n"
        "    return a\n"
    )
    assert "const a = [...xs];" in js
    assert "const b = [...xs];" in js
    assert "const c = new Set(xs);" in js
    assert "const d = toDict$(pairs);" in js
    assert "const e = [];" in js


def test_a_served_module_is_reachable_by_either_import_form() -> None:
    """`import json` and `from math import ceil` both resolve."""
    js = gen(
        "import json\nfrom math import ceil\n\n\n"
        "def f(payload, total):\n"
        "    return json.dumps({'pages': ceil(total / 10)})\n"
    )
    assert "JSON.stringify(" in js
    assert "Math.ceil(" in js
    # Neither module leaves an import behind: both map to a JS global.
    assert "json" not in js
    assert "ceil(" not in js.replace("Math.ceil(", "")


def test_a_module_constant_reads_as_a_value() -> None:
    """`math.pi` is a constant, not a call."""
    js = gen("import math\n\n\ndef f(r):\n    return math.pi * r * r\n")
    assert "Math.PI" in js


def test_asyncio_sleep_converts_seconds_to_milliseconds() -> None:
    """Python counts seconds and `setTimeout` counts milliseconds."""
    js = gen("import asyncio\n\n\nasync def f():\n    await asyncio.sleep(0.5)\n")
    assert "sleep$(0.5)" in js
    assert 'import { sleep as sleep$ } from "./runtime.js";' in js


def test_a_helper_import_cannot_collide_with_an_app_name() -> None:
    """The `$` alias is illegal in Python, so an app's own `sleep` is safe."""
    js = gen(
        "import asyncio\n\n\n"
        "def sleep(seconds):\n"
        "    return seconds\n\n\n"
        "async def f():\n"
        "    await asyncio.sleep(1)\n"
        "    return sleep(2)\n"
    )
    assert "sleep as sleep$" in js
    assert "export function sleep(seconds)" in js
    assert "await sleep$(1)" in js
    assert "return sleep(2)" in js


def test_a_compiled_pattern_keeps_python_re_semantics() -> None:
    """`Pattern.match` anchors at the start; `RegExp` has no `.match` at all.

    Emitting `_RE.match(s)` straight through shipped a call to a method the
    browser does not have — the page loads and dies on the line that runs it.
    """
    js = gen(
        'import re\n\n_RE = re.compile(r"[a-z]+")\n\n\n'
        "def f(value):\n"
        "    return [_RE.match(value), _RE.search(value), _RE.sub('x', value)]\n"
    )
    assert "new RegExp(" in js
    assert "reMatch$(_RE, value)" in js
    assert "reSearch$(_RE, value)" in js
    assert 'reSub$(_RE, "x", value)' in js


def test_re_sub_replaces_every_occurrence() -> None:
    """Python's `re.sub` is global; a JS `replace` with a string is not."""
    js = gen('import re\n\n\ndef f(text):\n    return re.sub(r"\\D", "", text)\n')
    assert 'reSub$("\\\\D", "", text)' in js


def test_a_str_enum_becomes_a_frozen_object() -> None:
    """An app enum is a constant table, which is what the core's enums ship as."""
    js = gen(
        "from enum import StrEnum\n\n\n"
        "class Phase(StrEnum):\n"
        '    """Phase."""\n\n'
        '    INBOX = "inbox"\n'
        '    CLEAR = "clear"\n'
    )
    assert "export const Phase = Object.freeze({" in js
    assert 'INBOX: "inbox",' in js
    assert 'CLEAR: "clear",' in js


def test_a_generator_expression_takes_the_comprehension_path() -> None:
    """`any(x for x in xs)` is a comprehension without the brackets."""
    js = gen("def f(rows):\n    return any(len(r) > 0 for r in rows)\n")
    assert "[...rows].map((r) => pyLen$(r) > 0).some(Boolean)" in js


def test_a_comprehension_over_a_string_iterates_characters() -> None:
    """Python iterates a string; a JS string has no `.map`.

    `String(value).map(...)` parsed, passed the golden, and threw in the browser.
    """
    js = gen("def f(value):\n    return [c for c in str(value)]\n")
    assert "[...String(value)]" in js


def test_a_string_predicate_becomes_a_pattern_test() -> None:
    """`c.isdigit()` has no JS counterpart, so it routes to a full match."""
    js = gen("def f(c):\n    return c.isdigit()\n")
    assert 'reFullmatch$("[0-9]+", c) !== null' in js


def test_a_refused_module_says_what_to_do_instead() -> None:
    """A diagnostic that only lists what is allowed leaves the reader stuck."""
    with pytest.raises(TranspileError) as excinfo:
        gen("import datetime\n")
    message = str(excinfo.value)
    assert "format the value in your state" in message
    with pytest.raises(TranspileError) as from_form:
        gen("from functools import partial\n")
    assert "write them inline" in str(from_form.value)


def test_an_unknown_module_member_is_refused_by_name() -> None:
    """`re.escape` does not exist in the browser, and silence would ship a bug."""
    with pytest.raises(TranspileError) as excinfo:
        gen("import re\n\n\ndef f(s):\n    return re.escape(s)\n")
    assert "`re.escape`" in str(excinfo.value)


def test_a_dict_get_reads_the_key_with_its_default() -> None:
    """A dict is a plain object, which has no `.get`.

    `state.errors.get("email", "")` shipped a page that died on the first
    render. `??` and not `||`, so a stored `0`/`""` is not replaced.
    """
    js = gen(
        "def view(app):\n"
        '    a = app.state.errors.get("email", "")\n'
        '    b = app.state.answers.get("q1")\n'
        "    return [a, b]\n"
    )
    assert 'const a = (app.state.errors["email"] ?? "");' in js
    assert 'const b = app.state.answers["q1"];' in js


def test_the_native_facade_keeps_its_own_get() -> None:
    """`native.storage.get(name)` is a real facade call, not a dict read."""
    js = gen(
        "from tempestweb import native\n\n\n"
        "async def load():\n"
        '    return await native.storage.get("key")\n'
    )
    assert 'await native.storage.get("key")' in js


def test_a_core_widget_method_is_refused_at_build_time() -> None:
    """Mode C ports a widget's builder, not the widget's Python methods.

    A method call transpiled cleanly and then threw `… is not a function` on the
    first render. Compiling something that dies is worse than refusing it. The
    one exception is `Form.validate`, which the client now carries.
    """
    with pytest.raises(TranspileError) as excinfo:
        gen(
            "from tempest_core import Form, Text\n\n"
            "form1 = Form(fields=[])\n\n\n"
            "def view(app):\n"
            "    return Text(content=str(form1.model_dump()))\n"
        )
    message = str(excinfo.value)
    assert "`Form.model_dump()`" in message
    assert "not the widget's Python methods" in message


def test_a_dataclasses_helper_the_emitter_cannot_serve_is_refused_by_name() -> None:
    """`asdict` is refused at build time, the way `json`/`math` refuse a member.

    `dataclasses` used to be waved through wholesale, so `asdict` compiled into
    a bare identifier and the page died with `ReferenceError: asdict is not
    defined` on the click that called it. The refusal also says what to write
    instead — the generated OpenAPI client used `asdict` for a request body.
    """
    with pytest.raises(TranspileError) as exc:
        transpile_source(
            "from dataclasses import asdict, dataclass\n", filename="app.py"
        )
    message = str(exc.value)
    assert "app.py:1: `dataclasses.asdict` is not available in Mode C" in message
    assert "build the dict literal yourself" in message


def test_an_unhinted_dataclasses_helper_lists_what_is_served() -> None:
    """A refused name with no tailored advice still names the served members."""
    with pytest.raises(TranspileError) as exc:
        transpile_source("from dataclasses import MISSING\n", filename="app.py")
    assert "only dataclass, field" in str(exc.value)


def test_dataclass_and_field_stay_importable() -> None:
    """The two names the emitter does serve keep compiling."""
    js = gen(
        "from dataclasses import dataclass, field\n"
        "@dataclass\nclass S:\n    rows: list[str] = field(default_factory=list)\n"
    )
    assert "this.rows = opts.rows !== undefined ? opts.rows : [];" in js


def test_a_classmethod_becomes_a_static_method_binding_cls() -> None:
    """An alternative constructor is what a generated client parses with.

    Refusing the decorator is what kept `Model.from_dict(...)` — and therefore
    the whole `tempestweb gen api` client — outside Mode C.
    """
    js = gen(
        "@dataclass\nclass S:\n"
        "    n: int = 0\n\n"
        "    @classmethod\n"
        "    def parse(cls, data: dict[str, int]) -> 'S':\n"
        "        return cls(n=data['n'])\n"
    )
    assert "static parse(data) {" in js
    assert "const cls = S;" in js
    assert "new cls(" in js


def test_a_staticmethod_becomes_a_static_method() -> None:
    """`@staticmethod` takes no receiver, so nothing is dropped or bound."""
    js = gen(
        "@dataclass\nclass S:\n"
        "    n: int = 0\n\n"
        "    @staticmethod\n"
        "    def double(value: int) -> int:\n"
        "        return value * 2\n"
    )
    assert "static double(value) {" in js
    assert "const cls" not in js


def test_another_decorator_on_a_method_is_still_refused() -> None:
    """Only the two binding decorators have somewhere to go in a JS class."""
    with pytest.raises(TranspileError, match="only @classmethod and @staticmethod"):
        transpile_source(
            "@dataclass\nclass S:\n"
            "    n: int = 0\n\n"
            "    @property\n"
            "    def double(self) -> int:\n"
            "        return self.n * 2\n",
            filename="app.py",
        )


def test_an_exception_class_declares_a_name_and_emits_nothing() -> None:
    """Mode C matches exceptions by name, so the class carries no runtime value.

    `raise Exc(msg)` already throws an `Error` tagged with the class name and
    `except Exc` tests that name, so refusing the declaration bought nothing —
    and it kept every module defining its own error type, the generated
    client's `ApiError` included, out of Mode C.
    """
    js = gen(
        "class ApiError(Exception):\n"
        '    """Raised when the API says no."""\n\n\n'
        "def fail() -> None:\n"
        '    raise ApiError("nope")\n'
    )
    assert "class ApiError" not in js
    assert 'Object.assign(new Error("nope"), { name: "ApiError" })' in js


def _emit_project(tmp_path: Path, files: dict[str, str]) -> dict[str, str]:
    """Write a project and transpile it from ``app.py``.

    Args:
        tmp_path: Where to write it.
        files: Relative path to source.

    Returns:
        Artifact name to emitted JS.
    """
    for name, source in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return transpile_project(tmp_path / "app.py", tmp_path)


def test_arguments_reach_the_parameter_python_gives_them() -> None:
    """By name, by position and past a skipped default; all used to be lost."""
    js = transpile_source(
        "from dataclasses import dataclass\n"
        "@dataclass\n"
        "class Point:\n"
        "    x: int\n"
        "    y: int = 0\n"
        "def f(a, b=1, c=2, *, d, e=3):\n"
        "    return a\n"
        "def g():\n"
        "    return [Point(1, 2), f(c=5, a=4, d=6), f(7, d=8)]\n"
    )
    assert "function f(a, b = 1, c = 2, { d, e = 3 } = {})" in js
    assert "new Point({ x: 1, y: 2 })" in js
    assert "f(4, undefined, 5, { d: 6 })" in js
    assert "f(7, undefined, undefined, { d: 8 })" in js


@pytest.mark.parametrize(
    ("call", "message"),
    [
        ("f(1, 2)", "takes 1 positional"),
        ("f(1, z=2)", "does not accept `z`"),
        ("f(1, a=2, k=3)", "two values for `a`"),
        ("f(1)", "is missing `k`"),
    ],
)
def test_a_call_python_refuses_is_refused_at_build(call: str, message: str) -> None:
    with pytest.raises(TranspileError, match=message):
        transpile_source(
            f"def f(a, *, k):\n    return a\ndef g():\n    return {call}\n"
        )


def test_a_parameter_named_like_a_function_keeps_its_own_call() -> None:
    js = transpile_source(
        "def send(a, b):\n    return a\ndef g(send):\n    return send(1)\n"
    )
    assert "return send(1);" in js


def test_isinstance_is_emitted_or_refused() -> None:
    js = transpile_source("def f(v):\n    return isinstance(v, str)\n")
    assert 'typeof v === "string"' in js
    with pytest.raises(TranspileError, match="isinstance"):
        transpile_source("def f(v):\n    return isinstance(v, int)\n")


def test_a_builtin_with_no_js_counterpart_is_refused() -> None:
    """It used to compile and throw ``ReferenceError`` on the page."""
    with pytest.raises(TranspileError, match="hash"):
        transpile_source("def f(v):\n    return hash(v)\n")


def test_a_union_of_types_is_an_alias() -> None:
    assert "Cell" not in transpile_source("Cell = str | None\nLIMIT = 3\n")


def test_a_submodule_import_is_a_namespace(tmp_path: Path) -> None:
    emitted = _emit_project(
        tmp_path,
        {
            "app.py": "from pkg import colors\ndef f():\n    return colors.mix(b=1)\n",
            "pkg/__init__.py": "",
            "pkg/colors.py": "def mix(a=0, b=0):\n    return a\n",
        },
    )
    js = emitted["app.gen.js"]
    assert 'import * as colors from "./pkg.colors.gen.js";' in js
    assert "colors.mix(undefined, 1)" in js


def test_a_package_does_not_reexport_what_its_module_does_not_emit(
    tmp_path: Path,
) -> None:
    """A type alias has no JS export, and naming one breaks the whole page."""
    emitted = _emit_project(
        tmp_path,
        {
            "app.py": (
                "from pkg import LIMIT, Tone\ndef f(t: Tone):\n    return LIMIT\n"
            ),
            "pkg/__init__.py": (
                "from pkg.models import LIMIT, Tone\n__all__ = ['LIMIT', 'Tone']\n"
            ),
            "pkg/models.py": (
                "from typing import Literal\nTone = Literal['a']\nLIMIT = 3\n"
            ),
        },
    )
    assert "Tone" not in emitted["pkg.gen.js"]
    assert "LIMIT" in emitted["pkg.gen.js"]


@pytest.mark.parametrize(
    ("python", "js"),
    [
        ("next((x for x in v if x), None)", "[0] ?? null)"),
        ("isinstance(v, dict)", "v?.constructor === Object"),
        ("frozenset(v)", "new Set(v)"),
        ("print(v)", "console.log(v)"),
        ("v.extend([1])", "v.push(..."),
    ],
)
def test_python_idioms_reach_their_js_form(python: str, js: str) -> None:
    assert js in transpile_source(f"def f(v):\n    return {python}\n")


def test_a_background_task_is_the_started_coroutine() -> None:
    js = transpile_source(
        "import asyncio\n"
        "async def poll():\n    return 1\n"
        "def f():\n    asyncio.ensure_future(poll())\n"
    )
    assert "Promise.resolve(poll())" in js


def test_native_error_is_importable_from_where_it_is_declared() -> None:
    js = transpile_source(
        "from tempestweb.native.dispatch import NativeError\n"
        "def f():\n"
        "    try:\n        return 1\n"
        "    except NativeError:\n        return 2\n"
    )
    assert '"NativeError"' in js
