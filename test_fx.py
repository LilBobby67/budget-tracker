import json
import time

import pytest

import fx


@pytest.fixture(autouse=True)
def _forget_failed_addresses():
    fx._failed.clear()
    yield
    fx._failed.clear()


def test_to_main():
    rates = {"USD": 1.25, "EUR": 1.0}
    assert fx.to_main(12.5, "USD", "EUR", rates) == 10.0
    assert fx.to_main(5, "EUR", "EUR", {}) == 5
    assert fx.to_main(5, "XYZ", "EUR", rates) is None


def test_cache_used_offline(tmp_path, monkeypatch):
    (tmp_path / fx.CACHE_FILE).write_text(json.dumps({"base": "EUR", "ts": 0, "rates": {"USD": 1.1}}))
    monkeypatch.setattr(fx, "_fetch", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    assert fx.get_rates("EUR", str(tmp_path)) == {"USD": 1.1}


def test_foreign_entry_roundtrip(tmp_path, monkeypatch):
    from budget_data_manager import BudgetDataManager
    m = BudgetDataManager(base_dir=str(tmp_path))
    monkeypatch.setattr(fx, "_fetch", lambda base, url, **k: {"USD": 2.0})
    assert m.convert_to_main(10, "$") == 5.0
    e = m.add_entry({"description": "x", "price": 5.0, "orig_currency": "$", "orig_amount": 10})
    m2 = BudgetDataManager(base_dir=str(tmp_path))
    got = next(i for i in m2.entries if i["id"] == e["id"])
    assert fx.foreign_note(got) == "$ 10.00" and got["price"] == 5.0
    m2.update_entry(e["id"], {"price": 6.0})
    assert "orig_currency" not in next(i for i in m2.entries if i["id"] == e["id"])


def test_address_rules():
    assert fx.valid_url(fx.DEFAULT_URL)
    assert fx.valid_url("https://example.org/rates?base={base}")
    assert not fx.valid_url("http://example.org/{base}")  # not https
    assert not fx.valid_url("https://example.org/latest")  # no {base}
    assert not fx.valid_url("https://example.org/ {base}")
    assert not fx.valid_url("")


def test_the_address_gets_the_main_currency_and_both_answer_shapes_work(tmp_path, monkeypatch):
    asked = []

    class Reply:
        def __init__(self, body):
            self.body = body

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(req, timeout=0):
        asked.append(req.full_url)
        return Reply(json.dumps({"rates": {"USD": 1.1}} if "other" in req.full_url else {"conversion_rates": {"USD": 1.2}}).encode())

    monkeypatch.setattr(fx.urllib.request, "urlopen", fake_open)
    assert fx.get_rates("EUR", str(tmp_path), force=True) == {"USD": 1.2}
    assert fx.get_rates("EUR", str(tmp_path), force=True, url="https://other.example/{base}") == {"USD": 1.1}
    assert asked == ["https://open.er-api.com/v6/latest/EUR", "https://other.example/EUR"]


def test_rates_from_another_address_are_not_reused(tmp_path, monkeypatch):
    (tmp_path / fx.CACHE_FILE).write_text(json.dumps({"base": "EUR", "ts": time.time(), "rates": {"USD": 1.1}}))
    monkeypatch.setattr(fx, "_fetch", lambda base, url, **k: {"USD": 9.0})
    assert fx.get_rates("EUR", str(tmp_path)) == {"USD": 1.1}  # saved from the default address: still fresh
    assert fx.get_rates("EUR", str(tmp_path), url="https://other.example/{base}") == {"USD": 9.0}


def test_a_failed_address_is_left_alone_for_an_hour(tmp_path, monkeypatch):
    calls = []

    def broken(base, url, **k):
        calls.append(url)
        raise OSError("closed")

    monkeypatch.setattr(fx, "_fetch", broken)
    for _ in range(3):
        assert fx.get_rates("EUR", str(tmp_path)) == {}
    assert len(calls) == 1
    fx.get_rates("EUR", str(tmp_path), force=True)  # "Check now" always tries
    assert len(calls) == 2
    fx._failed[fx.DEFAULT_URL] = time.time() - fx.RETRY_AFTER_SEC - 1
    fx.get_rates("EUR", str(tmp_path))
    assert len(calls) == 3


def test_last_update_is_the_time_the_rates_were_fetched(tmp_path, monkeypatch):
    assert fx.last_update(str(tmp_path)) is None
    monkeypatch.setattr(fx, "_fetch", lambda base, url, **k: {"USD": 2.0})
    before = time.time()
    fx.get_rates("EUR", str(tmp_path))
    assert before <= fx.last_update(str(tmp_path)) <= time.time()


def test_the_chosen_address_is_kept_checked_and_stays_on_this_device(tmp_path):
    from budget_data_manager import BudgetDataManager
    from sync_merge import LOCAL_ONLY
    m = BudgetDataManager(base_dir=str(tmp_path))
    assert m.fx_url == ""
    assert m.set_fx_url("https://other.example/{base}") == "https://other.example/{base}"
    assert BudgetDataManager(base_dir=str(tmp_path)).fx_url == "https://other.example/{base}"
    assert m.set_fx_url("http://not-secure.example/{base}") == ""  # unusable: back to the default
    assert m.set_fx_url(fx.DEFAULT_URL) == ""
    assert "fx_url" in LOCAL_ONLY


def test_settings_section_locks_checks_and_saves_the_address(tmp_path, monkeypatch):
    import asyncio
    import flet as ft
    from budget_data_manager import BudgetDataManager
    from data_ui import build_exchange_section

    m = BudgetDataManager(base_dir=str(tmp_path))
    palette = dict.fromkeys(("muted", "text", "primary"), "#000000")
    section = build_exchange_section(ft.Page.__new__(ft.Page), m, lambda key, **kw: key, palette, mobile=True)
    field, buttons, editing, when = section.controls[0], section.controls[2], section.controls[3], section.controls[4]
    change = buttons.controls[0]
    save, cancel, default = editing.controls
    assert field.disabled and field.value == fx.DEFAULT_URL and not editing.visible
    assert when.value == "fx_never"

    change.on_click(None)
    assert not field.disabled and editing.visible and not buttons.visible

    field.value = "http://insecure.example/{base}"
    asyncio.run(save.on_click(None))
    assert field.error == "fx_bad_url" and m.fx_url == ""

    monkeypatch.setattr(fx, "_fetch", lambda base, url, **k: {})  # an address that answers with nothing
    field.value = "https://broken.example/{base}"
    asyncio.run(save.on_click(None))
    assert field.error == "fx_no_rates" and m.fx_url == "" and not field.disabled

    monkeypatch.setattr(fx, "_fetch", lambda base, url, **k: {"USD": 1.1})
    field.value = "https://good.example/{base}"
    asyncio.run(save.on_click(None))
    assert field.error is None and m.fx_url == "https://good.example/{base}" and field.disabled
    assert when.value.startswith("fx_updated")

    change.on_click(None)
    asyncio.run(default.on_click(None))
    assert m.fx_url == "" and field.value == fx.DEFAULT_URL and field.disabled
