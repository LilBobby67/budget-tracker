"""Exchange rates for per-entry foreign currencies.

The API key is read from the EXCHANGE_API_KEY environment variable or from an
``API.env`` file (``EXCHANGE_API_KEY=...``, or a bare key on one line) found next to the
program, in the data folder or the working directory. The key is never committed or logged.
Without a key the free keyless endpoint is used. Rates are cached in ``fx_rates.json`` so
the app keeps working offline.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
from typing import Dict, Iterable, Optional

CACHE_FILE = "fx_rates.json"
CACHE_TTL_SEC = 12 * 3600
ENV_NAME = "EXCHANGE_API_KEY"

# UI currency symbol -> ISO code
ISO = {"€": "EUR", "$": "USD", "£": "GBP", "¥": "JPY", "zł": "PLN", "CHF": "CHF", "C$": "CAD", "A$": "AUD"}


def iso_code(symbol: str) -> str:
    return ISO.get(symbol, symbol)


def load_api_key(extra_dirs: Iterable[str] = ()) -> str:
    key = os.environ.get(ENV_NAME, "").strip()
    if key:
        return key
    dirs = list(extra_dirs) + [os.getcwd(), os.path.dirname(os.path.abspath(sys.argv[0] or "."))]
    if getattr(sys, "frozen", False):
        dirs.append(os.path.dirname(sys.executable))
    for d in dirs:
        path = os.path.join(d, "API.env")
        try:
            with open(path, encoding="utf-8-sig") as fh:
                for raw in fh:
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        name, _, val = line.partition("=")
                        if name.strip().upper().endswith("KEY") or name.strip().upper() in ("API", "API_KEY"):
                            return val.strip().strip("\"'")
                    elif re.fullmatch(r"[A-Za-z0-9]{12,}", line):
                        return line
        except OSError:
            continue
    return ""


def _fetch(base: str, key: str, timeout: float = 8.0) -> Dict[str, float]:
    url = (
        f"https://v6.exchangerate-api.com/v6/{key}/latest/{base}"
        if key
        else f"https://open.er-api.com/v6/latest/{base}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "BudgetTracker"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    rates = data.get("conversion_rates") or data.get("rates") or {}
    return {k: float(v) for k, v in rates.items() if isinstance(v, (int, float)) and v > 0}


def get_rates(base_iso: str, cache_dir: str, *, force: bool = False, key: Optional[str] = None) -> Dict[str, float]:
    """Units of each currency per 1 ``base_iso``. Fresh cache -> network -> stale cache -> {}."""
    path = os.path.join(cache_dir, CACHE_FILE)
    cached: Dict = {}
    try:
        with open(path, encoding="utf-8") as fh:
            cached = json.load(fh)
    except (OSError, ValueError):
        cached = {}
    fresh = cached.get("base") == base_iso and time.time() - float(cached.get("ts", 0)) < CACHE_TTL_SEC
    if fresh and not force:
        return cached.get("rates", {})
    try:
        rates = _fetch(base_iso, load_api_key([cache_dir]) if key is None else key)
        if rates:
            try:
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump({"base": base_iso, "ts": time.time(), "rates": rates}, fh)
            except OSError:
                pass
            return rates
    except Exception:
        pass
    return cached.get("rates", {}) if cached.get("base") == base_iso else {}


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
    return f"{cur} {float(amt):,.2f}"
