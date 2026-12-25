"""Tests for the file controls of a generated form."""

from __future__ import annotations

import pytest
from fastapi import UploadFile
from pydantic import BaseModel, Field

from tempestweb.html import render_to_html
from tempestweb.ssr_kit.forms import (
    UnsupportedFieldError,
    fields_for,
    form_for,
    form_spec_for,
)


class AvatarSchema(BaseModel):
    """A text field next to a required upload and an optional batch."""

    title: str = Field(min_length=3)
    avatar: UploadFile = Field(json_schema_extra={"ui": {"accept": "image/*"}})
    attachments: list[UploadFile] = Field(default_factory=list)


def test_upload_annotation_renders_a_file_control() -> None:
    specs = {spec.name: spec for spec in fields_for(AvatarSchema)}
    assert specs["avatar"].control == "file"
    assert specs["avatar"].accept == "image/*"
    assert specs["avatar"].multiple is False
    assert specs["attachments"].control == "file"
    assert specs["attachments"].multiple is True


def test_file_control_switches_the_enctype() -> None:
    html = render_to_html(form_for(AvatarSchema, action="/avatar"))
    assert 'enctype="multipart/form-data"' in html
    assert 'type="file" accept="image/*"' in html
    assert 'name="attachments"' in html
    assert 'multiple="multiple"' in html
    assert form_spec_for(AvatarSchema, action="/avatar").multipart is True


def test_explicit_enctype_wins() -> None:
    html = render_to_html(
        form_for(AvatarSchema, action="/avatar", attrs={"enctype": "text/plain"}),
    )
    assert 'enctype="text/plain"' in html
    assert "multipart/form-data" not in html


def test_forms_without_files_carry_no_enctype() -> None:
    class PlainSchema(BaseModel):
        """No upload at all."""

        title: str

    assert "enctype" not in render_to_html(form_for(PlainSchema, action="/x"))


def test_control_override_renders_a_file_control() -> None:
    class ForcedSchema(BaseModel):
        """A field marked as a file control by its ui block."""

        document: UploadFile | None = Field(
            default=None,
            json_schema_extra={
                "ui": {"control": "file", "accept": ".pdf", "multiple": True},
            },
        )

    spec = fields_for(ForcedSchema)[0]
    assert (spec.control, spec.accept, spec.multiple) == ("file", ".pdf", True)


def test_bytes_fields_are_still_rejected() -> None:
    class RawSchema(BaseModel):
        """Raw bytes have no form control."""

        payload: bytes

    with pytest.raises(UnsupportedFieldError, match="UploadFile"):
        fields_for(RawSchema)
