"""Signing in and syncing (no UI). Nothing here runs unless the user turns sync on.

A sync has three steps so a screen can keep the slow one off its own thread:
``snapshot()`` reads the local data, ``exchange()`` talks to the server and merges,
``apply()`` writes the result, unless the data changed in the meantime.
"""
from __future__ import annotations

import base64
import contextlib
import json
import os
from datetime import datetime
from typing import Any, Dict, Optional

import sync_crypto as crypto
import sync_merge
from budget_data_manager import BudgetDataManager
from storage import parse_document, write_atomic
from sync_cloud import Cloud, CloudError

ACCOUNT_FILE = "sync_account.json"
BASE_FILE = "sync_base.json"

# How to treat the two copies the first time a device is connected.
COMBINE, USE_CLOUD, USE_DEVICE = "combine", "cloud", "device"


class DataDrop(Exception):
    """The sync would leave much less data than the last one had: nothing was sent or changed.
    ``drops`` lists (kind, count before, count after)."""

    def __init__(self, drops):
        super().__init__(", ".join(f"{kind} {was}->{now}" for kind, was, now in drops))
        self.drops = drops


class SyncEngine:
    def __init__(self, data_mgr: BudgetDataManager, cloud: Optional[Cloud] = None):
        self.data = data_mgr
        self.cloud = cloud or Cloud()

    # --- local state ---

    def _path(self, name: str) -> str:
        return os.path.join(self.data.base_dir, name)

    def _load(self, name: str) -> Optional[Dict[str, Any]]:
        try:
            with open(self._path(name), "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _save(self, name: str, value: Dict[str, Any]) -> None:
        write_atomic(self._path(name), json.dumps(value))

    @property
    def account(self) -> Optional[Dict[str, Any]]:
        return self._load(ACCOUNT_FILE)

    def sign_out(self) -> None:
        """Stop syncing. The budget stays on this device."""
        for name in (ACCOUNT_FILE, BASE_FILE):
            with contextlib.suppress(FileNotFoundError):
                os.remove(self._path(name))

    # --- accounts ---

    def sign_up(self, email: str, password: str) -> str:
        """Create an account from this device's data. Returns the recovery key, shown only once."""
        auth, unlock = crypto.derive(email, password)
        return self._create_vault(email, self.cloud.sign_up(email.strip(), auth), unlock)

    def _create_vault(self, email: str, session: Dict[str, str], unlock: bytes) -> str:
        data_key, recovery = crypto.new_data_key(), crypto.new_recovery_key()
        local = self.snapshot()
        self.cloud.create(session, {"version": 1, **_vault(session, unlock, data_key, recovery, local)})
        self._remember(email, session, data_key)
        self._save(BASE_FILE, parse_document(local.decode("utf-8")))
        return recovery

    def sign_in(self, email: str, password: str) -> Optional[str]:
        """Returns a recovery key only if the account had no data yet (sign-up was interrupted)."""
        auth, unlock = crypto.derive(email, password)
        session = self.cloud.sign_in(email.strip(), auth)
        row = self.cloud.fetch(session)
        if row is None:
            self.sign_out()
            return self._create_vault(email, session, unlock)
        self._connect(email, session, _unwrap(unlock, row["key_wrap"]))
        return None

    def password_is_right(self, password: str) -> bool:
        """Whether this is the password of the account this device syncs with. Changes nothing here."""
        account = self.account
        if account is None:
            return False
        auth, _unlock = crypto.derive(account["email"], password)
        try:
            return self.cloud.sign_in(account["email"], auth)["user_id"] == account["user_id"]
        except CloudError as err:
            if err.code == "bad_login":
                return False
            raise

    def _connect(self, email: str, session: Dict[str, str], data_key: bytes) -> None:
        # Signing in again to the same account (after a password change) keeps what was synced,
        # so deletions made meanwhile are still known and nothing has to be asked. Not if the
        # online copy was started over: what is missing from it was not deleted.
        old = self.account or {}
        if (old.get("user_id"), old.get("data_key")) != (session["user_id"], _text(data_key)):
            self.sign_out()
        self._remember(email, session, data_key)

    def change_password(self, new_password: str) -> None:
        """Set a new password from a device that is still signed in. The old one is not needed."""
        session, account = self._session()
        row = self.cloud.fetch(session)
        if row is None:
            raise CloudError("server", "This account has no data.")
        self._replace_password(session, row, account["email"], base64.b64decode(account["data_key"]), new_password)

    def _replace_password(
        self, session: Dict[str, str], row: Dict[str, Any], email: str, data_key: bytes, new_password: str
    ) -> None:
        auth, unlock = crypto.derive(email, new_password)
        wrap = crypto.seal(unlock, data_key, "key")
        # Keep both until the server has the new password: if this stops halfway, whichever
        # password the server accepts can still open the data.
        both = wrap + " " + row["key_wrap"].split()[-1]
        if not self.cloud.update(session, row["version"], {"key_wrap": both}):
            raise CloudError("server", "The cloud copy changed. Try again.")
        self.cloud.set_password(session, auth)
        self.cloud.update(session, row["version"] + 1, {"key_wrap": wrap})  # harmless if it fails

    # --- forgotten password ---

    def send_reset_code(self, email: str) -> None:
        self.cloud.send_reset(email.strip())

    def check_reset_code(self, email: str, code: str) -> Dict[str, str]:
        """A code works only once, so keep the session in case the next step has to be repeated."""
        return self.cloud.verify_reset(email.strip(), "".join(code.split()))

    def reset_password(
        self, email: str, session: Dict[str, str], new_password: str, recovery_key: Optional[str]
    ) -> Optional[str]:
        """Set a new password after the emailed code was accepted.

        The recovery key opens the data. Without it (None) the online copy cannot be read by
        anyone, so it is replaced with this device's data. Returns a recovery key if a new one
        was made.
        """
        row = self.cloud.fetch(session)
        if row is not None and recovery_key is not None:
            data_key = crypto.unseal(crypto.recovery_unlock_key(recovery_key), row["recovery_wrap"], "key")
            self._replace_password(session, row, email, data_key, new_password)
            self._connect(email, session, data_key)
            return None
        auth, unlock = crypto.derive(email, new_password)
        self.cloud.set_password(session, auth)
        if row is None:
            self.sign_out()
            return self._create_vault(email, session, unlock)
        data_key, recovery = crypto.new_data_key(), crypto.new_recovery_key()
        local = self.snapshot()
        if not self.cloud.update(session, row["version"], _vault(session, unlock, data_key, recovery, local)):
            raise CloudError("server", "The cloud copy changed. Try again.")
        self._remember(email, session, data_key)
        self._save(BASE_FILE, parse_document(local.decode("utf-8")))
        return recovery

    def _session(self):
        account = self.account
        if account is None:
            raise CloudError("signed_out")
        session = self.cloud.refresh(account["refresh_token"])
        account["refresh_token"] = session["refresh_token"]  # each one works only once
        self._save(ACCOUNT_FILE, account)
        return session, account

    def _remember(self, email: str, session: Dict[str, str], data_key: bytes) -> None:
        self._save(ACCOUNT_FILE, {
            "email": email.strip(),
            "user_id": session["user_id"],
            "refresh_token": session["refresh_token"],
            "data_key": _text(data_key),
        })

    @property
    def needs_first_choice(self) -> bool:
        return self.account is not None and not os.path.exists(self._path(BASE_FILE))

    # --- syncing ---

    def snapshot(self) -> bytes:
        return self.data.export_backup(include_food=True)

    def exchange(self, local_bytes: bytes, first: str = COMBINE, prefer_local: bool = True,
                 allow_drop: bool = False) -> bytes:
        """Merge with the server copy, upload the result and return it. Raises DataDrop, before anything is
        sent, when the result would hold much less of something than the last sync did, unless
        ``allow_drop`` (the user said the deletions are meant)."""
        session, account = self._session()
        data_key = base64.b64decode(account["data_key"])
        local = parse_document(local_bytes.decode("utf-8"))
        base = self._load(BASE_FILE)
        for _attempt in range(3):
            row = self.cloud.fetch(session)
            if row is None:
                raise CloudError("server", "This account has no data.")
            remote = parse_document(
                crypto.unseal_budget(data_key, row["payload"], session["user_id"]).decode("utf-8")
            )
            if base is None and first == USE_CLOUD:
                result = sync_merge.keep_local_settings(_copy(remote), local)
            elif base is None and first == USE_DEVICE:
                self._keep_cloud_copy(remote)
                result = dict(local)
                if result.get("food") is None and remote.get("food") is not None:
                    result["food"] = remote["food"]  # nothing here to put in its place
            else:
                result = sync_merge.merge(base, local, remote, prefer_local)
            document = {**local, "config": result["config"], "periods": result["periods"]}
            if result.get("food") is not None:
                document["food"] = result["food"]
            if base is not None and not allow_drop:
                lost = sync_merge.drops(base, document)
                if lost:
                    raise DataDrop(lost)
            payload = json.dumps(document, ensure_ascii=False, allow_nan=False).encode("utf-8")
            if _content(document) == _content(remote) or self.cloud.update(
                session, row["version"], {"payload": crypto.seal_budget(data_key, payload, session["user_id"])}
            ):
                return payload
        raise CloudError("server", "The cloud copy keeps changing. Try again.")

    def _keep_cloud_copy(self, remote: Dict[str, Any]) -> None:
        """Before the cloud copy is replaced, keep it here as a file that Restore can open."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.data.backup_dir, f"cloud_before_replace_{stamp}.json")
        write_atomic(path, json.dumps(remote, ensure_ascii=False))

    def apply(self, before: bytes, merged: bytes) -> bool:
        """Write the merged data here. False if the user changed something while we were syncing."""
        if self.snapshot() != before:
            return False
        document = parse_document(merged.decode("utf-8"))
        if _content(document) != _content(parse_document(before.decode("utf-8"))):
            # The first connection can replace a lot at once, so keep a full copy of what was here.
            self.data.restore_backup(merged, keep_copy=self.needs_first_choice)
        self._save(BASE_FILE, document)
        return True

    def sync(self, first: str = COMBINE, allow_drop: bool = False) -> None:
        for _attempt in range(3):
            before = self.snapshot()
            if self.apply(before, self.exchange(before, first, allow_drop=allow_drop)):
                return
        raise CloudError("server", "The data keeps changing. Try again.")


def _text(key: bytes) -> str:
    return base64.b64encode(key).decode("ascii")


def _vault(session: Dict[str, str], unlock: bytes, data_key: bytes, recovery: str, local: bytes) -> Dict[str, str]:
    return {
        "key_wrap": crypto.seal(unlock, data_key, "key"),
        "recovery_wrap": crypto.seal(crypto.recovery_unlock_key(recovery), data_key, "key"),
        "payload": crypto.seal_budget(data_key, local, session["user_id"]),
    }


def _unwrap(unlock: bytes, wraps: str) -> bytes:
    """The data key. There are two wraps only if a password change was interrupted."""
    for wrap in wraps.split():
        with contextlib.suppress(crypto.WrongKey):
            return crypto.unseal(unlock, wrap, "key")
    raise crypto.WrongKey()


def _copy(value: Dict[str, Any]) -> Dict[str, Any]:
    return json.loads(json.dumps(value))


def content_of(data: bytes) -> Dict[str, Any]:
    return _content(parse_document(data.decode("utf-8")))


def _content(document: Dict[str, Any]) -> Dict[str, Any]:
    """The document without save timestamps, which change on every write."""
    periods = {
        key: {k: v for k, v in doc.items() if k != "last_saved_at"}
        for key, doc in document["periods"].items()
    }
    content = {"config": document["config"], "periods": periods}
    if document.get("food") is not None:
        content["food"] = {k: v for k, v in document["food"].items() if k != "reminders"}  # per device
    return content
