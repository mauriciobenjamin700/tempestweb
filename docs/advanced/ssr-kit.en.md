# SSR pages — `tempestweb.ssr_kit`

[Static SSR](ssr.md) turns a widget tree into HTML. `tempestweb.ssr_kit` brings the
pieces to build that tree: pages, components, forms generated from a Pydantic schema
and a typed stylesheet.

Use it for pages the server returns ready to read: an internal panel, a signup, a
landing page. You write no template and no CSS file.

!!! warning "Not the same as `tempestweb.components`"
    `Card`, `DataTable` and `NavItem` also exist in `tempestweb.components` or
    `tempestweb.presets`. Those are for **interactive** apps (Modes A, B and C).
    The ones here only emit HTML with class names, with no handlers.

## A complete example

Install the `server` extra, which brings FastAPI and uvicorn:

```bash
pip install "tempestweb[server]"
```

Save it as `main.py`:

```python
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from tempest_core import Widget
from tempestweb.html import render_document
from tempestweb.ssr_kit import app_stylesheet
from tempestweb.ssr_kit.components import Card, DataTable, NavBar, NavItem
from tempestweb.ssr_kit.css import StyleSheet, make_css_router, stylesheet_links
from tempestweb.ssr_kit.forms import form_for
from tempestweb.ssr_kit.layout import Shell
from tempestweb.ssr_kit.pages import Page

SHEET: StyleSheet = app_stylesheet()
CSS_URL: str = SHEET.url("/static/app.css")

app: FastAPI = FastAPI()
app.include_router(make_css_router(SHEET, path="/static/app.css"))


class User(BaseModel):
    """A row of the listing."""

    name: str = Field(title="Name")
    active: bool = Field(title="Active")


class UserFilter(BaseModel):
    """The search form."""

    q: str = Field(default="", title="Name", max_length=80)


USERS: list[User] = [User(name="Ana", active=True), User(name="Bruno", active=False)]


class BasePage(Page):
    """What every page shares."""

    title_suffix = " · Panel"
    stylesheets = (CSS_URL,)

    def shell(self, body: Widget) -> Widget:
        """Wrap the content in the navigation bar."""
        nav = NavBar(items=[NavItem(label="Users", href="/")], active_href="/")
        return Shell(header=nav, children=[body])


class UsersPage(BasePage):
    """The user listing."""

    q: str
    users: list[User]

    def body(self) -> Widget:
        """Build the content of this page."""
        search = form_for(
            UserFilter,
            action="/",
            method="get",
            values={"q": self.q},
            submit_label="Search",
        )
        table = DataTable(rows=self.users, row_schema=User)
        return Card(title=self.title, children=[search, table])


def respond(page: Page) -> HTMLResponse:
    """Render a page into a full HTML document."""
    head = stylesheet_links(*page.stylesheets) + page.head
    return HTMLResponse(render_document(page, title=page.document_title(), head=head))


@app.get("/")
async def users(q: str = "") -> HTMLResponse:
    """List the users whose name contains the search text."""
    found = [user for user in USERS if q.lower() in user.name.lower()]
    return respond(UsersPage(title="Users", q=q, users=found))
```

Run it and open <http://127.0.0.1:8000>:

```bash
uvicorn main:app
```

## Pages

A page is a class with typed fields. You implement `body()`. The `shell()` of the base
class wraps the content, so every page inherits the same header.

`document_title()` joins `title` and `title_suffix`. `stylesheets` and `head` are class
attributes: the function that builds the document reads both, like `respond` in the
example.

For a failed request, use `ErrorPage.from_error(status_code=404, detail="User not
found")`.

## Forms

`form_for` reads the schema and picks a control for each field:

| Field | Control |
| --- | --- |
| `str` | `<input type="text">` |
| `str` with `max_length` above 255 | `<textarea>` |
| `int`, `float`, `Decimal` | `<input type="number">` |
| `bool` | `<input type="checkbox">` |
| `Enum`, `Literal` | `<select>` |
| `date`, `datetime`, `time` | the date or time `<input>` |
| `UploadFile` | `<input type="file">`, with the right `enctype` on the `<form>` |

The field title becomes the label, the description becomes the hint and the constraints
become attributes such as `maxlength` and `min`.

Change a field with `json_schema_extra`:

```python
from pydantic import BaseModel, Field

from tempestweb.html import render_to_html
from tempestweb.ssr_kit.forms import form_for


class Article(BaseModel):
    """An article form."""

    body: str = Field(json_schema_extra={"ui": {"control": "textarea", "rows": 12}})


html: str = render_to_html(
    form_for(Article, action="/articles", errors={"body": ["Write something"]})
)
```

`values` and `errors` rebuild the form after an invalid submission, keeping what the
person typed.

!!! note "Reading the submission is the server's job"
    `ssr_kit` only draws the form. Validate the request body with the same schema. On
    FastAPI, `parse_form` from `tempest-fastapi-sdk` does it and returns `values` and
    `errors` ready to use.

## CSS

`app_stylesheet()` joins the color and spacing tokens (light and dark), the forms and
the components. Add your own rules with `extra`:

```python
from tempestweb.ssr_kit import app_stylesheet
from tempestweb.ssr_kit.css import Media, Rule, StyleSheet, ThemeTokens

theme: ThemeTokens = ThemeTokens()
mine: StyleSheet = StyleSheet(
    reset=False,
    rules=[
        Rule(".hero", declarations={"padding": theme.space("md")}),
        Media.min_width(768, [Rule(".hero", declarations={"padding": "48px"})]),
    ],
)
sheet: StyleSheet = app_stylesheet(theme=theme, extra=mine)
```

`sheet.url(...)` puts a version computed from the content in the URL. `make_css_router`
answers that URL with a one-year cache, and the URL changes when the CSS changes.

!!! info "Only the route needs FastAPI"
    `make_css_router` and `css_response` need the `server` extra. Everything else works
    with just `pip install tempestweb`. Without the route, write `sheet.to_css()` to a
    file.

## Typed attributes

`htmx()`, `aria()`, `data()` and `confirm()` return the dictionary you would pass as
`attrs`:

```python
from tempest_core import Button
from tempestweb.ssr_kit.attributes import aria, htmx

button: Button = Button(
    label="Save",
    attrs={**htmx(post="/tasks", target="#tasks"), **aria(label="Save task")},
)
```

`confirm("Remove it?")` only writes the `data-confirm` attribute. The page needs a
script that reads it and asks the question.

## Recap

- `Page` describes the screen; `shell()` holds what they all share.
- `form_for` generates the form from the schema that already validates the request.
- `app_stylesheet()` gives the whole look, and `extra` adds yours.
- `render_document` turns it all into HTML. Only the CSS route needs FastAPI.
