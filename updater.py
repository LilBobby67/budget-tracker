"""GitHub Releases updater (no UI, no Flet). Safe to import on every platform.

Only the program is replaced on update. User data (budget_data.json, monthly_data/, backups/...)
is never touched. Every download is verified against the SHA-256 published with the release.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from typing import Callable, Dict, Optional, Tuple

import ed25519
from app_version import APP_VERSION

REPO = "LilBobby67/budget-tracker"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
EXE_ASSET = "BudgetTracker.exe"
APK_ASSET = "BudgetTracker.apk"
APK_UPDATE_NAME = "BudgetTracker-update.apk"  # where the phone keeps a downloaded update until it is installed
SUMS_ASSET = "SHA256SUMS.txt"
SIG_ASSET = "SHA256SUMS.txt.sig"
# Ed25519 public key (64 hex characters) of the release publisher; see tools/make_update_key.py.
# While it is empty, self-update refuses to install anything.
PUBLIC_KEY = "b098264eea6eb036ccdd9119cf897f76ecd38cfb9e691ca93023bb0040e7e38d"
USER_AGENT = "BudgetTracker-Updater"


class UpdateError(Exception):
    """Raised for any network/verification failure (message is safe to show to the user)."""


def parse_version(text: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", str(text or ""))
    return tuple(int(n) for n in nums[:4]) or (0,)


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    a, b = parse_version(remote), parse_version(local)
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def _get(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=timeout)


def check_latest(timeout: float = 8.0) -> Dict[str, str]:
    """Return info about the latest release: version, tag, notes, exe_url, apk_url, sums_url."""
    try:
        with _get(API_LATEST, timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as err:  # offline, DNS, rate limit, bad JSON...
        raise UpdateError(str(err)) from err
    urls = {a.get("name"): a.get("browser_download_url", "") for a in data.get("assets", [])}
    tag = str(data.get("tag_name", ""))
    return {
        "version": tag.lstrip("vV"),
        "tag": tag,
        "notes": str(data.get("body") or ""),
        "page": str(data.get("html_url") or f"https://github.com/{REPO}/releases"),
        "exe_url": urls.get(EXE_ASSET, ""),
        "apk_url": urls.get(APK_ASSET, ""),
        "sums_url": urls.get(SUMS_ASSET, ""),
        "sig_url": urls.get(SIG_ASSET, ""),
    }


def parse_checksums(text: str) -> Dict[str, str]:
    """Parse `sha256sum`-style lines: '<hash>  <filename>'."""
    out: Dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


def verify_manifest(manifest: bytes, signature: bytes, version: str, public_key: Optional[str] = None) -> None:
    """Check that the publisher signed this checksum file for this exact version."""
    key = PUBLIC_KEY if public_key is None else public_key
    if not key:
        raise UpdateError("This build has no publisher key, so updates cannot be verified.")
    if not ed25519.verify(bytes.fromhex(key), manifest, signature):
        raise UpdateError("The release is not signed by the publisher; refusing to install.")
    if f"# version {version}" not in manifest.decode("utf-8", "replace").splitlines():
        raise UpdateError("The signature belongs to a different version; refusing to install.")


def fetch_expected_sha256(
    sums_url: str, asset_name: str, sig_url: str, version: str, timeout: float = 15.0
) -> str:
    if not sums_url or not sig_url:
        raise UpdateError("Release has no signed checksum file; refusing to install.")
    try:
        with _get(sums_url, timeout) as resp:
            manifest = resp.read(64 * 1024)
        with _get(sig_url, timeout) as resp:
            signature = resp.read(1024)
    except Exception as err:
        raise UpdateError(str(err)) from err
    verify_manifest(manifest, signature, version)
    sums = parse_checksums(manifest.decode("utf-8", "replace"))
    if asset_name not in sums:
        raise UpdateError("Checksum for the download is missing; refusing to install.")
    return sums[asset_name]


def download_verified(
    url: str,
    dest: str,
    expected_sha256: str,
    progress: Optional[Callable[[int, int], None]] = None,
    timeout: float = 30.0,
) -> None:
    """Download to `dest` (via a .part file) and verify the SHA-256; deletes the file on mismatch."""
    part = dest + ".part"
    h = hashlib.sha256()
    try:
        with _get(url, timeout) as resp, open(part, "wb") as f:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except Exception as err:
        _silent_remove(part)
        raise UpdateError(str(err)) from err
    if h.hexdigest().lower() != expected_sha256.lower():
        _silent_remove(part)
        raise UpdateError("Downloaded file failed its integrity check.")
    os.replace(part, dest)


def _silent_remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def private_update_dir() -> str:
    """The app's own cache folder on the phone: no other app can read it, and the app can always delete from it."""
    return os.environ.get("FLET_APP_STORAGE_TEMP") or tempfile.gettempdir()


def cleanup_downloaded_apks(extra_dirs: Optional[list] = None) -> int:
    """Delete leftover BudgetTracker*.apk files after an update. Best effort: Android
    may refuse to delete files another app (the browser) created; failures are ignored."""
    dirs = ["/storage/emulated/0/Download", "/sdcard/Download", tempfile.gettempdir()]
    dirs += [os.environ.get("FLET_APP_STORAGE_TEMP", ""), os.environ.get("FLET_APP_STORAGE_DATA", "")]
    dirs += list(extra_dirs or [])
    removed = 0
    for d in dirs:
        if not d or not os.path.isdir(d):
            continue
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            low = name.lower()
            if low.startswith("budgettracker") and low.endswith((".apk", ".apk.part")):
                path = os.path.join(d, name)
                _silent_remove(path)
                removed += 0 if os.path.exists(path) else 1
    return removed


def can_self_update() -> bool:
    """True only for the installed Windows .exe (not when running from source)."""
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def current_exe_path() -> str:
    return os.path.abspath(sys.executable)


FAILED_MARKER = ".update_failed"


def build_swap_script(new_exe: str, target: str, attempts: int = 90) -> str:
    """Batch helper: replace the exe once it is free. On failure leave a marker and restart the old one."""
    return (
        "@echo off\r\n"
        f'set "NEW={new_exe}"\r\n'
        f'set "TARGET={target}"\r\n'
        f"for /l %%i in (1,1,{attempts}) do (\r\n"
        '  move /y "%NEW%" "%TARGET%" >nul 2>&1 && goto done\r\n'
        "  ping -n 2 127.0.0.1 >nul\r\n"
        ")\r\n"
        f'echo failed> "%TARGET%{FAILED_MARKER}"\r\n'
        ":done\r\n"
        'start "" "%TARGET%"\r\n'
        '(goto) 2>nul & del "%~f0"\r\n'
    )


def take_failed_update(target_exe: Optional[str] = None) -> bool:
    """True (once) if the last attempt to replace the program failed."""
    marker = (target_exe or current_exe_path()) + FAILED_MARKER
    if not os.path.exists(marker):
        return False
    _silent_remove(marker)
    return True


def launch_windows_swap(new_exe: str, target_exe: Optional[str] = None) -> None:
    """Start a detached helper that waits for this process to exit, swaps the exe, and relaunches it."""
    target = target_exe or current_exe_path()
    bat = os.path.join(tempfile.gettempdir(), "budget_tracker_update.bat")
    # "mbcs" is the code page cmd.exe reads, so folders with non-ASCII names keep working.
    with open(bat, "w", encoding="mbcs" if os.name == "nt" else "utf-8", newline="") as f:
        f.write(build_swap_script(new_exe, target))
    env = dict(os.environ)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"  # let the relaunched onefile exe unpack itself afresh
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    subprocess.Popen(["cmd", "/c", bat], creationflags=flags, env=env, close_fds=True)
