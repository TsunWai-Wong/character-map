"""Tests that the user cookie reads back only as it was made."""

from src.user_cookie import make_user, read_user


def test_cookie_reads_back_as_its_user() -> None:
    """A new cookie names its user."""
    user_id, cookie = make_user("secret")

    assert read_user(cookie, "secret") == user_id


def test_changed_cookie_has_no_user() -> None:
    """A changed, cut or foreign cookie names nobody, and never raises."""
    user_id, cookie = make_user("secret")

    for changed in [f"x{cookie}", f"{cookie}x", f"{cookie}é", user_id, "", None]:
        assert read_user(changed, "secret") is None
    assert read_user(cookie, "another secret") is None
