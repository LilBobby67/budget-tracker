"""Headless check that a packaged build can open, save and reopen a budget.

``BudgetTracker.exe --self-test <folder>``: the folder may be empty (fresh install) or hold data
written by an earlier version (upgrade). Exit code 0 means every existing record survived.
"""
from __future__ import annotations

import traceback

from budget_data_manager import BudgetDataManager


def _records(manager: BudgetDataManager):
    return sorted((e.get("description", ""), e.get("price", 0.0)) for e in manager.entries)


def run(folder: str) -> int:
    try:
        first = BudgetDataManager(base_dir=folder)
        assert not first.damaged, first.damaged
        if not first.onboarding_completed:
            first.skip_onboarding()
        before = _records(first)
        first.add_entry({"description": "smoke test", "price": 1.25})
        second = BudgetDataManager(base_dir=folder)
        assert not second.damaged, second.damaged
        assert _records(second) == sorted(before + [("smoke test", 1.25)]), "records changed"
        second.compute_summary()
        return 0
    except Exception:
        with open(folder.rstrip("\\/") + ".selftest.log", "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())  # a windowed exe has no console
        return 1


if __name__ == "__main__":
    import sys

    sys.exit(run(sys.argv[1]))
