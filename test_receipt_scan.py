import io
import json
import urllib.error
from datetime import date

import pytest

import receipt_scan as rs

KEY = "k" * 39
CATS, CURS, TODAY = ["Food", "Other"], ["EUR", "USD"], date(2026, 12, 29)


def reply(**values):
    return {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(values)}]}]}


def test_key_is_kept_in_one_file_and_removed_when_emptied(tmp_path):
    assert rs.load_key(str(tmp_path)) == ""
    rs.save_key(str(tmp_path), f"  {KEY}\n")
    assert rs.load_key(str(tmp_path)) == KEY
    rs.save_key(str(tmp_path), "")
    assert not list(tmp_path.iterdir())


def test_a_read_receipt_becomes_form_values(monkeypatch):
    sent = []
    monkeypatch.setattr(rs, "_post", lambda key, body, timeout: sent.append((key, body)) or reply(
        total=24.8, currency="EUR", merchant="  Rimi  ", date="2026-12-19", category="Food", necessity="Essential"))
    got = rs.read_receipt(KEY, b"jpeg", "image/jpeg", CATS, CURS, TODAY)
    assert got == {"total": 24.8, "currency": "EUR", "description": "Rimi", "date": "2026-12-19",
                   "category": "Food", "necessity": "Essential"}
    key, body = sent[0]
    assert key == KEY and body["store"] is False and KEY not in json.dumps(body)


def test_doubtful_values_are_left_out():
    text = json.dumps(dict(total=5, currency="XXX", merchant=None, date="2031-01-01", category="Nope", necessity="?"))
    assert rs.parse_receipt(text, CATS, CURS, TODAY) == {"total": 5.0}
    for bad in ('{"total": null}', "not json", '{"total": -3}'):
        with pytest.raises(rs.ScanError) as err:
            rs.parse_receipt(bad, CATS, CURS, TODAY)
        assert err.value.reason == "unreadable"


def failing(code, message=""):
    def post(key, body, timeout):
        raise urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(json.dumps({"error": {"message": message}}).encode()))
    return post


@pytest.mark.parametrize("code,message,reason", [(403, "", "key"), (400, "API key not valid", "key"),
                                                 (429, "", "limit"), (400, "bad image", "service")])
def test_refusals_are_told_apart(monkeypatch, code, message, reason):
    monkeypatch.setattr(rs, "_post", failing(code, message))
    with pytest.raises(rs.ScanError) as err:
        rs.check_key(KEY)
    assert err.value.reason == reason


def test_the_lighter_model_steps_in_and_no_connection_is_named(monkeypatch):
    used = []

    def post(key, body, timeout):
        used.append(body["model"])
        if len(used) == 1:
            failing(429)(key, body, timeout)
        return {}

    monkeypatch.setattr(rs, "_post", post)
    rs.check_key(KEY)
    assert used == list(rs.MODELS)

    def offline(key, body, timeout):
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(rs, "_post", offline)
    with pytest.raises(rs.ScanError) as err:
        rs.check_key(KEY)
    assert err.value.reason == "offline"
