"""Tests for the block schema, and for reading text out of unfinished JSON."""

import json

import pytest

from gen_ui.blocks import BlockAnswer, read_text
from tests.fakes import write_answer


def test_schema_has_no_const() -> None:
    """Block types are an enum, because Gemini ignores const."""
    schema = BlockAnswer.model_json_schema()
    assert schema["$defs"]["BlockType"]["enum"] == ["message"]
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
    ],
)
def test_no_text_without_a_message(answer: str) -> None:
    """Plain text, an unfinished or unknown type and a missing text give nothing."""
    assert read_text(answer) == ""
