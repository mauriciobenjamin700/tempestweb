"""Forms generated from Pydantic schemas.

The schema that already validates the request also describes the form:
field names, types, defaults, constraints, titles and descriptions. This
package renders that description as accessible HTML, so the form and the
model can never drift apart.

:func:`form_for` renders a ``<form>`` in one call. :func:`form_spec_for` and
:func:`fields_for` expose the generated form as plain data — patch a label,
drop a field, reorder — before :func:`render_form` turns it into widgets.

Reading the submission back belongs to the server. Validate the body with the
same schema and pass the raw values and the messages back to :func:`form_for`
to re-render the page with nothing lost.

Example:
    ```python
    from pydantic import BaseModel, Field

    from tempestweb.html import render_to_html
    from tempestweb.ssr_kit.forms import form_for


    class SignupSchema(BaseModel):
        email: str
        password: str = Field(min_length=8)


    html: str = render_to_html(
        form_for(
            SignupSchema,
            action="/signup",
            values={"email": "ana@example.com"},
            errors={"password": ["Mínimo de 8 caracteres"]},
        )
    )
    ```
"""

from __future__ import annotations

from tempestweb.ssr_kit.forms.introspect import (
    UnsupportedFieldError as UnsupportedFieldError,
)
from tempestweb.ssr_kit.forms.introspect import fields_for as fields_for
from tempestweb.ssr_kit.forms.introspect import form_spec_for as form_spec_for
from tempestweb.ssr_kit.forms.render import form_for as form_for
from tempestweb.ssr_kit.forms.render import render_field as render_field
from tempestweb.ssr_kit.forms.render import render_form as render_form
from tempestweb.ssr_kit.forms.spec import Control as Control
from tempestweb.ssr_kit.forms.spec import FieldSpec as FieldSpec
from tempestweb.ssr_kit.forms.spec import FormClasses as FormClasses
from tempestweb.ssr_kit.forms.spec import FormSpec as FormSpec
from tempestweb.ssr_kit.forms.spec import SelectOption as SelectOption
from tempestweb.ssr_kit.forms.styles import form_stylesheet as form_stylesheet

__all__: list[str] = [
    "Control",
    "FieldSpec",
    "FormClasses",
    "FormSpec",
    "SelectOption",
    "UnsupportedFieldError",
    "fields_for",
    "form_for",
    "form_spec_for",
    "form_stylesheet",
    "render_field",
    "render_form",
]
