from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import QObject, Signal

from ..stats.store import CareerSummary, SessionRecord, StatsStore
from .definitions import ACHIEVEMENT_BY_KEY, ACHIEVEMENTS


class AchievementEngine(QObject):
    unlocked = Signal(object, int)
    progress_changed = Signal()

    def __init__(self, store: StatsStore, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self._records = store.achievement_records()

    @property
    def records(self) -> dict[str, tuple[float, int, float]]:
        return dict(self._records)

    def reload(self) -> None:
        self._records = self.store.achievement_records()
        self.progress_changed.emit()

    def is_unlocked(self, key: str) -> bool:
        return key in self._records

    def unlock_count(self, key: str) -> int:
        record = self._records.get(key)
        return int(record[1]) if record else 0

    def unlock(self, key: str) -> bool:
        definition = ACHIEVEMENT_BY_KEY.get(key)
        if definition is None:
            return False
        existing = self._records.get(key)
        if existing and not definition.repeatable:
            return False
        first, count, _last = self.store.unlock_achievement(key)
        self._records[key] = (first, count, _last)
        self.unlocked.emit(definition, count)
        self.progress_changed.emit()
        return True

    def on_session_started(self, started_at: float, last_started_at: float | None) -> None:
        prior = self.store.list_sessions(limit=1)
        if not prior:
            self.unlock("first_live")
        hour = datetime.fromtimestamp(started_at).hour
        if 3 <= hour < 5:
            self.unlock("night_3_5")
        if last_started_at and started_at - last_started_at > 14 * 86400:
            self.unlock("comeback_14d")

    def on_health(self, duration_seconds: int, dropped_frames: int, drop_rate: float) -> None:
        if duration_seconds >= 2 * 3600 and dropped_frames == 0:
            self.unlock("smooth_2h")

    def on_question_burst(self) -> None:
        self.unlock("question_burst")

    def on_mic_muted(self) -> None:
        self.unlock("mute_5min")

    def on_lock_toggles(self, count: int) -> None:
        if count > 5:
            self.unlock("lock_toggle_5")

    def on_self_danmaku(self, count: int) -> None:
        if count >= 20:
            self.unlock("self_20")

    def on_session_finished(
        self,
        record: SessionRecord,
        summary: CareerSummary,
        *,
        self_danmaku_count: int,
        haha_count: int,
        silent_30min: bool,
    ) -> None:
        duration = record.duration_seconds
        if duration >= 4 * 3600:
            self.unlock("single_4h")
        if duration >= 8 * 3600:
            self.unlock("single_8h")
        if duration < 180:
            self.unlock("short_3min")
        if record.peak_online >= 10:
            self.unlock("peak_10")
        if record.peak_online >= 50:
            self.unlock("peak_50")
        if record.peak_online >= 100:
            self.unlock("peak_100")
        if summary.duration_seconds >= 10 * 3600:
            self.unlock("total_10h")
            self.unlock("memory_miser")
        if summary.duration_seconds >= 50 * 3600:
            self.unlock("total_50h")
        if summary.duration_seconds >= 100 * 3600:
            self.unlock("total_100h")
        if self_danmaku_count >= 20:
            self.unlock("self_20")
        if haha_count > 50:
            self.unlock("haha_50")
        if silent_30min:
            self.unlock("silent_30min")

    def wall_rows(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for definition in ACHIEVEMENTS:
            record = self._records.get(definition.key)
            rows.append(
                {
                    "definition": definition,
                    "unlocked": record is not None,
                    "unlocked_at": record[0] if record else 0.0,
                    "count": record[1] if record else 0,
                }
            )
        return rows

    @property
    def completed(self) -> int:
        return sum(1 for key in self._records if key in ACHIEVEMENT_BY_KEY)

    @property
    def total(self) -> int:
        return len(ACHIEVEMENTS)
