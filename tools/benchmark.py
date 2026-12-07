"""Reproducible save and rendering-data baseline on a large budget (see docs/performance.md).

    python tools/benchmark.py [years] [entries_per_month]
"""
import json
import os
import platform
import statistics
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from budget_data_manager import BudgetDataManager  # noqa: E402


def timed(fn, repeat=20):
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return f"median {statistics.median(samples):7.1f} ms   max {max(samples):7.1f} ms"


def main(years: int = 5, per_month: int = 200) -> None:
    with tempfile.TemporaryDirectory() as folder:
        m = BudgetDataManager(base_dir=folder)
        m.skip_onboarding()
        rows = [
            {"id": i, "date": "2026-01-05", "description": f"item {i}", "category": "Other",
             "type": "Everyday Expense", "necessity": "Essential", "price": 3.5, "comment": ""}
            for i in range(1, per_month + 1)
        ]
        year = int(m.current_month[:4])
        for y in range(year - years, year):
            for month in range(1, 13):
                with open(m.get_month_file_path(f"{y}-{month:02d}"), "w", encoding="utf-8") as f:
                    json.dump({"salary": 2000, "entries": rows}, f)
        m.entries = [dict(r) for r in rows]
        m.save_current_month()

        print(f"{platform.system()} {platform.machine()}, Python {platform.python_version()}")
        print(f"{years} years x 12 months x {per_month} entries")
        print("start-up       ", timed(lambda: BudgetDataManager(base_dir=folder), 5))
        m.reload()
        print("add entry      ", timed(lambda: m.add_entry({"description": "x", "price": 1})))
        print("compute_summary", timed(m.compute_summary))
        print("year analytics ", timed(lambda: m.compute_year_analytics(year - 1)))
        print("full backup    ", timed(m.export_backup, 5))


if __name__ == "__main__":
    main(*[int(a) for a in sys.argv[1:3]])
