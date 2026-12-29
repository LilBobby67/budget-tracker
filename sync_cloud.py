"""The few Supabase calls sync needs (standard library only, so it also runs on Android)."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

PROJECT_URL = "https://zcwbwntzdcdhndztvjai.supabase.co"
# Made to be shipped inside apps: the database rules in supabase/schema.sql decide what it can reach.
PUBLISHABLE_KEY = "sb_publishable_C5g9n7hQKd9Y7p8aZZ84KA_xwAycv1d"


class CloudError(Exception):
    """code: offline, bad_login, bad_code, too_soon, not_invited, exists, signed_out or server."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(detail or code)
        self.code = code


def _request(method: str, path: str, body: Any = None, token: str = "", prefer: str = "") -> Any:
    headers = {"apikey": PUBLISHABLE_KEY, "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(PROJECT_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            text = response.read().decode("utf-8")
        return json.loads(text) if text else None
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")
        if "not_invited" in detail or "Database error saving new user" in detail:
            raise CloudError("not_invited", detail) from err
        if "already registered" in detail or "user_already_exists" in detail:
            raise CloudError("exists", detail) from err
        if "invalid_credentials" in detail or "Invalid login credentials" in detail:
            raise CloudError("bad_login", detail) from err
        if err.code == 429:
            raise CloudError("too_soon", detail) from err
        if "otp_expired" in detail or "Token has expired or is invalid" in detail:
            raise CloudError("bad_code", detail) from err
        if err.code == 401 or any(x in detail for x in ("refresh_token", "session_not_found", "session_expired")):
            raise CloudError("signed_out", detail) from err
        raise CloudError("server", f"{err.code} {detail}") from err
    except (OSError, ValueError) as err:
        raise CloudError("offline", str(err)) from err


def _session(reply: Dict[str, Any]) -> Dict[str, str]:
    if not reply or not reply.get("access_token"):
        raise CloudError("server", "No session. Is 'Confirm email' still switched on?")
    return {
        "access_token": reply["access_token"],
        "refresh_token": reply["refresh_token"],
        "user_id": reply["user"]["id"],
    }


class Cloud:
    def sign_up(self, email: str, password: str) -> Dict[str, str]:
        return _session(_request("POST", "/auth/v1/signup", {"email": email, "password": password}))

    def sign_in(self, email: str, password: str) -> Dict[str, str]:
        body = {"email": email, "password": password}
        return _session(_request("POST", "/auth/v1/token?grant_type=password", body))

    def refresh(self, refresh_token: str) -> Dict[str, str]:
        body = {"refresh_token": refresh_token}
        return _session(_request("POST", "/auth/v1/token?grant_type=refresh_token", body))

    def send_reset(self, email: str) -> None:
        """Email a one-time code. The server answers the same whether or not the account exists."""
        _request("POST", "/auth/v1/recover", {"email": email})

    def verify_reset(self, email: str, code: str) -> Dict[str, str]:
        body = {"type": "recovery", "email": email, "token": code}
        return _session(_request("POST", "/auth/v1/verify", body))

    def set_password(self, session: Dict[str, str], password: str) -> None:
        try:
            _request("PUT", "/auth/v1/user", {"password": password}, token=session["access_token"])
        except CloudError as err:
            if "same_password" not in str(err):  # a repeated attempt: already in place
                raise

    def rest(self, session: Dict[str, str], method: str, path: str, body: Any = None, prefer: str = "") -> Any:
        """A call to one of the shared-project tables."""
        return _request(method, "/rest/v1/" + path, body, token=session["access_token"], prefer=prefer)

    def fetch(self, session: Dict[str, str]) -> Optional[Dict[str, Any]]:
        user = urllib.parse.quote(session["user_id"])
        rows = _request("GET", f"/rest/v1/vaults?user_id=eq.{user}&select=*", token=session["access_token"])
        return rows[0] if rows else None

    def create(self, session: Dict[str, str], row: Dict[str, Any]) -> None:
        _request("POST", "/rest/v1/vaults", {**row, "user_id": session["user_id"]}, token=session["access_token"])

    def update(self, session: Dict[str, str], expected_version: int, changes: Dict[str, Any]) -> bool:
        """Write only if nobody else has written since we read. False means: read and merge again."""
        user = urllib.parse.quote(session["user_id"])
        rows = _request(
            "PATCH", f"/rest/v1/vaults?user_id=eq.{user}&version=eq.{int(expected_version)}",
            {**changes, "version": expected_version + 1},
            token=session["access_token"], prefer="return=representation",
        )
        return bool(rows)
