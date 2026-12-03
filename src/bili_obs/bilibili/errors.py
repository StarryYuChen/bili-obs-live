from __future__ import annotations

from ..errors import BiliAPIError

CODE_MESSAGES: dict[int, str] = {
    -101: "登录已过期，请重新扫码登录。",
    -400: "请求参数错误，请重新选择分区或标题。",
    -403: "B站拒绝了请求，请确认账号状态后重试。",
    -412: "请求过于频繁，请稍后再试。",
    60009: "分区不存在或已下线，请点击“同步分区”后重新选择。",
    60013: "该分区受实名认证限制，暂时无法开播。",
    60024: "B站要求完成人脸核验，请用哔哩哔哩 App 扫码验证。",
    60034: "B站当前仅允许直播姬开播（错误码 60034），请稍后重试或使用官方直播姬。",
    60037: "B站网页端在线开播已下线（错误码 60037），请稍后重试或使用官方直播姬。",
    65530: "登录凭证已失效，请重新扫码登录。",
    1002002: "直播间号错误，请重新登录。",
}


def message_for_code(code: int, fallback: str = "") -> str:
    if code in CODE_MESSAGES:
        return CODE_MESSAGES[code]
    if fallback:
        return f"B站返回错误（错误码 {code}）：{fallback}"
    return f"B站返回错误（错误码 {code}），请稍后重试。"


def ensure_code_zero(data: dict[str, object], action: str) -> None:
    try:
        code = int(data.get("code", -1))
    except (TypeError, ValueError):
        code = -1
    if code != 0:
        fallback = str(data.get("message") or data.get("msg") or "")
        raise BiliAPIError(code, fallback, message_for_code(code, fallback))
