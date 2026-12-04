from __future__ import annotations

import logging
from typing import Any

import httpx

from ..errors import BiliAPIError, BiliNetworkError

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Referer": "https://live.bilibili.com/",
    "Origin": "https://live.bilibili.com",
}


class BiliClient:
    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 15.0,
    ) -> None:
        self.http = httpx.Client(
            headers=DEFAULT_HEADERS,
            timeout=httpx.Timeout(timeout, connect=10.0),
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self.http.close()

    def set_cookies(self, cookies: dict[str, str]) -> None:
        self.http.cookies.clear()
        for name, value in cookies.items():
            if name and value:
                self.http.cookies.set(name, value, domain=".bilibili.com", path="/")

    def set_cookie(self, name: str, value: str) -> None:
        if name and value:
            self.http.cookies.set(name, value, domain=".bilibili.com", path="/")

    def cookies_dict(self) -> dict[str, str]:
        return {cookie.name: cookie.value for cookie in self.http.cookies.jar}

    def clear_cookies(self) -> None:
        self.http.cookies.clear()

    def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        path = httpx.URL(url).path
        try:
            response = self.http.request(method, url, **kwargs)
        except httpx.HTTPError as exc:
            logger.warning("%s %s 网络请求失败：%s", method, path, type(exc).__name__)
            raise BiliNetworkError("网络请求失败，请检查网络连接或代理设置。") from exc

        if response.status_code >= 400:
            logger.warning("%s %s HTTP %s", method, path, response.status_code)
            raise BiliNetworkError(f"B站服务器返回 HTTP {response.status_code}，请稍后重试。")

        try:
            data = response.json()
        except ValueError as exc:
            logger.warning("%s %s 返回内容无法解析", method, path)
            raise BiliAPIError(-1, "B站返回了无法解析的数据。") from exc

        if not isinstance(data, dict):
            raise BiliAPIError(-1, "B站返回的数据格式不正确。")

        logger.debug("%s %s -> code=%s", method, path, data.get("code", "?"))
        return data

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request("GET", url, params=params)

    def post_form(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return self._request("POST", url, data=data, params=params)
