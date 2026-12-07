from datetime import date, timedelta

import budget_data_manager as bdm


def manager(tmp_path, monkeypatch):
    monkeypatch.setattr(bdm, "resolve_storage_dir", lambda is_mobile=False: str(tmp_path))
    m = bdm.BudgetDataManager(base_dir=str(tmp_path))
    m.complete_onboarding(1000, monthly_salary=2000, salary_day=25, language="en")
    return m


def test_monthly_amount_counts_paydays_before_the_date(tmp_path, monkeypatch):
    m = manager(tmp_path, monkeypatch)
    item = {"price": 900.0, "saved": 0.0, "due_date": "2027-03-01"}
    plan = m.purchase_plan(item, date(2026, 12, 7))  # Dec, Jan and Feb 25
    assert (plan["months"], plan["per_month"], plan["overdue"]) == (3, 300.0, False)
    assert m.purchase_plan(item, date(2027, 3, 2))["overdue"]


def test_money_is_part_of_savings_and_never_counted_twice(tmp_path, monkeypatch):
    m = manager(tmp_path, monkeypatch)
    m.add_savings_entry("deposit", 100)
    due = (date.today() + timedelta(days=200)).isoformat()
    first = m.add_purchase("Trip", 500, due, 80)  # already inside savings
    assert m.get_savings_balance() == 100
    second = m.add_purchase("Bike", 300, due, 50)  # only 20 left unclaimed
    assert m.get_savings_balance() == 130
    m.fund_purchase(first["id"], 40)
    assert m.get_savings_balance() == 170 and first["saved"] == 120
    before = m.compute_summary()["remaining_salary"]
    m.complete_purchase(first["id"], 400)  # price 500: 400 from this month, 100 from savings
    assert m.get_savings_balance() == 70 and first["done"]
    assert m.compute_summary()["remaining_salary"] == before - 400
    m.delete_purchase(second["id"])
    assert m.get_savings_balance() == 70

    reloaded = bdm.BudgetDataManager(base_dir=str(tmp_path))
    assert [x["name"] for x in reloaded.purchases] == ["Trip"]


def test_saving_lowers_the_balance_and_marks_the_month_done(tmp_path, monkeypatch):
    m = manager(tmp_path, monkeypatch)
    before = m.compute_summary()["remaining_salary"]
    entry = m.add_savings_entry("deposit", 100)
    assert m.compute_summary()["remaining_salary"] == before - 100
    assert m.calculate_daily_budget()["remaining"] == before - 100

    due = (date.today() + timedelta(days=200)).isoformat()
    trip = m.add_purchase("Trip", 600, due)
    bike = m.add_purchase("Bike", 600, due)
    monthly = m.purchase_plan(trip)["per_month"]
    m.fund_purchase(trip["id"], monthly)
    plan = m.purchase_plan(trip)
    assert plan["month_done"] and plan["per_month"] == monthly and bike["saved"] == 0
    assert round(before - m.compute_summary()["remaining_salary"], 2) == round(100 + monthly, 2)

    m.add_savings_entry("deposit", 600)
    m.complete_purchase(trip["id"])  # the whole price leaves savings and is not handed back
    assert round(m.get_savings_balance(), 2) == round(100 + monthly, 2)
    assert round(before - m.compute_summary()["remaining_salary"], 2) == round(700 + monthly, 2)
    m.delete_savings_entry(entry["id"])
    assert round(before - m.compute_summary()["remaining_salary"], 2) == round(600 + monthly, 2)


def test_paying_ahead_lowers_the_monthly_amount(tmp_path, monkeypatch):
    m = manager(tmp_path, monkeypatch)
    item = m.add_purchase("Trip", 900, (date.today() + timedelta(days=100)).isoformat())
    months = m.purchase_plan(item)["months"]
    monthly = m.purchase_plan(item)["per_month"]
    m.fund_purchase(item["id"], monthly)
    assert m.purchase_plan(item)["per_month"] == monthly
    m.fund_purchase(item["id"], 100)  # more, although the month was done
    plan = m.purchase_plan(item)
    assert plan["month_done"] and plan["per_month"] < monthly
    assert abs(plan["per_month"] * (months - 1) - plan["remaining"]) < 0.05


def test_a_smaller_deposit_shows_the_later_monthly_amount(tmp_path, monkeypatch):
    m = manager(tmp_path, monkeypatch)
    item = m.add_purchase("Trip", 900, (date.today() + timedelta(days=100)).isoformat())
    months = m.purchase_plan(item)["months"]
    later = m.preview_deposit(item, 100)["later_per_month"]
    m.fund_purchase(item["id"], 100)
    plan = m.purchase_plan(item)
    assert plan["per_month"] == later == round(800 / (months - 1), 2)
    assert plan["due_now"] > 0 and not plan["month_done"]
