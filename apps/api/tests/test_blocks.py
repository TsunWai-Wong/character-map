"""Tests for the block schema, and for reading text out of unfinished JSON."""

import json

import pytest

from gen_ui.blocks import BlockAnswer, read_text
from tests.fakes import write_answer


def test_schema_has_no_const() -> None:
    """Each block's type is an enum, because Gemini ignores const."""
    schema = BlockAnswer.model_json_schema()
    types = [block["properties"]["type"]["enum"] for block in schema["$defs"].values()]
    assert sorted(types) == [
        ["add_character"],
        ["add_group"],
        ["add_photos"],
        ["add_relation"],
        ["message"],
        ["remove_character"],
        ["remove_group"],
        ["remove_relation"],
        ["update_character"],
        ["update_group"],
        ["update_relation"],
    ]
    assert '"const"' not in json.dumps(schema)


def test_text_only_grows() -> None:
    """Cut at any character, the text starts with what was read before."""
    answer = write_answer('Say "hi"\n😀', "Bye.")
    text = ""
    for end in range(len(answer) + 1):
        longer = read_text(answer[:end])
        assert longer.startswith(text)
        text = longer
    assert text == 'Say "hi"\n😀\n\nBye.'


@pytest.mark.parametrize(
    "answer",
    [
        "",
        "Jonas.",
        "12 characters",
        '{"blocks": [{"type": "mess',
        '{"blocks": [{"type": "add_character", "text": "Jonas"}]}',
        '{"blocks": [{"type": "message"}]}',
        '{"blocks": [{"type": "message", "text": 5}]}',
    ],
)
def test_no_text_without_a_message(answer: str) -> None:
    """Plain text, an unfinished or unknown type and a missing text give nothing."""
    assert read_text(answer) == ""
