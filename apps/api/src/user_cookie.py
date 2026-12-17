"""Make and check the signed cookie that gives each browser its user id.

A user is a browser, not a person: there is no login.
"""

import base64
import hashlib
import hmac
import secrets


def make_user(secret: str) -> tuple[str, str]:
    """Make a new user.

    Args:
        secret: The key that signs the cookie.

    Returns:
        The user id, and the cookie value `<id>.<signature>`.
    """
    user_id = secrets.token_urlsafe(16)
    return user_id, f"{user_id}.{_sign(user_id, secret)}"


def read_user(cookie: str | None, secret: str) -> str | None:
    """Return the user id of a cookie.

    Args:
        cookie: The cookie value, if the request has one.
        secret: The key that signed it.

    Returns:
        The id, or None if the cookie is missing or was changed.
    """
    user_id, _, signature = (cookie or "").rpartition(".")
    # Bytes, because compare_digest raises on text outside ASCII.
    expected = _sign(user_id, secret).encode()
    if user_id and hmac.compare_digest(signature.encode(), expected):
        return user_id
    return None


def _sign(user_id: str, secret: str) -> str:
    """Return the HMAC-SHA256 of a user id, in base64url without padding."""
    digest = hmac.new(secret.encode(), user_id.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
