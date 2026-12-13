"""Tests that blocks change the graph, and say the same as JSON Patch."""

import pytest

from gen_ui.blocks import (
    AddCharacter,
    AddGroup,
    AddRelation,
    GraphBlock,
    RemoveCharacter,
    RemoveGroup,
    RemoveRelation,
    UpdateCharacter,
    UpdateGroup,
    UpdateRelation,
)
from gen_ui.graph import (
    BlockSkipped,
    Change,
    Character,
    Edit,
    GraphState,
    Group,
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


@pytest.fixture
def grouped(graph: GraphState) -> GraphState:
    """Add two groups that share Walter. Hank is alone in a third."""
    graph.groups = {
        "cooks-1": Group(name="Cooks", color="blue", members=["walter-1", "jesse-1"]),
        "family-1": Group(name="Family", color="green", members=["walter-1"]),
        "dea-1": Group(name="DEA", color="gold", members=["hank-1"]),
    }
    return graph


def test_add_group_finds_members_and_a_free_color(grouped: GraphState) -> None:
    """Names and ids find the members, each counts once, and no color is reused."""
    members = ["Walter White", "hank-1", "walter-white"]
    block = AddGroup(type="add_group", name="Los Pollos", members=members)

    [change] = apply_block(grouped, block)

    group_id = change["path"].removeprefix("/groups/")
    assert group_id.startswith("los-pollos-")
    assert change["value"] == {
        "name": "Los Pollos",
        "color": "purple",
        "members": ["walter-1", "hank-1"],
    }
    assert grouped.groups[group_id].members == ["walter-1", "hank-1"]


def test_update_group_changes_only_what_is_given(grouped: GraphState) -> None:
    """A group is found by name, and the members not named stay."""
    recolor = UpdateGroup(type="update_group", id="Cooks", color="red")
    regroup = UpdateGroup(
        type="update_group",
        id="cooks-1",
        add_members=["Hank", "Walter White"],
        remove_members=["Jesse"],
    )

    assert apply_block(grouped, recolor) == [
        {"op": "add", "path": "/groups/cooks-1/color", "value": "red"}
    ]
    assert apply_block(grouped, regroup) == [
        {
            "op": "add",
            "path": "/groups/cooks-1/members",
            "value": ["walter-1", "hank-1"],
        }
    ]
    assert grouped.groups["cooks-1"] == Group(
        name="Cooks", color="red", members=["walter-1", "hank-1"]
    )


def test_remove_group_keeps_its_characters(grouped: GraphState) -> None:
    """Only the group goes."""
    block = RemoveGroup(type="remove_group", id="dea")

    assert apply_block(grouped, block) == [{"op": "remove", "path": "/groups/dea-1"}]
    assert "hank-1" in grouped.characters


def test_removed_character_leaves_its_groups(grouped: GraphState) -> None:
    """The others stay grouped, and a group left empty goes too."""
    walter = RemoveCharacter(type="remove_character", id="walter-1")

    assert apply_block(grouped, walter)[:2] == [
        {"op": "add", "path": "/groups/cooks-1/members", "value": ["jesse-1"]},
        {"op": "remove", "path": "/groups/family-1"},
    ]
    assert list(grouped.groups) == ["cooks-1", "dea-1"]


@pytest.mark.parametrize(
    ("block", "reason"),
    [
        (AddGroup(type="add_group", name="cooks", members=["Hank"]), "update_group"),
        (AddGroup(type="add_group", name="Cartel", members=["Gus"]), "'Gus'"),
        (AddGroup(type="add_group", name="Cartel", members=[]), "remove_group"),
        (
            UpdateGroup(type="update_group", id="DEA", remove_members=["Hank"]),
            "remove_group",
        ),
    ],
)
def test_wrong_group_is_skipped(
    grouped: GraphState, block: GraphBlock, reason: str
) -> None:
    """A second group with a name, an unknown member, and no members at all."""
    before = grouped.model_copy(deep=True)

    with pytest.raises(BlockSkipped, match=reason):
        apply_block(grouped, block)
    assert grouped == before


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
        "Groups in the graph:",
        "none",
    ]


def test_graph_prints_its_groups(grouped: GraphState) -> None:
    """The model reads each group's id, color and members."""
    assert "- cooks-1: Cooks (blue): Walter White, Jesse" in str(grouped)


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
        UpdateGroup(type="update_group", id="gus", name="Gus"),
        RemoveGroup(type="remove_group", id="gus"),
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


def test_describe_edits_names_groups() -> None:
    """A group reads as a group, also with a member that is gone."""
    cooks = {"name": "Cooks", "color": "blue", "members": ["w", "j"]}
    removal = [
        {"id": "j", "before": {"name": "Jesse"}},
        {"id": "g", "before": cooks, "after": cooks | {"members": ["w"]}},
    ]
    edits = [
        Edit.model_validate({"by": "user", "changes": [{"id": "g", "after": cooks}]}),
        Edit.model_validate({"by": "user", "changes": removal}),
    ]

    graph = GraphState(characters={"w": Character(name="Walter")})
    assert describe_edits(edits, graph) == [
        "The user added Cooks (blue): Walter, Jesse",
        "The user removed Jesse (no role); "
        "changed Cooks (blue): Walter, Jesse to Cooks (blue): Walter",
    ]
