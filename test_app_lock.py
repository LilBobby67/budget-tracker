import app_lock
import sync_crypto
import sync_engine
from budget_data_manager import BudgetDataManager
from sync_cloud import CloudError


def test_pin_and_recovery_code(tmp_path):
    folder = str(tmp_path)
    assert not app_lock.is_on(folder)
    code = app_lock.set_pin(folder, "48213907")
    assert app_lock.is_on(folder)
    assert app_lock.check_pin(folder, "48213907") and not app_lock.check_pin(folder, "48213908")
    assert app_lock.check_recovery(folder, code.lower().replace("-", " ")) and not app_lock.check_recovery(folder, "48213907")
    stored = (tmp_path / app_lock.LOCK_FILE).read_text()
    assert "48213907" not in stored and code.replace("-", "") not in stored
    app_lock.turn_off(folder)
    assert not app_lock.is_on(folder)


def test_only_four_to_eight_digits():
    assert app_lock.valid_pin("1234") and app_lock.valid_pin("12345678")
    assert not any(app_lock.valid_pin(x) for x in ("123", "123456789", "12a4", ""))


def test_the_account_password_is_checked_against_this_account(tmp_path):
    class Cloud:
        def sign_in(self, email, auth):
            if auth != sync_crypto.derive(email, "secret words")[0]:
                raise CloudError("bad_login")
            return {"user_id": "me"}

    data = BudgetDataManager(base_dir=str(tmp_path))
    engine = sync_engine.SyncEngine(data, Cloud())
    assert not engine.password_is_right("secret words")  # not signed in
    engine._remember("a@example.com", {"user_id": "me", "refresh_token": "r"}, b"k" * 32)
    before = engine.account
    assert engine.password_is_right("secret words") and not engine.password_is_right("other")
    assert engine.account == before
