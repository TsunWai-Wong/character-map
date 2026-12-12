"""The graph on the board, and the changes the model's blocks make to it."""

import re
import secrets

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
        """Write the character without its photo, which the model never sees."""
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
            f"- {character_id}: {character}"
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


def describe_changes(before: GraphState, after: GraphState) -> list[str]:
    """Say what changed from one graph to the next, for the model to read.

    Relations that went away with a character are left out.

    Args:
        before: The older graph.
        after: The newer graph.

    Returns:
        One line per change, such as "removed Hank (no role)".
    """
    # Relations use the newest names, so a rename is one change.
    named = GraphState(characters=before.characters | after.characters)

    def write_items(graph: GraphState) -> dict[str, str]:
        """Write each character and relation, by id."""
        characters = {id_: str(item) for id_, item in graph.characters.items()}
        relations = {
            id_: named.write_relation(item)
            for id_, item in graph.relations.items()
            if {item.source, item.target} <= after.characters.keys()
        }
        return characters | relations

    old, new = write_items(before), write_items(after)
    changes = []
    for id_ in old | new:
        if id_ not in new:
            changes.append(f"removed {old[id_]}")
        elif id_ not in old:
            changes.append(f"added {new[id_]}")
        elif old[id_] != new[id_]:
            changes.append(f"changed {old[id_]} to {new[id_]}")
    return changes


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
        BlockSkipped: The block names an item that is not in the graph.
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
