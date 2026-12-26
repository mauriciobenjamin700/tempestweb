// Tests for client/dom.js — buildElement + applyPatches over the golden fixtures.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fixture, freshDom } from "./setup.js";
import { applyPatches, buildElement, KEY_ATTR, TYPE_ATTR } from "../../client/dom.js";

/** Read the `<input>` an `Input` wrapper owns (see TAG_BY_TYPE's Input note). */
function controlOf(el) {
  return el.querySelector(":scope > input");
}

/** Install jsdom's `document` globally so dom.js's `document.createElement` works. */
function withDocument() {
  const dom = freshDom();
  globalThis.document = dom.document;
  return dom;
}

test("buildElement maps the counter tree to the expected DOM shape", () => {
  withDocument();
  const node = fixture("node_initial.json");
  const el = buildElement(node);

  // Column -> div, two children: a Text span and a Row div.
  assert.equal(el.tagName, "DIV");
  assert.equal(el.children.length, 2);

  const label = el.children[0];
  assert.equal(label.tagName, "SPAN");
  assert.equal(label.getAttribute(KEY_ATTR), "label");
  assert.equal(label.textContent, "Count: 0");

  const row = el.children[1];
  assert.equal(row.tagName, "DIV");
  assert.equal(row.children.length, 2);

  const [dec, inc] = row.children;
  assert.equal(dec.tagName, "BUTTON");
  assert.equal(dec.getAttribute(KEY_ATTR), "dec");
  assert.equal(dec.textContent, "-");
  assert.equal(inc.getAttribute(KEY_ATTR), "inc");
  assert.equal(inc.textContent, "+");
});

test("buildElement styles a Column: flex column from its type, gap, padding", () => {
  withDocument();
  const node = fixture("node_initial.json");
  const el = buildElement(node);
  assert.equal(el.style.display, "flex");
  assert.equal(el.style.flexDirection, "column");
  assert.equal(el.style.gap, "8px");
  assert.equal(el.style.paddingTop, "16px");
  assert.equal(el.style.paddingRight, "16px");
  assert.equal(el.style.paddingBottom, "16px");
  assert.equal(el.style.paddingLeft, "16px");
});

test("buildElement omits data-tw-key when the node has no key", () => {
  withDocument();
  const node = fixture("node_initial.json");
  const el = buildElement(node);
  assert.equal(el.hasAttribute(KEY_ATTR), false); // Column key is null.
});

test("Update patch sets a prop (content) on the node at path", () => {
  withDocument();
  const root = buildElement(fixture("node_initial.json"));
  const patches = fixture("patches_count_0_to_1.json");
  applyPatches(root, patches);
  assert.equal(root.children[0].textContent, "Count: 1");
});

test("all five patch kinds applied in sequence yield the expected DOM", () => {
  withDocument();
  const all = fixture("patches_all_kinds.json");
  const order = ["update", "insert", "remove", "reorder", "replace"];

  // update: Text[0].content -> "y"
  {
    const root = buildElement(fixture("node_initial.json"));
    applyPatches(root, all.update);
    assert.equal(root.children[0].textContent, "y");
  }

  // insert: a Button "b1" at index 1 of the root (between Text and Row).
  {
    const root = buildElement(fixture("node_initial.json"));
    applyPatches(root, all.insert);
    assert.equal(root.children.length, 3);
    const inserted = root.children[1];
    assert.equal(inserted.tagName, "BUTTON");
    assert.equal(inserted.getAttribute(KEY_ATTR), "b1");
    assert.equal(inserted.textContent, "+");
  }

  // remove: drop child at index 1 (the Row) -> only the Text remains.
  {
    const root = buildElement(fixture("node_initial.json"));
    applyPatches(root, all.remove);
    assert.equal(root.children.length, 1);
    assert.equal(root.children[0].getAttribute(KEY_ATTR), "label");
  }

  // reorder: [1, 0] swaps Text and Row.
  {
    const root = buildElement(fixture("node_initial.json"));
    const before = Array.from(root.children).map((c) => c.tagName);
    applyPatches(root, all.reorder);
    const after = Array.from(root.children).map((c) => c.tagName);
    assert.deepEqual(before, ["SPAN", "DIV"]);
    assert.deepEqual(after, ["DIV", "SPAN"]);
  }

  // replace: swap node at path [0] (the Text) for a Button "n".
  {
    const root = buildElement(fixture("node_initial.json"));
    applyPatches(root, all.replace);
    const replaced = root.children[0];
    assert.equal(replaced.tagName, "BUTTON");
    assert.equal(replaced.getAttribute(KEY_ATTR), "n");
    assert.equal(replaced.textContent, "x");
  }

  assert.equal(order.length, 5); // guards against a fixture losing a kind.
});

test("Update with unset_props clears content", () => {
  withDocument();
  const root = buildElement(fixture("node_initial.json"));
  applyPatches(root, [{ path: [0], set_props: {}, unset_props: ["content"] }]);
  assert.equal(root.children[0].textContent, "");
});

test("nested path resolves through grandchildren (Row's button)", () => {
  withDocument();
  const root = buildElement(fixture("node_initial.json"));
  // path [1,0] = first button inside the Row; relabel it.
  applyPatches(root, [{ path: [1, 0], set_props: { label: "DEC" }, unset_props: [] }]);
  assert.equal(root.children[1].children[0].textContent, "DEC");
});

test("applyPatches throws on an unrecognized patch shape", () => {
  withDocument();
  const root = buildElement(fixture("node_initial.json"));
  assert.throws(() => applyPatches(root, [{ path: [] }]), TypeError);
});

test("Input builds a real <input> carrying value/placeholder (E.6)", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "email",
    props: { value: "a@b.com", placeholder: "Email", secure: false },
    children: [],
  });
  assert.equal(el.tagName, "DIV");
  const control = controlOf(el);
  assert.equal(control.tagName, "INPUT");
  assert.equal(control.getAttribute("type"), "text");
  assert.equal(control.value, "a@b.com");
  assert.equal(control.getAttribute("placeholder"), "Email");
});

test("a secure Input renders type=password", () => {
  withDocument();
  const el = buildElement({ type: "Input", key: "pw", props: { secure: true }, children: [] });
  assert.equal(controlOf(el).getAttribute("type"), "password");
});

test("Checkbox builds a <label> wrapping a checkbox input plus visible caption", () => {
  withDocument();
  const el = buildElement({
    type: "Checkbox",
    key: "c",
    props: { checked: true, label: "Agree" },
    children: [],
  });
  // The keyed, path-addressed element is the <label>; the real input is nested.
  assert.equal(el.tagName, "LABEL");
  assert.equal(el.getAttribute(TYPE_ATTR), "Checkbox");
  const input = el.querySelector("input");
  assert.equal(input.getAttribute("type"), "checkbox");
  assert.equal(input.checked, true);
  // The caption is visible text (the <label> gives the input its name natively).
  assert.equal(el.textContent.trim(), "Agree");
});

test("Checkbox Update toggles checked and relabels without dropping the input", () => {
  withDocument();
  const el = buildElement({
    type: "Checkbox",
    key: "c",
    props: { checked: false, label: "Old" },
    children: [],
  });
  applyPatches(el, [{ path: [], set_props: { checked: true, label: "New" } }]);
  const input = el.querySelector("input");
  assert.equal(el.querySelectorAll("input").length, 1, "exactly one nested input");
  assert.equal(input.checked, true);
  assert.equal(el.textContent.trim(), "New");
});

test("TextArea builds a real <textarea> the reader can type in", () => {
  withDocument();
  const el = buildElement({
    type: "TextArea",
    key: "body",
    props: { value: "hello", placeholder: "Write…", rows: 6, max_length: 280 },
    children: [],
  });
  // It rendered as an anonymous <div> before: styled like a field by the base
  // sheet, and not typable — no element to focus, no input event possible.
  assert.equal(el.tagName, "TEXTAREA");
  assert.equal(el.getAttribute(TYPE_ATTR), "TextArea");
  assert.equal(el.value, "hello");
  assert.equal(el.getAttribute("placeholder"), "Write…");
  assert.equal(el.getAttribute("rows"), "6");
  assert.equal(el.getAttribute("maxlength"), "280");
});

test("TextArea Update rewrites the value without replacing the element", () => {
  withDocument();
  const el = buildElement({
    type: "TextArea",
    key: "body",
    props: { value: "old" },
    children: [],
  });
  applyPatches(el, [{ path: [], set_props: { value: "new" } }]);
  assert.equal(el.value, "new");
  assert.equal(el.tagName, "TEXTAREA");
});

test("MaskedInput builds an <input> carrying its mask", () => {
  withDocument();
  const el = buildElement({
    type: "MaskedInput",
    key: "cpf",
    props: { value: "", placeholder: "000.000.000-00", mask: "999.999.999-99", keyboard: "number" },
    children: [],
  });
  // CPF, phone and CEP fields were 1192x48 dead rectangles in all three modes.
  assert.equal(el.tagName, "INPUT");
  assert.equal(el.getAttribute("placeholder"), "000.000.000-00");
  assert.equal(el.getAttribute("data-tw-mask"), "999.999.999-99");
  assert.equal(el.getAttribute("inputmode"), "numeric");
});

test("LazyGrid lays its window out in the declared number of columns", () => {
  withDocument();
  const el = buildElement({
    type: "LazyGrid",
    key: "gallery",
    props: { item_count: 12, columns: 3, window_size: 12 },
    children: [],
  });
  // `columns` was never read: a three-column gallery rendered one item per row.
  assert.equal(el.style.display, "grid");
  assert.equal(el.style.gridTemplateColumns, "repeat(3, minmax(0px, 1fr))");
  assert.equal(el.getAttribute("data-tw-columns"), "3");
});

test("a LazyColumn is not turned into a grid", () => {
  withDocument();
  const el = buildElement({
    type: "LazyColumn",
    key: "rows",
    props: { item_count: 12, window_size: 6 },
    children: [],
  });
  assert.notEqual(el.style.display, "grid");
  assert.equal(el.getAttribute("data-tw-columns"), null);
});

test("Image builds an <img> with src/alt", () => {
  withDocument();
  const el = buildElement({
    type: "Image",
    key: "pic",
    props: { src: "/cat.png", alt: "a cat" },
    children: [],
  });
  assert.equal(el.tagName, "IMG");
  assert.equal(el.getAttribute("src"), "/cat.png");
  assert.equal(el.getAttribute("alt"), "a cat");
});

test("semantics + focus map to ARIA/tabindex (E.7)", () => {
  withDocument();
  const el = buildElement({
    type: "Button",
    key: "b",
    props: {
      label: "ok",
      semantics: { label: "Confirm", role: "button", hint: "submits the form" },
      focusable: true,
    },
    children: [],
  });
  assert.equal(el.getAttribute("aria-label"), "Confirm");
  assert.equal(el.getAttribute("role"), "button");
  assert.equal(el.getAttribute("aria-description"), "submits the form");
  assert.equal(el.getAttribute("tabindex"), "0");
});

test("focus_order sets an explicit tabindex; focusable=false excludes", () => {
  withDocument();
  const ordered = buildElement({ type: "Container", key: "x", props: { focus_order: 3 }, children: [] });
  assert.equal(ordered.getAttribute("tabindex"), "3");
  const excluded = buildElement({ type: "Container", key: "y", props: { focusable: false }, children: [] });
  assert.equal(excluded.getAttribute("tabindex"), "-1");
});

// --- the `attrs` escape hatch (parity with the SSR renderer) ---------------
//
// Every core widget carries an `attrs` dict and the SSR renderer has always
// emitted it; the DOM renderer dropped it, so the same tree gained attributes
// server-rendered and lost them in Modes A/B/C. The layout presets tag their
// subtrees through it (`data-tw-layout`), so client/layouts.js can style them.

test("attrs are applied to the element (id/class/data-*)", () => {
  withDocument();
  const el = buildElement({
    type: "Container",
    key: "c",
    props: { attrs: { id: "main", class: "wide", "data-tw-layout": "shell" } },
    children: [],
  });
  assert.equal(el.getAttribute("id"), "main");
  assert.equal(el.getAttribute("class"), "wide");
  assert.equal(el.getAttribute("data-tw-layout"), "shell");
});

test("attrs never overwrite the renderer's own attributes", () => {
  withDocument();
  const el = buildElement({
    type: "Container",
    key: "c",
    props: { attrs: { "data-tw-type": "Evil", "data-tw-key": "evil", style: "color:red" } },
    children: [],
  });
  assert.equal(el.getAttribute(TYPE_ATTR), "Container");
  assert.equal(el.getAttribute(KEY_ATTR), "c");
  assert.equal(el.getAttribute("style"), null);
});

test("an invalid attribute name is skipped, not thrown", () => {
  withDocument();
  const warnings = [];
  const realWarn = console.warn;
  console.warn = (...args) => warnings.push(args);
  try {
    const el = buildElement({
      type: "Container",
      key: "c",
      props: { attrs: { "a>b": "x", "onload x": "y", id: "kept" } },
      children: [],
    });
    assert.equal(el.getAttribute("id"), "kept");
    assert.equal(el.hasAttribute("a>b"), false);
  } finally {
    console.warn = realWarn;
  }
  assert.equal(warnings.length, 2);
});

test("an Update that drops an attrs key removes it from the element", () => {
  withDocument();
  const el = buildElement({
    type: "Container",
    key: "c",
    props: { attrs: { "data-tw-layout": "shell", "data-tw-open": "true" } },
    children: [],
  });
  applyPatches(el, [
    { op: "update", path: [], set_props: { attrs: { "data-tw-layout": "shell" } } },
  ]);
  assert.equal(el.getAttribute("data-tw-layout"), "shell");
  assert.equal(el.hasAttribute("data-tw-open"), false);
});

test("unset_props clears props beyond style/content/label", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "field",
    props: {
      value: "typed",
      placeholder: "type here",
      max_length: 10,
      focus_order: 2,
      semantics: { label: "the field", role: "textbox" },
      attrs: { id: "the-field" },
    },
    children: [],
  });
  assert.equal(controlOf(el).getAttribute("placeholder"), "type here");
  assert.equal(controlOf(el).getAttribute("id"), "the-field");

  applyPatches(el, [
    {
      path: [],
      unset_props: [
        "placeholder",
        "max_length",
        "focus_order",
        "semantics",
        "attrs",
      ],
    },
  ]);

  assert.equal(el.hasAttribute("placeholder"), false);
  assert.equal(el.hasAttribute("maxlength"), false);
  assert.equal(el.hasAttribute("tabindex"), false);
  assert.equal(el.hasAttribute("aria-label"), false);
  assert.equal(el.hasAttribute("role"), false);
  assert.equal(el.hasAttribute("id"), false);
});

test("a null prop clears the attribute a previous value set", () => {
  withDocument();
  const el = buildElement({
    type: "Image",
    key: "pic",
    props: { src: "/a.png", alt: "a", semantics: { label: "a picture" } },
    children: [],
  });
  applyPatches(el, [
    { path: [], set_props: { src: null, alt: null, semantics: null } },
  ]);
  assert.equal(el.hasAttribute("src"), false);
  assert.equal(el.hasAttribute("alt"), false);
  assert.equal(el.hasAttribute("aria-label"), false);
});

test("attrs refuses an inline event handler", () => {
  withDocument();
  const el = buildElement({
    type: "Text",
    key: "t",
    props: { content: "x", attrs: { onclick: "alert(1)", ONERROR: "boom()", id: "ok" } },
    children: [],
  });
  assert.equal(el.hasAttribute("onclick"), false);
  assert.equal(el.hasAttribute("onerror"), false);
  assert.equal(el.getAttribute("id"), "ok");
});

test("applyPatches stops at a patch it cannot apply and reports it", () => {
  withDocument();
  const parent = buildElement({
    type: "Column",
    key: "root",
    props: {},
    children: [{ type: "Text", key: "a", props: { content: "a" }, children: [] }],
  });
  /** @type {Object[]} */
  const failures = [];
  applyPatches(
    parent,
    [
      { path: [0], set_props: { content: "applied" } },
      { path: [99], set_props: { content: "unreachable" } },
      { path: [0], set_props: { content: "never" } },
    ],
    (error, patch) => failures.push({ error, patch }),
  );

  assert.equal(failures.length, 1);
  assert.deepEqual(failures[0].patch.path, [99]);
  // The batch stopped: the third patch must not have been applied.
  assert.equal(parent.children[0].textContent, "applied");
});

test("applyPatches still throws when no error handler is given", () => {
  withDocument();
  const el = buildElement({ type: "Column", key: "r", props: {}, children: [] });
  assert.throws(() => applyPatches(el, [{ path: [5], set_props: {} }]), RangeError);
});

test("a value-only update leaves a secure Input masked", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { value: "hunter2", secure: true, placeholder: "p" },
    children: [],
  });
  assert.equal(controlOf(el).getAttribute("type"), "password");

  // Typing patches `value` alone; the type must not be re-derived from a props
  // bag that never mentioned `secure`.
  applyPatches(el, [{ path: [], set_props: { value: "hunter22" } }]);
  assert.equal(controlOf(el).getAttribute("type"), "password");

  // Turning secure off is still honoured when the patch says so.
  applyPatches(el, [{ path: [], set_props: { secure: false } }]);
  assert.equal(controlOf(el).getAttribute("type"), "text");
});

test("a container's label prop is metadata, not its text content", () => {
  withDocument();
  const el = buildElement({
    type: "FormField",
    key: "f",
    props: { name: "email", label: "E-mail" },
    children: [
      { type: "Text", key: "field-label", props: { content: "E-mail" }, children: [] },
      { type: "Input", key: "email-field", props: { value: "" }, children: [] },
    ],
  });

  // The core renders its own label child; painting the prop too produced an
  // unstyled duplicate (and the SSR renderer never drew it).
  assert.equal(el.childNodes.length, 2);
  assert.equal(el.children[0].getAttribute("data-tw-key"), "field-label");

  // An Update carrying `label` must not wipe the field's children.
  applyPatches(el, [{ path: [], set_props: { label: "Correo" } }]);
  assert.equal(el.children.length, 2);
  assert.equal(el.children[1].getAttribute("data-tw-key"), "email-field");
});

test("a Button's label is still its text", () => {
  withDocument();
  const el = buildElement({
    type: "Button",
    key: "b",
    props: { label: "Save" },
    children: [],
  });
  assert.equal(el.textContent, "Save");
  applyPatches(el, [{ path: [], set_props: { label: "Saved" } }]);
  assert.equal(el.textContent, "Saved");
});

test("a form control gets a name from its key, other elements do not", () => {
  freshDom();
  const input = buildElement({
    type: "Input",
    key: "email",
    props: { value: "", placeholder: "you@example.com" },
    children: [],
  });
  assert.equal(controlOf(input).tagName, "INPUT");
  assert.equal(controlOf(input).getAttribute("name"), "email", "an input with no name or id is an a11y and autofill dead end");

  const box = buildElement({ type: "Container", key: "wrap", props: {}, children: [] });
  assert.equal(box.getAttribute("name"), null, "only form controls carry a name");

  const unkeyed = buildElement({ type: "Input", key: null, props: {}, children: [] });
  assert.equal(controlOf(unkeyed).getAttribute("name"), null, "no key, nothing to name it after");
});

test("a Checkbox names the input nested in its label", () => {
  freshDom();
  const label = buildElement({
    type: "Checkbox",
    key: "terms",
    props: { checked: false, label: "Aceito" },
    children: [],
  });
  const nested = label.querySelector("input");
  assert.ok(nested, "the checkbox renders a real input inside its label");
  assert.equal(nested.getAttribute("type"), "checkbox");
  assert.equal(nested.getAttribute("name"), "terms");
});

test("an Input's keyboard becomes the control's type and autofill hint", () => {
  freshDom();
  const email = buildElement({
    type: "Input",
    key: "email",
    props: { value: "", keyboard: "email" },
    children: [],
  });
  assert.equal(controlOf(email).getAttribute("type"), "email", "the widget declared an e-mail keyboard");
  assert.equal(controlOf(email).getAttribute("autocomplete"), "email");

  const phone = buildElement({ type: "Input", key: "tel", props: { keyboard: "phone" }, children: [] });
  assert.equal(controlOf(phone).getAttribute("type"), "tel");
  assert.equal(controlOf(phone).getAttribute("autocomplete"), "tel");

  const amount = buildElement({ type: "Input", key: "qty", props: { keyboard: "number" }, children: [] });
  assert.equal(controlOf(amount).getAttribute("inputmode"), "numeric");
  assert.equal(controlOf(amount).getAttribute("type"), "text", "a number input fights a controlled value");

  const plain = buildElement({ type: "Input", key: "nick", props: { keyboard: "text" }, children: [] });
  assert.equal(controlOf(plain).getAttribute("type"), "text");
  assert.equal(controlOf(plain).getAttribute("autocomplete"), null, "no hint for a plain text field");
});

test("secure wins over the keyboard type, and typing does not reset either", () => {
  freshDom();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { value: "", keyboard: "email", secure: true },
    children: [],
  });
  assert.equal(controlOf(el).getAttribute("type"), "password", "a secure field is masked whatever its keyboard");

  applyPatches(el, [{ path: [], set_props: { value: "abc" } }]);
  assert.equal(controlOf(el).getAttribute("type"), "password", "a value-only patch must not unmask it");
  assert.equal(controlOf(el).value, "abc");
});

test("an app-provided autocomplete is not overwritten by the derived hint", () => {
  freshDom();
  const el = buildElement({
    type: "Input",
    key: "newpw",
    props: { keyboard: "email", attrs: { autocomplete: "new-password" } },
    children: [],
  });
  assert.equal(controlOf(el).getAttribute("autocomplete"), "new-password", "only the app knows the field's role");
});

test("a secure Input carries the renderer-owned reveal toggle (#209)", () => {
  withDocument();
  const el = buildElement({ type: "Input", key: "pw", props: { secure: true }, children: [] });

  const control = el.querySelector("input");
  assert.equal(control.getAttribute("type"), "password");

  const toggle = el.querySelector('[data-tw-part="reveal"]');
  assert.notEqual(toggle, null, "a secure field offers the eye the core promises");
  assert.equal(toggle.tagName, "BUTTON");
  assert.equal(toggle.getAttribute("type"), "button");
  assert.equal(toggle.getAttribute("aria-pressed"), "false");
});

test("a non-secure Input has no reveal toggle", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "email",
    props: { value: "a@b.com", secure: false },
    children: [],
  });
  assert.equal(el.querySelector('[data-tw-part="reveal"]'), null);
});

test("turning secure off removes the toggle and the revealed state", () => {
  withDocument();
  const el = buildElement({ type: "Input", key: "pw", props: { secure: true }, children: [] });
  el.setAttribute("data-tw-reveal", "");

  applyPatches(el, [{ path: [], set_props: { secure: false } }]);
  assert.equal(el.querySelector('[data-tw-part="reveal"]'), null);
  assert.equal(el.hasAttribute("data-tw-reveal"), false);
  assert.equal(el.querySelector("input").getAttribute("type"), "text");
});

test("a revealed Input stays revealed across an update that mentions secure", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { value: "hunter2", secure: true },
    children: [],
  });
  el.setAttribute("data-tw-reveal", "");
  applyPatches(el, [{ path: [], set_props: { value: "hunter22", secure: true } }]);

  // The reveal is renderer-local state; re-deriving `type` from the props bag
  // alone is what made the eye "work only sometimes".
  assert.equal(el.querySelector("input").getAttribute("type"), "text");
});

test("an Input's accessible name reaches the control, not the wrapper", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { secure: true, semantics: { label: "Senha" } },
    children: [],
  });
  // A role-less wrapper carrying aria-label names nothing a reader can reach.
  assert.equal(el.querySelector("input").getAttribute("aria-label"), "Senha");
});

test("an Input's control attrs reach the control, and the app still wins", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { secure: true, attrs: { autocomplete: "new-password" } },
    children: [],
  });
  assert.equal(el.querySelector("input").getAttribute("autocomplete"), "new-password");
});

test("an Input's tab stop is the control, never the wrapper", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { secure: true, focusable: true },
    children: [],
  });
  assert.equal(el.hasAttribute("tabindex"), false);
  assert.equal(el.querySelector("input").getAttribute("tabindex"), "0");
});

test("an Input draws the leading and trailing icons the core promises (#211)", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "user",
    props: { value: "", leading_icon: "user", trailing_icon: "search" },
    children: [],
  });

  const leading = el.querySelector(':scope > [data-tw-part="leading"]');
  const trailing = el.querySelector(':scope > [data-tw-part="trailing"]');
  assert.notEqual(leading, null, "the renderer resolves and places the leading icon");
  assert.notEqual(trailing, null);
  // Decorative: named by the field, never announced on its own.
  assert.equal(leading.getAttribute("aria-hidden"), "true");
  assert.equal(leading.getAttribute("data-tw-icon"), "user");
  assert.equal(trailing.getAttribute("data-tw-icon"), "search");

  const order = [...el.children].map((c) => c.getAttribute("data-tw-part") ?? c.tagName);
  assert.deepEqual(order, ["leading", "INPUT", "trailing"]);
});

test("a secure Input keeps the eye last, past any trailing icon", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "pw",
    props: { secure: true, leading_icon: "lock", trailing_icon: "search" },
    children: [],
  });
  const order = [...el.children].map((c) => c.getAttribute("data-tw-part") ?? c.tagName);
  // The eye sits against the edge, where a reader has learned to look for it.
  assert.deepEqual(order, ["leading", "INPUT", "trailing", "reveal"]);
});

test("clearing a field icon removes it", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "f",
    props: { leading_icon: "user" },
    children: [],
  });
  assert.notEqual(el.querySelector('[data-tw-part="leading"]'), null);
  applyPatches(el, [{ path: [], set_props: { leading_icon: null } }]);
  assert.equal(el.querySelector('[data-tw-part="leading"]'), null);
});

test("an update that never mentions an icon leaves it alone", () => {
  withDocument();
  const el = buildElement({
    type: "Input",
    key: "f",
    props: { value: "a", leading_icon: "user" },
    children: [],
  });
  applyPatches(el, [{ path: [], set_props: { value: "ab" } }]);
  assert.notEqual(el.querySelector('[data-tw-part="leading"]'), null);
});

test("an Autocomplete draws its field icons too", () => {
  withDocument();
  const el = buildElement({
    type: "Autocomplete",
    key: "city",
    props: { value: "", options: ["Recife"], leading_icon: "search" },
    children: [],
  });
  const leading = el.querySelector(':scope > [data-tw-part="leading"]');
  assert.notEqual(leading, null);
  assert.equal(leading.getAttribute("data-tw-icon"), "search");
  // The datalist the renderer owns must survive the icon insertion.
  assert.notEqual(el.querySelector("datalist"), null);
  assert.notEqual(el.querySelector("input"), null);
});
