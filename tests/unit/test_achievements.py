from __future__ import annotations

import time

from bili_obs.achievements.definitions import ACHIEVEMENTS, CATEGORIES
from bili_obs.achievements.engine import AchievementEngine
from bili_obs.stats import CareerSummary, SessionRecord, StatsStore


def test_catalog_has_required_categories_and_hidden_achievements() -> None:
    assert len(ACHIEVEMENTS) >= 16
    assert set(CATEGORIES) == {
        "生涯里程碑",
        "OBS 黑历史与硬核质量",
        "直播间互动与下饭",
        "作息与彩蛋",
    }
    assert any(item.hidden for item in ACHIEVEMENTS)
    assert any(item.tier == "gold" for item in ACHIEVEMENTS)


def test_engine_unlocks_once_and_counts_repeatable(tmp_path) -> None:
    store = StatsStore(tmp_path / "stats.db")
    engine = AchievementEngine(store)
    events: list[tuple[str, int]] = []
    engine.unlocked.connect(lambda item, count: events.append((item.key, count)))
    assert engine.unlock("first_live") is True
    assert engine.unlock("first_live") is False
    assert engine.unlock("question_burst") is True
    assert engine.unlock("question_burst") is True
    assert events == [("first_live", 1), ("question_burst", 1), ("question_burst", 2)]
    assert engine.completed == 2


def test_session_start_and_finish_achievements(tmp_path) -> None:
    store = StatsStore(tmp_path / "stats.db")
    engine = AchievementEngine(store)
    start = time.mktime((2026, 1, 2, 3, 30, 0, 0, 0, -1))
    engine.on_session_started(start, start - 20 * 86400)
    record = SessionRecord(
        id=1,
        started_at=start,
        ended_at=start + 4 * 3600,
        status="settled",
        duration_seconds=4 * 3600,
        title="",
        area_name="",
        peak_online=120,
        danmaku_count=100,
        active_uid_count=1,
        top_phrases={},
        gift_count=0,
        gift_value=0,
        sc_count=0,
        sc_value=0,
        obs_avg_bitrate=0,
        obs_avg_fps=0,
        obs_dropped_frames=0,
        obs_peak_drop_rate=0,
        is_test=False,
        is_record=False,
        record_fields=(),
    )
    summary = CareerSummary(
        scope="career",
        session_count=1,
        duration_seconds=10 * 3600,
        max_online=120,
        danmaku_count=100,
        gift_value=0,
        first_live_date="2025-01-01",
        days_since_first=365,
        avg_bitrate=0,
        avg_fps=0,
        dropped_frames=0,
        top_areas=(),
    )
    engine.on_session_finished(
        record,
        summary,
        self_danmaku_count=20,
        haha_count=51,
        silent_30min=True,
    )
    assert engine.is_unlocked("night_3_5")
    assert engine.is_unlocked("comeback_14d")
    assert engine.is_unlocked("single_4h")
    assert engine.is_unlocked("peak_100")
    assert engine.is_unlocked("total_10h")
    assert engine.is_unlocked("memory_miser")
    assert engine.is_unlocked("self_20")
    assert engine.is_unlocked("haha_50")
    assert engine.is_unlocked("silent_30min")
