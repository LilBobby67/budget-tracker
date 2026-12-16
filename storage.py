"""Safe persistence primitives: validation, locking and all-or-nothing multi-file writes.

No UI and no budget rules in here.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import math
import os
import random
import threading
import time
from typing import Any, Dict, Iterator, List, Optional

JOURNAL_FILE = "txn_journal.json"
LOCK_FILE = ".budget.lock"
MAX_AMOUNT = 1e12

_MONEY_KEYS = {
    "price", "amount", "salary", "base_salary", "carryover", "want_limit", "orig_amount",
    "default_salary", "default_want_limit", "savings_goal",
}
_RECORD_LISTS = {
    "entries", "extra_incomes", "resisted", "presets", "wishlist", "recurring_bills",
}


class BudgetError(ValueError):
    """A refused action. ``str()`` is a translated message that is safe to show."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


class DamagedFile(Exception):
    """A data file exists but cannot be trusted. It must not be overwritten."""

    def __init__(self, path: str, reason: str):
        super().__init__(f"{os.path.basename(path)}: {reason}")
        self.path = path


def parse_amount(value: Any) -> float:
    """Parse user or stored money. Accepts a decimal comma; rejects NaN, infinity and absurd sizes."""
    if isinstance(value, str):
        value = value.replace(",", ".").strip()
    number = float(value)
    if not math.isfinite(number) or abs(number) > MAX_AMOUNT:
        raise ValueError("Amount must be a finite number.")
    return number


def check_data(node: Any, key: str = "") -> None:
    """Raise ValueError if stored data holds unusable money values or malformed record lists."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in _MONEY_KEYS and v not in (None, ""):
                parse_amount(v)
            if k in _RECORD_LISTS and isinstance(v, list) and not all(isinstance(i, dict) for i in v):
                raise ValueError(f"'{k}' holds a malformed record")
            check_data(v, k)
    elif isinstance(node, list):
        for item in node:
            check_data(item, key)
    elif isinstance(node, float) and not math.isfinite(node):
        raise ValueError(f"'{key}' is not a finite number")


def parse_document(text: str) -> Dict[str, Any]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    check_data(data)
    return data


def _read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def _digest(text: Optional[str]) -> Optional[str]:
    return None if text is None else hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_atomic(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    # One temporary file per thread: two saves of the same file at once (sync in the background while the
    # user taps) must not write into each other's copy.
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            with contextlib.suppress(OSError):
                os.fsync(f.fileno())
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: antivirus or indexer briefly holds the file
                if attempt == 19:
                    raise
                time.sleep(0.05)
    finally:
        with contextlib.suppress(OSError):
            os.remove(tmp)


class Store:
    """Reads and writes JSON documents under ``base_dir``.

    Between ``begin()`` and ``commit()`` writes are only staged. ``commit()`` records them in a
    journal first, so an interrupted commit is finished on the next start: the files end up
    either all old or all new.
    """

    def __init__(self, base_dir: str):
        self.base_dir = base_dir
        self.staged: Optional[Dict[str, Optional[str]]] = None
        self.seen: Dict[str, Optional[str]] = {}

    @contextlib.contextmanager
    def lock(self, timeout: float = 10.0) -> Iterator[None]:
        """Exclusive cross-process lock on the data folder (held only while writing)."""
        os.makedirs(self.base_dir, exist_ok=True)  # the folder may be new, or gone since start
        handle = open(os.path.join(self.base_dir, LOCK_FILE), "a+b")
        try:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt

                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise BudgetError("busy")
                    time.sleep(0.05)
            try:
                yield
            finally:
                if os.name == "nt":
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            handle.close()

    def read_text(self, path: str) -> Optional[str]:
        if self.staged is not None and path in self.staged:
            return self.staged[path]
        text = _read_text(path)
        self.seen[path] = _digest(text)
        return text

    def read(self, path: str) -> Optional[Dict[str, Any]]:
        """Return the document, None if missing, or raise DamagedFile."""
        try:
            text = self.read_text(path)
            return None if text is None else parse_document(text)
        except (OSError, ValueError, TypeError, RecursionError) as err:
            raise DamagedFile(path, str(err)) from err

    def exists(self, path: str) -> bool:
        if self.staged is not None and path in self.staged:
            return self.staged[path] is not None
        return os.path.exists(path)

    def changed_on_disk(self, path: str) -> bool:
        """True if someone else changed a file since we last read or wrote it."""
        if path not in self.seen:
            return False
        try:
            return _digest(_read_text(path)) != self.seen[path]
        except (OSError, ValueError):
            return True

    def begin(self) -> None:
        self.staged = {}

    def abort(self) -> None:
        self.staged = None

    def commit(self) -> Dict[str, Optional[str]]:
        staged, self.staged = self.staged or {}, None
        if len(staged) > 1:
            journal = {os.path.relpath(p, self.base_dir): text for p, text in staged.items()}
            write_atomic(os.path.join(self.base_dir, JOURNAL_FILE), json.dumps(journal))
        self._apply(staged)
        if len(staged) > 1:
            os.remove(os.path.join(self.base_dir, JOURNAL_FILE))
        return staged

    def _apply(self, changes: Dict[str, Optional[str]]) -> None:
        for path, text in changes.items():
            if text is None:
                with contextlib.suppress(FileNotFoundError):
                    os.remove(path)
            else:
                write_atomic(path, text)
            self.seen[path] = _digest(text)

    def recover(self) -> bool:
        """Finish a commit that was interrupted. Returns True if there was one."""
        journal_path = os.path.join(self.base_dir, JOURNAL_FILE)
        text = _read_text(journal_path)
        if text is None:
            return False
        seen = dict(self.seen)
        self._apply({os.path.join(self.base_dir, rel): body for rel, body in json.loads(text).items()})
        self.seen = seen  # so the caller notices the files changed under it
        os.remove(journal_path)
        return True


def next_id(items: List[Dict[str, Any]]) -> int:
    """Generate a unique integer ID.

    Based on the clock, so that two synced devices do not hand out the same number and a deleted
    record's number is not used again. Stays below 2**53.
    """
    max_id = 0
    for item in items:
        try:
            val = int(item.get("id", 0))
            if val > max_id:
                max_id = val
        except (TypeError, ValueError):
            continue
    return max(max_id + 1, time.time_ns() // 1_000_000 * 1000 + random.randrange(1000))
