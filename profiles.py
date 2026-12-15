"""Several people on one device, each with their own data folder and sync account (no UI).

The first user keeps using the data folder itself, so existing installs do not move any files.
Everyone added later gets ``profiles/<id>/`` inside it.
"""
from __future__ import annotations

import json
import os
import secrets
from typing import Dict, List

import budget_data_manager as bdm
from storage import write_atomic

REGISTRY = "profiles.json"
FOLDER = "profiles"
MAIN = "main"
NAME_LIMIT = 30
# What tells people apart on the phone, where the name does not fit. Readable on light and dark backgrounds.
COLORS = ("#2563EB", "#16A34A", "#EA580C", "#9333EA", "#DB2777", "#0D9488", "#CA8A04", "#DC2626")


def storage_root(is_mobile: bool) -> str:
    return bdm.resolve_storage_dir(is_mobile=is_mobile)


def load(root: str) -> Dict:
    """{"active": id, "users": [{"id", "name", "color"}]}. A missing or unreadable list means one user.
    A user without a colour gets the first one nobody else has."""
    try:
        with open(os.path.join(root, REGISTRY), "r", encoding="utf-8") as f:
            data = json.load(f)
        users = [{"id": str(u["id"]), "name": str(u.get("name", "")), "color": _color(u.get("color"))} for u in data["users"]]
        active = str(data.get("active", MAIN))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        users, active = [], MAIN
    if not any(u["id"] == MAIN for u in users):
        users.insert(0, {"id": MAIN, "name": "", "color": ""})
    if not any(u["id"] == active for u in users):
        active = MAIN
    for user in users:
        if not user["color"]:
            user["color"] = next_color(users)
    return {"active": active, "users": users}


def _color(value) -> str:
    text = str(value or "").upper()
    return text if text in COLORS else ""


def next_color(users: List[Dict[str, str]]) -> str:
    """The first colour nobody uses yet (the list starts over when all are taken)."""
    taken = [u.get("color") for u in users]
    return next((c for c in COLORS if c not in taken), COLORS[len(users) % len(COLORS)])


def _save(root: str, data: Dict) -> None:
    write_atomic(os.path.join(root, REGISTRY), json.dumps(data, ensure_ascii=False, indent=2))


def user_dir(root: str, user_id: str) -> str:
    return root if user_id == MAIN else os.path.join(root, FOLDER, user_id)


def data_dir(root: str) -> str:
    """The folder of the active user."""
    path = user_dir(root, load(root)["active"])
    os.makedirs(path, exist_ok=True)
    return path


def users(root: str) -> List[Dict[str, str]]:
    return load(root)["users"]


def _clean(name: str) -> str:
    return " ".join(str(name or "").split())[:NAME_LIMIT]


def add(root: str, name: str, language: str = "en", color: str = "") -> str:
    """Create a user and make them active. They start at the first-start screen."""
    data = load(root)
    user_id = secrets.token_hex(4)
    folder = user_dir(root, user_id)
    os.makedirs(folder)
    fresh = bdm.BudgetDataManager(base_dir=folder)
    fresh.language = language  # so their first screen is readable
    fresh.save_config()
    data["users"].append({"id": user_id, "name": _clean(name), "color": _color(color) or next_color(data["users"])})
    data["active"] = user_id
    _save(root, data)
    return user_id


def switch(root: str, user_id: str) -> None:
    data = load(root)
    if any(u["id"] == user_id for u in data["users"]):
        data["active"] = user_id
        _save(root, data)


def rename(root: str, user_id: str, name: str, color: str = "") -> None:
    """Change a user's name and, when one is given, their colour."""
    data = load(root)
    for user in data["users"]:
        if user["id"] == user_id:
            user["name"] = _clean(name)
            user["color"] = _color(color) or user["color"]
    _save(root, data)


def remove(root: str, user_id: str) -> bool:
    """Take a user off the list. Their folder is renamed, not deleted. Not for the active or first user."""
    data = load(root)
    if user_id in (MAIN, data["active"]) or not any(u["id"] == user_id for u in data["users"]):
        return False
    folder = user_dir(root, user_id)
    if os.path.isdir(folder):
        os.replace(folder, os.path.join(root, FOLDER, "removed-" + user_id))
        try:  # do not leave a signed-in account behind
            os.remove(os.path.join(root, FOLDER, "removed-" + user_id, "sync_account.json"))
        except FileNotFoundError:
            pass
    data["users"] = [u for u in data["users"] if u["id"] != user_id]
    _save(root, data)
    return True
