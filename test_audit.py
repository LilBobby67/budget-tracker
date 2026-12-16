"""Regression tests for the audit findings (GitHub issues #1-#13)."""
import csv
import json
import os
import subprocess
import time
from datetime import date, timedelta

import pytest

import budget_data_manager as bdm
import ed25519
import fx
import storage
import updater
from budget_data_manager import BudgetDataManager
from storage import BudgetError


def make(path) -> BudgetDataManager:
    m = BudgetDataManager(base_dir=str(path))
    if not m.onboarding_completed:
        m.skip_onboarding()
    return m


def read(path) -> bytes:
    with open(path, "rb") as f:
        return f.read()


# --- H1: damaged files -------------------------------------------------------

@pytest.mark.parametrize("which", ["config", "month"])
def test_damaged_file_survives_startup_and_can_be_restored(tmp_path, which):
    m = make(tmp_path)
    m.add_savings_entry("deposit", 500)
    m.add_entry({"description": "Rent", "price": 100})
    path = m.config_path if which == "config" else m.get_month_file_path(m.current_month)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"entries": [')
    broken = read(path)

    again = BudgetDataManager(base_dir=str(tmp_path))
    assert again.damaged == [path]
    assert read(path) == broken
    with pytest.raises(BudgetError):
        again.add_entry({"description": "x", "price": 1})
    assert read(path) == broken

    restored, failed = again.restore_damaged()
    assert restored and not failed and not again.damaged
    assert again.get_savings_balance() == 500
    assert [e["description"] for e in again.entries] == ["Rent"]
    assert any(".corrupt-" in n for n in os.listdir(os.path.dirname(path)))


def test_damaged_past_period_does_not_block_current_work(tmp_path):
    m = make(tmp_path)
    path = m.get_month_file_path("2020-01")
    with open(path, "w", encoding="utf-8") as f:
        f.write("{")
    with pytest.raises(BudgetError):
        m.load_month("2020-01")
    m.add_entry({"description": "still works", "price": 1})
    assert read(path) == b"{" and m.unreadable == [path]


# --- H2: two instances -------------------------------------------------------

def test_second_instance_cannot_overwrite_the_first(tmp_path):
    a = make(tmp_path)
    b = BudgetDataManager(base_dir=str(tmp_path))
    a.add_entry({"description": "from a", "price": 1})
    with pytest.raises(BudgetError) as err:
        b.add_entry({"description": "from b", "price": 2})
    assert err.value.code == "stale"
    b.add_entry({"description": "from b", "price": 2})  # reloaded, so the retry is safe
    final = BudgetDataManager(base_dir=str(tmp_path))
    assert sorted(e["description"] for e in final.entries) == ["from a", "from b"]


# --- H3: reused ids ----------------------------------------------------------

def test_reopening_a_task_never_deletes_an_unrelated_expense(tmp_path):
    m = make(tmp_path)
    task = m.add_todo({"title": "Buy", "amount": 10})
    m.toggle_todo(task["id"])
    m.delete_entry(m.entries[0]["id"])
    m.add_entry({"description": "Unrelated", "price": 5})
    result = m.toggle_todo(task["id"])
    assert result["refunded"] == 0
    assert [e["description"] for e in m.entries] == ["Unrelated"]


def test_legacy_task_link_to_wrong_expense_is_dropped(tmp_path):
    m = make(tmp_path)
    task = m.add_todo({"title": "Buy", "amount": 10})
    m.add_entry({"description": "Unrelated", "price": 5})
    task_ref = m.todo_tasks[0]
    task_ref.update(done=True, entry_id=m.entries[0]["id"], entry_month=m.current_month)
    m.save_config()
    again = BudgetDataManager(base_dir=str(tmp_path))
    again.toggle_todo(task["id"])
    assert [e["description"] for e in again.entries] == ["Unrelated"]


# --- H4: currency ------------------------------------------------------------

def test_currency_locks_once_money_is_recorded(tmp_path):
    m = make(tmp_path)
    m.set_currency("$")
    m.set_currency("€")
    m.add_entry({"description": "x", "price": 100})
    with pytest.raises(BudgetError):
        m.set_currency("$")
    assert m.currency == "€" and m.entries[0]["currency"] == "€"


# --- H5: all or nothing ------------------------------------------------------

def _state(base):
    out = {}
    for folder in (base, os.path.join(base, "monthly_data")):
        for name in os.listdir(folder):
            if name.startswith("budget_") and name.endswith(".json"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    data = json.load(f)
                for key in ("last_saved_at", "closed_at"):
                    data.pop(key, None)
                out[name] = data
    return out


def _fail_after(monkeypatch, writes):
    real, count = storage.write_atomic, {"n": 0}

    def flaky(path, text):
        if count["n"] >= writes:
            raise OSError("power cut")
        count["n"] += 1
        real(path, text)

    monkeypatch.setattr(storage, "write_atomic", flaky)


@pytest.mark.parametrize("action", ["task", "payday"])
@pytest.mark.parametrize("writes", [0, 1, 2])
def test_interrupted_write_leaves_old_or_new_state(tmp_path, monkeypatch, action, writes):
    m = make(tmp_path)
    task = m.add_todo({"title": "Buy", "amount": 10})
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    if action == "payday":
        m.set_salary_day((date.today() + timedelta(days=10)).day)
        m.add_entry({"description": "moves", "price": 3, "date": tomorrow})
    old = _state(str(tmp_path))
    _fail_after(monkeypatch, writes)
    with pytest.raises(OSError):
        if action == "task":
            m.toggle_todo(task["id"])
        else:
            ok, info = m.trigger_early_payday(tomorrow)
            assert ok, info
    monkeypatch.undo()

    after = BudgetDataManager(base_dir=str(tmp_path))
    new = _state(str(tmp_path))
    assert not after.damaged
    if writes == 0:  # the journal was never written
        assert new == old
    else:  # the journal exists, so the commit is completed on restart
        if action == "task":
            assert after.todo_tasks[0]["done"] and [e["description"] for e in after.entries] == ["Buy"]
        else:
            assert [e["description"] for e in after.entries] == ["moves"]


# --- M2 / M3 -----------------------------------------------------------------

def test_editing_salary_keeps_carryover(tmp_path):
    m = make(tmp_path)
    m.set_salary(1000)
    m.carryover = 200
    m.save_current_month()
    m.set_salary(1200)  # equals salary + carryover: must not be mistaken for the old format
    again = BudgetDataManager(base_dir=str(tmp_path))
    assert (again.salary, again.carryover) == (1200, 200)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "nan", "1e999"])
def test_non_finite_amounts_are_rejected(tmp_path, bad):
    m = make(tmp_path)
    for call in (
        lambda: m.add_entry({"description": "x", "price": bad}),
        lambda: m.set_salary(bad),
        lambda: m.add_savings_entry("deposit", bad),
        lambda: m.add_extra_income(bad),
        lambda: m.add_todo({"title": "x", "amount": bad}),
        lambda: m.set_want_limit(bad),
    ):
        with pytest.raises(ValueError):
            call()
    assert not m.entries and not m.savings_entries and not m.todo_tasks and m.salary == 0
    with pytest.raises(ValueError):
        storage.parse_amount(bad)


def test_non_finite_amount_on_disk_is_treated_as_damaged(tmp_path):
    m = make(tmp_path)
    path = m.get_month_file_path(m.current_month)
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"entries": [{"price": NaN}]}')
    assert BudgetDataManager(base_dir=str(tmp_path)).damaged == [path]


# --- M4: backup --------------------------------------------------------------

def test_full_backup_restores_into_a_clean_install(tmp_path):
    src = make(tmp_path / "a")
    src.set_salary(900)
    src.add_entry({"description": "Rent", "price": 100})
    src.add_savings_entry("deposit", 50)
    src.add_todo({"title": "Call"})
    blob = src.export_backup()

    dst = BudgetDataManager(base_dir=str(tmp_path / "b"))
    dst.restore_backup(blob)
    assert dst.salary == 900 and dst.get_savings_balance() == 50
    assert [e["description"] for e in dst.entries] == ["Rent"]
    assert [t["title"] for t in dst.todo_tasks] == ["Call"]


@pytest.mark.parametrize("blob", [
    b"garbage",
    b"{}",
    b'{"format": "budget-tracker-backup", "version": 1, "config": {}, "periods": {"../x": {}}}',
    b'{"format": "budget-tracker-backup", "version": 1, "config": {}, "periods": {"2026-01": {"entries": [1]}}}',
    b'{"format": "budget-tracker-backup", "version": 1, "config": {"default_salary": "abc"}, "periods": {}}',
])
def test_invalid_backup_changes_nothing(tmp_path, blob):
    m = make(tmp_path)
    m.add_entry({"description": "keep", "price": 1})
    old = _state(str(tmp_path))
    with pytest.raises(BudgetError):
        m.restore_backup(blob)
    assert _state(str(tmp_path)) == old


# --- M5: payday while open ----------------------------------------------------

def test_write_after_payday_goes_to_the_new_period(tmp_path, monkeypatch):
    m = make(tmp_path)
    m.add_entry({"description": "old", "price": 1})
    old_key, later = m.current_month, m.display_planned_next_payday + timedelta(days=1)

    class Later(date):
        @classmethod
        def today(cls):
            return later

    monkeypatch.setattr(bdm, "date", Later)
    with pytest.raises(BudgetError) as err:  # ids belong to the closed period
        m.delete_entry(m.entries[0]["id"])
    assert err.value.code == "period_rolled"
    m.add_entry({"description": "new", "price": 2})
    assert m.current_month != old_key
    assert [e["description"] for e in m.entries] == ["new"]
    with open(m.get_month_file_path(old_key), encoding="utf-8") as f:
        assert [e["description"] for e in json.load(f)["entries"]] == ["old"]


# --- M6: CSV ------------------------------------------------------------------

def test_csv_formulas_are_written_as_text(tmp_path):
    m = make(tmp_path)
    m.add_entry({"description": '=HYPERLINK("x")', "comment": "@SUM(1)", "price": -3})
    out = tmp_path / "out.csv"
    m.export_csv(str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        row = list(csv.reader(f))[1]
    assert row[2] == "'=HYPERLINK(\"x\")" and row[7] == "'@SUM(1)" and row[6] == "-3.00"


@pytest.fixture(autouse=True)
def _forget_failed_addresses():
    fx._failed.clear()
    yield
    fx._failed.clear()


# --- M7: old rates ------------------------------------------------------------

def test_old_rate_is_reported_with_its_age(tmp_path, monkeypatch):
    m = make(tmp_path)
    ts = time.time() - 5 * 86400
    (tmp_path / fx.CACHE_FILE).write_text(json.dumps({"base": "EUR", "ts": ts, "rates": {"USD": 2.0}}))

    def offline(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(fx, "_fetch", offline)
    quote = m.quote_conversion(10, "USD")
    assert quote == {"amount": 5.0, "rate": 2.0, "ts": ts, "stale": True}
    assert m.convert_to_main(10, "USD") is None
    entry = m.add_entry({"description": "x", "price": 5, "orig_currency": "USD", "orig_amount": 10,
                         "fx_rate": 2.0, "fx_ts": ts})
    assert (entry["fx_rate"], entry["fx_ts"]) == (2.0, ts)


# --- H6: signed updates -------------------------------------------------------

# RFC 8032, section 7.1, test 3
PUB = "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025"
MSG = bytes.fromhex("af82")
SIG = bytes.fromhex(
    "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac"
    "18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"
)


def test_ed25519_matches_the_rfc_vector():
    assert ed25519.verify(bytes.fromhex(PUB), MSG, SIG)
    assert not ed25519.verify(bytes.fromhex(PUB), MSG + b"x", SIG)
    assert not ed25519.verify(bytes.fromhex(PUB), MSG, SIG[:-1] + b"\x00")


def test_update_without_publisher_verification_is_rejected():
    with pytest.raises(updater.UpdateError):
        updater.verify_manifest(b"# version 1.0\n", b"0" * 64, "1.0", public_key="")
    with pytest.raises(updater.UpdateError):
        updater.verify_manifest(b"# version 1.0\n", b"0" * 64, "1.0", public_key=PUB)
    with pytest.raises(updater.UpdateError):
        updater.fetch_expected_sha256("https://example.invalid/s", "BudgetTracker.exe", "", "1.0")


def test_validly_signed_manifest_is_accepted(tmp_path):
    crypto = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ed25519")
    from cryptography.hazmat.primitives import serialization

    key = crypto.Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    manifest = b"# version 2.0\n" + b"a" * 64 + b"  BudgetTracker.exe\n"
    updater.verify_manifest(manifest, key.sign(manifest), "2.0", public_key=public)
    with pytest.raises(updater.UpdateError):
        updater.verify_manifest(manifest, key.sign(manifest), "2.1", public_key=public)


# --- M8: failed replacement ---------------------------------------------------

@pytest.mark.skipif(os.name != "nt", reason="Windows swap helper")
@pytest.mark.parametrize("works", [True, False])
def test_swap_script_replaces_or_reports(tmp_path, works):
    target, new = tmp_path / "app.cmd", tmp_path / "app.new"
    target.write_text("@exit\n")
    if works:
        new.write_text("@rem new\n@exit\n")
    script = updater.build_swap_script(str(new), str(target), attempts=1)
    script = script.replace('start "" "%TARGET%"', "rem relaunch skipped")
    bat = tmp_path / "swap.bat"
    bat.write_text(script, newline="")
    subprocess.run(["cmd", "/c", str(bat)], check=False, timeout=60)
    assert ("new" in target.read_text()) == works
    assert updater.take_failed_update(str(target)) != works


def test_smoke_test_covers_fresh_and_reopen(tmp_path):
    import selftest

    folder = str(tmp_path / "data")
    assert selftest.run(folder) == 0
    assert selftest.run(folder) == 0


def test_two_threads_saving_one_file_do_not_trip_over_each_other(tmp_path):
    import threading
    from storage import write_atomic
    path = str(tmp_path / "doc.json")
    errors = []

    def save(text):
        for _ in range(100):
            try:
                write_atomic(path, text)
            except Exception as err:  # noqa: BLE001 - any failure counts
                errors.append(err)

    threads = [threading.Thread(target=save, args=(json.dumps({"n": n}),)) for n in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors and json.loads(open(path, encoding="utf-8").read())["n"] in (0, 1)
