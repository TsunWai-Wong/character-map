"""Cap a day's use, such as model calls, of each user, each IP and the whole app."""

from collections import Counter
from datetime import date


class DailyLimits:
    """Count use per user, per IP and in total, for one day.

    Not thread-safe: callers hold a lock.
    """

    def __init__(self, per_user: int, per_ip: int, total: int) -> None:
        """Set the limits.

        Args:
            per_user: Use a day for one user.
            per_ip: Use a day from one IP.
            total: Use a day for everyone.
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

    def add_use(self, user_id: str, ip: str, amount: int) -> None:
        """Add use, such as a run's model calls, to its user, IP and the total."""
        self._start_day()
        for key, _ in self._list_keys(user_id, ip):
            self._counts[key] += amount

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
