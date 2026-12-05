from __future__ import annotations

import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

GOLD_COIN_PER_RMB = 1000.0


def gold_coin_to_rmb(coin: float) -> float:
    return max(0.0, float(coin)) / GOLD_COIN_PER_RMB


@dataclass(slots=True)
class SessionSnapshot:
    started_at: float = 0.0
    ended_at: float = 0.0
    title: str = ""
    area_name: str = ""
    peak_online: int = 0
    danmaku_count: int = 0
    active_uid_count: int = 0
    top_phrases: dict[str, int] = field(default_factory=dict)
    gift_count: int = 0
    gift_value: float = 0.0
    sc_count: int = 0
    sc_value: float = 0.0
    obs_avg_bitrate: float = 0.0
    obs_avg_fps: float = 0.0
    obs_dropped_frames: int = 0
    obs_peak_drop_rate: float = 0.0

    @property
    def duration_seconds(self) -> int:
        if not self.started_at:
            return 0
        end = self.ended_at or self.started_at
        return max(0, int(end - self.started_at))


@dataclass(slots=True)
class SessionRecord:
    id: int
    started_at: float
    ended_at: float | None
    status: str
    duration_seconds: int
    title: str
    area_name: str
    peak_online: int
    danmaku_count: int
    active_uid_count: int
    top_phrases: dict[str, int]
    gift_count: int
    gift_value: float
    sc_count: int
    sc_value: float
    obs_avg_bitrate: float
    obs_avg_fps: float
    obs_dropped_frames: int
    obs_peak_drop_rate: float
    is_test: bool
    is_record: bool
    record_fields: tuple[str, ...]

    @property
    def when(self) -> str:
        return datetime.fromtimestamp(self.started_at).strftime("%Y-%m-%d %H:%M")

    @property
    def gift_rmb(self) -> float:
        return gold_coin_to_rmb(self.gift_value)

    @property
    def total_rmb(self) -> float:
        return self.gift_rmb + max(0.0, self.sc_value)


@dataclass(slots=True)
class CareerBaseline:
    first_live_date: str = ""
    total_sessions: int = 0
    total_duration_seconds: int = 0
    max_online: int = 0
    total_danmaku: int = 0
    total_gift_value: float = 0.0


@dataclass(slots=True)
class CareerSummary:
    scope: str
    session_count: int
    duration_seconds: int
    max_online: int
    danmaku_count: int
    gift_value: float
    first_live_date: str
    days_since_first: int
    avg_bitrate: float
    avg_fps: float
    dropped_frames: int
    top_areas: tuple[tuple[str, int], ...]
    gift_coin: float = 0.0
    sc_rmb: float = 0.0


class StatsStore:
    """Small SQLite store for the two career views.

    Connections are opened per operation; write volume is a handful of rows
    per minute, which keeps the application free of a long-lived DB thread.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=NORMAL")
        return connection

    def _init(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at REAL NOT NULL,
                    ended_at REAL,
                    status TEXT NOT NULL DEFAULT 'live',
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL DEFAULT '',
                    area_name TEXT NOT NULL DEFAULT '',
                    peak_online INTEGER NOT NULL DEFAULT 0,
                    danmaku_count INTEGER NOT NULL DEFAULT 0,
                    active_uid_count INTEGER NOT NULL DEFAULT 0,
                    top_phrases TEXT NOT NULL DEFAULT '{}',
                    gift_count INTEGER NOT NULL DEFAULT 0,
                    gift_value REAL NOT NULL DEFAULT 0,
                    sc_count INTEGER NOT NULL DEFAULT 0,
                    sc_value REAL NOT NULL DEFAULT 0,
                    obs_avg_bitrate REAL NOT NULL DEFAULT 0,
                    obs_avg_fps REAL NOT NULL DEFAULT 0,
                    obs_dropped_frames INTEGER NOT NULL DEFAULT 0,
                    obs_peak_drop_rate REAL NOT NULL DEFAULT 0,
                    is_test INTEGER NOT NULL DEFAULT 0,
                    is_record INTEGER NOT NULL DEFAULT 0,
                    record_fields TEXT NOT NULL DEFAULT '[]',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS career_baseline (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    first_live_date TEXT NOT NULL DEFAULT '',
                    total_sessions INTEGER NOT NULL DEFAULT 0,
                    total_duration_seconds INTEGER NOT NULL DEFAULT 0,
                    max_online INTEGER NOT NULL DEFAULT 0,
                    total_danmaku INTEGER NOT NULL DEFAULT 0,
                    total_gift_value REAL NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS achievements (
                    key TEXT PRIMARY KEY,
                    unlocked_at REAL NOT NULL,
                    unlock_count INTEGER NOT NULL DEFAULT 1,
                    last_unlocked_at REAL NOT NULL
                );
                INSERT OR IGNORE INTO career_baseline (id, updated_at) VALUES (1, 0);
                """
            )

    def begin_session(self, title: str, area_name: str, started_at: float | None = None) -> int:
        now = time.time()
        started = started_at or now
        with self._lock, self._connect() as db:
            cursor = db.execute(
                "INSERT INTO sessions (started_at, status, title, area_name, created_at, updated_at)"
                " VALUES (?, 'live', ?, ?, ?, ?)",
                (started, title, area_name, now, now),
            )
            return int(cursor.lastrowid)

    def checkpoint(self, session_id: int, snapshot: SessionSnapshot) -> None:
        self._write_snapshot(session_id, snapshot, status="live", ended=False)

    def finish_session(
        self,
        session_id: int,
        snapshot: SessionSnapshot,
        *,
        is_test: bool = False,
    ) -> SessionRecord:
        with self._lock:
            snapshot.ended_at = snapshot.ended_at or time.time()
            record_fields = self._record_fields(session_id, snapshot)
            self._write_snapshot(
                session_id,
                snapshot,
                status="settled",
                ended=True,
                is_test=is_test,
                is_record=bool(record_fields),
                record_fields=record_fields,
            )
            record = self.get_session(session_id)
            if record is None:
                raise RuntimeError("session was not stored")
            return record

    def _write_snapshot(
        self,
        session_id: int,
        snapshot: SessionSnapshot,
        *,
        status: str,
        ended: bool,
        is_test: bool | None = None,
        is_record: bool = False,
        record_fields: tuple[str, ...] = (),
    ) -> None:
        values = (
            snapshot.ended_at if ended else None,
            status,
            snapshot.duration_seconds,
            snapshot.title,
            snapshot.area_name,
            max(0, snapshot.peak_online),
            max(0, snapshot.danmaku_count),
            max(0, snapshot.active_uid_count),
            json.dumps(
                dict(
                    sorted(snapshot.top_phrases.items(), key=lambda item: (-item[1], item[0]))[:10]
                ),
                ensure_ascii=False,
            ),
            max(0, snapshot.gift_count),
            max(0.0, snapshot.gift_value),
            max(0, snapshot.sc_count),
            max(0.0, snapshot.sc_value),
            max(0.0, snapshot.obs_avg_bitrate),
            max(0.0, snapshot.obs_avg_fps),
            max(0, snapshot.obs_dropped_frames),
            max(0.0, snapshot.obs_peak_drop_rate),
            1 if is_test else 0,
            1 if is_record else 0,
            json.dumps(list(record_fields), ensure_ascii=False),
            time.time(),
            session_id,
        )
        with self._lock, self._connect() as db:
            db.execute(
                """
                UPDATE sessions SET ended_at=?, status=?, duration_seconds=?, title=?,
                    area_name=?, peak_online=?, danmaku_count=?, active_uid_count=?,
                    top_phrases=?, gift_count=?, gift_value=?, sc_count=?, sc_value=?,
                    obs_avg_bitrate=?, obs_avg_fps=?, obs_dropped_frames=?, obs_peak_drop_rate=?,
                    is_test=COALESCE(?, is_test), is_record=?, record_fields=?, updated_at=?
                WHERE id=?
                """,
                values,
            )
            if is_test is not None:
                db.execute(
                    "UPDATE sessions SET is_test=? WHERE id=?", (1 if is_test else 0, session_id)
                )

    def _record_fields(self, session_id: int, snapshot: SessionSnapshot) -> tuple[str, ...]:
        history = self.list_sessions(limit=10_000, include_tests=False)
        baseline = self.baseline()
        prior = [row for row in history if row.id != session_id and not row.is_test]
        fields: list[str] = []
        if snapshot.peak_online > max(
            [row.peak_online for row in prior] + [baseline.max_online, 0]
        ):
            fields.append("最高高能人数")
        if snapshot.duration_seconds > max([row.duration_seconds for row in prior] + [0]):
            fields.append("单场时长")
        if snapshot.danmaku_count > max([row.danmaku_count for row in prior] + [0]):
            fields.append("单场弹幕数")
        gift_rmb = snapshot.gift_value / GOLD_COIN_PER_RMB
        if gift_rmb + snapshot.sc_value > max(
            [row.gift_value / GOLD_COIN_PER_RMB + row.sc_value for row in prior]
            + [baseline.total_gift_value, 0]
        ):
            fields.append("单场礼物/SC收入")
        return tuple(fields)

    def recover_unfinished(self) -> list[int]:
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT * FROM sessions WHERE status='live'").fetchall()
            recovered: list[int] = []
            for row in rows:
                started = float(row["started_at"])
                updated = float(row["updated_at"] or started)
                duration = max(0, int(updated - started))
                db.execute(
                    "UPDATE sessions SET status='interrupted', ended_at=?, duration_seconds=?,"
                    " updated_at=? WHERE id=?",
                    (updated, duration, time.time(), row["id"]),
                )
                recovered.append(int(row["id"]))
            return recovered

    def get_session(self, session_id: int) -> SessionRecord | None:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        return self._row(row) if row is not None else None

    def list_sessions(self, limit: int = 500, *, include_tests: bool = True) -> list[SessionRecord]:
        where = "" if include_tests else " WHERE is_test=0"
        with self._lock, self._connect() as db:
            rows = db.execute(
                f"SELECT * FROM sessions{where} ORDER BY started_at DESC LIMIT ?",  # noqa: S608
                (max(1, limit),),
            ).fetchall()
        return [self._row(row) for row in rows]

    def set_test(self, session_id: int, is_test: bool) -> None:
        with self._lock, self._connect() as db:
            db.execute(
                "UPDATE sessions SET is_test=?, updated_at=? WHERE id=?",
                (1 if is_test else 0, time.time(), session_id),
            )

    def delete_session(self, session_id: int) -> None:
        with self._lock, self._connect() as db:
            db.execute("DELETE FROM sessions WHERE id=?", (session_id,))

    def baseline(self) -> CareerBaseline:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM career_baseline WHERE id=1").fetchone()
        if row is None:
            return CareerBaseline()
        return CareerBaseline(
            first_live_date=str(row["first_live_date"]),
            total_sessions=int(row["total_sessions"]),
            total_duration_seconds=int(row["total_duration_seconds"]),
            max_online=int(row["max_online"]),
            total_danmaku=int(row["total_danmaku"]),
            total_gift_value=float(row["total_gift_value"]),
        )

    def save_baseline(self, baseline: CareerBaseline) -> None:
        with self._lock, self._connect() as db:
            db.execute(
                "UPDATE career_baseline SET first_live_date=?, total_sessions=?,"
                " total_duration_seconds=?, max_online=?, total_danmaku=?,"
                " total_gift_value=?, updated_at=? WHERE id=1",
                (
                    baseline.first_live_date.strip(),
                    max(0, baseline.total_sessions),
                    max(0, baseline.total_duration_seconds),
                    max(0, baseline.max_online),
                    max(0, baseline.total_danmaku),
                    max(0.0, baseline.total_gift_value),
                    time.time(),
                ),
            )

    def career(self, *, include_baseline: bool, start_ts: float | None = None) -> CareerSummary:
        sessions = self.list_sessions(limit=100_000, include_tests=False)
        if start_ts is not None:
            sessions = [row for row in sessions if row.started_at >= start_ts]
        baseline = self.baseline() if include_baseline else CareerBaseline()
        total_duration = (
            sum(row.duration_seconds for row in sessions) + baseline.total_duration_seconds
        )
        total_count = len(sessions) + baseline.total_sessions
        max_online = max([row.peak_online for row in sessions] + [baseline.max_online, 0])
        total_danmaku = sum(row.danmaku_count for row in sessions) + baseline.total_danmaku
        gift_coin = sum(row.gift_value for row in sessions)
        sc_rmb = sum(row.sc_value for row in sessions)
        gift_value = gift_coin / GOLD_COIN_PER_RMB + sc_rmb + baseline.total_gift_value
        first_date = baseline.first_live_date
        if not first_date and sessions:
            first_date = datetime.fromtimestamp(min(row.started_at for row in sessions)).strftime(
                "%Y-%m-%d"
            )
        days = 0
        if first_date:
            try:
                days = max(
                    0,
                    (datetime.now().date() - datetime.strptime(first_date, "%Y-%m-%d").date()).days
                    + 1,
                )
            except ValueError:
                days = 0
        areas: dict[str, int] = {}
        for row in sessions:
            if row.area_name:
                areas[row.area_name] = areas.get(row.area_name, 0) + 1
        top_areas = tuple(sorted(areas.items(), key=lambda item: (-item[1], item[0]))[:8])
        avg_bitrate = (
            sum(row.obs_avg_bitrate for row in sessions) / len(sessions) if sessions else 0.0
        )
        avg_fps = sum(row.obs_avg_fps for row in sessions) / len(sessions) if sessions else 0.0
        dropped = sum(row.obs_dropped_frames for row in sessions)
        return CareerSummary(
            scope="career" if include_baseline else "program",
            session_count=total_count,
            duration_seconds=total_duration,
            max_online=max_online,
            danmaku_count=total_danmaku,
            gift_value=gift_value,
            first_live_date=first_date,
            days_since_first=days,
            avg_bitrate=avg_bitrate,
            avg_fps=avg_fps,
            dropped_frames=dropped,
            top_areas=top_areas,
            gift_coin=gift_coin,
            sc_rmb=sc_rmb,
        )

    def achievement_records(self) -> dict[str, tuple[float, int, float]]:
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT * FROM achievements").fetchall()
        return {
            str(row["key"]): (
                float(row["unlocked_at"]),
                int(row["unlock_count"]),
                float(row["last_unlocked_at"]),
            )
            for row in rows
        }

    def unlock_achievement(self, key: str) -> tuple[float, int, float]:
        now = time.time()
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM achievements WHERE key=?", (key,)).fetchone()
            if row is None:
                db.execute(
                    "INSERT INTO achievements (key, unlocked_at, unlock_count, last_unlocked_at)"
                    " VALUES (?, ?, 1, ?)",
                    (key, now, now),
                )
                return now, 1, now
            count = int(row["unlock_count"]) + 1
            db.execute(
                "UPDATE achievements SET unlock_count=?, last_unlocked_at=? WHERE key=?",
                (count, now, key),
            )
            return float(row["unlocked_at"]), count, now

    @staticmethod
    def period_start(period: str) -> float | None:
        now = datetime.now()
        if period == "month":
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif period == "year":
            start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            return None
        return start.timestamp()

    @staticmethod
    def _row(row: sqlite3.Row) -> SessionRecord:
        try:
            phrases = json.loads(row["top_phrases"] or "{}")
        except ValueError:
            phrases = {}
        try:
            fields = json.loads(row["record_fields"] or "[]")
        except ValueError:
            fields = []
        return SessionRecord(
            id=int(row["id"]),
            started_at=float(row["started_at"]),
            ended_at=float(row["ended_at"]) if row["ended_at"] is not None else None,
            status=str(row["status"]),
            duration_seconds=int(row["duration_seconds"]),
            title=str(row["title"]),
            area_name=str(row["area_name"]),
            peak_online=int(row["peak_online"]),
            danmaku_count=int(row["danmaku_count"]),
            active_uid_count=int(row["active_uid_count"]),
            top_phrases=phrases if isinstance(phrases, dict) else {},
            gift_count=int(row["gift_count"]),
            gift_value=float(row["gift_value"]),
            sc_count=int(row["sc_count"]),
            sc_value=float(row["sc_value"]),
            obs_avg_bitrate=float(row["obs_avg_bitrate"]),
            obs_avg_fps=float(row["obs_avg_fps"]),
            obs_dropped_frames=int(row["obs_dropped_frames"]),
            obs_peak_drop_rate=float(row["obs_peak_drop_rate"]),
            is_test=bool(row["is_test"]),
            is_record=bool(row["is_record"]),
            record_fields=tuple(str(item) for item in fields) if isinstance(fields, list) else (),
        )
