from datetime import date, timedelta

from budget_data_manager import AUTO_BACKUPS_KEPT, BudgetDataManager


def manager(tmp_path):
    mgr = BudgetDataManager(base_dir=str(tmp_path))
    mgr.set_salary(2000)
    return mgr


def write_period(mgr, key, essential, initial=False):
    entries = [{"price": essential, "necessity": "Essential"}, {"price": 999, "necessity": "Unnecessary"}]
    mgr._write_json(mgr.get_month_file_path(key), {"entries": entries, "is_initial_period": initial}, False)


def test_runway_uses_last_three_full_periods(tmp_path):
    mgr = manager(tmp_path)
    for key, amount, initial in [("2000-01", 5000, False), ("2000-02", 300, False), ("2000-03", 600, False),
                                 ("2000-04", 900, False), ("2000-05", 10, True)]:
        write_period(mgr, key, amount, initial)
    assert mgr.get_savings_stats()["essential_cost"] == 600
    assert mgr.compute_summary()["savings_stats"]["essential_cost"] == 600


def test_hold_planned_lowers_daily_budget_only(tmp_path):
    mgr = manager(tmp_path)
    mgr.add_purchase("Trip", 600, (date.today() + timedelta(days=200)).isoformat())
    plain = mgr.calculate_daily_budget()
    mgr.set_hold_planned(True)
    held = mgr.calculate_daily_budget()
    assert held["held"] > 0 and held["remaining"] == plain["remaining"]
    assert held["daily_budget"] < plain["daily_budget"]
    assert BudgetDataManager(base_dir=str(tmp_path)).hold_planned


def test_category_limits_persist_and_drop_zero(tmp_path):
    mgr = manager(tmp_path)
    mgr.set_category_limits({"Food": 300, "Gaming": 0, "Nonsense": 5})
    assert BudgetDataManager(base_dir=str(tmp_path)).category_limits == {"Food": 300.0}


def test_auto_backup_once_a_day_keeps_newest_and_restores(tmp_path):
    mgr = manager(tmp_path)
    first = date(2030, 1, 1)
    for i in range(AUTO_BACKUPS_KEPT + 2):
        assert mgr.auto_backup(first + timedelta(days=i))
        assert not mgr.auto_backup(first + timedelta(days=i))
    saved = mgr.list_auto_backups()
    assert len(saved) == AUTO_BACKUPS_KEPT and saved[0][0] == "2030-01-09"
    mgr.set_salary(10)
    with open(saved[0][1], "rb") as f:
        mgr.restore_backup(f.read())
    assert mgr.salary == 2000


def test_reminders_cover_bills_payday_and_purchases(tmp_path):
    import reminders

    mgr = manager(tmp_path)
    today = date.today()
    mgr.add_recurring_bill({"description": "Rent", "price": 400, "start_date": today.isoformat()})
    mgr.add_purchase("Trip", 600, (today + timedelta(days=200)).isoformat())
    found = reminders.upcoming(mgr, lambda key, **kw: key + str(kw.get("name", "")), today)
    titles = [r.title for r in found]
    assert "rem_bill" in titles and "rem_payday" in titles
    assert all(r.day >= today for r in found)
    assert any("Rent" in r.body for r in found)


def test_reminder_time_persists_and_rejects_nonsense(tmp_path):
    mgr = manager(tmp_path)
    mgr.set_reminder_time("18:30")
    assert BudgetDataManager(base_dir=str(tmp_path)).reminder_time == "18:30"
    mgr.set_reminder_time("25:99")
    assert mgr.reminder_time == "10:00"
