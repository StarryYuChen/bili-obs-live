from __future__ import annotations

import json

from bili_obs.models import Account
from bili_obs.security.secrets_store import Secrets, SecretsStore


def test_secrets_store_round_trip_and_atomic_write(tmp_path) -> None:
    path = tmp_path / "secrets.json"
    store = SecretsStore(path)
    account = Account(
        uid="42",
        uname="tester",
        room_id="100",
        cookies={"SESSDATA": "secret-sessdata", "bili_jct": "secret-csrf"},
    )
    secrets = Secrets(
        account=account, obs_password="obs-secret", llm_api_key="sk-test-key-not-real"
    )
    assert "obs-secret" not in repr(secrets)
    assert "sk-test-key-not-real" not in repr(secrets)
    store.save(secrets)
    loaded = store.load()
    assert loaded.account is not None
    assert loaded.account.uid == "42"
    assert loaded.account.cookies["SESSDATA"] == "secret-sessdata"
    assert loaded.obs_password == "obs-secret"
    assert loaded.llm_api_key == "sk-test-key-not-real"
    assert not path.with_name("secrets.json.tmp").exists()

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["account"]["cookies"]["SESSDATA"] == "secret-sessdata"


def test_account_repr_does_not_contain_cookies() -> None:
    account = Account(uid="42", uname="tester", room_id="100", cookies={"SESSDATA": "secret"})
    assert "secret" not in repr(account)
    assert "tester" in repr(account)
