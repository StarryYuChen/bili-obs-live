from __future__ import annotations


class BiliError(Exception):
    """Base class for errors that are safe to show to the user."""


class BiliNetworkError(BiliError):
    pass


class BiliAPIError(BiliError):
    def __init__(self, code: int, message: str, user_message: str | None = None) -> None:
        self.code = code
        self.raw_message = message
        super().__init__(user_message or message or f"B站返回错误（错误码 {code}）")


class BiliAuthError(BiliError):
    pass


class ObsError(Exception):
    """Base class for OBS errors that are safe to show to the user."""


class ObsUnavailableError(ObsError):
    pass


class ObsAuthError(ObsError):
    pass


class ObsAlreadyStreamingError(ObsError):
    pass


class ObsRequestError(ObsError):
    pass
