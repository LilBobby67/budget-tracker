import json
import fx


def test_to_main():
    rates = {"USD": 1.25, "EUR": 1.0}
    assert fx.to_main(12.5, "USD", "EUR", rates) == 10.0
    assert fx.to_main(5, "EUR", "EUR", {}) == 5
    assert fx.to_main(5, "XYZ", "EUR", rates) is None


def test_api_key_from_file(tmp_path, monkeypatch):
    monkeypatch.delenv("EXCHANGE_API_KEY", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "fx_key", None)  # ignore any build-embedded key
    (tmp_path / "API.env").write_text("EXCHANGE_API_KEY=abc123secret\n")
    assert fx.load_api_key([str(tmp_path)]) == "abc123secret"
    (tmp_path / "API.env").write_text("abcdef1234567890\n")
    assert fx.load_api_key([str(tmp_path)]) == "abcdef1234567890"


def test_cache_used_offline(tmp_path, monkeypatch):
    (tmp_path / fx.CACHE_FILE).write_text(json.dumps({"base": "EUR", "ts": 0, "rates": {"USD": 1.1}}))
    monkeypatch.setattr(fx, "_fetch", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    assert fx.get_rates("EUR", str(tmp_path), key="") == {"USD": 1.1}


def test_foreign_entry_roundtrip(tmp_path, monkeypatch):
    from budget_data_manager import BudgetDataManager
    m = BudgetDataManager(base_dir=str(tmp_path))
    monkeypatch.setattr(fx, "get_rates", lambda base, d, **k: {"USD": 2.0})
    assert m.convert_to_main(10, "$") == 5.0
    e = m.add_entry({"description": "x", "price": 5.0, "orig_currency": "$", "orig_amount": 10})
    m2 = BudgetDataManager(base_dir=str(tmp_path))
    got = next(i for i in m2.entries if i["id"] == e["id"])
    assert fx.foreign_note(got) == "$ 10.00" and got["price"] == 5.0
    m2.update_entry(e["id"], {"price": 6.0})
    assert "orig_currency" not in next(i for i in m2.entries if i["id"] == e["id"])
