from __future__ import annotations

import logging
import time

from ..errors import BiliAPIError, BiliAuthError
from ..models import Account, QRLogin, QRPollResult
from ..security.redaction import redactor
from ..security.secrets_store import SecretsStore
from .client import BiliClient

logger = logging.getLogger(__name__)

QR_GENERATE_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/generate"
QR_POLL_URL = "https://passport.bilibili.com/x/passport-login/web/qrcode/poll"
NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
ROOM_BY_UID_URL = "https://api.live.bilibili.com/room/v2/Room/room_id_by_uid"
FINGERPRINT_URL = "https://api.bilibili.com/x/frontend/finger/spi"


class AuthService:
    def __init__(self, client: BiliClient, store: SecretsStore) -> None:
        self.client = client
        self.store = store

    def restore_session(self) -> tuple[Account | None, str]:
        secrets = self.store.load()
        if secrets.account is None:
            return None, ""
        self.client.set_cookies(secrets.account.cookies)
        try:
            nav = self._fetch_nav()
            account = self._account_from_nav(nav, existing=secrets.account)
        except (BiliAPIError, BiliAuthError) as exc:
            logger.info("保存的登录凭证不可用：%s", exc)
            return None, "登录已过期，请重新扫码登录。"
        except Exception:
            logger.warning("启动时校验登录状态失败")
            return None, "暂时无法验证登录状态，请检查网络后重新登录。"

        secrets.account = account
        self.store.save(secrets)
        return account, ""

    def generate_qr(self) -> QRLogin:
        data = self.client.get_json(QR_GENERATE_URL)
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            raise BiliAPIError(
                code, str(data.get("message") or ""), "获取登录二维码失败，请稍后重试。"
            )
        payload = data.get("data")
        if not isinstance(payload, dict) or not payload.get("url") or not payload.get("qrcode_key"):
            raise BiliAPIError(-1, "missing qr payload", "B站返回的二维码数据不完整，请重试。")
        return QRLogin(url=str(payload["url"]), key=str(payload["qrcode_key"]))

    def poll_qr(self, key: str) -> QRPollResult:
        data = self.client.get_json(
            QR_POLL_URL,
            params={"qrcode_key": key, "source": "live_pc"},
        )
        payload = data.get("data")
        if not isinstance(payload, dict):
            return QRPollResult(-1, "登录状态查询失败，请重试。")
        try:
            code = int(payload.get("code", -1))
        except (TypeError, ValueError):
            code = -1

        if code == 0:
            account = self._finish_login()
            return QRPollResult(0, "登录成功。", account)

        messages = {
            86101: "请使用哔哩哔哩 App 扫码。",
            86090: "已扫码，请在手机上确认登录。",
            86038: "二维码已过期，请刷新后重试。",
        }
        return QRPollResult(code, messages.get(code, "等待扫码确认…"))

    def _finish_login(self) -> Account:
        self.ensure_buvid3()
        nav = self._fetch_nav()
        account = self._account_from_nav(nav, existing=None)
        secrets = self.store.load()
        secrets.account = account
        self.store.save(secrets)
        redactor.add_many(account.cookies)
        return account

    def _fetch_nav(self) -> dict[str, object]:
        data = self.client.get_json(NAV_URL)
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            if code == -101:
                raise BiliAuthError("登录已过期，请重新扫码登录。")
            raise BiliAPIError(code, str(data.get("message") or ""))
        payload = data.get("data")
        if not isinstance(payload, dict) or not payload.get("isLogin"):
            raise BiliAuthError("登录已过期，请重新扫码登录。")
        return payload

    def _account_from_nav(self, nav: dict[str, object], existing: Account | None) -> Account:
        uid = nav.get("mid")
        if isinstance(uid, bool) or not isinstance(uid, (int, str)):
            raise BiliAuthError("无法获取 B 站账号信息，请重新登录。")
        uid_str = str(uid)
        uname = str(nav.get("uname") or (existing.uname if existing else "B站用户"))
        face = str(nav.get("face") or (existing.face if existing else ""))
        room_id = self._room_id_from_nav(nav, uid_str)
        cookies = self.client.cookies_dict()
        if not cookies:
            if existing is None:
                raise BiliAuthError("登录凭证为空，请重新扫码登录。")
            cookies = existing.cookies

        return Account(
            uid=uid_str,
            uname=uname,
            room_id=room_id,
            cookies=cookies,
            face=face,
            saved_at=time.time(),
        )

    def _room_id_from_nav(self, nav: dict[str, object], uid: str) -> str:
        data = self.client.get_json(ROOM_BY_UID_URL, params={"uid": uid})
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code == 0 and isinstance(data.get("data"), dict):
            room_id = data["data"].get("room_id")
            if room_id:
                return str(room_id)

        live_room = nav.get("live_room")
        if isinstance(live_room, dict) and live_room.get("roomid"):
            room_id = str(live_room["roomid"])
            if room_id != "0":
                return room_id

        if code == 404:
            raise BiliAuthError("该账号尚未开通直播间，请先在 B 站开通直播间。")
        raise BiliAuthError("无法获取直播间号，请先在 B 站开通直播间后重试。")

    def ensure_buvid3(self) -> None:
        if self.client.cookies_dict().get("buvid3"):
            return
        data = self.client.get_json(FINGERPRINT_URL)
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0 or not isinstance(data.get("data"), dict):
            raise BiliAPIError(code, "buvid3 获取失败", "无法获取设备标识（buvid3），请稍后重试。")
        b3 = data["data"].get("b_3")
        if not isinstance(b3, str) or not b3:
            raise BiliAPIError(-1, "buvid3 missing", "无法获取设备标识（buvid3），请稍后重试。")
        self.client.set_cookie("buvid3", b3)
        logger.debug("已获取 buvid3（值已脱敏）")

    def logout(self) -> None:
        self.client.clear_cookies()
        secrets = self.store.load()
        secrets.account = None
        self.store.save(secrets)
        redactor.clear_known()
        redactor.add_secret(secrets.obs_password)
        logger.info("已退出 B 站账号")
