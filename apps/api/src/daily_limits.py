"""Cap the model calls a day of each user, each IP and the whole app."""

from collections import Counter
from datetime import date


class DailyLimits:
    """Count model calls per user, per IP and in total, for one day.

    Not thread-safe: callers hold a lock.
    """

    def __init__(self, per_user: int, per_ip: int, total: int) -> None:
        """Set the limits.

        Args:
            per_user: Calls a day for one user.
            per_ip: Calls a day from one IP.
            total: Calls a day for everyone.
        """
        self._per_user = per_user
        self._per_ip = per_ip
        self._total = total
        self._day = date.today()
        self._counts: Counter[str] = Counter()

    def is_over(self, user_id: str, ip: str) -> bool:
        """Say whether any counter of this user and IP has reached its limit."""
        self._start_day()
        return any(
            self._counts[key] >= limit for key, limit in self._list_keys(user_id, ip)
        )

    def add_calls(self, user_id: str, ip: str, calls: int) -> None:
        """Add a run's model calls to its user's, its IP's and the total."""
        self._start_day()
        for key, _ in self._list_keys(user_id, ip):
            self._counts[key] += calls

    def _list_keys(self, user_id: str, ip: str) -> list[tuple[str, int]]:
        """Return each counter's key and its limit."""
        return [
            (f"user:{user_id}", self._per_user),
            (f"ip:{ip}", self._per_ip),
            ("total", self._total),
        ]

    def _start_day(self) -> None:
        """Clear the counters when the day has changed."""
        today = date.today()
        if today != self._day:
            self._day = today
            self._counts.clear()
