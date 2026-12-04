from __future__ import annotations

from bili_obs.models import ObsStats, ObsStreamStatus
from bili_obs.obs.health import compute_health


def test_bitrate_uses_output_bytes_delta() -> None:
    status = ObsStreamStatus(
        active=True,
        output_bytes=2_000_000,
        output_duration_ms=120_000,
        output_skipped_frames=10,
        output_total_frames=7200,
    )
    stats = ObsStats(active_fps=60.0)
    health = compute_health(
        status,
        stats,
        previous_bytes=1_750_000,
        previous_time=100.0,
        now=102.0,
    )
    assert health.bitrate_kbps == 1000.0
    assert health.fps == 60.0
    assert health.dropped_frames == 10
    assert abs(health.drop_rate - (10 / 7200 * 100)) < 0.001
    assert health.duration_seconds == 120


def test_bitrate_falls_back_to_average_without_previous_sample() -> None:
    status = ObsStreamStatus(active=True, output_bytes=1_000_000, output_duration_ms=80_000)
    health = compute_health(status, ObsStats())
    assert health.bitrate_kbps == 100.0
    assert health.fps == 0.0
    assert health.duration_seconds == 80


def test_health_handles_reset_counters() -> None:
    status = ObsStreamStatus(active=True, output_bytes=100, output_duration_ms=10_000)
    health = compute_health(
        status,
        ObsStats(output_skipped_frames=2, output_total_frames=100),
        previous_bytes=1000,
        previous_time=10.0,
        now=12.0,
    )
    assert health.bitrate_kbps == 0.08
    assert health.dropped_frames == 2
    assert health.drop_rate == 2.0
