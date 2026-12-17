"""Tests that each daily limit counts its own calls, for one day."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from src import daily_limits
from src.daily_limits import DailyLimits


def test_each_limit_counts_its_own_calls() -> None:
    """The user, IP and total limits stop runs once reached, and only theirs."""
    limits = DailyLimits(per_user=2, per_ip=3, total=4)

    limits.add_calls("ann", "ip-1", 2)
    assert limits.is_over("ann", "ip-2")
    assert not limits.is_over("bob", "ip-1")

    limits.add_calls("bob", "ip-1", 1)
    assert limits.is_over("cat", "ip-1")
    assert not limits.is_over("cat", "ip-2")

    limits.add_calls("dan", "ip-3", 1)
    assert limits.is_over("eve", "ip-4")


def test_new_day_clears_the_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Calls made yesterday no longer count."""
    limits = DailyLimits(per_user=1, per_ip=1, total=1)
    limits.add_calls("ann", "ip-1", 1)

    tomorrow = date.today() + timedelta(days=1)
    monkeypatch.setattr(daily_limits, "date", SimpleNamespace(today=lambda: tomorrow))

    assert not limits.is_over("ann", "ip-1")
