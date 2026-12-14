"""Exchange rates for per-entry foreign currencies.

Rates come from a public address that needs no key (``DEFAULT_URL``, the open access service of
ExchangeRate-API). The address can be changed in Settings in case it closes: ``{base}`` in it stands for
the main currency's ISO code, and the answer must list the rates under ``rates`` or ``conversion_rates``.
Rates are cached in ``fx_rates.json`` so the app keeps working offline, and after a failed attempt the
address is left alone for an hour.
"""
from __future__ import annotations

import json
import os
import time
import urllib.request
from typing import Dict, Optional

CACHE_FILE = "fx_rates.json"
CACHE_TTL_SEC = 12 * 3600
DEFAULT_URL = "https://open.er-api.com/v6/latest/{base}"
PROVIDER_URL = "https://www.exchangerate-api.com"
RETRY_AFTER_SEC = 3600
_failed: Dict[str, float] = {}  # address -> when it last failed (this run only)

# UI currency symbol -> ISO code
ISO = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY", "zł": "PLN", "CHF": "CHF", "C$": "CAD", "A$": "AUD"}


# ISO codes offered in the add-entry currency dropdown (main-currency symbols map via ISO above)
ENTRY_CURRENCIES = [
    "EUR", "USD", "GBP", "JPY", "PLN", "CHF", "CAD", "AUD", "SEK", "NOK", "DKK", "CZK", "HUF",
    "RON", "BGN", "ISK", "TRY", "UAH", "RUB", "CNY", "HKD", "SGD", "KRW", "INR", "AED", "ILS",
    "BRL", "MXN", "ZAR", "NZD", "THB",
]


def iso_code(symbol: str) -> str:
    return ISO.get(symbol, symbol)


def valid_url(url: str) -> bool:
    """An https address with {base} in it, as the settings page asks for."""
    return (isinstance(url, str) and url.startswith("https://") and "{base}" in url
            and len(url) <= 300 and not any(ch.isspace() for ch in url))


def _fetch(base: str, url: str, timeout: float = 8.0) -> Dict[str, float]:
    req = urllib.request.Request(url.replace("{base}", base), headers={"User-Agent": "BudgetTracker"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    rates = data.get("conversion_rates") or data.get("rates") or {}
    return {k: float(v) for k, v in rates.items() if isinstance(v, (int, float)) and v > 0}


def last_update(cache_dir: str) -> Optional[float]:
    """When the saved rates were fetched (Unix time), or None if there are none."""
    try:
        with open(os.path.join(cache_dir, CACHE_FILE), encoding="utf-8") as fh:
            return float(json.load(fh)["ts"]) or None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def get_quote(base_iso: str, cache_dir: str, *, force: bool = False, url: Optional[str] = None) -> Dict:
    """Rates per 1 ``base_iso`` with their age: {"rates", "ts", "stale"}.

    Fresh cache -> network -> old cache (stale=True) -> no rates. ``url`` is the address to ask (default
    ``DEFAULT_URL``); rates saved from another address are not used.
    """
    url = url or DEFAULT_URL
    path = os.path.join(cache_dir, CACHE_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            cached = json.load(fh)
        rates = {k: float(v) for k, v in cached["rates"].items() if 0 < float(v) < float("inf")}
        ts = float(cached["ts"])
        if cached["base"] != base_iso or cached.get("url", DEFAULT_URL) != url:
            rates, ts = {}, 0.0
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        rates, ts = {}, 0.0
    if rates and not force and 0 <= time.time() - ts < CACHE_TTL_SEC:
        return {"rates": rates, "ts": ts, "stale": False}
    if force or time.time() - _failed.get(url, 0.0) >= RETRY_AFTER_SEC:
        try:
            fetched = _fetch(base_iso, url)
        except Exception:
            fetched = {}
        if fetched:
            _failed.pop(url, None)
            now = time.time()
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump({"base": base_iso, "ts": now, "rates": fetched, "url": url}, fh)
            except OSError:
                pass
            return {"rates": fetched, "ts": now, "stale": False}
        _failed[url] = time.time()
    return {"rates": rates, "ts": ts, "stale": bool(rates)}


def get_rates(base_iso: str, cache_dir: str, *, force: bool = False, url: Optional[str] = None) -> Dict[str, float]:
    """Units of each currency per 1 ``base_iso`` (may be old; see ``get_quote``)."""
    return get_quote(base_iso, cache_dir, force=force, url=url)["rates"]


def to_main(amount: float, from_iso: str, main_iso: str, rates: Dict[str, float]) -> Optional[float]:
    """Convert ``amount`` of ``from_iso`` into the main currency (rates are per 1 main)."""
    if from_iso == main_iso:
        return round(amount, 2)
    r = rates.get(from_iso)
    if not r:
        return None
    return round(amount / r, 2)


def foreign_note(entry: Dict) -> str:
    """'USD 12.00' for an entry paid in another currency, else ''."""
    cur = entry.get("orig_currency")
    amt = entry.get("orig_amount")
    if not cur or not amt:
        return ""
    note = f"{cur} {float(amt):,.2f}"
    if entry.get("fx_rate") and entry.get("fx_ts"):  # which rate was used, and from when
        note += f" @ {float(entry['fx_rate']):.4f} ({time.strftime('%d.%m.%Y', time.localtime(float(entry['fx_ts'])))})"
    return note
