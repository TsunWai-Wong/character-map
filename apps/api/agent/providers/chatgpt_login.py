"""Sign in with ChatGPT, so that model calls use the user's own plan.

The flow is OpenAI's, for open-source apps that run on the user's computer. See
developers.openai.com/siwc/token-sharing-open-source.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import logging
import os
import secrets
import tempfile
import time
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlencode

import httpx
import jwt
from pydantic import BaseModel, ConfigDict

from ..models import JsonObject
from .fallback import ProviderUnavailable

if TYPE_CHECKING:
    from src.config import Settings

logger = logging.getLogger(__name__)

# OpenAI's name for an app that has no client id yet.
NEW_CLIENT = "dynamic_agent_client"

# The permission to use the plan. A login may come back without it.
PLAN_SCOPE = "chatgpt.tokens.use.direct"

# Refresh errors that only a new sign-in can fix.
ENDED_CODES = frozenset(
    {
        "invalid_grant",
        "invalid_refresh_token",
        "token_expired",
        "refresh_token_expired",
        "refresh_token_invalidated",
        "refresh_token_reused",
    }
)


class SignedOut(Exception):
    """Nobody is signed in, or the login has ended."""


class LoginFailed(Exception):
    """A sign-in did not finish. The message is for the user."""


class LoginRecord(BaseModel):
    """What the login file holds. Signing out keeps only the ids."""

    model_config = ConfigDict(frozen=True)

    # Names this computer to OpenAI. It stays the same across sign-ins.
    host_id: str
    # OpenAI gives these at an account's first sign-in. Its next one reuses them.
    client_id: str | None = None
    subject: str | None = None

    email: str | None = None
    id_token: str | None = None
    access_token: str | None = None
    refresh_token: str | None = None
    expires_at: float = 0.0


class LoginAttempt(BaseModel):
    """A sign-in that waits for the browser to come back."""

    model_config = ConfigDict(frozen=True)

    client_id: str | None
    nonce: str
    verifier: str
    redirect_uri: str
    started_at: float


class ChatGPTLogin:
    """One ChatGPT account, kept in a file only this user can read."""

    def __init__(self, settings: Settings) -> None:
        """Set up the login. Nothing is read or sent yet.

        Args:
            settings: Application settings.
        """
        self._settings = settings
        self._path = settings.chatgpt_login_file
        self._client = httpx.Client(timeout=settings.http_timeout_s)
        self._attempts: dict[str, LoginAttempt] = {}

    def start_login(self, redirect_uri: str, other_account: bool = False) -> str:
        """Begin a sign-in.

        Args:
            redirect_uri: Where the browser comes back to, on 127.0.0.1.
            other_account: Whether to take any account, instead of the one that
                signed in before. That one is forgotten once this sign-in works.

        Returns:
            The OpenAI page to open in the browser.
        """
        settings = self._settings
        with self._lock_file():
            record = self._load_record()
            self._save_record(record)
        client_id = None if other_account else record.client_id

        for state, attempt in list(self._attempts.items()):
            if self._is_old(attempt):
                self._attempts.pop(state, None)

        state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
        self._attempts[state] = LoginAttempt(
            client_id=client_id,
            nonce=nonce,
            verifier=verifier,
            redirect_uri=redirect_uri,
            started_at=time.time(),
        )
        digest = hashlib.sha256(verifier.encode()).digest()
        query = {
            "client_id": client_id or NEW_CLIENT,
            "ext_agent_host_id": record.host_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "scope": " ".join([*settings.chatgpt_scopes, PLAN_SCOPE]),
            "resource": settings.chatgpt_resource,
            "state": state,
            "nonce": nonce,
            "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        }
        if client_id is None:
            query["agent_name_hint"] = settings.chatgpt_app_name
        return f"{settings.chatgpt_authorize_url}?{urlencode(query)}"

    def finish_login(self, reply: Mapping[str, str]) -> None:
        """Turn the browser's reply into a saved login.

        Args:
            reply: The query of the callback.

        Raises:
            LoginFailed: The reply is not valid, or the user said no.
        """
        attempt = self._attempts.pop(reply.get("state", ""), None)
        if attempt is None or self._is_old(attempt):
            raise LoginFailed("This sign-in is too old. Start it again from the app.")
        if "error" in reply:
            raise LoginFailed("The sign-in was not approved.")
        client_id = reply.get("client_id") or attempt.client_id
        if not client_id or attempt.client_id not in (None, client_id):
            raise LoginFailed("ChatGPT sent a reply for another app. Try again.")
        try:
            tokens = self._post_token(
                grant_type="authorization_code",
                client_id=client_id,
                code=reply.get("code", ""),
                code_verifier=attempt.verifier,
                redirect_uri=attempt.redirect_uri,
            ).raise_for_status()
            claims = self._read_identity(
                tokens.json()["id_token"], client_id, attempt.nonce
            )
        except (httpx.HTTPError, jwt.PyJWTError, KeyError) as error:
            # Only the type: the message may hold part of a token.
            logger.warning("ChatGPT sign-in failed: %s", type(error).__name__)
            raise LoginFailed("ChatGPT could not sign you in. Try again.") from error
        # Not saved without the permission, so the next try asks for it again.
        if PLAN_SCOPE not in tokens.json().get("scope", "").split():
            raise LoginFailed("The app was not allowed to use your ChatGPT plan.")

        with self._lock_file():
            record = self._load_record()
            # An app id belongs to one account.
            if attempt.client_id and record.subject != claims["sub"]:
                raise LoginFailed(
                    "This is not the ChatGPT account you used before. To switch, "
                    'choose "Use another account" in the app.'
                )
            identity = {
                "client_id": client_id,
                "subject": claims["sub"],
                "email": claims.get("email"),
            }
            # Without the old tokens, which may be another account's.
            record = self._drop_tokens(record).model_copy(update=identity)
            self._save_record(self._add_tokens(record, tokens.json()))

    def get_access_token(self) -> str:
        """Return a token for one model call, renewed if it is about to end.

        Returns:
            The token.

        Raises:
            SignedOut: The user must sign in first.
            ProviderUnavailable: The token ended, and OpenAI gave no new one.
        """
        # One refresh at a time: each one replaces the refresh token.
        with self._lock_file():
            record = self._load_record()
            if record.access_token is None or record.client_id is None:
                raise SignedOut("Sign in with ChatGPT first.")
            left = record.expires_at - time.time()
            if left > self._settings.chatgpt_refresh_margin_seconds:
                return record.access_token

            response = self._post_token(
                grant_type="refresh_token",
                client_id=record.client_id,
                refresh_token=record.refresh_token or "",
            )
            if response.is_success:
                record = self._add_tokens(record, response.json())
                self._save_record(record)
            elif _read_code(response) in ENDED_CODES:
                self._save_record(self._drop_tokens(record))
                raise SignedOut("The ChatGPT login has ended. Sign in again.")
            elif left <= 0:
                raise ProviderUnavailable(
                    f"ChatGPT did not renew the login: HTTP {response.status_code}"
                )
            return record.access_token or ""

    def get_email(self) -> str | None:
        """Return the account's email, or None when nobody is signed in."""
        record = self._load_record()
        return (record.email or "") if record.access_token else None

    def has_account(self) -> bool:
        """Say whether an account has signed in before, even if it is out now."""
        return self._load_record().client_id is not None

    def sign_out(self) -> bool:
        """End the login here and at OpenAI.

        Returns:
            Whether OpenAI confirmed it. If not, the user can disconnect the app
            in ChatGPT's settings.
        """
        with self._lock_file():
            record = self._load_record()
            if record.access_token is None:
                return True
            self._save_record(self._drop_tokens(record))
        try:
            response = self._client.post(
                self._settings.chatgpt_revoke_url,
                data={
                    "token": record.refresh_token or "",
                    "token_type_hint": "refresh_token",
                    "client_id": record.client_id or "",
                },
            )
        except httpx.HTTPError:
            return False
        return response.is_success

    def _is_old(self, attempt: LoginAttempt) -> bool:
        """Say whether a sign-in has waited too long."""
        limit = self._settings.chatgpt_login_timeout_seconds
        return time.time() - attempt.started_at > limit

    def _post_token(self, **fields: str) -> httpx.Response:
        """Ask OpenAI for tokens, with the fields of one grant."""
        return self._client.post(
            self._settings.chatgpt_token_url,
            data={**fields, "resource": self._settings.chatgpt_resource},
        )

    def _read_identity(self, id_token: str, client_id: str, nonce: str) -> JsonObject:
        """Check an ID token, and return what it says about the user.

        Args:
            id_token: The token.
            client_id: The app the token must be for.
            nonce: The sign-in the token must be for.

        Returns:
            The claims.

        Raises:
            httpx.HTTPError: OpenAI's keys could not be fetched.
            jwt.PyJWTError: The token is not valid.
            KeyError: No key matches the token.
        """
        keys = self._client.get(self._settings.chatgpt_keys_url).raise_for_status()
        claims: JsonObject = jwt.decode(
            id_token,
            jwt.PyJWKSet.from_dict(keys.json())[
                jwt.get_unverified_header(id_token)["kid"]
            ],
            algorithms=["RS256"],
            audience=client_id,
            issuer=self._settings.chatgpt_issuer,
            options={"require": ["exp", "sub", "nonce"]},
        )
        if not secrets.compare_digest(claims["nonce"], nonce):
            raise jwt.InvalidTokenError("The token is for another sign-in.")
        return claims

    @staticmethod
    def _add_tokens(record: LoginRecord, tokens: JsonObject) -> LoginRecord:
        """Return a record with new tokens. A token that was not sent stays."""
        names = ("id_token", "access_token", "refresh_token")
        new = {name: tokens[name] for name in names if tokens.get(name)}
        expires_at = time.time() + tokens["expires_in"]
        return record.model_copy(update={**new, "expires_at": expires_at})

    @staticmethod
    def _drop_tokens(record: LoginRecord) -> LoginRecord:
        """Return a record with only the ids, for a later sign-in."""
        return LoginRecord(
            **record.model_dump(include={"host_id", "client_id", "subject"})
        )

    @contextmanager
    def _lock_file(self) -> Iterator[None]:
        """Keep other threads and processes off the login file."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _load_record(self) -> LoginRecord:
        """Read the login file. Without one, this computer gets its id."""
        if not self._path.exists():
            return LoginRecord(host_id=f"urn:uuid:{uuid.uuid4()}")
        return LoginRecord.model_validate_json(self._path.read_text())

    def _save_record(self, record: LoginRecord) -> None:
        """Replace the login file in one step."""
        # mkstemp makes a file that only this user can read.
        handle, name = tempfile.mkstemp(dir=self._path.parent)
        with os.fdopen(handle, "w") as file:
            file.write(record.model_dump_json())
        Path(name).replace(self._path)


def _read_code(response: httpx.Response) -> str | None:
    """Return the error code of a failed token request, if it has one."""
    try:
        error = response.json().get("error")
    except ValueError:
        return None
    return error.get("code") if isinstance(error, dict) else error
