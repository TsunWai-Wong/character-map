"""Tests of the ChatGPT login's routes."""

from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from agent.providers import ChatGPTLogin, LoginFailed
from src.main import build_agent
from src.server import create_app
from tests.fakes import make_settings


def _make_client(
    base_url: str = "http://127.0.0.1:8000",
    client: tuple[str, int] = ("127.0.0.1", 50000),
    **overrides: Any,
) -> TestClient:
    """Serve the app to a client on this computer, with no API key by default."""
    overrides = {"gemini_api_key": None, "openai_api_key": None, **overrides}
    settings = make_settings(**overrides)
    app = create_app(build_agent(settings), settings)
    return TestClient(app, base_url=base_url, client=client, follow_redirects=False)


CHAIN = [{"provider": "openai", "model": "gpt-test"}]
GEMINI = [{"provider": "gemini", "model": "gemini-test"}]


@pytest.mark.parametrize(
    ("overrides", "required"),
    [
        ({"llm_chain": GEMINI}, False),
        ({"llm_chain": CHAIN}, True),
        ({"llm_chain": CHAIN, "openai_api_key": "test-key"}, False),
        ({"llm_chain": [*GEMINI, *CHAIN]}, True),
        ({"llm_chain": [*GEMINI, *CHAIN], "gemini_api_key": "test-key"}, False),
    ],
)
def test_status_says_whether_a_login_is_needed(
    overrides: dict[str, Any], required: bool
) -> None:
    """An openai model needs one, unless a model in the chain has a key."""
    status = _make_client(**overrides).get("/auth/status").json()
    assert status == {
        "required": required,
        "signed_in": False,
        "email": None,
        "has_account": False,
        "uses_plan": False,
    }


@pytest.mark.parametrize(
    ("overrides", "uses_plan"),
    [
        ({"llm_chain": CHAIN}, True),
        ({"llm_chain": [*CHAIN, *GEMINI], "gemini_api_key": "test-key"}, True),
        ({"llm_chain": [*GEMINI, *CHAIN]}, True),
        ({"llm_chain": [*GEMINI, *CHAIN], "gemini_api_key": "test-key"}, False),
        ({"llm_chain": CHAIN, "openai_api_key": "test-key"}, False),
        ({"llm_chain": GEMINI}, False),
    ],
)
def test_status_says_whether_the_plan_is_used(
    overrides: dict[str, Any], uses_plan: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once signed in, the plan is used unless a model with a key comes first."""
    monkeypatch.setattr(ChatGPTLogin, "get_email", lambda self: "neo@example.com")
    status = _make_client(**overrides).get("/auth/status").json()
    assert status["signed_in"]
    assert status["uses_plan"] is uses_plan


def test_login_comes_back_to_this_server() -> None:
    """The browser is sent to OpenAI, which sends it back to 127.0.0.1."""
    response = _make_client("http://localhost:8123").get("/auth/login")
    assert response.is_redirect
    url = urlparse(response.headers["Location"])
    assert url.hostname == "auth.openai.com"
    assert parse_qs(url.query)["redirect_uri"] == [
        "http://127.0.0.1:8123/auth/callback"
    ]


def test_login_can_ask_for_another_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """The link in the app says whether to take any account."""
    asked = []

    def start_login(self: ChatGPTLogin, redirect_uri: str, other_account: bool) -> str:
        asked.append(other_account)
        return "https://auth.openai.com"

    monkeypatch.setattr(ChatGPTLogin, "start_login", start_login)
    client = _make_client()
    client.get("/auth/login")
    client.get("/auth/login?other_account=true")
    assert asked == [False, True]


def test_callback_tells_the_user_how_it_went(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed sign-in shows its reason, as text and not as HTML."""
    client = _make_client()
    assert client.get("/auth/callback?state=unknown").status_code == 400

    def finish_login(self: ChatGPTLogin, reply: Mapping[str, str]) -> None:
        if reply["code"] != "good":
            raise LoginFailed("Not <approved>.")

    monkeypatch.setattr(ChatGPTLogin, "finish_login", finish_login)
    failed = client.get("/auth/callback?code=bad")
    assert failed.status_code == 400
    assert "The sign-in did not work" in failed.text
    assert "Not &lt;approved&gt;." in failed.text
    done = client.get("/auth/callback?code=good")
    assert done.headers["Content-Type"].startswith("text/html")
    assert "You are signed in" in done.text


@pytest.mark.parametrize(
    "caller",
    [
        {"client": ("192.168.1.5", 50000)},
        {"base_url": "http://evil.test:8000"},
    ],
)
def test_only_this_computer_can_sign_in(caller: dict[str, Any]) -> None:
    """Another computer, or a website with its own name for this one, is refused."""
    client = _make_client(**caller)
    assert client.get("/auth/login").status_code == 403
    assert client.get("/auth/status").status_code == 403
    assert client.delete("/auth/login").status_code == 403


@pytest.mark.parametrize("chain", [CHAIN, [*GEMINI, *CHAIN]])
def test_signed_out_run_asks_to_sign_in(
    chain: list[dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A message sent while signed out gets a clear answer, and sign-out is safe."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    client = _make_client(llm_chain=chain)
    assert client.delete("/auth/login").json() == {"confirmed_by_openai": True}
    run = {
        "threadId": "chat-1",
        "runId": "run-1",
        "messages": [{"id": "m1", "role": "user", "content": "Who is in Dark?"}],
    }
    assert "Sign in with ChatGPT first." in client.post("/agent", json=run).text
