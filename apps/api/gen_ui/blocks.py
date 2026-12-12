"""The blocks the model answers in, and the text inside them."""

from enum import StrEnum

from pydantic import BaseModel
from pydantic_core import from_json


# An enum, not a Literal: Pydantic writes that as const, which Gemini ignores.
class BlockType(StrEnum):
    """What a block is."""

    MESSAGE = "message"


class Block(BaseModel):
    """One piece of the answer."""

    type: BlockType
    text: str


class BlockAnswer(BaseModel):
    """The final answer, in reading order."""

    blocks: list[Block]


def read_text(answer_json: str) -> str:
    """Return the message text in an answer, which may still be streaming.

    Args:
        answer_json: The answer's JSON so far.

    Returns:
        The text of the message blocks, with a blank line between them. It only
        grows as more JSON arrives. Empty when the answer is not JSON.
    """
    try:
        answer = from_json(answer_json, allow_partial="trailing-strings")
    except ValueError:
        return ""
    blocks = answer.get("blocks", []) if isinstance(answer, dict) else []
    return "\n\n".join(
        block["text"]
        for block in blocks
        if block.get("type") == BlockType.MESSAGE and block.get("text")
    )
