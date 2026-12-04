import json
import tempfile
import unittest
from datetime import date, timedelta

from budget_data_manager import BudgetDataManager


class BudgetCarryoverTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.manager = BudgetDataManager(base_dir=self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_rollover_keeps_salary_separate_and_carryover_spendable(self):
        manager = self.manager
        manager.default_salary = 2000.0
        manager.salary = 2000.0
        manager.carryover = 125.0
        manager.entries = []
        manager.extra_incomes = []

        new_month = "2099-01"
        new_start = date(2099, 1, 1)
        new_end = date(2099, 1, 31)
        manager._rollover_month(
            manager.current_month,
            new_month,
            live_rollover=True,
            old_end_date=date.today(),
            new_start_date=new_start,
            new_end_date=new_end,
            new_planned_next=new_end + timedelta(days=1),
        )

        with open(manager.get_month_file_path(new_month), "r", encoding="utf-8") as file:
            period = json.load(file)
        self.assertEqual(period["salary"], 2000.0)
        self.assertEqual(period["carryover"], 2125.0)

        manager.current_month = new_month
        manager.load_month(new_month)
        summary = manager.compute_summary()
        self.assertEqual(summary["salary"], 2000.0)
        self.assertEqual(summary["effective_income"], 4125.0)
        self.assertEqual(manager.compute_year_analytics(2099)["total_income"], 2000.0)

    def test_legacy_period_load_splits_salary_and_carryover(self):
        manager = self.manager
        period_start = date(2098, 1, 1)
        period_end = date(2098, 1, 31)
        period = {
            "month": "2098-01",
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "planned_next_payday": (period_end + timedelta(days=1)).isoformat(),
            "salary": 2125.0,
            "base_salary": 2000.0,
            "carryover": 125.0,
            "entries": [],
            "extra_incomes": [],
            "resisted": [],
        }
        manager._write_json(manager.get_month_file_path("2098-01"), period, create_backup=False)
        manager.current_month = "2098-01"
        manager.load_month("2098-01")

        summary = manager.compute_summary()
        self.assertEqual(manager.salary, 2000.0)
        self.assertEqual(manager.carryover, 125.0)
        self.assertEqual(summary["effective_income"], 2125.0)
        self.assertEqual(manager.compute_year_analytics(2098)["total_income"], 2000.0)

    def test_early_payday_keeps_new_salary_separate_from_carryover(self):
        manager = self.manager
        manager.default_salary = 2000.0
        manager.salary = 2000.0
        manager.carryover = 125.0
        manager.period_start = date(2097, 1, 1)
        manager.display_planned_next_payday = date(2097, 2, 1)
        manager.entries = []
        manager.extra_incomes = []

        ok, info = manager.preview_early_payday("2097-01-15")

        self.assertTrue(ok)
        self.assertEqual(info["new_salary"], 2000.0)
        self.assertEqual(info["carryover"], 2125.0)


if __name__ == "__main__":
    unittest.main()