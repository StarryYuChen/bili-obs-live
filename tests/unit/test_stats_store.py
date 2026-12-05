from __future__ import annotations

import time

from bili_obs.stats import CareerBaseline, SessionSnapshot, StatsStore
from bili_obs.stats.reports import write_session_reports
from bili_obs.stats.store import gold_coin_to_rmb


def snapshot(started: float, *, peak: int = 100, danmaku: int = 50) -> SessionSnapshot:
    return SessionSnapshot(
        started_at=started,
        ended_at=started + 3600,
        title="测试场",
        area_name="虚拟 / 虚拟主播",
        peak_online=peak,
        danmaku_count=danmaku,
        active_uid_count=8,
        top_phrases={"哈哈": 3, "主播好": 2},
        gift_count=4,
        gift_value=30.0,
        sc_count=1,
        sc_value=30.0,
        obs_avg_bitrate=5000,
        obs_avg_fps=59.8,
        obs_dropped_frames=2,
        obs_peak_drop_rate=0.2,
    )


def test_session_roundtrip_and_career_views(tmp_path) -> None:
    store = StatsStore(tmp_path / "stats.db")
    started = time.time() - 7200
    session_id = store.begin_session("测试场", "虚拟 / 虚拟主播", started)
    store.checkpoint(session_id, snapshot(started))
    record = store.finish_session(session_id, snapshot(started))
    assert record.id == session_id
    assert record.duration_seconds >= 3600
    assert record.peak_online == 100
    assert record.is_record is True
    assert "最高高能人数" in record.record_fields
    assert record.top_phrases["哈哈"] == 3
    assert record.gift_rmb == 0.03
    assert record.total_rmb == 30.03
    assert gold_coin_to_rmb(100) == 0.1
    program = store.career(include_baseline=False)
    assert program.session_count == 1
    assert program.max_online == 100
    baseline = CareerBaseline(
        first_live_date="2020-01-01",
        total_sessions=10,
        total_duration_seconds=36000,
        max_online=500,
        total_danmaku=1000,
        total_gift_value=1000.0,
    )
    store.save_baseline(baseline)
    career = store.career(include_baseline=True)
    assert career.session_count == 11
    assert career.duration_seconds == 39600
    assert career.max_online == 500
    assert career.gift_value == 1030.03
    assert career.gift_coin == 30.0
    assert career.sc_rmb == 30.0
    assert career.days_since_first >= 1
    assert career.top_areas[0][0] == "虚拟 / 虚拟主播"
    markdown, html = write_session_reports(record, tmp_path / "reports")
    assert markdown.is_file() and html.is_file()
    assert "刷新个人纪录" in html.read_text(encoding="utf-8")
    assert "SESSDATA" not in markdown.read_text(encoding="utf-8")
    store.set_test(session_id, True)
    assert store.career(include_baseline=False).session_count == 0
    assert store.career(include_baseline=True).session_count == 10


def test_unfinished_session_recovery(tmp_path) -> None:
    store = StatsStore(tmp_path / "stats.db")
    started = time.time() - 120
    session_id = store.begin_session("中断场", "测试", started)
    store.checkpoint(session_id, snapshot(started, peak=3, danmaku=1))
    recovered = store.recover_unfinished()
    assert recovered == [session_id]
    record = store.get_session(session_id)
    assert record is not None
    assert record.status == "interrupted"
    assert record.duration_seconds >= 0


def test_achievement_unlock_counts(tmp_path) -> None:
    store = StatsStore(tmp_path / "stats.db")
    first, count, _ = store.unlock_achievement("first_live")
    assert count == 1
    first2, count2, _ = store.unlock_achievement("first_live")
    assert first2 == first
    assert count2 == 2
    records = store.achievement_records()
    assert records["first_live"][1] == 2
