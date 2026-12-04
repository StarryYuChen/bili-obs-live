from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from ..models import Account
from ..paths import secrets_path
from .redaction import redactor

logger = logging.getLogger(__name__)


@dataclass(slots=True, repr=False)
class Secrets:
    account: Account | None = None
    obs_password: str = field(default="")
    llm_api_key: str = field(default="", repr=False)

    def __repr__(self) -> str:
        return f"Secrets(account={self.account!r}, obs_password=***, llm_api_key=***)"


class SecretsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or secrets_path()

    def load(self) -> Secrets:
        if not self.path.exists():
            return Secrets()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.warning("本地凭证文件读取失败，需要重新登录")
            return Secrets()

        if not isinstance(raw, dict):
            return Secrets()

        account = None
        account_raw = raw.get("account")
        if isinstance(account_raw, dict):
            cookies_raw = account_raw.get("cookies")
            cookies: dict[str, str] = {}
            if isinstance(cookies_raw, dict):
                for key, value in cookies_raw.items():
                    if isinstance(key, str) and isinstance(value, str) and value:
                        cookies[key] = value
            uid = account_raw.get("uid")
            room_id = account_raw.get("room_id")
            if cookies and isinstance(uid, (str, int)) and isinstance(room_id, (str, int)):
                account = Account(
                    uid=str(uid),
                    uname=str(account_raw.get("uname") or "B站用户"),
                    room_id=str(room_id),
                    cookies=cookies,
                    face=str(account_raw.get("face") or ""),
                    saved_at=float(account_raw.get("saved_at") or 0),
                )

        password = raw.get("obs_password")
        llm_api_key = raw.get("llm_api_key")
        result = Secrets(
            account=account,
            obs_password=password if isinstance(password, str) else "",
            llm_api_key=llm_api_key if isinstance(llm_api_key, str) else "",
        )
        self._register(result)
        return result

    def save(self, secrets: Secrets) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        account_payload: dict[str, object] | None = None
        if secrets.account is not None:
            account = secrets.account
            account_payload = {
                "uid": account.uid,
                "uname": account.uname,
                "face": account.face,
                "room_id": account.room_id,
                "cookies": account.cookies,
                "saved_at": account.saved_at,
            }
        payload = {
            "version": 1,
            "account": account_payload,
            "obs_password": secrets.obs_password,
            "llm_api_key": secrets.llm_api_key,
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        temp = self.path.with_name(self.path.name + ".tmp")
        try:
            temp.write_text(data, encoding="utf-8")
            os.replace(temp, self.path)
        finally:
            temp.unlink(missing_ok=True)
        self._register(secrets)

    def _register(self, secrets: Secrets) -> None:
        if secrets.account is not None:
            redactor.add_many(secrets.account.cookies)
        redactor.add_secret(secrets.obs_password)
        redactor.add_secret(secrets.llm_api_key)
