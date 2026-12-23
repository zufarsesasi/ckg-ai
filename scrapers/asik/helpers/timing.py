"""Seconds since this scraper process started, for the step lines of the job
log ("[12.3s] Step 4: Fill identitas"), so a slow step shows where the time
went. The prefix starts with a digit, so Rich never reads it as markup."""

from __future__ import annotations

import time

_T0 = time.monotonic()


def ts() -> str:
    return f"[{time.monotonic() - _T0:.1f}s]"
