"""Sync between two devices, with the server replaced by an in-memory fake."""
import json
import os
from datetime import date

import pytest

import profiles
import sync_crypto
import sync_engine
from budget_data_manager import BudgetDataManager
from nutrition_data import Nutrition
from sync_cloud import CloudError
from sync_merge import merge


class FakeCloud:
    def __init__(self):
        self.users, self.rows = {}, {}

    def _session(self, email):
        return {"access_token": email, "refresh_token": email, "user_id": "id-" + email}

    def sign_up(self, email, password):
        if email in self.users:
            raise CloudError("exists")
        self.users[email] = password
        return self._session(email)

    def sign_in(self, email, password):
        if self.users.get(email) != password:
            raise CloudError("bad_login")
        return self._session(email)

    def refresh(self, token):
        return self._session(token)

    def set_password(self, session, password):
        if getattr(self, "refuse_password", False):
            raise CloudError("offline")
        self.users[session["access_token"]] = password

    def send_reset(self, email):
        self.code = "123456"

    def verify_reset(self, email, code):
        if code != self.code or email not in self.users:
            raise CloudError("bad_code")
        self.code = None
        return self._session(email)

    def fetch(self, session):
        row = self.rows.get(session["user_id"])
        return dict(row) if row else None

    def create(self, session, row):
        self.rows[session["user_id"]] = dict(row)

    def update(self, session, expected_version, changes):
        row = self.rows[session["user_id"]]
        if row["version"] != expected_version:
            return False
        row.update(changes, version=expected_version + 1)
        return True


@pytest.fixture(autouse=True)
def fast_kdf(monkeypatch):
    monkeypatch.setattr(sync_crypto, "ITERATIONS", 10)


def device(tmp_path, name):
    folder = tmp_path / name
    folder.mkdir()
    mgr = BudgetDataManager(base_dir=str(folder))
    mgr.complete_onboarding(500, monthly_salary=2000, salary_day=10)
    return mgr


def spend(mgr, what, price=5.0):
    return mgr.add_entry({
        "date": date.today().isoformat(), "description": what, "category": "Food",
        "type": "Everyday Expense", "necessity": "Essential", "price": price,
    })


def names(mgr):
    return sorted(e["description"] for e in mgr.entries)


@pytest.fixture
def pair(tmp_path):
    cloud = FakeCloud()
    pc, phone = device(tmp_path, "pc"), device(tmp_path, "phone")
    a, b = sync_engine.SyncEngine(pc, cloud), sync_engine.SyncEngine(phone, cloud)
    spend(pc, "bread")
    recovery = a.sign_up("me@example.com", "correct horse")
    b.sign_in("me@example.com", "correct horse")
    assert b.needs_first_choice
    b.sync(sync_engine.USE_CLOUD)
    return cloud, a, b, recovery


def test_second_device_receives_data_and_server_sees_no_plain_text(pair):
    cloud, a, b, _ = pair
    assert names(b.data) == ["bread"]
    stored = json.dumps(cloud.rows)
    assert "bread" not in stored and "correct horse" not in stored
    assert cloud.users["me@example.com"] != "correct horse"


def test_offline_additions_on_both_devices_survive(pair):
    _, a, b, _ = pair
    spend(a.data, "from pc")
    spend(b.data, "from phone")
    a.sync()
    b.sync()
    a.sync()
    assert names(a.data) == names(b.data) == ["bread", "from pc", "from phone"]


def test_deletion_stays_deleted_and_edit_travels(pair):
    _, a, b, _ = pair
    spend(a.data, "milk")
    a.sync()
    b.sync()
    ids = {e["description"]: e["id"] for e in b.data.entries}
    b.data.delete_entry(ids["bread"])
    b.sync()
    a.sync()
    b.sync()
    assert names(a.data) == names(b.data) == ["milk"]


def test_monthly_bill_created_on_both_devices_is_not_doubled():
    def side(entry_id, paid):
        entry = {"id": entry_id, "uid": str(entry_id), "recurring_id": 7, "description": "rent", "paid": paid}
        return {"config": {}, "periods": {"2026-12": {"entries": [entry]}}}

    result = merge({"config": {}, "periods": {}}, side(100, False), side(200, True), prefer_local=False)
    entries = result["periods"]["2026-12"]["entries"]
    assert len(entries) == 1 and entries[0]["paid"] is True


def test_bill_added_on_one_device_appears_once_on_both(pair):
    _, a, b, _ = pair
    a.data.add_recurring_bill({"description": "rent", "price": 400, "category": "Housing", "necessity": "Essential"})
    a.data.sync_recurring_bills_for_current_month()
    a.sync()
    b.sync()
    b.data.sync_recurring_bills_for_current_month()
    b.sync()
    a.sync()
    for mgr in (a.data, b.data):
        assert [x["description"] for x in mgr.recurring_bills] == ["rent"]
        assert names(mgr).count("rent") == names(a.data).count("rent")


def test_change_during_sync_is_not_overwritten(pair):
    _, a, b, _ = pair
    spend(b.data, "from phone")
    b.sync()
    before = a.snapshot()
    merged = a.exchange(before)
    spend(a.data, "typed meanwhile")
    assert a.apply(before, merged) is False
    a.sync()
    assert names(a.data) == ["bread", "from phone", "typed meanwhile"]


def test_nothing_new_uploads_nothing(pair):
    cloud, a, b, _ = pair
    a.sync()
    version = cloud.rows["id-me@example.com"]["version"]
    a.sync()
    b.sync()
    assert cloud.rows["id-me@example.com"]["version"] == version


def test_replacing_the_cloud_keeps_a_restorable_copy(pair):
    _, a, b, _ = pair
    b.sign_out()
    b.sign_in("me@example.com", "correct horse")
    spend(b.data, "only on phone")
    b.data.delete_entry(next(e["id"] for e in b.data.entries if e["description"] == "bread"))
    b.sync(sync_engine.USE_DEVICE)
    a.sync()
    assert names(a.data) == ["only on phone"]
    copies = [f for f in os.listdir(b.data.backup_dir) if f.startswith("cloud_before_replace_")]
    with open(os.path.join(b.data.backup_dir, copies[0]), "rb") as f:
        a.data.restore_backup(f.read())
    assert names(a.data) == ["bread"]


def test_wrong_password_and_recovery_key(pair):
    cloud, _, b, recovery = pair
    with pytest.raises(CloudError):
        b.sign_in("me@example.com", "wrong")
    row = cloud.rows["id-me@example.com"]
    key = sync_crypto.unseal(sync_crypto.recovery_unlock_key(recovery.lower()), row["recovery_wrap"], "key")
    assert b"bread" in sync_crypto.unseal_budget(key, row["payload"], "id-me@example.com")
    with pytest.raises(sync_crypto.WrongKey):
        sync_crypto.unseal_budget(key, row["payload"], "id-someone-else")


def test_same_number_for_different_new_records_keeps_both_and_their_links():
    base = {"config": {"recurring_bills": []}, "periods": {}}

    def side(name):
        return {
            "config": {
                "recurring_bills": [{"id": 1, "description": name}],
                "todo_tasks": [{"id": 1, "title": name, "bill_id": 1}],
            },
            "periods": {"2026-12": {
                "entries": [{"id": 1, "uid": name, "recurring_id": 1, "description": name}],
                "dismissed_recurring_ids": [],
            }},
        }

    result = merge(base, side("pc"), side("phone"))
    bills = {b["description"]: b["id"] for b in result["config"]["recurring_bills"]}
    assert len(set(bills.values())) == 2
    assert {t["title"]: t["bill_id"] for t in result["config"]["todo_tasks"]} == bills
    assert {e["description"]: e["recurring_id"] for e in result["periods"]["2026-12"]["entries"]} == bills


def test_screen_settings_stay_on_their_device():
    local = {"config": {"ui_scale": 1.0, "currency": "€"}, "periods": {}}
    remote = {"config": {"ui_scale": 1.5, "currency": "$"}, "periods": {}}
    result = merge(local, local, remote)
    assert result["config"] == {"ui_scale": 1.0, "currency": "$"}


def test_two_users_on_one_device_sync_with_their_own_accounts(tmp_path):
    cloud, root = FakeCloud(), str(tmp_path)

    def open_active():
        return BudgetDataManager(base_dir=profiles.data_dir(root))

    first = open_active()
    first.complete_onboarding(500)
    spend(first, "mine")
    sync_engine.SyncEngine(first, cloud).sign_up("one@example.com", "password one")

    other = profiles.add(root, "Mari")
    second = open_active()
    second.complete_onboarding(900)
    spend(second, "hers")
    sync_engine.SyncEngine(second, cloud).sign_up("two@example.com", "password two")

    for user, email, expected in ((profiles.MAIN, "one@example.com", "mine"), (other, "two@example.com", "hers")):
        profiles.switch(root, user)
        engine = sync_engine.SyncEngine(open_active(), cloud)
        engine.sync()
        assert engine.account["email"] == email and names(engine.data) == [expected]


def test_changing_the_password_keeps_data_and_does_not_bring_deletions_back(pair):
    cloud, a, b, recovery = pair
    spend(a.data, "milk")
    a.sync()
    b.sync()
    a.change_password("brand new password")
    with pytest.raises(CloudError):
        b.sign_in("me@example.com", "correct horse")
    b.data.delete_entry(next(e["id"] for e in b.data.entries if e["description"] == "bread"))
    b.sign_in("me@example.com", "brand new password")
    assert not b.needs_first_choice
    b.sync()
    a.sync()
    assert names(a.data) == names(b.data) == ["milk"]
    row = cloud.rows["id-me@example.com"]
    assert " " not in row["key_wrap"]
    sync_crypto.unseal(sync_crypto.recovery_unlock_key(recovery), row["recovery_wrap"], "key")


def test_interrupted_password_change_leaves_the_old_password_working(pair):
    cloud, a, b, _ = pair
    cloud.refuse_password = True
    with pytest.raises(CloudError):
        a.change_password("brand new password")
    b.sign_in("me@example.com", "correct horse")
    cloud.refuse_password = False
    a.change_password("brand new password")
    b.sign_in("me@example.com", "brand new password")


def forgot(engine):
    engine.send_reset_code("me@example.com")
    return engine.check_reset_code("me@example.com", " 123 456 ")


def test_forgotten_password_with_the_recovery_key_keeps_everything(pair):
    cloud, a, b, recovery = pair
    session = forgot(b)
    with pytest.raises(sync_crypto.WrongKey):
        b.reset_password("me@example.com", session, "brand new password", "AAAA-BBBB")
    assert b.reset_password("me@example.com", session, "brand new password", recovery.lower()) is None
    assert not b.needs_first_choice
    a.sign_in("me@example.com", "brand new password")
    a.sync()
    assert names(a.data) == ["bread"]


def test_starting_over_does_not_delete_anything_on_other_devices(pair):
    cloud, a, b, old_recovery = pair
    spend(a.data, "only on pc")
    a.sync()
    recovery = b.reset_password("me@example.com", forgot(b), "brand new password", None)
    assert recovery and recovery != old_recovery
    a.sign_in("me@example.com", "brand new password")
    assert a.needs_first_choice
    a.sync()
    b.sync()
    assert names(a.data) == names(b.data) == ["bread", "only on pc"]


def egg(food):
    return next(f for f in food.basic_foods("en") if f["key"] == "b:egg")


def test_food_data_travels_between_devices_and_combines(pair):
    _, a, b, _ = pair
    day = date.today().isoformat()
    pc, phone = Nutrition(a.data.base_dir), Nutrition(b.data.base_dir)
    pc.set_enabled(True)
    pc.set_goal(weight=70)
    pc.save_food({"name": "Bar", "kcal": 300})
    pc.log_food(day, "breakfast", egg(pc), 100)
    a.sync()
    b.sync()
    phone.reload()
    assert phone.enabled and phone.data["goal"]["weight"] == 70
    assert [f["name"] for f in phone.data["foods"]] == ["Bar"] and len(phone.entries(day)) == 1

    pc.log_food(day, "lunch", egg(pc), 50)
    pc.add_water(day, 250)
    phone.log_food(day, "dinner", egg(phone), 60)
    phone.add_water(day, 500)
    phone.delete_food(f"c:{phone.data['foods'][0]['id']}")
    phone.set_reminders(dinner_on=True)
    a.sync()
    b.sync()
    a.sync()
    pc.reload()
    phone.reload()
    for food in (pc, phone):
        assert sorted(e["grams"] for e in food.entries(day)) == [50, 60, 100]
        assert food.water(day) == 750 and food.data["foods"] == []
    assert phone.data["reminders"]["dinner_on"] and not pc.data["reminders"]["dinner_on"]


def test_an_app_without_food_sync_does_not_wipe_it(pair):
    cloud, a, b, _ = pair
    pc = Nutrition(a.data.base_dir)
    pc.set_height(180)
    a.sync()
    # what an older version uploads after a change: the same document, rebuilt without the food part
    b.snapshot = b.data.export_backup
    b.sync()
    spend(b.data, "from the old phone")
    b.sync()
    a.sync()
    pc.reload()
    assert pc.data["height_cm"] == 180 and "from the old phone" in names(a.data)


def test_first_connection_keeps_real_settings_over_untouched_ones(pair, tmp_path):
    cloud, a, _, _ = pair
    pc = Nutrition(a.data.base_dir)
    pc.set_height(180)
    pc.set_settings({"kcal": 2000}, False)
    a.sync()
    tablet = sync_engine.SyncEngine(device(tmp_path, "tablet"), cloud)
    fresh = Nutrition(tablet.data.base_dir)
    fresh.set_enabled(True)  # a food file with nothing filled in
    tablet.sign_in("me@example.com", "correct horse")
    tablet.sync()  # combine
    fresh.reload()
    assert fresh.data["height_cm"] == 180 and fresh.data["targets"]["kcal"] == 2000 and fresh.enabled


def test_food_lost_on_one_device_is_not_deleted_everywhere(pair):
    """The phone's food file was lost (it started empty): sync stops instead of deleting it on the PC."""
    cloud, a, b, _ = pair
    day = date.today().isoformat()
    pc = Nutrition(a.data.base_dir)
    pc.set_enabled(True)
    for n in range(12):
        pc.log_food(day, "lunch", egg(pc), 10 + n)
    a.sync()
    b.sync()
    os.remove(os.path.join(b.data.base_dir, "nutrition.json"))
    phone = Nutrition(b.data.base_dir)
    phone.set_enabled(True)  # anything saved on top of the empty start
    rows_before = json.dumps(cloud.rows)
    with pytest.raises(sync_engine.DataDrop) as caught:
        b.sync()
    assert ("food_log", 12, 0) in caught.value.drops
    assert json.dumps(cloud.rows) == rows_before  # nothing was sent
    a.sync()
    pc.reload()
    assert len(pc.entries(day)) == 12


def test_purchases_lost_on_one_device_are_not_deleted_everywhere(pair):
    cloud, a, b, _ = pair
    for n in range(11):
        spend(a.data, f"item {n}")
    a.sync()
    b.sync()
    for entry in list(b.data.entries):  # as if the period file had been lost
        b.data.delete_entry(entry["id"])
    with pytest.raises(sync_engine.DataDrop) as caught:
        b.sync()
    assert caught.value.drops[0][0] == "entries"
    a.sync()
    assert len(a.data.entries) == 12


def test_data_lost_elsewhere_does_not_delete_it_here(pair):
    """The check also holds when the loss arrives from the other device."""
    _, a, b, _ = pair
    for n in range(11):
        spend(a.data, f"item {n}")
    a.sync()
    b.sync()
    for entry in list(b.data.entries):
        b.data.delete_entry(entry["id"])
    b.sync(allow_drop=True)  # the phone says yes, it meant it
    assert b.data.entries == []
    with pytest.raises(sync_engine.DataDrop):
        a.sync()  # the PC still asks before losing them
    assert len(a.data.entries) == 12
    a.sync(allow_drop=True)
    assert a.data.entries == []


def test_deleting_a_few_records_syncs_without_asking(pair):
    _, a, b, _ = pair
    for n in range(11):
        spend(a.data, f"item {n}")
    a.sync()
    b.sync()
    for entry in list(b.data.entries)[:3]:
        b.data.delete_entry(entry["id"])
    b.sync()
    a.sync()
    assert len(a.data.entries) == 9


def test_an_unreadable_food_file_is_never_synced_as_empty(pair):
    _, a, _, _ = pair
    pc = Nutrition(a.data.base_dir)
    pc.set_enabled(True)
    a.sync()
    with open(os.path.join(a.data.base_dir, "nutrition.json"), "w", encoding="utf-8") as f:
        f.write("{ half a file")
    with pytest.raises(Exception):
        a.sync()


def test_the_app_pauses_sync_and_asks_before_losing_data(pair):
    import asyncio
    import flet as ft
    import sync_ui
    from budget_data_manager import resolve_theme_palette
    from test_ui_wiring import fake_page, walk
    from translations import tr

    _, a, b, _ = pair
    for n in range(11):
        spend(a.data, f"item {n}")
    a.sync()
    b.sync()
    for entry in list(b.data.entries):
        b.data.delete_entry(entry["id"])
    page = fake_page()
    controller = sync_ui.SyncController(page, b.data, lambda k, **kw: tr("en", k, **kw), lambda: None,
                                        palette=lambda: resolve_theme_palette("classic", False))
    controller.engine = b
    assert asyncio.run(controller.run()) is False
    assert controller.state[0] == "paused"
    dialog = page.dialogs[-1]
    words = " ".join(str(c.value) for c in walk(dialog) if isinstance(c, ft.Text))
    assert "Purchases: 12" in words
    asyncio.run(controller.run())  # the loop trying again does not stack another dialog
    assert page.dialogs.count(dialog) == 1 and len(page.dialogs) == 1
    anyway = next(c for c in walk(dialog) if isinstance(c, ft.TextButton) and "Sync anyway" in str(c.content.value))
    asyncio.run(anyway.on_click(None))
    assert controller.state[0] == "done" and b.data.entries == []

