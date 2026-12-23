"""Decide what an automatic start should do, because GitHub starts scheduled jobs hours late.

    python3 -m morning.clock     (from scripts/) waits until 06:00 Taiwan if that is near, then prints go=true or go=false
"""

from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta

from . import store

START_HOUR = 6
# A GitHub job may run for 6 hours. Waiting longer than this would be cut off.
LONGEST_WAIT = timedelta(hours=5, minutes=50)
# A start after this is too late to be a morning brief.
LAST_HOUR = 14


def wait_for(now: datetime) -> timedelta | None:
    """How long to wait before building: zero in the morning, None when this start should do nothing."""
    start = now.replace(hour=START_HOUR, minute=0, second=0, microsecond=0)
    if now >= start:
        return timedelta(0) if now.hour < LAST_HOUR else None
    return start - now if start - now <= LONGEST_WAIT else None


def main() -> int:
    wait = wait_for(store.now_tst())
    if wait:
        print(f"Waiting {wait} for {START_HOUR:02d}:00 Taiwan.", file=sys.stderr, flush=True)
        while (left := wait_for(store.now_tst())):  # read the clock again: a long sleep can drift
            time.sleep(min(left.total_seconds(), 300))
    print(f"go={'false' if wait is None else 'true'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
