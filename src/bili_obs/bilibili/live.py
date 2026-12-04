from __future__ import annotations

import logging
import time

from ..danmaku.models import OnlineRankEntry, OnlineRankSnapshot
from ..danmaku.wbi import WbiSigner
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
SEND_DANMAKU_URL = "https://api.live.bilibili.com/msg/send"
ONLINE_GOLD_RANK_URL = (
    "https://api.live.bilibili.com/xlive/general-interface/v1/rank/getOnlineGoldRank"
)

DANMAKU_SEND_MESSAGES = {
    -101: "未登录或登录已过期，请重新扫码登录。",
    -111: "CSRF 校验失败，请重新登录后再试。",
    10030: "发送过快，请稍后再试。",
    10031: "发送频率过高，请稍后再试。",
    10032: "账号当前被禁言，无法发送弹幕。",
    1003212: "弹幕字数超限，请缩短后重试。",
    10039: "弹幕包含屏蔽词，请修改后再试。",
}


class LiveService:
    def __init__(self, client: BiliClient) -> None:
        self.client = client
        self._wbi = WbiSigner(client)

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

    def send_danmaku(self, room_id: str | int, message: str, csrf: str) -> None:
        message = message.strip()
        if not message:
            raise BiliAPIError(-1, "empty danmaku", "弹幕内容不能为空。")
        if len(message) > 20:
            raise BiliAPIError(-1, "too long", "弹幕最多 20 个字符。")
        params = self._wbi.sign({"web_location": "444.8"})
        data = self.client.post_form(
            SEND_DANMAKU_URL,
            params=params,
            data={
                "color": 16777215,
                "fontsize": 25,
                "mode": 1,
                "bubble": 0,
                "msg": message,
                "csrf": csrf,
                "csrf_token": csrf,
                "roomid": int(room_id),
                "rnd": int(time.time()),
            },
        )
        try:
            code = int(data.get("code", -1))
        except (TypeError, ValueError):
            code = -1
        if code != 0:
            raw = str(data.get("message") or data.get("msg") or "")
            raise BiliAPIError(code, raw, _danmaku_error_message(code, raw))
        logger.info("发送弹幕成功（内容不记录）")

    def get_online_gold_rank(
        self,
        room_id: str | int,
        ruid: str | int,
        *,
        page: int = 1,
        page_size: int = 50,
    ) -> OnlineRankSnapshot:
        try:
            snapshot = self._fetch_online_gold_rank(room_id, ruid, page=page, page_size=page_size)
        except BiliAPIError:
            snapshot = None
        if snapshot is not None and (snapshot.entries or snapshot.online_num > 0):
            return snapshot

        # The rank endpoint needs the streamer's UID, not necessarily the
        # logged-in viewer UID. Resolve it from the room when the first request
        # was rejected or returned an empty board.
        try:
            info = self.get_room_info(room_id)
            anchor_uid = _safe_int(info.get("uid"))
        except BiliAPIError:
            anchor_uid = 0
        if anchor_uid and str(anchor_uid) != str(ruid):
            try:
                retried = self._fetch_online_gold_rank(
                    room_id, anchor_uid, page=page, page_size=page_size
                )
                if retried.entries or retried.online_num > 0:
                    return retried
            except BiliAPIError:
                pass
        return snapshot or OnlineRankSnapshot(online_num=0, entries=())

    def _fetch_online_gold_rank(
        self,
        room_id: str | int,
        ruid: str | int,
        *,
        page: int,
        page_size: int,
    ) -> OnlineRankSnapshot:
        data = self.client.get_json(
            ONLINE_GOLD_RANK_URL,
            params={
                "roomId": str(room_id),
                "ruid": str(ruid),
                "page": str(max(1, page)),
                "pageSize": str(max(1, min(50, page_size))),
            },
        )
        ensure_code_zero(data, "获取高能榜")
        payload = data.get("data")
        if not isinstance(payload, dict):
            raise BiliAPIError(-1, "rank payload missing", "B站返回的高能榜数据格式不正确。")
        online_num = _safe_int(payload.get("onlineNum"))
        items = payload.get("OnlineRankItem")
        if not isinstance(items, list):
            items = []
        entries: list[OnlineRankEntry] = []
        for item in items[:50]:
            if not isinstance(item, dict):
                continue
            uname = str(item.get("name") or "").strip()
            if not uname:
                continue
            entries.append(
                OnlineRankEntry(
                    rank=max(1, _safe_int(item.get("userRank"), len(entries) + 1)),
                    uid=_safe_int(item.get("uid")),
                    uname=uname[:80],
                    score=max(0, _safe_int(item.get("score"))),
                    guard_level=max(0, _safe_int(item.get("guard_level"))),
                )
            )
        entries.sort(key=lambda entry: entry.rank)
        return OnlineRankSnapshot(online_num=max(0, online_num), entries=tuple(entries))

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


def _safe_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _danmaku_error_message(code: int, raw: str) -> str:
    if code in DANMAKU_SEND_MESSAGES:
        return DANMAKU_SEND_MESSAGES[code]
    if "禁言" in raw:
        return "账号当前被禁言，无法发送弹幕。"
    if "屏蔽" in raw or "敏感" in raw:
        return "弹幕包含屏蔽词，请修改后再试。"
    if "过快" in raw or "频繁" in raw:
        return "发送过快，请稍后再试。"
    if "长" in raw:
        return "弹幕字数超限，请缩短后重试。"
    return f"发送弹幕失败（错误码 {code}）：{raw or '请稍后重试。'}"


def timestamp_now() -> int:
    return int(time.time())
