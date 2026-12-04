from __future__ import annotations

from ..models import ObsHealth, ObsStats, ObsStreamStatus


def compute_health(
    status: ObsStreamStatus,
    stats: ObsStats,
    *,
    previous_bytes: int = 0,
    previous_time: float = 0.0,
    now: float = 0.0,
) -> ObsHealth:
    """Compute stream health from one status/stats sample.

    Bitrate uses the delta between two outputBytes samples when possible;
    otherwise it falls back to the average since the stream started.
    """
    duration = max(0, status.output_duration_ms) / 1000.0
    elapsed = now - previous_time if previous_time > 0 and now > previous_time else 0.0
    if previous_bytes > 0 and status.output_bytes >= previous_bytes and elapsed > 0:
        bitrate = (status.output_bytes - previous_bytes) * 8.0 / elapsed / 1000.0
    elif duration > 0:
        bitrate = status.output_bytes * 8.0 / duration / 1000.0
    else:
        bitrate = 0.0

    fps = max(0.0, stats.active_fps)
    if fps <= 0 and duration > 0:
        fps = max(0, status.output_total_frames) / duration

    dropped = max(0, status.output_skipped_frames or stats.output_skipped_frames)
    total = max(0, status.output_total_frames or stats.output_total_frames)
    drop_rate = (dropped / total * 100.0) if total > 0 else 0.0
    return ObsHealth(
        bitrate_kbps=max(0.0, bitrate),
        fps=fps,
        dropped_frames=dropped,
        drop_rate=min(100.0, drop_rate),
        duration_seconds=int(duration),
    )
