from __future__ import annotations

from ..errors import (
    ObsAlreadyStreamingError,
    ObsAuthError,
    ObsRequestError,
    ObsUnavailableError,
)

try:
    from obsws_python.error import OBSSDKError, OBSSDKRequestError, OBSSDKTimeoutError
except Exception:  # pragma: no cover - only used when dependency is missing
    OBSSDKError = OBSSDKRequestError = OBSSDKTimeoutError = Exception  # type: ignore[assignment,misc]


def describe_obs_exception(exc: BaseException) -> str:
    text = str(exc).lower()
    if "authentication" in text or "password" in text:
        return "OBS WebSocket 密码错误，请在设置中重新填写。"
    if isinstance(exc, (ConnectionRefusedError, OSError)):
        return (
            "无法连接 OBS WebSocket。请确认 OBS 已启动，并在"
            "“工具 → WebSocket 服务器设置”中启用，端口 4455。"
        )
    if isinstance(exc, OBSSDKTimeoutError) or "timed out" in text or "timeout" in text:
        return "连接 OBS 超时，请检查 OBS WebSocket 是否正常响应。"
    if isinstance(exc, OBSSDKRequestError):
        comment = getattr(exc, "comment", "") or ""
        code = getattr(exc, "code", "")
        return f"OBS 拒绝了请求（{code}）：{comment or '请检查 OBS 设置。'}"
    if isinstance(exc, OBSSDKError):
        return "无法连接 OBS WebSocket，请检查地址、端口和密码。"
    return "OBS 操作失败，请确认 OBS 正在运行且 WebSocket 已开启。"


def raise_obs_error(exc: BaseException) -> None:
    message = describe_obs_exception(exc)
    text = str(exc).lower()
    if "authentication" in text or "password" in text:
        raise ObsAuthError(message) from exc
    if isinstance(exc, (ConnectionRefusedError, OSError)):
        raise ObsUnavailableError(message) from exc
    if isinstance(exc, OBSSDKTimeoutError):
        raise ObsRequestError(message) from exc
    if isinstance(exc, OBSSDKRequestError):
        raise ObsRequestError(message) from exc
    if isinstance(exc, OBSSDKError):
        raise ObsUnavailableError(message) from exc
    raise ObsRequestError(message) from exc


def already_streaming_error() -> ObsAlreadyStreamingError:
    return ObsAlreadyStreamingError(
        "OBS 正在推流，已取消自动接管。请先手动停止 OBS 推流，再重试开播。"
    )
