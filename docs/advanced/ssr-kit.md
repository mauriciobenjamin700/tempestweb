# Páginas SSR — `tempestweb.ssr_kit`

O [SSR estático](ssr.md) transforma uma árvore de widgets em HTML. O
`tempestweb.ssr_kit` traz as peças para montar essa árvore: páginas, componentes,
formulários gerados de um schema Pydantic e uma folha de estilo tipada.

Use para páginas que o servidor devolve prontas: painel interno, cadastro,
landing. Você não escreve template nem arquivo CSS.

!!! warning "Não confunda com `tempestweb.components`"
    `Card`, `DataTable` e `NavItem` também existem em `tempestweb.components` ou
    `tempestweb.presets`. Aqueles são para apps **interativos** (Modos A, B e C).
    Os daqui só emitem HTML com nomes de classe, sem handler.

## Um exemplo completo

Instale o extra `server`, que traz o FastAPI e o uvicorn:

```bash
pip install "tempestweb[server]"
```

Salve como `main.py`:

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

    name: str = Field(title="Nome")
    active: bool = Field(title="Ativo")


class UserFilter(BaseModel):
    """The search form."""

    q: str = Field(default="", title="Nome", max_length=80)


USERS: list[User] = [User(name="Ana", active=True), User(name="Bruno", active=False)]


class BasePage(Page):
    """What every page shares."""

    title_suffix = " · Painel"
    stylesheets = (CSS_URL,)

    def shell(self, body: Widget) -> Widget:
        """Wrap the content in the navigation bar."""
        nav = NavBar(items=[NavItem(label="Usuários", href="/")], active_href="/")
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
            submit_label="Buscar",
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
    return respond(UsersPage(title="Usuários", q=q, users=found))
```

Rode e abra <http://127.0.0.1:8000>:

```bash
uvicorn main:app
```

## Páginas

Uma página é uma classe com campos tipados. Você implementa `body()`. O `shell()`
da classe base envolve o conteúdo, então todas as páginas herdam o mesmo topo.

`document_title()` junta `title` e `title_suffix`. `stylesheets` e `head` são
atributos de classe: a função que monta o documento lê os dois, como o `respond`
do exemplo.

Para uma requisição que falhou, use `ErrorPage.from_error(status_code=404,
detail="Usuário não encontrado")`.

## Formulários

`form_for` lê o schema e escolhe o controle de cada campo:

| Campo | Controle |
| --- | --- |
| `str` | `<input type="text">` |
| `str` com `max_length` acima de 255 | `<textarea>` |
| `int`, `float`, `Decimal` | `<input type="number">` |
| `bool` | `<input type="checkbox">` |
| `Enum`, `Literal` | `<select>` |
| `date`, `datetime`, `time` | o `<input>` de data ou hora |
| `UploadFile` | `<input type="file">`, com o `enctype` certo no `<form>` |

O título do campo vira o rótulo, a descrição vira a dica e as restrições viram
atributos como `maxlength` e `min`.

Mude um campo com `json_schema_extra`:

```python
from pydantic import BaseModel, Field

from tempestweb.html import render_to_html
from tempestweb.ssr_kit.forms import form_for


class Article(BaseModel):
    """An article form."""

    body: str = Field(json_schema_extra={"ui": {"control": "textarea", "rows": 12}})


html: str = render_to_html(
    form_for(Article, action="/articles", errors={"body": ["Escreva um texto"]})
)
```

`values` e `errors` remontam o formulário depois de um envio inválido, com o que a
pessoa digitou.

!!! note "Ler o envio é com o servidor"
    O `ssr_kit` só desenha o formulário. Valide o corpo da requisição com o mesmo
    schema. No FastAPI, o `parse_form` do `tempest-fastapi-sdk` faz isso e devolve
    `values` e `errors` prontos.

## CSS

`app_stylesheet()` junta os tokens de cor e espaço (claro e escuro), os
formulários e os componentes. Acrescente as suas regras com `extra`:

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

`sheet.url(...)` põe na URL uma versão calculada do conteúdo. O `make_css_router`
responde essa URL com cache de um ano, e a URL muda quando o CSS muda.

!!! info "Só a rota precisa do FastAPI"
    `make_css_router` e `css_response` pedem o extra `server`. O resto funciona só
    com `pip install tempestweb`. Sem a rota, grave `sheet.to_css()` num arquivo.

## Atributos tipados

`htmx()`, `aria()`, `data()` e `confirm()` devolvem o dicionário que você passaria
em `attrs`:

```python
from tempest_core import Button
from tempestweb.ssr_kit.attributes import aria, htmx

button: Button = Button(
    label="Salvar",
    attrs={**htmx(post="/tasks", target="#tasks"), **aria(label="Salvar tarefa")},
)
```

`confirm("Remover?")` só grava o atributo `data-confirm`. A página precisa de um
script que leia o atributo e faça a pergunta.

## Recapitulando

- `Page` descreve a tela; `shell()` guarda o que todas têm em comum.
- `form_for` gera o formulário do schema que já valida a requisição.
- `app_stylesheet()` dá o visual inteiro, e `extra` acrescenta o seu.
- `render_document` transforma tudo em HTML. Só a rota do CSS precisa do FastAPI.
