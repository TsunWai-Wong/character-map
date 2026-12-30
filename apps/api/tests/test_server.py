"""Tests that the server streams runs and keeps each chat's session."""

import json
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx2
import pytest
from fastapi.testclient import TestClient

from agent.agent import Agent, Emit
from agent.event_store import EventStore, RunState
from agent.guardrails import StepBudget
from agent.middleware import Stop
from agent.models import StructuredResponse, Usage
from agent.providers import (
    AllModelsFailed,
    ChatChunk,
    ChatResponse,
    GeminiProvider,
    Message,
    ProviderUnavailable,
    ToolCall,
)
from src.config import Settings
from src.main import build_agent
from src.server import ChatTitle, create_app
from src.services.characters import CharacterService
from src.user_cookie import make_user
from tests.fakes import make_settings, script_model, write_answer


@pytest.fixture(autouse=True)
def photo_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, ...]]:
    """Find a photo of everyone but Hank, and return what was asked for."""
    calls: list[tuple[object, ...]] = []

    def find_photos(
        self: CharacterService, title: str, kind: str, names: list[str], wiki: str
    ) -> dict[str, str]:
        calls.append((title, kind, names, wiki))
        return {name: f"{name}.png" for name in names if name != "Hank"}

    monkeypatch.setattr(CharacterService, "find_photos", find_photos)
    return calls


@pytest.fixture(autouse=True)
def title_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Fail every title call, and return the prompts they were sent."""
    prompts: list[str] = []

    def generate_response(
        self: GeminiProvider, system: str, prompt: str, *args: object, **kwargs: object
    ) -> StructuredResponse[ChatTitle]:
        prompts.append(prompt)
        raise ValueError("no title")

    monkeypatch.setattr(GeminiProvider, "generate_response", generate_response)
    return prompts


def _make_client(settings: Settings) -> TestClient:
    """Serve the agent built from the settings."""
    return TestClient(create_app(build_agent(settings), settings))


def _serve_scripted_agent(
    monkeypatch: pytest.MonkeyPatch,
    reply: Callable[[list[Message]], ChatResponse],
    **overrides: Any,
) -> TestClient:
    """Serve an agent whose model answers with reply, and a stand-in find_plot."""

    def find_plot(title: str, kind: str) -> str:
        """Stand in for the real tool.

        Args:
            title: The title.
            kind: movie or series.
        """
        return f"plot of {title}"

    script_model(monkeypatch, reply)
    settings = make_settings(
        gemini_api_key="test-key",
        llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
        **overrides,
    )
    agent = build_agent(settings)
    agent.tools.register_tool("find_plot", find_plot)
    return TestClient(create_app(agent, settings))


def _run_input() -> dict[str, Any]:
    """Return the input of a run on one chat with one user message."""
    return {
        "threadId": "chat-1",
        "runId": "run-1",
        "messages": [{"id": "m1", "role": "user", "content": "Who is in Dark?"}],
    }


def _stream_run(client: TestClient, **extra: Any) -> list[dict[str, Any]]:
    """Run the agent once, with any extra input, and return the streamed events."""
    body = client.post("/agent", json={**_run_input(), **extra}).text
    return [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


def _record_sessions(monkeypatch: pytest.MonkeyPatch) -> list[EventStore]:
    """Answer every run with "done", and return the log of each run's session."""
    seen: list[EventStore] = []

    def run_loop(self: Agent, question: str, *, state: RunState, emit: Emit) -> str:
        seen.append(state.event_store)
        return "done"

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    return seen


def test_web_app_is_served_beside_the_api(tmp_path: Path) -> None:
    """With web_dir, one address has the page and the API, for this computer."""
    (tmp_path / "index.html").write_text("the board")
    settings = make_settings(web_dir=tmp_path)
    app = create_app(build_agent(settings), settings)

    local = TestClient(app, base_url="http://127.0.0.1:8000")
    assert local.get("/").text == "the board"
    assert local.post("/agent", json={}).status_code == 422
    assert TestClient(app, base_url="http://evil.test").get("/").status_code == 400
    assert _make_client(make_settings(web_dir=None)).get("/").status_code == 404


def test_agent_keeps_one_session_per_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    """Runs on the same thread share its session; another thread gets its own."""
    seen = _record_sessions(monkeypatch)
    client = _make_client(make_settings())

    client.post("/agent", json=_run_input())
    client.post("/agent", json=_run_input())
    client.post("/agent", json={**_run_input(), "threadId": "chat-2"})

    assert seen[0] is seen[1]
    assert seen[2] is not seen[0]


def test_other_user_gets_a_new_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    """Another browser that sends the same thread id cannot continue the chat."""
    seen = _record_sessions(monkeypatch)
    client = _make_client(make_settings())
    other = TestClient(client.app)

    client.post("/agent", json=_run_input())
    other.post("/agent", json=_run_input())

    assert seen[1] is not seen[0]


def test_changed_cookie_gets_a_new_user(monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed cookie is replaced by a new one, and its chat starts over."""
    seen = _record_sessions(monkeypatch)
    client = _make_client(make_settings())

    first = client.post("/agent", json=_run_input()).cookies["user"]
    changed = f"x{first}"
    second = client.post(
        "/agent", json=_run_input(), headers={"Cookie": f"user={changed}"}
    ).cookies["user"]

    assert second.split(".")[0] not in (first.split(".")[0], changed.split(".")[0])
    assert seen[1] is not seen[0]


def test_idle_chat_starts_over(
    monkeypatch: pytest.MonkeyPatch, title_calls: list[str]
) -> None:
    """A chat idle too long gets a new session and says so, and keeps its title."""
    seen = _record_sessions(monkeypatch)
    client = _serve_scripted_agent(
        monkeypatch, lambda messages: ChatResponse(text="done"), session_idle_minutes=1
    )
    messages = [
        *_run_input()["messages"],
        {"id": "a1", "role": "assistant", "content": "Jonas and Martha."},
        {"id": "m2", "role": "user", "content": "And Claudia?"},
    ]

    def list_custom(events: list[dict[str, Any]]) -> list[str]:
        return [event["name"] for event in events if event["type"] == "CUSTOM"]

    _stream_run(client)
    soon = _stream_run(client, messages=messages)
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 120)
    later = _stream_run(client, messages=messages)

    assert list_custom(soon) == []
    assert list_custom(later) == ["chat_expired"]
    assert later[-1]["type"] == "RUN_FINISHED"
    assert seen[1] is seen[0]
    assert seen[2] is not seen[0]
    assert title_calls == ["Who is in Dark?"]


def test_run_past_daily_limit_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Past a user's limit, a run calls no model and says the app is busy."""
    calls: list[int] = []

    def reply(messages: list[Message]) -> ChatResponse:
        calls.append(len(messages))
        return ChatResponse(text="done")

    client = _serve_scripted_agent(monkeypatch, reply, daily_model_calls_per_user=1)
    other = TestClient(client.app)

    _stream_run(client)
    made = len(calls)
    refused = _stream_run(client)

    assert [event["type"] for event in refused] == ["RUN_STARTED", "RUN_ERROR"]
    assert refused[-1]["code"] == "busy"
    assert len(calls) == made
    assert _stream_run(other)[-1]["type"] == "RUN_FINISHED"


def test_agent_streams_run_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """A run with one tool call streams each step, the call, the answer and usage."""
    arguments = {"title": "Dark", "kind": "series"}
    replies = [
        ChatResponse(
            tool_calls=[ToolCall(id="call-1", name="find_plot", arguments=arguments)],
            usage=Usage(input_tokens=10, output_tokens=2, total_tokens=12),
        ),
        ChatResponse(
            text="Jonas and Martha.",
            # 10 of these tokens are thinking.
            usage=Usage(input_tokens=30, output_tokens=5, total_tokens=45),
        ),
    ]
    client = _serve_scripted_agent(
        monkeypatch, lambda messages: replies.pop(0), llm_token_budget=1000
    )

    events = _stream_run(client)

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "STEP_STARTED",
        "STEP_FINISHED",
        "CUSTOM",
        "TOOL_CALL_START",
        "TOOL_CALL_ARGS",
        "TOOL_CALL_END",
        "TOOL_CALL_RESULT",
        "STEP_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "STEP_FINISHED",
        "CUSTOM",
        "RUN_FINISHED",
    ]
    assert events[0]["threadId"] == "chat-1"
    assert events[4]["toolCallName"] == "find_plot"
    assert json.loads(events[5]["delta"]) == arguments
    assert events[7]["toolCallId"] == "call-1"
    assert "plot of Dark" in events[7]["content"]
    assert events[10]["delta"] == "Jonas and Martha."
    # Each call's own input and output, without thinking.
    assert [events[3]["value"], events[13]["value"]] == [
        {"used": 12, "window": 1000},
        {"used": 35, "window": 1000},
    ]
    assert events[-1]["usage"] == [
        {"inputTokens": 40, "outputTokens": 7, "totalTokens": 57}
    ]


def test_agent_streams_thoughts_then_text(monkeypatch: pytest.MonkeyPatch) -> None:
    """Thoughts and reply text stream as two messages, each closed in turn."""

    def stream_chat(
        self: GeminiProvider, *args: object, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        yield ChatChunk(text="**Listing", is_thought=True)
        yield ChatChunk(text=" characters**", is_thought=True)
        start, end = write_answer("Jonas and Martha.").split("and")
        yield ChatChunk(text=start)
        yield ChatChunk(text="and" + end)
        yield ChatResponse(text=f"{start}and{end}")

    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)

    events = _stream_run(client)

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "STEP_STARTED",
        "REASONING_START",
        "REASONING_MESSAGE_START",
        "REASONING_MESSAGE_CONTENT",
        "REASONING_MESSAGE_CONTENT",
        "REASONING_MESSAGE_END",
        "REASONING_END",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "STEP_FINISHED",
        "RUN_FINISHED",
    ]
    assert [event["delta"] for event in events if "delta" in event] == [
        "**Listing",
        " characters**",
        "Jonas ",
        "and Martha.",
    ]


def test_agent_streams_blocks_as_one_message(monkeypatch: pytest.MonkeyPatch) -> None:
    """Text streams out of JSON cut anywhere, and the session keeps only the text."""
    # Cut inside a key, a type, a text, the next block's type and its text.
    pieces = [
        '{"blo',
        'cks": [{"type": "mess',
        'age", "text": "Jonas',
        ' and Martha."}, {"type": "mess',
        'age", "text": "Any',
        'one else?"}]}',
    ]
    seen: list[list[Message]] = []

    def stream_chat(
        self: GeminiProvider, *, messages: list[Message], **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        seen.append(messages)
        yield from (ChatChunk(text=piece) for piece in pieces)
        yield ChatResponse(text="".join(pieces))

    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)

    events = _stream_run(client)
    _stream_run(client)

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "STEP_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "STEP_FINISHED",
        "RUN_FINISHED",
    ]
    assert [event["delta"] for event in events if "delta" in event] == [
        "Jonas",
        " and Martha.",
        "\n\nAny",
        "one else?",
    ]
    # The second run reads the first one's answer from the session.
    assert seen[1][1].text == "Jonas and Martha.\n\nAnyone else?"


def test_model_sees_graph_on_every_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """The prompt ends with the panel's graph, then with what the run added."""
    jesse = write_answer({"type": "add_character", "name": "Jesse"})
    arguments = {"title": "Dark", "kind": "series"}
    find_plot = ToolCall(id="call-1", name="find_plot", arguments=arguments)
    replies = [ChatResponse(text=jesse, tool_calls=[find_plot]), ChatResponse()]
    prompts: list[str] = []

    def stream_chat(
        self: GeminiProvider, *, system: str, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        prompts.append(system)
        reply = replies.pop(0)
        if reply.text:
            yield ChatChunk(text=reply.text)
        yield reply

    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    graph = {"characters": {"w1": {"name": "Walter", "role": "cook"}}}

    client.post("/agent", json={**_run_input(), "state": graph})

    assert "- w1: Walter (cook)" in prompts[0]
    assert "Jesse" not in prompts[0]
    assert "Jesse (no role)" in prompts[1]


def _serve_answers(
    monkeypatch: pytest.MonkeyPatch, replies: list[ChatResponse]
) -> TestClient:
    """Serve an agent whose model gives these replies, with their JSON as it is."""

    def stream_chat(
        self: GeminiProvider, *args: object, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        reply = replies.pop(0)
        if reply.text:
            yield ChatChunk(text=reply.text)
        yield reply

    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    return client


def _add(*names: str) -> ChatResponse:
    """Return a reply that adds characters."""
    blocks = [{"type": "add_character", "name": name} for name in names]
    return ChatResponse(text=write_answer("Done.", *blocks))


def _record_prompts(monkeypatch: pytest.MonkeyPatch, *answers: str) -> list[list[str]]:
    """Make the model give these answers, and return the messages of each call."""
    prompts: list[list[str]] = []
    replies = list(answers)

    def stream_chat(
        self: GeminiProvider, *, messages: list[Message], **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        prompts.append([message.text for message in messages])
        yield ChatChunk(text=replies[0])
        yield ChatResponse(text=replies.pop(0))

    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    return prompts


def test_note_tells_what_the_graph_does_not_show(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The note has the context, the edits, and what failed in the last answer."""
    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    failed = {"type": "remove_character", "id": "gus"}
    prompts = _record_prompts(
        monkeypatch,
        write_answer("Done.", failed),
        write_answer("Ok."),
        write_answer("Ok."),
    )
    removal = {"by": "user", "changes": [{"id": "h1", "before": {"name": "Hank"}}]}
    selected = {"description": "Selected on the board", "value": "w1"}

    _stream_run(client, forwardedProps={"edits": [removal]})
    _stream_run(client, context=[selected])
    _stream_run(client)

    question = "Who is in Dark?"
    edits = (
        "[Board update]\n"
        "Edits since the last message, oldest first:\n"
        "- The user removed Hank (no role)"
    )
    assert prompts[0] == [edits, question]
    assert prompts[1][-2:] == [
        "[Board update]\n"
        "Selected on the board: w1\n"
        "Changes you tried to make in your last answer, but that failed:\n"
        f"- {failed}: No character 'gus' in the graph.",
        question,
    ]
    # With nothing to tell, there is no note.
    assert prompts[2][-2:] == ["Ok.", question]


HANK_AND_WALTER = {
    "characters": {"w1": {"name": "Walter"}, "h1": {"name": "Hank"}},
    "relations": {"r1": {"source": "h1", "target": "w1", "label": "chases"}},
}


def _ask_to_remove_hank(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[TestClient, list[list[str]], dict[str, Any]]:
    """Run until the app asks about Hank.

    Returns:
        The client, the messages of each model call, and the interrupt.
    """
    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    remove_hank = {"type": "remove_character", "id": "h1"}
    prompts = _record_prompts(
        monkeypatch, write_answer("Remove Hank?", remove_hank), write_answer("Ok.")
    )
    events = _stream_run(client, state=HANK_AND_WALTER)
    assert "STATE_DELTA" not in [event["type"] for event in events]
    assert events[-1]["outcome"]["type"] == "interrupt"
    [interrupt] = events[-1]["outcome"]["interrupts"]
    return client, prompts, interrupt


def test_approved_removal_needs_no_model_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """A yes removes the character and its relations."""
    client, prompts, interrupt = _ask_to_remove_hank(monkeypatch)
    assert interrupt["metadata"] == {
        "removals": [{"kind": "character", "name": "Hank"}]
    }
    answer = {"interruptId": interrupt["id"], "status": "resolved", "payload": True}

    events = _stream_run(client, state=HANK_AND_WALTER, resume=[answer])

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "STATE_DELTA",
        "RUN_FINISHED",
    ]
    assert events[1]["delta"] == [
        {"op": "remove", "path": "/relations/r1"},
        {"op": "remove", "path": "/characters/h1"},
    ]
    assert len(prompts) == 1


@pytest.mark.parametrize(
    ("answer", "model_calls"),
    [({"status": "resolved", "payload": False}, 1), ({"status": "cancelled"}, 2)],
)
def test_denied_removal_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any], model_calls: int
) -> None:
    """A no and a new message both keep the character. Only the message is answered."""
    client, prompts, interrupt = _ask_to_remove_hank(monkeypatch)
    resume = [{"interruptId": interrupt["id"], **answer}]

    events = _stream_run(client, state=HANK_AND_WALTER, resume=resume)

    assert "STATE_DELTA" not in [event["type"] for event in events]
    assert events[-1]["type"] == "RUN_FINISHED"
    assert "outcome" not in events[-1]
    assert len(prompts) == model_calls

    if model_calls == 1:
        _stream_run(client, state=HANK_AND_WALTER)
    assert "'id': 'h1'}: A human declined this." in prompts[1][-2]


def test_one_question_covers_characters_and_groups(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Removing a group waits for the user like removing a character."""
    removals = [
        {"type": "remove_character", "id": "Hank"},
        {"type": "remove_group", "id": "Cooks"},
    ]
    client = _serve_answers(
        monkeypatch, [ChatResponse(text=write_answer("Remove both?", *removals))]
    )
    cooks = {"name": "Cooks", "color": "blue", "members": ["w1"]}
    state = {**HANK_AND_WALTER, "groups": {"g1": cooks}}

    asked = _stream_run(client, state=state)
    [interrupt] = asked[-1]["outcome"]["interrupts"]
    answer = {"interruptId": interrupt["id"], "status": "resolved", "payload": True}
    events = _stream_run(client, state=state, resume=[answer])

    assert interrupt["metadata"]["removals"] == [
        {"kind": "character", "name": "Hank"},
        {"kind": "group", "name": "Cooks"},
    ]
    paths = [
        change["path"]
        for event in events
        if event["type"] == "STATE_DELTA"
        for change in event["delta"]
    ]
    assert paths == ["/relations/r1", "/characters/h1", "/groups/g1"]


@pytest.mark.parametrize(
    ("answer", "changes"),
    [
        (
            {"status": "resolved", "payload": True},
            ["remove /characters/h1", "add /characters/hank", "add /characters/jonas"],
        ),
        ({"status": "resolved", "payload": False}, ["add /characters/jonas"]),
        ({"status": "cancelled"}, []),
    ],
)
def test_blocks_after_a_removal_wait_for_the_answer(
    monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any], changes: list[str]
) -> None:
    """A yes replaces the cards, a no only adds, and a new message drops it all."""
    arguments = {"title": "Dark", "kind": "series"}
    find_plot = ToolCall(id="call-1", name="find_plot", arguments=arguments)
    remove_hank = {"type": "remove_character", "id": "h1"}
    adds = [{"type": "add_character", "name": name} for name in ("Hank", "Jonas")]
    replies = [
        ChatResponse(tool_calls=[find_plot]),
        ChatResponse(text=write_answer("Remove Hank?", remove_hank, *adds)),
        ChatResponse(text=write_answer("Ok.")),
    ]
    client = _serve_answers(monkeypatch, replies)
    state = {"characters": {"h1": {"name": "Hank"}}}

    asked = _stream_run(client, state=state)
    [interrupt] = asked[-1]["outcome"]["interrupts"]
    resume = [{"interruptId": interrupt["id"], **answer}]
    events = _stream_run(client, state=state, resume=resume)

    assert "STATE_DELTA" not in [event["type"] for event in asked]
    assert interrupt["metadata"] == {
        "removals": [{"kind": "character", "name": "Hank"}]
    }
    sent = [
        change
        for event in events
        if event["type"] == "STATE_DELTA"
        for change in event["delta"]
    ]
    photos = [change["value"] for change in sent if change["path"].endswith("/image")]
    assert photos == (["Jonas.png"] if changes else [])
    assert [
        f"{change['op']} {change['path'].split('-')[0]}"
        for change in sent
        if not change["path"].endswith("/image")
    ] == changes


def test_answer_to_a_lost_question_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """After a restart, a yes must not look as if it worked."""
    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    answer = {"interruptId": "gone", "status": "resolved", "payload": True}

    assert _stream_run(client, resume=[answer])[-1]["type"] == "RUN_ERROR"


def test_added_characters_get_photos(
    monkeypatch: pytest.MonkeyPatch, photo_calls: list[tuple[object, ...]]
) -> None:
    """Photos of the new characters follow the reply, as one change."""
    arguments = {"title": "Dark", "kind": "series", "fandom_wiki": "dark"}
    find_plot = ToolCall(id="call-1", name="find_plot", arguments=arguments)
    replies = [
        ChatResponse(tool_calls=[find_plot]),
        _add("Jonas", "Hank"),
        _add("Martha"),
    ]
    client = _serve_answers(monkeypatch, replies)

    events = _stream_run(client)
    _stream_run(client)

    assert [event["type"] for event in events[-5:]] == [
        "STEP_FINISHED",
        "CUSTOM",
        "STATE_DELTA",
        "CUSTOM",
        "RUN_FINISHED",
    ]
    step = {"id": "photos", "kind": "photos", "doing": "Looking for photos"}
    assert [events[-4]["value"], events[-2]["value"]] == [
        {**step, "status": "active", "done": ""},
        {**step, "status": "done", "done": "Added 1 of 2 photos"},
    ]
    [change] = events[-3]["delta"]
    assert change["path"].startswith("/characters/jonas-")
    assert change["path"].endswith("/image")
    assert change["value"] == "Jonas.png"
    # The second run reads no plot, so it uses the title from the first.
    assert photo_calls == [
        ("Dark", "series", ["Jonas", "Hank"], "dark"),
        ("Dark", "series", ["Martha"], "dark"),
    ]


def test_add_photos_fills_cards_on_the_board(
    monkeypatch: pytest.MonkeyPatch, photo_calls: list[tuple[object, ...]]
) -> None:
    """Only cards without a photo get one, and the next note tells what failed."""
    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    arguments = {"title": "Dark", "kind": "series"}
    find_plot = ToolCall(id="call-1", name="find_plot", arguments=arguments)
    ids = ["m1", "m2", "h1", "j1", "gus"]
    replies = [
        ChatResponse(tool_calls=[find_plot]),
        ChatResponse(text=write_answer({"type": "add_photos", "ids": ids})),
        ChatResponse(text=write_answer("Ok.")),
    ]
    notes: list[str] = []

    def stream_chat(
        self: GeminiProvider, *, messages: list[Message], **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        notes.append(messages[-2].text if len(messages) > 1 else "")
        reply = replies.pop(0)
        if reply.text:
            yield ChatChunk(text=reply.text)
        yield reply

    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    state = {
        "characters": {
            "m1": {"name": "Martha"},
            "m2": {"name": "Martha"},
            "h1": {"name": "Hank"},
            "j1": {"name": "Jonas", "image": "mine.png"},
        }
    }

    events = _stream_run(client, state=state)
    _stream_run(client, state=state)

    assert events[-3]["delta"] == [
        {"op": "add", "path": "/characters/m1/image", "value": "Martha.png"},
        {"op": "add", "path": "/characters/m2/image", "value": "Martha.png"},
    ]
    assert photo_calls == [("Dark", "series", ["Martha", "Hank"], None)]
    assert "'ids': ['gus']}: No character 'gus' in the graph." in notes[-1]
    assert "'ids': ['j1']}: 'j1' already has a photo." in notes[-1]
    assert "'ids': ['h1']}: No photo was found" in notes[-1]


def test_no_photos_before_a_title_is_known(
    monkeypatch: pytest.MonkeyPatch, photo_calls: list[tuple[object, ...]]
) -> None:
    """Without a plot to take the title from, the run just ends."""
    client = _serve_answers(monkeypatch, [_add("Martha")])

    events = _stream_run(client)

    assert events[-1]["type"] == "RUN_FINISHED"
    assert "CUSTOM" not in [event["type"] for event in events]
    assert photo_calls == []


def test_stopped_run_sends_its_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    """A guardrail's answer never streams, but still reaches the chat."""
    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(StepBudget, "before_model", lambda self, state: Stop("No."))

    events = _stream_run(client)

    assert [event["delta"] for event in events if "delta" in event] == ["No."]
    assert events[-1]["type"] == "RUN_FINISHED"


def test_context_usage_drops_on_the_call_after_compaction(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first model call after a summary reports the smaller context."""
    replies = [
        ChatResponse(text="Jonas, Martha " + "and many others, " * 30),
        ChatResponse(
            tool_calls=[
                ToolCall(id="call-1", name="find_plot", arguments={"title": "Dark"})
            ]
        ),
        ChatResponse(text="They talked about Dark."),
        ChatResponse(text="Jonas and Martha."),
    ]

    def reply(messages: list[Message]) -> ChatResponse:
        # One token per character the model was sent.
        size = sum(len(message.text) for message in messages)
        usage = Usage(input_tokens=size, output_tokens=0, total_tokens=size)
        return replies.pop(0).model_copy(update={"usage": usage})

    client = _serve_scripted_agent(
        monkeypatch, reply, llm_token_budget=200, context_keep_last_runs=1
    )

    _stream_run(client)
    events = _stream_run(client)

    used = [event["value"]["used"] for event in events if event["type"] == "CUSTOM"]
    assert replies == []
    assert used[1] < used[0]


def test_first_run_names_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    """The first run sends a title, cut to the limit, before the run ends."""

    def generate_response(
        self: GeminiProvider, *args: object, **kwargs: object
    ) -> StructuredResponse[ChatTitle]:
        return StructuredResponse(
            output=ChatTitle(title="Dark main characters"), model="test", usage=None
        )

    client = _serve_scripted_agent(
        monkeypatch, lambda messages: ChatResponse(text="done"), chat_title_max_chars=9
    )
    monkeypatch.setattr(GeminiProvider, "generate_response", generate_response)

    first, second = _stream_run(client), _stream_run(client)

    titles = [event["value"] for event in first if event["type"] == "CUSTOM"]
    assert titles == ["Dark main"]
    assert first[-1]["type"] == "RUN_FINISHED"
    assert "CUSTOM" not in [event["type"] for event in second]


def test_failed_title_is_not_retried(
    monkeypatch: pytest.MonkeyPatch, title_calls: list[str]
) -> None:
    """A failed title call leaves the run alone, and later runs don't try again."""
    client = _serve_scripted_agent(
        monkeypatch, lambda messages: ChatResponse(text="done")
    )

    for events in (_stream_run(client), _stream_run(client)):
        assert "CUSTOM" not in [event["type"] for event in events]
        assert events[-1]["type"] == "RUN_FINISHED"
    assert title_calls == ["Who is in Dark?"]


def test_agent_ends_with_run_error_when_no_model_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chain with no working model ends the stream with RUN_ERROR."""

    def run_loop(self: Agent, question: str, *, state: RunState, emit: Emit) -> str:
        raise AllModelsFailed([])

    monkeypatch.setattr(Agent, "run_loop", run_loop)

    events = _stream_run(_make_client(make_settings()))

    assert [event["type"] for event in events] == ["RUN_STARTED", "RUN_ERROR"]
    assert events[-1]["code"] == "all_models_failed"
    assert events[-1]["message"] == (
        "The model is overloaded or timed out. Try again in a minute."
    )


def test_rate_limited_models_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """When the models are at their usage limit, the run says so."""

    class RateLimitError(Exception):
        """Stands in for a provider's 429."""

    def reply(messages: list[Message]) -> ChatResponse:
        raise RateLimitError("quota exceeded")

    events = _stream_run(_serve_scripted_agent(monkeypatch, reply))

    assert events[-1]["type"] == "RUN_ERROR"
    assert events[-1]["code"] == "rate_limited"
    assert "usage limit" in events[-1]["message"]


def test_agent_refuses_second_run_in_running_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chat takes one run at a time, and is free again once its run ends."""
    during_run: list[int] = []

    def run_loop(self: Agent, question: str, *, state: RunState, emit: Emit) -> str:
        if not during_run:
            during_run.append(client.post("/agent", json=_run_input()).status_code)
        return "done"

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    settings = make_settings()
    client = _make_client(settings)
    # TestClient keeps a new cookie only once the run's stream ends.
    _, cookie = make_user(settings.cookie_secret.get_secret_value())
    client.cookies.set("user", cookie)

    first = client.post("/agent", json=_run_input())
    after_run = client.post("/agent", json=_run_input())

    assert during_run == [409]
    assert first.status_code == 200
    assert after_run.status_code == 200


def _upload(
    client: TestClient, name: str = "novel.txt", thread_id: str = "chat-1"
) -> httpx2.Response:
    """Upload a two-paragraph text to a chat."""
    return client.post(
        "/documents",
        params={"thread_id": thread_id},
        headers={"X-File-Name": quote(name)},
        content=b"It was dark.\n\nThen light came.",
    )


def test_attached_document_is_noted_and_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The model is told of the file, and its tool reads the file's lines.

    The reader makes the first call, so the main agent's calls are the others.
    """
    name = "Café – notes.txt"
    read = ToolCall(
        id="call-1",
        name="read_document",
        arguments={"document": name, "start_line": 1, "end_line": 2},
    )
    replies = [
        ChatResponse(text="Notes."),
        ChatResponse(tool_calls=[read]),
        ChatResponse(text="Done."),
    ]
    seen: list[list[Message]] = []

    def reply(messages: list[Message]) -> ChatResponse:
        seen.append(messages)
        return replies.pop(0)

    client = _serve_scripted_agent(monkeypatch, reply, documents_dir=tmp_path)
    uploaded = _upload(client, name)
    document = uploaded.json()
    _stream_run(client, forwardedProps={"documents": [document["id"]]})

    assert "user" in uploaded.cookies
    assert document == {
        "id": document["id"],
        "name": name,
        "lines": 2,
        "words": 6,
    }
    assert seen[1][0].text == f"[Attached]\n- `{name}`: 2 lines, about 6 words"
    result = seen[2][-1].tool_result
    assert result is not None
    assert "1| It was dark.\n2| Then light came." in result.output


def test_upload_refuses_wrong_type_and_size(tmp_path: Path) -> None:
    """A type the app cannot read, and a file over the limit, are not saved."""
    client = _make_client(make_settings(documents_dir=tmp_path, document_max_bytes=10))

    wrong = _upload(client, "notes.docx")
    big = _upload(client)
    streamed = client.post(
        "/documents",
        params={"thread_id": "chat-1"},
        headers={"X-File-Name": "a.txt"},
        content=iter([b"x" * 6, b"x" * 6]),
    )

    assert (wrong.status_code, big.status_code, streamed.status_code) == (
        415,
        413,
        413,
    )
    assert wrong.json()["detail"] == "You can only add .txt, .md, .epub, .pdf files."
    assert list(tmp_path.iterdir()) == []


def test_upload_past_daily_limit_is_refused(tmp_path: Path) -> None:
    """Past a user's bytes for the day, an upload is refused. Others still upload."""
    client = _make_client(
        make_settings(documents_dir=tmp_path, daily_upload_bytes_per_user=5)
    )
    other = TestClient(client.app)

    assert _upload(client).status_code == 200
    refused = _upload(client)

    assert refused.status_code == 429
    assert refused.json()["detail"] == "Too many uploads today. Try again tomorrow."
    assert _upload(other).status_code == 200


def test_document_of_another_user_or_chat_is_not_found(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A document id works only for its own user and chat."""
    _record_sessions(monkeypatch)
    client = _make_client(make_settings(documents_dir=tmp_path))
    other = TestClient(client.app)
    props = {"forwardedProps": {"documents": [_upload(client).json()["id"]]}}

    def run(client: TestClient, thread_id: str) -> int:
        body = {**_run_input(), "threadId": thread_id, **props}
        return client.post("/agent", json=body).status_code

    assert run(other, "chat-1") == 404
    assert run(client, "chat-2") == 404
    assert run(client, "chat-1") == 200


def test_idle_chat_loses_its_documents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The cleanup deletes an idle chat's files, with no new message."""
    _record_sessions(monkeypatch)
    settings = make_settings(
        documents_dir=tmp_path, session_idle_minutes=1, cleanup_interval_seconds=0.01
    )
    with _make_client(settings) as client:
        document = _upload(client).json()["id"]
        _stream_run(client, forwardedProps={"documents": [document]})
        assert list(tmp_path.glob("*/*/"))

        now = time.time()
        monkeypatch.setattr(time, "time", lambda: now + 120)
        deadline = time.monotonic() + 5
        while list(tmp_path.glob("*/*/")) and time.monotonic() < deadline:
            time.sleep(0.01)

    assert not list(tmp_path.glob("*/*/"))


def test_old_document_is_kept_when_sent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Sending a file attached long ago does not delete it."""
    _record_sessions(monkeypatch)
    client = _make_client(make_settings(documents_dir=tmp_path, session_idle_minutes=1))
    document = _upload(client).json()["id"]
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 120)

    _stream_run(client, forwardedProps={"documents": [document]})

    assert [folder.name for folder in tmp_path.glob("*/*/")] == [document]


def test_removed_document_is_deleted_for_its_user_only(tmp_path: Path) -> None:
    """The web app may delete a user's file. Another user can't."""
    client = _make_client(make_settings(documents_dir=tmp_path))
    other = TestClient(client.app)
    _upload(other)
    path = f"/documents/{_upload(client).json()['id']}"
    preflight = {
        "Origin": "http://web.test",
        "Access-Control-Request-Method": "DELETE",
    }

    assert client.options(path, headers=preflight).status_code == 200
    assert other.delete(path).status_code == 204
    assert len(list(tmp_path.glob("*/*/"))) == 2
    assert client.delete(path).status_code == 204
    assert len(list(tmp_path.glob("*/*/"))) == 1


def test_reading_a_document_shows_as_a_step(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The panel sees the reading begin, then end, before the agent's first call."""
    client = _serve_scripted_agent(
        monkeypatch,
        lambda messages: ChatResponse(text="Notes."),
        documents_dir=tmp_path,
    )
    document = _upload(client).json()["id"]

    events = _stream_run(client, forwardedProps={"documents": [document]})

    steps = [event for event in events if event.get("name") == "work_step"]
    assert [(step["value"]["status"], step["value"]["kind"]) for step in steps] == [
        ("active", "document"),
        ("done", "document"),
    ]
    assert steps[0]["value"]["doing"] == "Reading novel.txt"
    assert steps[1]["value"]["done"] == "Read novel.txt"
    assert events.index(steps[1]) < next(
        i for i, event in enumerate(events) if event["type"] == "STEP_STARTED"
    )


def test_unreadable_document_ends_the_run_with_its_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A document the reader cannot read fails its step, and the agent says so."""

    def reply(messages: list[Message]) -> ChatResponse:
        raise ProviderUnavailable("down")

    client = _serve_scripted_agent(monkeypatch, reply, documents_dir=tmp_path)
    document = _upload(client).json()["id"]

    events = _stream_run(client, forwardedProps={"documents": [document]})

    steps = [
        event["value"]["status"] for event in events if event.get("name") == "work_step"
    ]
    text = "".join(e["delta"] for e in events if e["type"] == "TEXT_MESSAGE_CONTENT")
    assert steps == ["active", "failed"]
    assert text == "Couldn't read the document. Send your message again in a minute."
    assert events[-1]["type"] == "RUN_FINISHED"


def test_upload_over_the_token_limit_is_refused(tmp_path: Path) -> None:
    """A document the reader could not take in one call says so, and is not saved."""
    client = _make_client(
        make_settings(documents_dir=tmp_path, document_max_tokens=1000)
    )

    refused = client.post(
        "/documents",
        params={"thread_id": "chat-1"},
        headers={"X-File-Name": "long.txt"},
        content=b"a" * 6000,
    )

    assert refused.status_code == 422
    assert refused.json()["detail"] == (
        "This document is too long: about 2,000 tokens; the limit is 1,000."
    )
    assert list(tmp_path.iterdir()) == []


def test_reply_that_breaks_partway_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """A model that fails after its first chunk ends the run with reply_broken."""

    def stream_chat(
        self: GeminiProvider, *args: object, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        yield ChatChunk(text='{"blocks": [')
        raise ProviderUnavailable("down")

    client = _serve_scripted_agent(monkeypatch, lambda messages: ChatResponse())
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)

    events = _stream_run(client)

    assert events[-1]["type"] == "RUN_ERROR"
    assert events[-1]["code"] == "reply_broken"
    assert "Undo its changes" in events[-1]["message"]


def test_upload_near_the_token_limit_is_counted_by_the_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The estimate is over the limit, but within its band, so the count decides."""
    counts = [900, 2400]
    asked: list[str] = []

    def count_tokens(self: GeminiProvider, text: str, *, model: str | None) -> int:
        asked.append(text)
        return counts.pop(0)

    monkeypatch.setattr(GeminiProvider, "count_tokens", count_tokens)
    client = _make_client(
        make_settings(
            documents_dir=tmp_path,
            document_max_tokens=1000,
            gemini_api_key="test-key",
            llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
        )
    )

    def upload() -> httpx2.Response:
        return client.post(
            "/documents",
            params={"thread_id": "chat-1"},
            headers={"X-File-Name": "long.txt"},
            content=b"a" * 4400,
        )

    accepted, refused = upload(), upload()

    assert accepted.status_code == 200
    assert refused.status_code == 422
    assert refused.json()["detail"] == (
        "This document is too long: about 2,000 tokens; the limit is 1,000."
    )
    assert asked == ["1| " + "a" * 4400] * 2
