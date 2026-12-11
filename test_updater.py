import hashlib
import io
import json
from unittest.mock import patch

import pytest

import updater


def test_version_compare():
    assert updater.is_newer("1.0.1", "1.0.0")
    assert updater.is_newer("v1.10.0", "1.9.9")
    assert updater.is_newer("2", "1.9")
    assert not updater.is_newer("1.0.0", "1.0.0")
    assert not updater.is_newer("1.0", "1.0.0")
    assert not updater.is_newer("garbage", "1.0.0")


def test_parse_checksums():
    h = "a" * 64
    assert updater.parse_checksums(f"{h}  BudgetTracker.exe\n{h.upper()} *x.apk") == {
        "BudgetTracker.exe": h,
        "x.apk": h,
    }


class _Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_check_latest_parses_release():
    payload = {
        "tag_name": "v1.2.3",
        "body": "notes",
        "assets": [
            {"name": "BudgetTracker.exe", "browser_download_url": "http://x/e"},
            {"name": "SHA256SUMS.txt", "browser_download_url": "http://x/s"},
        ],
    }
    with patch.object(updater, "_get", return_value=_Resp(json.dumps(payload).encode())):
        info = updater.check_latest()
    assert info["version"] == "1.2.3" and info["exe_url"] == "http://x/e" and info["apk_url"] == ""


def test_check_latest_offline_raises_updateerror():
    with patch.object(updater, "_get", side_effect=OSError("offline")):
        with pytest.raises(updater.UpdateError):
            updater.check_latest()


def test_download_verifies_checksum(tmp_path):
    data = b"hello"
    good = hashlib.sha256(data).hexdigest()
    dest = str(tmp_path / "f.bin")
    with patch.object(updater, "_get", side_effect=lambda *a, **k: _Resp(data)):
        updater.download_verified("http://x", dest, good)
        assert open(dest, "rb").read() == data
        bad = str(tmp_path / "g.bin")
        with pytest.raises(updater.UpdateError):
            updater.download_verified("http://x", bad, "0" * 64)
    assert not (tmp_path / "g.bin").exists() and not (tmp_path / "g.bin.part").exists()


def test_cleanup_downloaded_apks(tmp_path):
    import updater
    (tmp_path / "BudgetTracker.apk").write_bytes(b"x")
    (tmp_path / "BudgetTracker (1).apk").write_bytes(b"x")
    (tmp_path / "other.apk").write_bytes(b"x")
    assert updater.cleanup_downloaded_apks([str(tmp_path)]) == 2
    assert [p.name for p in tmp_path.iterdir()] == ["other.apk"]


def test_the_phone_keeps_an_update_in_its_own_folder_and_removes_it_later(tmp_path, monkeypatch):
    monkeypatch.setenv("FLET_APP_STORAGE_TEMP", str(tmp_path))
    assert updater.private_update_dir() == str(tmp_path)
    kept = tmp_path / updater.APK_UPDATE_NAME
    kept.write_bytes(b"apk")
    (tmp_path / "notes.txt").write_text("keep")
    assert updater.cleanup_downloaded_apks() >= 1
    assert not kept.exists() and (tmp_path / "notes.txt").exists()
