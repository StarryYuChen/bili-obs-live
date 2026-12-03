from __future__ import annotations

import logging
import time

from ..errors import BiliAPIError
from ..models import (
    AreaGroup,
    AreaOption,
    FaceChallenge,
    StartLiveResult,
    StreamCredentials,
)
from .client import BiliClient
from .errors import ensure_code_zero, message_for_code
from .sign import live_version_params, start_live_params

logger = logging.getLogger(__name__)

SERVER_TIME_URL = "https://api.bilibili.com/x/report/click/now"
LIVE_VERSION_URL = (
    "https://api.live.bilibili.com/xlive/app-blink/v1/liveVersionInfo/getHomePageLiveVersion"
)
AREA_LIST_URL = "https://api.live.bilibili.com/room/v1/Area/getList"
ROOM_INFO_URL = "https://api.live.bilibili.com/room/v1/Room/get_info"
ROOM_UPDATE_URL = "https://api.live.bilibili.com/room/v1/Room/update"
START_LIVE_URL = "https://api.live.bilibili.com/room/v1/Room/startLive"
STOP_LIVE_URL = "https://api.live.bilibili.com/room/v1/Room/stopLive"
FACE_CHECK_URL = (
    "https://api.live.bilibili.com/xlive/app-blink/v1/preLive/IsUserIdentifiedByFaceAuth"
)
FACE_FALLBACK_URL = (
    "https://www.bilibili.com/blackboard/live/face-auth-middle.html?source_event=400&mid={uid}"
)


class LiveService:
    def __init__(self, client: BiliClient) -> None:
        self.client = client

    def get_server_time(self) -> int:
        data = self.client.get_json(SERVER_TIME_URL)
        ensure_code_zero(data, "获取服务器时间")
        payload = data.get("data")
        if not isinstance(payload, dict) or payload.get("now") is None:
            raise BiliAPIError(-1, "server time missing", "无法获取 B 站服务器时间，请稍后重试。")
        try:
            return int(payload["now"])
        except (TypeError, ValueError) as exc:
            raise BiliAPIError(-1, "bad server time", "B站返回的服务器时间格式错误。") from exc

    def get_live_version(self, ts: int) -> tuple[str, int]:
        data = self.client.get_json(LIVE_VERSION_URL, params=live_version_params(ts))
        ensure_code_zero(data, "获取直播姬版本")
        payload = data.get("data")
        if not isinstance(payload, dict):
            raise BiliAPIError(-1, "version payload missing", "无法获取直播姬版本，请稍后重试。")
        version = payload.get("curr_version")
        build = payload.get("build")
        if not version or build is None:
            raise BiliAPIError(-1, "version fields missing", "B站返回的直播姬版本信息不完整。")
        try:
            return str(version), int(build)
        except (TypeError, ValueError) as exc:
            raise BiliAPIError(-1, "bad build", "B站返回的直播姬构建号格式错误。") from exc

    def get_areas(self) -> list[AreaGroup]:
        data = self.client.get_json(AREA_LIST_URL, params={"show_pinyin": 1})
        ensure_code_zero(data, "获取分区列表")
        payload = data.get("data")
        if not isinstance(payload, list):
            raise BiliAPIError(-1, "area payload missing", "B站返回的分区数据格式不正确。")

        groups: list[AreaGroup] = []
        for parent in payload:
            if not isinstance(parent, dict):
                continue
            parent_name = str(parent.get("name") or "").strip()
            children = parent.get("list")
            if not parent_name or not isinstance(children, list):
                continue
            options: list[AreaOption] = []
            for child in children:
                if not isinstance(child, dict):
                    continue
                child_name = str(child.get("name") or "").strip()
                try:
                    area_id = int(child.get("id"))
                except (TypeError, ValueError):
                    continue
                if child_name and area_id > 0:
                    options.append(AreaOption(parent=parent_name, name=child_name, area_id=area_id))
            if options:
                groups.append(AreaGroup(name=parent_name, options=tuple(options)))
        return groups

    def get_room_info(self, room_id: str | int) -> dict[str, object]:
        data = self.client.get_json(ROOM_INFO_URL, params={"room_id": str(room_id)})
        ensure_code_zero(data, "获取直播间信息")
        payload = data.get("data")
        if not isinstance(payload, dict):
            raise BiliAPIError(-1, "room payload missing", "B站返回的直播间信息格式不正确。")
        return payload

    def is_room_live(self, room_id: str | int) -> bool:
        info = self.get_room_info(room_id)
        try:
            return int(info.get("live_status", 0)) == 1
        except (TypeError, ValueError):
            return False

    def update_title(self, room_id: str | int, title: str, csrf: str) -> None:
        data = self.client.post_form(
            ROOM_UPDATE_URL,
            data={
                "room_id": str(room_id),
                "platform": "pc_link",
                "title": title,
                "csrf_token": csrf,
                "csrf": csrf,
            },
        )
        ensure_code_zero(data, "更新直播标题")

    def start_live(
        self,
        *,
        room_id: str | int,
        area_id: int,
        csrf: str,
        uid: str,
    ) -> StartLiveResult:
        ts = self.get_server_time()
        version, build = self.get_live_version(ts)
        params = start_live_params(
            room_id=room_id,
            area_id=area_id,
            csrf=csrf,
            ts=ts,
            version=version,
            build=build,
        )
        logger.info("请求 startLive（room=%s, area=%s, version=%s）", room_id, area_id, version)
        data = self.client.post_form(START_LIVE_URL, data=params)
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        message = str(data.get("message") or data.get("msg") or "")

        if code == 0:
            payload = data.get("data")
            if not isinstance(payload, dict):
                raise BiliAPIError(-1, "start payload missing", "B站开播成功但未返回推流信息。")
            credentials = self._parse_credentials(payload)
            if credentials is None:
                raise BiliAPIError(-1, "rtmp missing", "B站开播成功但未提供推流地址，请稍后重试。")
            logger.info("startLive 成功（推流信息已脱敏）")
            return StartLiveResult(code=0, message="", credentials=credentials)

        if code in (60024, 60043):
            payload = data.get("data")
            payload = payload if isinstance(payload, dict) else {}
            qr = payload.get("qr")
            qr_payload = str(qr) if isinstance(qr, str) and qr else ""
            if not qr_payload and code == 60043:
                qr_payload = FACE_FALLBACK_URL.format(uid=uid)
            risk_extra = payload.get("risk_extra")
            voucher = ""
            if isinstance(risk_extra, dict) and risk_extra.get("v_voucher"):
                voucher = str(risk_extra["v_voucher"])
            face_message = message or message_for_code(code)
            if not qr_payload:
                face_message = (
                    "B站要求实名/人脸核验，但未返回二维码。请到 B 站 App 内完成核验后重试。"
                )
            return StartLiveResult(
                code=code,
                message=face_message,
                face=FaceChallenge(
                    code=code,
                    payload=qr_payload,
                    message=face_message,
                    poll_supported=code == 60024 and bool(qr_payload),
                ),
                risk_voucher=voucher,
            )

        raise BiliAPIError(code, message, message_for_code(code, message))

    def _parse_credentials(self, payload: dict[str, object]) -> StreamCredentials | None:
        rtmp = payload.get("rtmp")
        addr = ""
        code = ""
        if isinstance(rtmp, dict):
            addr = str(rtmp.get("addr") or "")
            code = str(rtmp.get("code") or "")

        if (not addr or not code) and isinstance(payload.get("protocols"), list):
            for protocol in payload["protocols"]:
                if not isinstance(protocol, dict):
                    continue
                if str(protocol.get("protocol") or "").lower() != "rtmp":
                    continue
                if protocol.get("addr") and protocol.get("code"):
                    addr = str(protocol["addr"])
                    code = str(protocol["code"])
                    break

        if not addr or not code:
            return None
        return StreamCredentials(addr=addr, code=code, live_key=str(payload.get("live_key") or ""))

    def stop_live(self, room_id: str | int, csrf: str) -> None:
        data = self.client.post_form(
            STOP_LIVE_URL,
            data={
                "room_id": str(room_id),
                "platform": "pc_link",
                "csrf_token": csrf,
                "csrf": csrf,
            },
        )
        ensure_code_zero(data, "关闭直播")

    def check_face_identified(self, room_id: str | int, csrf: str) -> bool:
        data = self.client.post_form(
            FACE_CHECK_URL,
            data={
                "room_id": str(room_id),
                "face_auth_code": "60024",
                "csrf_token": csrf,
                "csrf": csrf,
                "visit_id": "",
            },
        )
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            return False
        payload = data.get("data")
        if not isinstance(payload, dict):
            return False
        return bool(payload.get("is_identified"))


def timestamp_now() -> int:
    return int(time.time())
