"""Projects shared between accounts: a trip several people add their purchases to.

Each purchase stays in its owner's budget. A copy of its date, description, amount and category goes to the
server, encrypted with a key that only the people holding the invite code have. Publishing compares what the
project holds here with what this account has on the server and makes the server match, so purchases added,
changed or removed while offline need no queue.

A member can ask others for a share of a purchase. Paying one is a flag on the server; each side's app then
enters it in its own budget (``settle``).

A shared project is an ordinary project with ``share = {"trip": id, "key": text, "me": name}``."""
from __future__ import annotations

import base64
import binascii
import json
import os
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import sync_crypto as crypto
from budget_data_manager import entry_amount
from storage import write_atomic
from sync_cloud import CloudError

CACHE_FILE = "shared_projects_cache.json"
MINIMAL = "return=minimal"


class BadCode(Exception):
    """The invite code is not one, or it leads nowhere."""


class Removed(Exception):
    """This account is not in the trip any more, and may not come back."""


def invite_code(share: Dict[str, str]) -> str:
    raw = uuid.UUID(share["trip"]).bytes + base64.b64decode(share["key"])
    return base64.urlsafe_b64encode(raw).decode("ascii")


def read_code(code: str) -> Dict[str, str]:
    try:
        raw = base64.urlsafe_b64decode("".join(str(code).split()).encode("ascii"))
    except (binascii.Error, ValueError):
        raise BadCode() from None
    if len(raw) != 48:
        raise BadCode()
    return {"trip": str(uuid.UUID(bytes=raw[:16])), "key": base64.b64encode(raw[16:]).decode("ascii")}


def shared(data) -> List[Dict[str, Any]]:
    return [p for p in data.projects if isinstance(p.get("share"), dict)]


def _seal(share: Dict[str, str], purpose: str, value: Any) -> str:
    return crypto.seal(base64.b64decode(share["key"]), json.dumps(value, ensure_ascii=False).encode("utf-8"), purpose)


def _open(share: Dict[str, str], purpose: str, text: str) -> Any:
    return json.loads(crypto.unseal(base64.b64decode(share["key"]), text, purpose).decode("utf-8"))


def my_items(data, project_id: int) -> Dict[str, Dict[str, Any]]:
    """What this device would show the others: purchase id -> the fields they see. The comment stays private."""
    out = {}
    for row in data.project_entries(project_id):
        e = row["entry"]
        uid = str(e.get("uid") or f"{row['month']}-{e.get('id')}")
        out[uid] = {
            "date": str(e.get("date", "")), "description": str(e.get("description", "")),
            "price": round(entry_amount(e), 2), "currency": str(e.get("currency") or data.currency),
            "category": str(e.get("category", "Other")),
        }
    return out


class Trips:
    """The server side, for one signed-in account. ``engine`` is the sync engine."""

    def __init__(self, engine):
        self.engine = engine

    def _call(self, session, method: str, path: str, body: Any = None, prefer: str = "") -> Any:
        return self.engine.cloud.rest(session, method, path, body, prefer)

    def start(self, data, project_id: int, me: str) -> Dict[str, str]:
        """Share a project of this account. Returns what to store on it."""
        project = data.get_project(project_id)
        session, _account = self.engine._session()
        share = {"trip": str(uuid.uuid4()), "key": base64.b64encode(crypto.new_data_key()).decode("ascii"), "me": me}
        trip = share["trip"]
        self._call(session, "POST", "trips", {"id": trip, "name": _seal(share, "name/" + trip, project["name"])}, MINIMAL)
        self._enter(session, share)
        data.set_project_share(project_id, share)
        return share

    def _enter(self, session, share: Dict[str, str]) -> None:
        trip = share["trip"]
        sealed = _seal(share, f"member/{trip}/{session['user_id']}", share["me"])
        self._call(session, "POST", "trip_members?on_conflict=trip_id,user_id",
                   {"trip_id": trip, "user_id": session["user_id"], "name": sealed},
                   "resolution=merge-duplicates," + MINIMAL)

    def join(self, data, code: str, me: str) -> int:
        """Join with an invite code. Returns the id of the local project."""
        share = {**read_code(code), "me": me}
        for project in shared(data):
            if project["share"]["trip"] == share["trip"]:
                return project["id"]
        session, _account = self.engine._session()
        try:
            self._enter(session, share)
            rows = self._call(session, "GET", f"trips?id=eq.{share['trip']}&select=name")
            name = _open(share, "name/" + share["trip"], rows[0]["name"])
        except (IndexError, crypto.WrongKey):
            raise BadCode() from None
        except CloudError as err:
            if "violates foreign key" in str(err):
                raise BadCode() from None
            if "row-level security" in str(err):
                raise Removed() from None
            raise
        taken = {p["name"].casefold() for p in data.projects}
        free, n = str(name)[:36], 2
        while free.casefold() in taken:  # never merged into a project of one's own
            free, n = f"{str(name)[:36]} {n}", n + 1
        project = data.add_project(free)
        data.set_project_share(project["id"], share)
        return project["id"]

    def publish(self, session, share: Dict[str, str], mine: Dict[str, Dict[str, Any]]) -> None:
        """Make this account's purchases on the server match ``mine``."""
        trip, me = share["trip"], session["user_id"]
        purpose = f"item/{trip}/{me}/"
        there: Dict[str, Any] = {}
        for row in self._call(session, "GET", f"trip_items?trip_id=eq.{trip}&owner=eq.{me}&select=uid,payload") or []:
            try:
                there[row["uid"]] = _open(share, purpose + row["uid"], row["payload"])
            except (crypto.WrongKey, ValueError):
                there[row["uid"]] = None
        changed = [{"trip_id": trip, "owner": me, "uid": uid, "payload": _seal(share, purpose + uid, item)}
                   for uid, item in mine.items() if there.get(uid) != item]
        if changed:
            self._call(session, "POST", "trip_items?on_conflict=trip_id,owner,uid", changed,
                       "resolution=merge-duplicates," + MINIMAL)
        gone = sorted(set(there) - set(mine))
        for i in range(0, len(gone), 50):
            names = ",".join(f'"{quote(uid)}"' for uid in gone[i:i + 50])
            self._call(session, "DELETE", f"trip_items?trip_id=eq.{trip}&owner=eq.{me}&uid=in.({names})", prefer=MINIMAL)
            # nothing left to owe a share of
            self._call(session, "DELETE", f"trip_debts?trip_id=eq.{trip}&creditor=eq.{me}&paid=eq.false&uid=in.({names})",
                       prefer=MINIMAL)

    def read(self, session, share: Dict[str, str]) -> Dict[str, Any]:
        """{"me": id, "owner": id, "members": {id: name}, "items": [...]}, newest purchase first."""
        trip = share["trip"]
        members: Dict[str, str] = {}
        for row in self._call(session, "GET", f"trip_members?trip_id=eq.{trip}&select=user_id,name") or []:
            try:
                members[row["user_id"]] = str(_open(share, f"member/{trip}/{row['user_id']}", row["name"]))[:30]
            except (crypto.WrongKey, ValueError):
                continue
        items = []
        for row in self._call(session, "GET", f"trip_items?trip_id=eq.{trip}&select=owner,uid,payload") or []:
            owner = row["owner"]
            if owner not in members:
                continue
            try:
                item = _open(share, f"item/{trip}/{owner}/{row['uid']}", row["payload"])
                items.append({"owner": owner, "uid": row["uid"], "date": str(item["date"]), "description": str(item["description"]),
                              "price": float(item["price"]), "currency": str(item["currency"]),
                              "category": str(item["category"])})
            except (crypto.WrongKey, ValueError, KeyError, TypeError):
                continue
        items.sort(key=lambda i: i["date"], reverse=True)
        rows = self._call(session, "GET", f"trips?id=eq.{trip}&select=owner") or [{}]
        return {"me": session["user_id"], "owner": rows[0].get("owner", ""), "members": members, "items": items,
                "debts": self._debts(session, share)}

    def _debts(self, session, share: Dict[str, str]) -> List[Dict[str, Any]]:
        """The shares this account owes or is owed."""
        trip, me, out = share["trip"], session["user_id"], []
        path = f"trip_debts?trip_id=eq.{trip}&select=creditor,debtor,uid,payload,paid"
        for row in self._call(session, "GET", path) or []:
            creditor, debtor, uid = row["creditor"], row["debtor"], row["uid"]
            if me not in (creditor, debtor):
                continue
            try:
                owed = _open(share, f"debt/{trip}/{creditor}/{debtor}/{uid}", row["payload"])
                out.append({"creditor": creditor, "debtor": debtor, "uid": uid, "paid": bool(row["paid"]),
                            "amount": round(float(owed["amount"]), 2), "currency": str(owed["currency"]),
                            "description": str(owed["description"]), "category": str(owed["category"])})
            except (crypto.WrongKey, ValueError, KeyError, TypeError):
                continue
        return out

    def split(self, share: Dict[str, str], item: Dict[str, Any], amounts: Dict[str, float]) -> None:
        """Ask for ``amounts`` (member id -> sum) of one of this account's purchases, replacing what was
        asked before. Shares already paid stay as they are."""
        session, _account = self.engine._session()
        trip, me, uid = share["trip"], session["user_id"], item["uid"]
        self._call(session, "DELETE", f"trip_debts?trip_id=eq.{trip}&creditor=eq.{me}&uid=eq.{quote(uid)}&paid=eq.false",
                   prefer=MINIMAL)
        rows = [{"trip_id": trip, "creditor": me, "debtor": who, "uid": uid, "paid": False,
                 "payload": _seal(share, f"debt/{trip}/{me}/{who}/{uid}", {
                     "amount": amount, "currency": item["currency"], "description": item["description"],
                     "category": item["category"]})}
                for who, amount in amounts.items() if who != me and amount > 0]
        if rows:
            self._call(session, "POST", "trip_debts?on_conflict=trip_id,creditor,uid,debtor", rows,
                       "resolution=ignore-duplicates," + MINIMAL)

    def cancel(self, share: Dict[str, str], uid: str, debtor: str) -> None:
        session, _account = self.engine._session()
        self._call(session, "DELETE", f"trip_debts?trip_id=eq.{share['trip']}&creditor=eq.{session['user_id']}"
                   f"&debtor=eq.{quote(debtor)}&uid=eq.{quote(uid)}&paid=eq.false", prefer=MINIMAL)

    def pay(self, share: Dict[str, str], creditor: str, uid: str) -> None:
        session, _account = self.engine._session()
        self._call(session, "PATCH", f"trip_debts?trip_id=eq.{share['trip']}&creditor=eq.{quote(creditor)}"
                   f"&debtor=eq.{session['user_id']}&uid=eq.{quote(uid)}&paid=eq.false", {"paid": True}, MINIMAL)

    def publish_all(self, projects: List[tuple]) -> None:
        """``projects`` is [(share, items)]. One that fails does not stop the others."""
        if not projects:
            return
        session, _account = self.engine._session()
        failed: Optional[CloudError] = None
        for share, mine in projects:
            try:
                self.publish(session, share, mine)
            except CloudError as err:
                failed = err
        if failed:
            raise failed

    def refresh(self, share: Dict[str, str], mine: Optional[Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
        """Publish (when ``mine`` is given) and read."""
        session, _account = self.engine._session()
        here = f"trip_members?trip_id=eq.{share['trip']}&user_id=eq.{session['user_id']}&select=user_id"
        if not self._call(session, "GET", here):
            raise Removed()
        if mine is not None:
            self.publish(session, share, mine)
        return self.read(session, share)

    def remove(self, share: Dict[str, str], user_id: str) -> None:
        """For the trip's creator: take a person and their purchases out, for good."""
        session, _account = self.engine._session()
        trip = share["trip"]
        # barred first, so they cannot slip back in between the two calls
        self._call(session, "POST", "trip_removed?on_conflict=trip_id,user_id", {"trip_id": trip, "user_id": user_id},
                   "resolution=ignore-duplicates," + MINIMAL)
        self._call(session, "DELETE", f"trip_members?trip_id=eq.{trip}&user_id=eq.{quote(user_id)}", prefer=MINIMAL)

    def leave(self, data, project_id: int) -> None:
        """Take this account's purchases out of the trip. They stay in the budget here."""
        share = data.get_project(project_id)["share"]
        session, _account = self.engine._session()
        self._call(session, "DELETE", f"trip_members?trip_id=eq.{share['trip']}&user_id=eq.{session['user_id']}",
                   prefer=MINIMAL)
        data.set_project_share(project_id, None)


def to_publish(data) -> List[tuple]:
    return [(dict(p["share"]), my_items(data, p["id"])) for p in shared(data)]


def split_evenly(price: float, people: List[str], me: str) -> Dict[str, float]:
    """What each of the others owes; the cents that do not divide stay with the one who paid."""
    each = int(round(price * 100)) // max(1, len(people)) / 100
    return {who: each for who in people if who != me}


def owed(data) -> Dict[str, int]:
    """Trip id -> how many shares this account still has to pay, as last loaded."""
    out = {}
    for project in shared(data):
        view = cached(data.base_dir, project["share"]["trip"]) or {}
        count = sum(1 for d in view.get("debts", []) if d["debtor"] == view.get("me") and not d["paid"]
                    and d["creditor"] in view.get("members", {}))
        if count:
            out[project["share"]["trip"]] = count
    return out


def settle(data, share: Dict[str, str], view: Dict[str, Any], t) -> List[str]:
    """Enter newly paid shares in this budget and remember the view. Returns what to tell the user."""
    trip, me = share["trip"], view["me"]
    before = {(d["creditor"], d["uid"]) for d in (cached(data.base_dir, trip) or {}).get("debts", [])}
    remember(data.base_dir, trip, view)
    told = []
    for debt in view["debts"]:
        paying = debt["debtor"] == me
        other = view["members"].get(debt["creditor" if paying else "debtor"], "?")
        amount = f"{debt['currency']}{debt['amount']:,.2f}"
        if not debt["paid"]:
            if paying and (debt["creditor"], debt["uid"]) not in before:
                told.append(t("trip_debt_new", name=other, amount=amount))
            continue
        key = f"{trip}:{debt['creditor']}:{debt['uid']}:{debt['debtor']}"
        same = debt["currency"] == data.currency  # no exchange rate is guessed
        what = t("trip_debt_entry" if paying else "trip_debt_income", name=other, what=debt["description"])
        if data.settle_debt(key, paying, debt["amount"] if same else 0, what, debt["category"]):
            if not same:
                told.append(t("trip_debt_currency", amount=amount))
            elif not paying:
                told.append(t("trip_debt_got", name=other, amount=amount))
    return told


def cached(folder: str, trip: str) -> Optional[Dict[str, Any]]:
    try:
        with open(os.path.join(folder, CACHE_FILE), encoding="utf-8") as f:
            return json.load(f).get(trip)
    except (OSError, ValueError, AttributeError):
        return None


def remember(folder: str, trip: str, view: Dict[str, Any]) -> None:
    path = os.path.join(folder, CACHE_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            everything = dict(json.load(f))
    except (OSError, ValueError, TypeError):
        everything = {}
    everything[trip] = view
    write_atomic(path, json.dumps(everything, ensure_ascii=False))


def totals(items: List[Dict[str, Any]]) -> Dict[str, float]:
    """Sum per currency: people may keep their budgets in different ones."""
    out: Dict[str, float] = {}
    for item in items:
        out[item["currency"]] = round(out.get(item["currency"], 0.0) + item["price"], 2)
    return out
