"""Tests that blocks change the graph, and say the same as JSON Patch."""

import pytest

from gen_ui.blocks import (
    AddCharacter,
    AddRelation,
    GraphBlock,
    RemoveCharacter,
    RemoveRelation,
    UpdateCharacter,
    UpdateRelation,
)
from gen_ui.graph import (
    BlockSkipped,
    Change,
    Character,
    Edit,
    GraphState,
    Relation,
    apply_block,
    describe_edits,
)


@pytest.fixture
def graph() -> GraphState:
    """Return Walter and Jesse, who are partners, and Hank, who chases Walter."""
    return GraphState(
        characters={
            "walter-1": Character(name="Walter White", image="walter.png"),
            "jesse-1": Character(name="Jesse", role="student"),
            "hank-1": Character(name="Hank"),
        },
        relations={
            "partner-1": Relation(source="walter-1", target="jesse-1", label="partner"),
            "chases-1": Relation(source="hank-1", target="walter-1", label="chases"),
        },
    )


def test_add_character_makes_readable_id(graph: GraphState) -> None:
    """A new character gets an id from its name, and leaves out what is unknown."""
    block = AddCharacter(type="add_character", name="Saul Goodman", role="lawyer")

    [change] = apply_block(graph, block)

    character_id = change["path"].removeprefix("/characters/")
    assert character_id.startswith("saul-goodman-")
    assert change["op"] == "add"
    assert change["value"] == {"name": "Saul Goodman", "role": "lawyer"}
    assert graph.characters[character_id].name == "Saul Goodman"


def test_add_character_reuses_same_name(graph: GraphState) -> None:
    """A character that is there already is left as it is."""
    before = graph.model_copy(deep=True)
    block = AddCharacter(type="add_character", name="walter white", role="teacher")

    assert apply_block(graph, block) == []
    assert graph == before


@pytest.mark.parametrize("source", ["Walter White", "walter-1", "walter-white"])
def test_add_relation_finds_characters(graph: GraphState, source: str) -> None:
    """A name, an id and a name written like an id all find the character."""
    block = AddRelation(
        type="add_relation", source=source, target="Hank", label="lies to"
    )

    [change] = apply_block(graph, block)

    relation_id = change["path"].removeprefix("/relations/")
    assert relation_id.startswith("lies-to-")
    assert change["value"] == {
        "source": "walter-1",
        "target": "hank-1",
        "label": "lies to",
    }
    assert graph.relations[relation_id].source == "walter-1"


def test_add_relation_allows_one_each_way(graph: GraphState) -> None:
    """A relation back is fine, but a second one the same way is skipped."""
    back = AddRelation(
        type="add_relation", source="Jesse", target="Walter White", label="fears"
    )
    again = AddRelation(
        type="add_relation", source="Walter White", target="Jesse", label="teaches"
    )

    assert len(apply_block(graph, back)) == 1
    before = graph.model_copy(deep=True)
    with pytest.raises(BlockSkipped, match="partner-1"):
        apply_block(graph, again)
    assert graph == before


def test_updates_change_only_what_is_given(graph: GraphState) -> None:
    """An update without a role keeps the role."""
    rename = UpdateCharacter(type="update_character", id="jesse-1", name="Jesse P.")
    relabel = UpdateRelation(type="update_relation", id="partner-1", label="cooks with")

    assert apply_block(graph, rename) == [
        {"op": "add", "path": "/characters/jesse-1/name", "value": "Jesse P."}
    ]
    assert apply_block(graph, relabel) == [
        {"op": "add", "path": "/relations/partner-1/label", "value": "cooks with"}
    ]
    assert graph.characters["jesse-1"] == Character(name="Jesse P.", role="student")
    assert graph.relations["partner-1"].label == "cooks with"


def test_remove_character_takes_its_relations(graph: GraphState) -> None:
    """The relations go first, so none is ever left without an end."""
    block = RemoveCharacter(type="remove_character", id="jesse-1")

    assert apply_block(graph, block) == [
        {"op": "remove", "path": "/relations/partner-1"},
        {"op": "remove", "path": "/characters/jesse-1"},
    ]
    assert list(graph.characters) == ["walter-1", "hank-1"]
    assert list(graph.relations) == ["chases-1"]


def test_remove_relation_keeps_characters(graph: GraphState) -> None:
    """Only the relation goes."""
    block = RemoveRelation(type="remove_relation", id="chases-1")

    assert apply_block(graph, block) == [
        {"op": "remove", "path": "/relations/chases-1"}
    ]
    assert list(graph.relations) == ["partner-1"]
    assert len(graph.characters) == 3


def test_graph_prints_its_ids(graph: GraphState) -> None:
    """The model gets the ids to edit by, and who has no photo, but no URL."""
    assert str(graph).splitlines() == [
        "Characters in the graph:",
        "- walter-1: Walter White (no role)",
        "- jesse-1: Jesse (student), no photo",
        "- hank-1: Hank (no role), no photo",
        "Relations in the graph:",
        "- partner-1: Walter White -- partner --> Jesse",
        "- chases-1: Hank -- chases --> Walter White",
    ]


@pytest.mark.parametrize(
    "block",
    [
        AddRelation(
            type="add_relation", source="Walter White", target="Gus", label="x"
        ),
        UpdateCharacter(type="update_character", id="gus", name="Gus Fring"),
        UpdateRelation(type="update_relation", id="gus", label="x"),
        RemoveCharacter(type="remove_character", id="gus"),
        RemoveRelation(type="remove_relation", id="gus"),
    ],
)
def test_unknown_item_is_skipped(graph: GraphState, block: GraphBlock) -> None:
    """A block about something that is not there changes nothing."""
    before = graph.model_copy(deep=True)

    with pytest.raises(BlockSkipped, match="(?i)gus"):
        apply_block(graph, block)
    assert graph == before


def test_unfinished_items_print_without_gaps() -> None:
    """A card without a name and a relation without a label still read well."""
    graph = GraphState(
        characters={"a": Character(name=""), "b": Character(name="Hank")},
        relations={"r": Relation(source="b", target="a")},
    )

    assert "- a: unnamed (no role)" in str(graph)
    assert "- r: Hank -- no label --> unnamed" in str(graph)


def test_describe_edits_tells_each_edit_in_order() -> None:
    """Each edit is one line, also for a character that came and went."""
    kit, kate = {"name": "Kit"}, {"name": "Kate", "role": "pilot"}
    edits = [
        Edit.model_validate({"by": by, "changes": changes})
        for by, changes in (
            ("agent", [{"id": "k", "after": kit}]),
            ("user", [{"id": "k", "before": kit, "after": kate}]),
            ("user", [{"id": "k", "before": kate, "after": kate | {"image": "k.png"}}]),
            ("user", [{"id": "k", "before": kate}]),
        )
    ]

    assert describe_edits(edits, GraphState()) == [
        "You added Kit (no role)",
        "The user changed Kit (no role) to Kate (pilot)",
        "The user removed Kate (pilot)",
    ]


def test_describe_edits_keeps_relations_of_removed(graph: GraphState) -> None:
    """A character goes in one edit with its relations, which still have names."""
    hank, chases = graph.characters.pop("hank-1"), graph.relations.pop("chases-1")
    changes = [
        Change(id="hank-1", before=hank),
        Change(id="chases-1", before=chases),
    ]

    assert describe_edits([Edit(by="user", changes=changes)], graph) == [
        "The user removed Hank (no role); removed Hank -- chases --> Walter White"
    ]
