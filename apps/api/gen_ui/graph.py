"""The graph on the board, and the changes the model's blocks make to it."""

import re
import secrets
from typing import Literal

from pydantic import BaseModel, Field

from agent.models import JsonObject

from .blocks import (
    AddCharacter,
    AddRelation,
    GraphBlock,
    RemoveCharacter,
    RemoveRelation,
    UpdateCharacter,
    UpdateRelation,
)


class Character(BaseModel):
    """A card on the board."""

    name: str
    role: str | None = None
    image: str | None = None

    def __str__(self) -> str:
        """Write the character without its photo, whose URL the model never sees."""
        return f"{self.name or 'unnamed'} ({self.role or 'no role'})"


class Relation(BaseModel):
    """A line between two cards. The source and target are character ids."""

    source: str
    target: str
    label: str | None = None


class GraphState(BaseModel):
    """The characters and relations, by id. The panel and the agent share it."""

    characters: dict[str, Character] = Field(default_factory=dict)
    relations: dict[str, Relation] = Field(default_factory=dict)

    def __str__(self) -> str:
        """Write the graph as short lines with ids, for the model to read."""
        characters = [
            f"- {character_id}: {character}{'' if character.image else ', no photo'}"
            for character_id, character in self.characters.items()
        ]
        relations = [
            f"- {relation_id}: {self.write_relation(relation)}"
            for relation_id, relation in self.relations.items()
        ]
        return "\n".join(
            [
                "Characters in the graph:",
                *(characters or ["none"]),
                "Relations in the graph:",
                *(relations or ["none"]),
            ]
        )

    def write_relation(self, relation: Relation) -> str:
        """Write a relation with names, such as "Hank -- chases --> Walter"."""
        source = self.characters[relation.source].name or "unnamed"
        target = self.characters[relation.target].name or "unnamed"
        return f"{source} -- {relation.label or 'no label'} --> {target}"


class Change(BaseModel):
    """One item of an edit. An added one has no before, a removed one no after."""

    id: str
    before: Character | Relation | None = None
    after: Character | Relation | None = None


class Edit(BaseModel):
    """One edit of the board, such as removing a card and its relations."""

    by: Literal["user", "agent"]
    changes: list[Change]


def describe_edits(edits: list[Edit], graph: GraphState) -> list[str]:
    """Say what each edit changed, for the model to read.

    Args:
        edits: The edits, oldest first.
        graph: The graph after them.

    Returns:
        One line per edit, such as "The user removed Hank (no role)". An edit
        the model can't see, such as a new photo, has none.
    """
    # Relations use the newest names, also of characters that are gone.
    characters = {
        change.id: item
        for edit in edits
        for change in edit.changes
        for item in (change.before, change.after)
        if isinstance(item, Character)
    }
    named = GraphState(characters=characters | graph.characters)

    lines = []
    for edit in edits:
        changes = [text for c in edit.changes if (text := _write_change(c, named))]
        if changes:
            who = "The user" if edit.by == "user" else "You"
            lines.append(f"{who} {'; '.join(changes)}")
    return lines


def _write_change(change: Change, named: GraphState) -> str:
    """Write a change, or nothing if the model can't see it.

    Args:
        change: The change.
        named: A graph with every character the change may name.

    Returns:
        The change, such as "added Hank (no role)".
    """
    before, after = (
        named.write_relation(item) if isinstance(item, Relation) else str(item)
        for item in (change.before, change.after)
    )
    if change.before is None:
        return f"added {after}"
    if change.after is None:
        return f"removed {before}"
    return f"changed {before} to {after}" if before != after else ""


class BlockSkipped(Exception):
    """The graph cannot take a block. The message says why."""


def apply_block(graph: GraphState, block: GraphBlock) -> list[JsonObject]:
    """Change the graph as a block says.

    Args:
        graph: The graph to change.
        block: The model's edit.

    Returns:
        The same change as JSON Patch operations. Empty if nothing changed.

    Raises:
        BlockSkipped: The block names an item that is not in the graph, or adds
            a second relation from one character to another.
    """
    match block:
        case AddCharacter():
            if _find_character(graph, block.name):
                return []
            character = Character(name=block.name, role=block.role)
            character_id = _make_id(block.name)
            graph.characters[character_id] = character
            value = character.model_dump(exclude_none=True)
            return [_set_value(f"/characters/{character_id}", value)]

        case AddRelation():
            relation = Relation(
                source=get_character_id(graph, block.source),
                target=get_character_id(graph, block.target),
                label=block.label,
            )
            _check_no_relation(graph, relation.source, relation.target)
            relation_id = _make_id(block.label)
            graph.relations[relation_id] = relation
            value = relation.model_dump(exclude_none=True)
            return [_set_value(f"/relations/{relation_id}", value)]

        case UpdateCharacter():
            character_id = get_character_id(graph, block.id)
            changes = block.model_dump(include={"name", "role"}, exclude_none=True)
            for field, value in changes.items():
                setattr(graph.characters[character_id], field, value)
            return [
                _set_value(f"/characters/{character_id}/{field}", value)
                for field, value in changes.items()
            ]

        case UpdateRelation():
            _get_relation(graph, block.id).label = block.label
            return [_set_value(f"/relations/{block.id}/label", block.label)]

        case RemoveCharacter():
            character_id = get_character_id(graph, block.id)
            relation_ids = [
                relation_id
                for relation_id, relation in graph.relations.items()
                if character_id in (relation.source, relation.target)
            ]
            for relation_id in relation_ids:
                del graph.relations[relation_id]
            del graph.characters[character_id]
            paths = [f"/relations/{relation_id}" for relation_id in relation_ids]
            paths.append(f"/characters/{character_id}")
            return [{"op": "remove", "path": path} for path in paths]

        case RemoveRelation():
            _get_relation(graph, block.id)
            del graph.relations[block.id]
            return [{"op": "remove", "path": f"/relations/{block.id}"}]


def _find_character(graph: GraphState, name_or_id: str) -> str | None:
    """Return the id of a character.

    The model also makes up ids from names, such as "walter-white", so names
    match once both are written that way.

    Args:
        graph: The graph to look in.
        name_or_id: What the model called the character.

    Returns:
        The id, or None if no character matches.
    """
    if name_or_id in graph.characters:
        return name_or_id
    slug = _make_slug(name_or_id)
    for character_id, character in graph.characters.items():
        if _make_slug(character.name) == slug:
            return character_id
    return None


def get_character_id(graph: GraphState, name_or_id: str) -> str:
    """Return the id of a character, or raise BlockSkipped."""
    character_id = _find_character(graph, name_or_id)
    if character_id is None:
        raise BlockSkipped(f"No character {name_or_id!r} in the graph.")
    return character_id


def _check_no_relation(graph: GraphState, source: str, target: str) -> None:
    """Raise BlockSkipped if a relation already goes from source to target."""
    for relation_id, relation in graph.relations.items():
        if (relation.source, relation.target) == (source, target):
            written = graph.write_relation(relation)
            raise BlockSkipped(f"Relation {relation_id!r} is there: {written}.")


def _get_relation(graph: GraphState, relation_id: str) -> Relation:
    """Return a relation, or raise BlockSkipped."""
    if relation_id not in graph.relations:
        raise BlockSkipped(f"No relation {relation_id!r} in the graph.")
    return graph.relations[relation_id]


def _set_value(path: str, value: JsonObject | str) -> JsonObject:
    """Build the operation that sets a value. Add also replaces what is there."""
    return {"op": "add", "path": path, "value": value}


def _make_slug(text: str) -> str:
    """Write text like an id, such as "walter-white"."""
    return re.sub(r"\W+", "-", text.casefold()).strip("-")


def _make_id(text: str) -> str:
    """Make a new id that is readable, such as "walter-white-3f2a9c"."""
    return f"{_make_slug(text)}-{secrets.token_hex(3)}"
