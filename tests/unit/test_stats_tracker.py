from __future__ import annotations

from bili_obs.danmaku.models import DanmakuKind, DanmakuMessage
from bili_obs.stats.tracker import LiveSessionTracker


def test_tracker_counts_messages_gifts_and_health() -> None:
    tracker = LiveSessionTracker(started_at=100.0, title="标题", area_name="分区")
    tracker.on_message(DanmakuMessage(DanmakuKind.DANMU, "A", "哈哈哈哈", uid=1))
    tracker.on_message(DanmakuMessage(DanmakuKind.DANMU, "B", "草", uid=2))
    tracker.on_message(
        DanmakuMessage(DanmakuKind.GIFT, "C", gift_name="礼物", gift_count=2, price=10, uid=3)
    )
    tracker.on_message(DanmakuMessage(DanmakuKind.SUPER_CHAT, "D", "SC", price=30, uid=4))
    tracker.on_viewer_count(42)
    tracker.on_health(5000, 60, 2, 0.5)
    snapshot = tracker.snapshot(ended_at=200.0)
    assert snapshot.danmaku_count == 2
    assert snapshot.active_uid_count == 4
    assert snapshot.peak_online == 42
    assert snapshot.gift_count == 2
    assert snapshot.gift_value == 20
    assert snapshot.sc_value == 30
    assert snapshot.obs_avg_bitrate == 5000
    assert snapshot.obs_avg_fps == 60
    assert snapshot.top_phrases["哈哈哈哈"] == 1


def test_tracker_detects_question_burst() -> None:
    tracker = LiveSessionTracker()
    tracker.on_message(DanmakuMessage(DanmakuKind.DANMU, "A", "????????", uid=1))
    assert tracker.question_burst(threshold=8, window=5) is True
