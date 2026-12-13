"""The blocks the model answers in, and how to read them while they stream."""

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic_core import from_json

from agent.models import JsonObject

GroupColor = Literal["blue", "green", "purple", "gold", "pink", "teal", "red", "brown"]


def _write_type_as_enum(schema: JsonObject) -> None:
    """Swap the const of a block's type for an enum, because Gemini ignores const."""
    block_type = schema["properties"]["type"]
    block_type["enum"] = [block_type.pop("const")]


class Block(BaseModel):
    """One piece of the answer. The docstrings below reach the model."""

    model_config = ConfigDict(json_schema_extra=_write_type_as_enum)


class MessageBlock(Block):
    """Text the user reads in the chat."""

    type: Literal["message"]
    text: str


class AddCharacter(Block):
    """Add a character to the graph."""

    type: Literal["add_character"]
    name: str
    role: str | None = None


class AddRelation(Block):
    """Relate two characters that are in the graph, from source to target."""

    type: Literal["add_relation"]
    source: str
    target: str
    label: str


class AddPhotos(Block):
    """Look up photos for the characters with these ids that have none."""

    type: Literal["add_photos"]
    ids: list[str]


class UpdateCharacter(Block):
    """Change the name or the role of the character with this id."""

    type: Literal["update_character"]
    id: str
    name: str | None = None
    role: str | None = None


class UpdateRelation(Block):
    """Change the label of the relation with this id."""

    type: Literal["update_relation"]
    id: str
    label: str


class RemoveCharacter(Block):
    """Ask the user to remove the character with this id, and its relations."""

    type: Literal["remove_character"]
    id: str


class RemoveRelation(Block):
    """Remove the relation with this id."""

    type: Literal["remove_relation"]
    id: str


class AddGroup(Block):
    """Group characters that are in the graph. One can be in several groups."""

    type: Literal["add_group"]
    name: str
    members: list[str]
    color: GroupColor | None = None


class UpdateGroup(Block):
    """Change the name, the color or some members of the group with this id."""

    type: Literal["update_group"]
    id: str
    name: str | None = None
    color: GroupColor | None = None
    add_members: list[str] = []
    remove_members: list[str] = []


class RemoveGroup(Block):
    """Ask the user to remove the group with this id. Its characters stay."""

    type: Literal["remove_group"]
    id: str


GraphBlock = (
    AddCharacter
    | AddRelation
    | UpdateCharacter
    | UpdateRelation
    | RemoveCharacter
    | RemoveRelation
    | AddGroup
    | UpdateGroup
    | RemoveGroup
)


class BlockAnswer(BaseModel):
    """The final answer, in reading order."""

    blocks: list[MessageBlock | GraphBlock | AddPhotos]


def read_blocks(answer_json: str) -> list[JsonObject]:
    """Return the blocks in an answer, which may still be streaming.

    Args:
        answer_json: The answer's JSON so far.

    Returns:
        The blocks, unchecked. The last one may be unfinished. Empty when the
        answer is not JSON.
    """
    try:
        answer = from_json(answer_json, allow_partial="trailing-strings")
    except ValueError:
        return []
    return answer.get("blocks", []) if isinstance(answer, dict) else []


def read_text(answer_json: str) -> str:
    """Return the message text in an answer, which may still be streaming.

    Args:
        answer_json: The answer's JSON so far.

    Returns:
        The text of the message blocks, with a blank line between them. It only
        grows as more JSON arrives.
    """
    texts = [
        block.get("text")
        for block in read_blocks(answer_json)
        if block.get("type") == "message"
    ]
    return "\n\n".join(text for text in texts if text and isinstance(text, str))
