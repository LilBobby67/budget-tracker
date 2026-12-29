"""Three-way merge of two copies of the budget (no UI, no network).

A snapshot is ``{"config": {...}, "periods": {key: {...}}}``. ``base`` is the snapshot both sides
had after the last sync, which is how additions, edits and deletions are told apart. When both
sides changed the same value, ``prefer_local`` decides.
"""
from __future__ import annotations

import copy
from typing import Any, Callable, Dict, Hashable, List, Optional

import nutrition_data
from budget_data_manager import next_id

Snapshot = Dict[str, Any]

# Settings that belong to one screen or one device. They are never overwritten by the other side.
LOCAL_ONLY = {
    "ui_scale", "fx_url", "theme_mode", "recurring_bills_collapsed", "extra_income_collapsed",
    "dues_collapsed", "todo_strip_collapsed", "spend_mode",
    "collapsed_recurring_groups", "collapsed_todo_folders", "hidden_panels", "tx_side_view",
    "sidebar_card_order", "sidebar_card_heights", "reminders_on", "reminder_time",
}
CONFIG_RECORDS = ("presets", "projects", "wishlist", "purchases", "recurring_bills", "todo_tasks", "savings_entries")
PERIOD_RECORDS = ("entries", "extra_incomes", "resisted")
SETS = ("recurring_groups", "todo_folders", "dismissed_recurring_ids", "settled_debts")
MAPS = ("category_limits", "folder_colors", "folder_emojis")
# Values that only make sense together.
GROUPS = (("active_period_start", "active_period_end", "planned_next_payday", "last_active_month"),)

# list holding the record -> places that point at its id
REFERENCES = {
    "recurring_bills": (("entries", "recurring_id"), ("dismissed_recurring_ids", None), ("todo_tasks", "bill_id")),
    "todo_tasks": (("recurring_bills", "todo_id"), ("entries", "todo_id")),
    "purchases": (("entries", "purchase_id"), ("savings_entries", "purchase_id")),
    "entries": (("todo_tasks", "entry_id"),),
    "projects": (("entries", "project"),),
}

# The food document (nutrition.json): lists of records, and settings merged entry by entry.
FOOD_RECORDS = ("foods", "recipes", "meals", "prepped")
FOOD_MAPS = ("targets", "body", "goal", "last_grams", "weights", "shopped", "mood", "breaks", "workouts")

_MISSING = object()


def empty_snapshot() -> Snapshot:
    return {"config": {}, "periods": {}}


def _key(name: str, item: Dict[str, Any]) -> Hashable:
    # Both devices create the month's copy of a bill on their own: it is still one bill.
    if name == "entries" and item.get("recurring_id") is not None:
        return ("bill", item["recurring_id"])
    return ("id", item.get("id"))


def _index(name: str, items: Any) -> Dict[Hashable, Dict[str, Any]]:
    return {_key(name, i): i for i in (items or []) if isinstance(i, dict)}


def _same_record(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    """Whether two records that appeared separately under one id are really the same one."""
    if a.get("uid") and b.get("uid"):
        return a["uid"] == b["uid"]
    return a == b


def _lists_named(snapshot: Snapshot, name: str) -> List[list]:
    docs = [snapshot["config"], *snapshot["periods"].values()]
    return [d[name] for d in docs if isinstance(d.get(name), list)]


def _separate_new_ids(base: Snapshot, local: Snapshot, remote: Snapshot) -> None:
    """Two devices can give different new records the same number: renumber the local one."""
    for name in CONFIG_RECORDS + PERIOD_RECORDS:
        if name in CONFIG_RECORDS:
            triples = [(base["config"], local["config"], remote["config"])]
        else:
            triples = [
                (base["periods"].get(k, {}), doc, remote["periods"].get(k, {}))
                for k, doc in local["periods"].items()
            ]
        used = [i for snap in (base, local, remote) for items in _lists_named(snap, name) for i in items]
        for base_doc, local_doc, remote_doc in triples:
            known, theirs = _index(name, base_doc.get(name)), _index(name, remote_doc.get(name))
            for item in local_doc.get(name) or []:
                key = _key(name, item)
                if key[0] != "id" or key in known or key not in theirs or _same_record(item, theirs[key]):
                    continue
                old, item["id"] = item.get("id"), next_id(used)
                used.append(item)
                _repoint(local, name, old, item["id"])


def _repoint(snapshot: Snapshot, name: str, old: Any, new: Any) -> None:
    for list_name, field in REFERENCES.get(name, ()):
        for items in _lists_named(snapshot, list_name):
            for index, value in enumerate(items):
                if field is None:
                    if value == old:
                        items[index] = new
                elif value.get(field) == old:
                    value[field] = new


def _pick(base: Any, local: Any, remote: Any, prefer_local: bool) -> Any:
    if local == remote or remote == base:
        return local
    if local == base:
        return remote
    return local if prefer_local else remote


def _merge_fields(base: Dict, local: Dict, remote: Dict, prefer_local: bool) -> Dict:
    out = {}
    for key in list(local) + [k for k in remote if k not in local]:
        value = _pick(base.get(key, _MISSING), local.get(key, _MISSING), remote.get(key, _MISSING), prefer_local)
        if value is not _MISSING:
            out[key] = value
    return out


def _merge_records(name: str, base: Any, local: Any, remote: Any, prefer_local: bool) -> list:
    known, ours, theirs = _index(name, base), _index(name, local), _index(name, remote)
    out = []
    for key in list(ours) + [k for k in theirs if k not in ours]:
        old, mine, other = known.get(key), ours.get(key), theirs.get(key)
        if mine is not None and other is not None:
            out.append(_merge_fields(old or {}, mine, other, prefer_local))
            continue
        item = mine if mine is not None else other
        # Present on one side only: new there, or deleted on the other. An edit beats a deletion.
        if old is None or item != old:
            out.append(item)
    return out


def _merge_set(base: Any, local: Any, remote: Any) -> list:
    base, local, remote = base or [], local or [], remote or []
    out = [v for v in local if v in remote or v not in base]
    return out + [v for v in remote if v not in local and v not in base]


def _merge_document(base: Dict, local: Dict, remote: Dict, prefer_local: bool) -> Dict:
    special: Dict[str, Callable] = {}
    for name in CONFIG_RECORDS + PERIOD_RECORDS:
        special[name] = lambda n=name: _merge_records(n, base.get(n), local.get(n), remote.get(n), prefer_local)
    for name in SETS:
        special[name] = lambda n=name: _merge_set(base.get(n), local.get(n), remote.get(n))
    for name in MAPS:
        special[name] = lambda n=name: _merge_fields(
            base.get(n) or {}, local.get(n) or {}, remote.get(n) or {}, prefer_local
        )

    grouped = {key for group in GROUPS for key in group}
    keys = list(local) + [k for k in remote if k not in local]
    out = _merge_fields(
        base, {k: v for k, v in local.items() if k not in special and k not in grouped},
        {k: v for k, v in remote.items() if k not in special and k not in grouped}, prefer_local,
    )
    for key in keys:
        if key in special:
            out[key] = special[key]()
    for group in GROUPS:
        chosen = _pick(
            [base.get(k) for k in group], [local.get(k) for k in group], [remote.get(k) for k in group], prefer_local
        )
        out.update({k: v for k, v in zip(group, chosen) if v is not None})
    return out


def merge_food(base: Optional[Dict], local: Optional[Dict], remote: Optional[Dict], prefer_local: bool) -> Optional[Dict]:
    """The food data of both sides. A side without any (an app older than food sync, or a device that
    never used it) takes nothing away. Reminders stay as they are on this device."""
    if local is None:
        if remote is None:
            return None
        return {**copy.deepcopy(remote), "reminders": nutrition_data.default_data()["reminders"]}
    if remote is None:
        return copy.deepcopy(local)
    first = base is None
    base = base or nutrition_data.default_data()  # so an untouched setting never beats a real one
    handled = {*FOOD_RECORDS, *FOOD_MAPS, "pinned", "skipped", "rest_days", "log", "water", "reminders"}
    out = _merge_fields(
        base, {k: v for k, v in local.items() if k not in handled},
        {k: v for k, v in remote.items() if k not in handled}, prefer_local)
    for name in FOOD_RECORDS:
        out[name] = _merge_records(name, base.get(name), local.get(name), remote.get(name), prefer_local)
    for name in FOOD_MAPS:
        out[name] = _merge_fields(base.get(name) or {}, local.get(name) or {}, remote.get(name) or {}, prefer_local)
    out["pinned"] = _merge_set(base.get("pinned"), local.get("pinned"), remote.get("pinned"))
    out["skipped"] = _merge_set(base.get("skipped"), local.get("skipped"), remote.get("skipped"))
    out["rest_days"] = _merge_set(base.get("rest_days"), local.get("rest_days"), remote.get("rest_days"))
    logs = [side.get("log") or {} for side in (base, local, remote)]
    out["log"] = {}
    for day in sorted(set(logs[1]) | set(logs[2])):
        entries = _merge_records("log", *(log.get(day) for log in logs), prefer_local)
        if entries:
            out["log"][day] = entries
    waters = [side.get("water") or {} for side in (base, local, remote)]
    out["water"] = {}
    for day in sorted(set(waters[1]) | set(waters[2])):
        old, mine, other = (water.get(day, 0) for water in waters)
        # Glasses added on both devices add up; on the first connection the same ones may be on both.
        total = max(mine, other) if first else max(0, mine + other - old)
        if total:
            out["water"][day] = total
    out["reminders"] = local.get("reminders") or nutrition_data.default_data()["reminders"]
    return out


# --- a guard against losing data through sync ---
# A device whose data was lost (an unreadable file started empty, a folder removed) looks to the merge like
# one where everything was deleted, and the next sync would delete it everywhere. So a sync that would
# leave much less of something than the last sync had stops and asks first.
DROP_MIN = 10  # fewer records than this were there before: no check (deleting a few by hand is normal)
DROP_SHARE = 0.5  # more than this share of them gone at once counts as a loss

FOOD_LOGS = ("log",)  # day -> list of records
FOOD_DAYS = ("weights", "mood", "workouts")  # day -> one record


def counts(snapshot: Optional[Snapshot]) -> Dict[str, int]:
    """How many records of each kind the snapshot holds: the purchases and other lists, the periods, and
    the food records. Settings are not counted."""
    if not snapshot:
        return {}
    config = snapshot.get("config") or {}
    periods = snapshot.get("periods") or {}
    out = {name: len(config.get(name) or []) for name in CONFIG_RECORDS}
    out["periods"] = len(periods)
    for name in PERIOD_RECORDS:
        out[name] = sum(len((doc or {}).get(name) or []) for doc in periods.values())
    food = snapshot.get("food")
    if isinstance(food, dict):
        for name in FOOD_RECORDS:
            out["food_" + name] = len(food.get(name) or [])
        for name in FOOD_LOGS:
            out["food_" + name] = sum(len(day or []) for day in (food.get(name) or {}).values())
        for name in FOOD_DAYS:
            out["food_" + name] = len(food.get(name) or {})
    return out


def drops(before: Optional[Snapshot], after: Snapshot) -> List[tuple]:
    """(kind, count before, count after) for each kind of record of which a large part would disappear.
    Food that is missing on one side altogether is not compared: such a side takes nothing away."""
    old, new = counts(before), counts(after)
    out = []
    for name, was in old.items():
        if name not in new:
            continue
        now = new[name]
        if was >= DROP_MIN and was - now > was * DROP_SHARE:
            out.append((name, was, now))
    return out


def keep_local_settings(result: Snapshot, local: Snapshot) -> Snapshot:
    if local.get("food") is not None:
        food = result.get("food") or local["food"]
        result["food"] = {**food, "reminders": local["food"].get("reminders", {})}
    elif result.get("food") is not None:
        result["food"] = merge_food(None, None, result["food"], True)
    for key in LOCAL_ONLY:
        if key in local["config"]:
            result["config"][key] = local["config"][key]
    return result


def merge(base: Optional[Snapshot], local: Snapshot, remote: Snapshot, prefer_local: bool = True) -> Snapshot:
    base = copy.deepcopy(base or empty_snapshot())
    local, remote = copy.deepcopy(local), copy.deepcopy(remote)
    _separate_new_ids(base, local, remote)

    periods = {}
    for key in sorted(set(local["periods"]) | set(remote["periods"])):
        old = base["periods"].get(key)
        mine, other = local["periods"].get(key), remote["periods"].get(key)
        if mine is not None and other is not None:
            periods[key] = _merge_document(old or {}, mine, other, prefer_local)
        else:
            doc = mine if mine is not None else other
            if old is None or doc != old:
                periods[key] = doc
    config = _merge_document(base["config"], local["config"], remote["config"], prefer_local)
    result = {"config": config, "periods": periods}
    food = merge_food(base.get("food"), local.get("food"), remote.get("food"), prefer_local)
    if food is not None:
        result["food"] = food
    return keep_local_settings(result, local)
