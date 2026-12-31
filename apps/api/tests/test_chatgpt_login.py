"""Tests of the ChatGPT login against a stand-in for OpenAI, with no network."""

import json
import stat
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from agent.providers import (
    ChatGPTLogin,
    LoginFailed,
    ProviderUnavailable,
    SignedOut,
)
from agent.providers.chatgpt_login import PLAN_SCOPE
from src.config import Settings
from tests.fakes import make_settings


class FakeOpenAI:
    """Answers the token, key and revoke requests, and records the forms sent."""

    def __init__(self, settings: Settings) -> None:
        """Make a signing key. The next tokens can be changed through `tokens`."""
        self.settings = settings
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.forms: list[dict[str, str]] = []
        self.claims: dict[str, Any] = {"sub": "user-1", "email": "neo@example.com"}
        self.tokens: dict[str, Any] = {
            "access_token": "access-1",
            "refresh_token": "refresh-1",
            "expires_in": 3600,
            "scope": f"openid {PLAN_SCOPE}",
        }
        self.failure: httpx.Response | None = None

    def handle(self, request: httpx.Request) -> httpx.Response:
        """Answer one request."""
        if str(request.url) == self.settings.chatgpt_keys_url:
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1"}]})
        self.forms.append(dict(parse_qsl(request.content.decode())))
        if self.failure:
            return self.failure
        if str(request.url) == self.settings.chatgpt_revoke_url:
            return httpx.Response(200)
        id_token = jwt.encode(self.claims, self.key, "RS256", {"kid": "k1"})
        return httpx.Response(200, json={**self.tokens, "id_token": id_token})


def _make_login(**overrides: Any) -> tuple[ChatGPTLogin, FakeOpenAI, Path]:
    """Return a login, the OpenAI it talks to, and its file."""
    settings = make_settings(**overrides)
    openai = FakeOpenAI(settings)
    login = ChatGPTLogin(settings)
    login._client = httpx.Client(transport=httpx.MockTransport(openai.handle))
    return login, openai, settings.chatgpt_login_file


def _start(login: ChatGPTLogin, other_account: bool = False) -> dict[str, str]:
    """Start a sign-in, and return the query of the page to open."""
    url = login.start_login("http://127.0.0.1:8000/auth/callback", other_account)
    return {name: values[0] for name, values in parse_qs(urlparse(url).query).items()}


def _sign_in(
    login: ChatGPTLogin,
    openai: FakeOpenAI,
    app_id: str = "app-1",
    other_account: bool = False,
    **claims: Any,
) -> dict[str, str]:
    """Sign in, with any claims replaced. Returns the query of the page."""
    query = _start(login, other_account)
    openai.claims = {
        **openai.claims,
        "iss": openai.settings.chatgpt_issuer,
        "aud": app_id,
        "exp": time.time() + 60,
        "nonce": query["nonce"],
        **claims,
    }
    login.finish_login({"state": query["state"], "code": "code", "client_id": app_id})
    return query


def test_first_sign_in_saves_a_private_file() -> None:
    """A new app registers, and its login is saved for its owner only."""
    login, openai, path = _make_login()
    assert login.get_email() is None

    query = _sign_in(login, openai)

    assert query["client_id"] == "dynamic_agent_client"
    assert query["agent_name_hint"] == "Link"
    assert PLAN_SCOPE in query["scope"].split()
    assert openai.forms[0]["client_id"] == "app-1"
    assert openai.forms[0]["redirect_uri"] == query["redirect_uri"]
    assert login.get_email() == "neo@example.com"
    assert login.get_access_token() == "access-1"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "claims",
    [
        {"nonce": "other"},
        {"aud": "other-app"},
        {"iss": "https://evil.test"},
        {"exp": 1},
    ],
)
def test_bad_id_token_is_refused(claims: dict[str, Any]) -> None:
    """A token for another sign-in, app or issuer, or an old one, saves nothing."""
    login, openai, _ = _make_login()
    with pytest.raises(LoginFailed):
        _sign_in(login, openai, **claims)
    assert login.get_email() is None


def test_token_signed_by_someone_else_is_refused() -> None:
    """The signature must match OpenAI's published key."""
    login, openai, _ = _make_login()
    other = FakeOpenAI(openai.settings)

    def handle(request: httpx.Request) -> httpx.Response:
        is_keys = str(request.url) == openai.settings.chatgpt_keys_url
        other.claims = openai.claims
        return (openai if is_keys else other).handle(request)

    login._client = httpx.Client(transport=httpx.MockTransport(handle))
    with pytest.raises(LoginFailed):
        _sign_in(login, openai)


def test_reply_must_match_a_waiting_sign_in() -> None:
    """An unknown, used, old or refused sign-in fails before any request."""
    login, openai, _ = _make_login()
    query = _sign_in(login, openai)
    sent = len(openai.forms)

    for reply in (
        {"state": "unknown", "code": "code"},
        {"state": query["state"], "code": "code", "client_id": "app-1"},
        {"state": _start(login)["state"], "error": "access_denied"},
        {"state": _start(login)["state"], "code": "code", "client_id": "other"},
    ):
        with pytest.raises(LoginFailed):
            login.finish_login(reply)

    late, openai_late, _ = _make_login(chatgpt_login_timeout_seconds=0.001)
    state = _start(late)["state"]
    time.sleep(0.01)
    with pytest.raises(LoginFailed):
        late.finish_login({"state": state, "code": "code", "client_id": "app-1"})
    assert len(openai.forms) == sent
    assert openai_late.forms == []


def test_login_without_plan_permission_is_not_saved() -> None:
    """The next try registers again, so OpenAI asks for the permission again."""
    login, openai, _ = _make_login()
    openai.tokens["scope"] = "openid"
    with pytest.raises(LoginFailed, match="not allowed"):
        _sign_in(login, openai)
    assert _start(login)["client_id"] == "dynamic_agent_client"


def test_old_token_is_renewed_and_replaced() -> None:
    """A token about to end is swapped once, along with its refresh token."""
    login, openai, _ = _make_login()
    openai.tokens["expires_in"] = 10
    _sign_in(login, openai)
    openai.tokens = {
        "access_token": "access-2",
        "refresh_token": "refresh-2",
        "expires_in": 3600,
    }

    assert login.get_access_token() == "access-2"
    assert login.get_access_token() == "access-2"

    assert len(openai.forms) == 2
    assert openai.forms[1]["grant_type"] == "refresh_token"
    assert openai.forms[1]["refresh_token"] == "refresh-1"
    assert login._load_record().refresh_token == "refresh-2"


def test_parallel_calls_renew_once() -> None:
    """Two models on one login share the renewal, as it replaces the old token."""
    login, openai, _ = _make_login()
    openai.tokens["expires_in"] = 10
    _sign_in(login, openai)
    openai.tokens = {"access_token": "access-2", "expires_in": 3600}

    def handle_slowly(request: httpx.Request) -> httpx.Response:
        time.sleep(0.05)
        return openai.handle(request)

    other = ChatGPTLogin(openai.settings)
    for each in (login, other):
        each._client = httpx.Client(transport=httpx.MockTransport(handle_slowly))
    with ThreadPoolExecutor() as pool:
        calls = [pool.submit(each.get_access_token) for each in (login, other) * 4]

    assert {call.result() for call in calls} == {"access-2"}
    assert len(openai.forms) == 2


def test_failed_renewal() -> None:
    """An outage keeps the login. A login that ended signs the user out."""
    login, openai, _ = _make_login()
    openai.tokens["expires_in"] = 10
    _sign_in(login, openai)

    openai.failure = httpx.Response(503, text="down")
    assert login.get_access_token() == "access-1"

    record = login._load_record()
    login._save_record(record.model_copy(update={"expires_at": 0.0}))
    with pytest.raises(ProviderUnavailable):
        login.get_access_token()
    assert login.get_email() == "neo@example.com"

    openai.failure = httpx.Response(400, json={"error": "invalid_grant"})
    with pytest.raises(SignedOut):
        login.get_access_token()
    assert login.get_email() is None


def _fail_to_connect(request: httpx.Request) -> httpx.Response:
    """Stand in for a computer that is offline."""
    raise httpx.ConnectError("offline")


@pytest.mark.parametrize("handle", [None, _fail_to_connect])
def test_sign_out_keeps_only_the_ids(
    handle: Callable[[httpx.Request], httpx.Response] | None,
) -> None:
    """Signing out always works here. The next sign-in uses the same app id."""
    login, openai, path = _make_login()
    host = _sign_in(login, openai)["ext_agent_host_id"]
    if handle:
        login._client = httpx.Client(transport=httpx.MockTransport(handle))

    assert login.sign_out() is (handle is None)

    assert login.get_email() is None
    with pytest.raises(SignedOut):
        login.get_access_token()
    saved = path.read_text()
    assert not any(secret in saved for secret in ("access-1", "refresh-1", "neo@"))
    query = _start(login)
    assert query["client_id"] == "app-1"
    assert query["ext_agent_host_id"] == host
    assert "agent_name_hint" not in query


def test_another_account_is_refused() -> None:
    """The app id belongs to one account, so another one cannot take it over."""
    login, openai, _ = _make_login()
    _sign_in(login, openai)
    login.sign_out()
    with pytest.raises(LoginFailed, match="Use another account"):
        _sign_in(login, openai, sub="user-2")
    assert login.get_email() is None


def test_user_can_switch_accounts() -> None:
    """Another account gets an app id of its own, and replaces the first."""
    login, openai, path = _make_login()
    assert not login.has_account()
    host = _sign_in(login, openai)["ext_agent_host_id"]
    login.sign_out()
    assert login.has_account()

    # Not finished, so the first account still signs in with its app id.
    query = _start(login, other_account=True)
    assert query["client_id"] == "dynamic_agent_client"
    assert query["agent_name_hint"] == "Link"
    assert query["ext_agent_host_id"] == host
    assert _start(login)["client_id"] == "app-1"

    second = {"app_id": "app-2", "sub": "user-2", "email": "trinity@example.com"}
    _sign_in(login, openai, other_account=True, **second)
    assert login.get_email() == "trinity@example.com"
    login.sign_out()
    assert _start(login)["client_id"] == "app-2"
    assert "app-1" not in path.read_text()
