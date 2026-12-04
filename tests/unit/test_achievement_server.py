from __future__ import annotations

import queue

from bili_obs.achievements.definitions import ACHIEVEMENT_BY_KEY
from bili_obs.achievements.server import AchievementOverlayServer


def test_achievement_overlay_publish_pushes_sse_payload() -> None:
    server = AchievementOverlayServer(8765)
    client: queue.Queue[dict[str, object]] = queue.Queue()
    server._clients.add(client)
    server.publish(ACHIEVEMENT_BY_KEY["first_live"], 2)
    payload = client.get_nowait()
    assert payload["key"] == "first_live"
    assert payload["count"] == 2
    assert payload["name"] == "麦克风测试"
