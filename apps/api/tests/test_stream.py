"""Tests that graph blocks reach the panel as they finish streaming."""

from ag_ui.core import (
    BaseEvent,
    CustomEvent,
    StateDeltaEvent,
    TextMessageContentEvent,
)

from agent.agent import ModelCallStarted
from agent.event_store import RunState
from agent.models import JsonObject
from agent.providers import ChatChunk, ChatResponse
from gen_ui.graph import Character, GraphState
from gen_ui.stream import UiStream
from src.main import build_agent
from tests.fakes import make_settings, write_answer

WALTER: JsonObject = {"type": "add_character", "name": "Walter"}
JESSE: JsonObject = {"type": "add_character", "name": "Jesse"}
PARTNER: JsonObject = {
    "type": "add_relation",
    "source": "Walter",
    "target": "Jesse",
    "label": "partner",
}


def _stream(
    *pieces: str, graph: GraphState | None = None
) -> tuple[list[str], RunState]:
    """Stream an answer in pieces, then end the model call.

    Args:
        *pieces: The answer's JSON, cut anywhere.
        graph: The graph on the board. None starts with an empty one.

    Returns:
        Each text and each change sent, in order, and the run.
    """
    sent: list[str] = []

    def note(event: BaseEvent) -> None:
        if isinstance(event, TextMessageContentEvent):
            sent.append(event.delta)
        if isinstance(event, StateDeltaEvent):
            [change] = event.delta
            # Without the random end of the id.
            sent.append(f"{change.op} {change.path.rpartition('-')[0]}")

    run = RunState.begin_run("Who is in it?")
    agent = build_agent(make_settings())
    stream = UiStream(note, agent, run, graph or GraphState())
    stream.send_event(ModelCallStarted())
    for piece in pieces:
        stream.send_event(ChatChunk(text=piece))
    stream.send_event(ChatResponse(text="".join(pieces)))
    return sent, run


def _list_skips(run: RunState) -> list[tuple[str, str]]:
    """Return the type of each skipped block and why it was skipped."""
    return [
        (event.data["block"]["type"], event.data["reason"])
        for event in run.list_events("block_skipped")
    ]


def test_each_block_is_sent_once_at_any_cut() -> None:
    """Blocks go out in order and once, wherever the stream is cut."""
    answer = write_answer("Here.", WALTER, JESSE, PARTNER)
    expected = [
        "add /characters/walter",
        "add /characters/jesse",
        "add /relations/partner",
    ]
    for size in range(1, len(answer) + 1):
        pieces = [answer[i : i + size] for i in range(0, len(answer), size)]
        sent, run = _stream(*pieces)
        assert [item for item in sent if "/" in item] == expected
        assert "".join(item for item in sent if "/" not in item) == "Here."
        assert _list_skips(run) == []


def test_block_is_sent_when_the_next_one_starts() -> None:
    """The board fills while the model is still writing."""
    answer = write_answer(WALTER, JESSE, "Done.")
    start_of_jesse = answer.index('{"type": "add_character", "name": "Jesse"')

    sent, _ = _stream(answer[:start_of_jesse], "{", answer[start_of_jesse + 1 :])

    assert sent == ["add /characters/walter", "Done.", "add /characters/jesse"]


def test_bad_blocks_are_skipped_and_recorded() -> None:
    """A bad block changes nothing, and the blocks after it still count."""
    no_name = {"type": "add_character"}
    unknown = {"type": "add_planet", "name": "Mars"}

    sent, run = _stream(write_answer(WALTER, no_name, PARTNER, unknown, JESSE))

    assert sent == ["add /characters/walter", "add /characters/jesse"]
    assert _list_skips(run) == [
        ("add_character", "It does not match the schema."),
        ("add_relation", "No character 'Jesse' in the graph."),
        ("add_planet", "It does not match the schema."),
    ]


def test_removal_waits_for_the_user() -> None:
    """A removal changes nothing yet, and neither does any block after it."""
    graph = GraphState(characters={"w1": Character(name="Walter")})
    remove_walter = {"type": "remove_character", "id": "Walter"}
    remove_gus = {"type": "remove_character", "id": "gus"}

    sent, run = _stream(write_answer(remove_walter, remove_gus, JESSE), graph=graph)

    assert sent == []
    assert list(graph.characters) == ["w1"]
    assert [event.data["block"] for event in run.list_events("block_held")] == [
        {"type": "remove_character", "id": "w1"},
        {**JESSE, "role": None},
    ]
    assert _list_skips(run) == [
        ("remove_character", "No character 'gus' in the graph.")
    ]


def test_cut_off_answer_drops_only_its_last_block() -> None:
    """A name cut short must not become a character."""
    answer = write_answer(WALTER, JESSE)

    sent, run = _stream(answer[: answer.index("sse")])

    assert sent == ["add /characters/walter"]
    assert _list_skips(run) == [("add_character", "The answer was cut off.")]


def test_blocks_change_the_graph_on_the_board() -> None:
    """The agent edits what the panel sent, and a known name sends nothing."""
    graph = GraphState(characters={"w1": Character(name="Walter")})

    sent, _ = _stream(write_answer(WALTER, JESSE, PARTNER), graph=graph)

    assert sent == ["add /characters/jesse", "add /relations/partner"]
    [relation] = graph.relations.values()
    assert relation.source == "w1"


def test_step_is_active_done_or_failed() -> None:
    """A step is active until it has a done text, or it is marked failed."""
    events: list[BaseEvent] = []
    stream = UiStream(
        events.append,
        build_agent(make_settings()),
        RunState.begin_run("Who is in it?"),
        GraphState(),
    )

    stream.send_step("document", "Reading a.txt")
    stream.send_step("document", "Reading a.txt", "Read a.txt")
    stream.send_step("document", "Reading a.txt", failed=True)

    assert [
        (event.value["status"], event.value["done"])
        for event in events
        if isinstance(event, CustomEvent)
    ] == [("active", ""), ("done", "Read a.txt"), ("failed", "")]
