"""Every form status the ASIK runner emits is counted exactly once
(FORM_SUCCEEDED / FORM_FAILED / FORM_SKIPPED in app/tasks/sync.py).

A status in none of the sets keeps `failed == 0` and stamps asik_synced_at on a
patient whose form never reached ASIK — so it is never retried. `no_button`
sat in "skipped" until 2026-12-31: 4 freshly registered patients were stamped
with their Nakes forms unsent. The statuses are read from the runner's source,
so a new one fails here until someone decides where it counts.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.tasks import sync

_RUNNER = Path(__file__).resolve().parents[2] / "scrapers" / "asik_sync" / "sync.py"
_EMIT = re.compile(r'(?:\["status"\] = |"status": |_vanished_record\(target, )"([a-z_]+)"')


def _runner_statuses() -> set[str]:
    return set(_EMIT.findall(_RUNNER.read_text()))


def test_every_runner_status_counts_exactly_once():
    found = _runner_statuses()
    assert {"submitted", "no_button", "row_vanished", "skipped_no_section"} <= found
    sets = (sync.FORM_SUCCEEDED, sync.FORM_FAILED, sync.FORM_SKIPPED)
    for status in found:
        assert sum(status in s for s in sets) == 1, status


def test_a_missing_input_data_button_is_retried():
    # The runner only reaches no_button for a form it has data for.
    assert "no_button" in sync.FORM_FAILED
    assert "row_vanished" in sync.FORM_FAILED
    # Forms we have nothing for, or are deliberately held, never block the stamp.
    assert {"skipped_no_section", "incomplete_data"} <= sync.FORM_SKIPPED
