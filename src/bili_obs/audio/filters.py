from __future__ import annotations

import json
import os
import time
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from ..obs.service import ObsService
from .dsp import Prescription

PREFIX = "[BiliOBS]"
BACKUP_FILENAME = "obs_filter_backups.json"


@dataclass(frozen=True, slots=True)
class FilterSpec:
    name: str
    kind: str
    settings: dict[str, object]


@dataclass(slots=True)
class ApplyResult:
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def build_filter_specs(rx: Prescription) -> list[FilterSpec]:
    suppression = {
        "method": str(rx.noise_suppress.get("method", "rnnoise")),
    }
    if suppression["method"] == "speex":
        suppression["suppress_level"] = int(rx.noise_suppress.get("suppress_level", -30))
    return [
        FilterSpec(f"{PREFIX} 降噪", "noise_suppress_filter_v2", suppression),
        FilterSpec(
            f"{PREFIX} 噪声门",
            "noise_gate_filter",
            {
                "close_threshold": float(rx.gate.get("close_threshold", -45.0)),
                "open_threshold": float(rx.gate.get("open_threshold", -37.0)),
                "attack_time": float(rx.gate.get("attack_time", 10.0)),
                "release_time": float(rx.gate.get("release_time", 220.0)),
                "hold_time": float(rx.gate.get("hold_time", 120.0)),
            },
        ),
        FilterSpec(
            f"{PREFIX} 三段均衡",
            "basic_eq_filter",
            {
                "low": float(rx.eq.get("low_gain", 0.0)),
                "mid": float(rx.eq.get("mid_gain", 0.0)),
                "high": float(rx.eq.get("high_gain", 0.0)),
            },
        ),
        FilterSpec(
            f"{PREFIX} 压缩器",
            "compressor_filter",
            {
                "ratio": float(rx.compressor.get("ratio", 3.0)),
                "threshold": float(rx.compressor.get("threshold", -20.0)),
                "attack_time": float(rx.compressor.get("attack_time", 12.0)),
                "release_time": float(rx.compressor.get("release_time", 180.0)),
                "output_gain": float(rx.compressor.get("output_gain", 4.0)),
            },
        ),
        FilterSpec(
            f"{PREFIX} 限制器",
            "limiter_filter",
            {
                "threshold": float(rx.limiter.get("threshold", -1.0)),
                "release_time": 60.0,
            },
        ),
    ]


def snapshot_filters(filters: list[dict[str, object]]) -> list[dict[str, object]]:
    snapshot: list[dict[str, object]] = []
    for item in filters:
        name = str(item.get("filterName") or "")
        if not name.startswith(PREFIX):
            continue
        snapshot.append(
            {
                "filterName": name,
                "filterKind": str(item.get("filterKind") or ""),
                "filterEnabled": bool(item.get("filterEnabled", True)),
                "filterSettings": dict(item.get("filterSettings") or {}),
            }
        )
    return snapshot


def load_backups(path: Path) -> dict[str, object]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def save_original_backup(
    path: Path, source_name: str, filters: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Save original [BiliOBS] filters only once per source."""
    data = load_backups(path)
    sources = data.setdefault("sources", {})
    if not isinstance(sources, dict):
        sources = {}
        data["sources"] = sources
    if source_name in sources:
        existing = sources[source_name]
        if isinstance(existing, dict) and isinstance(existing.get("filters"), list):
            return [dict(item) for item in existing["filters"] if isinstance(item, dict)]
    snapshot = snapshot_filters(filters)
    sources[source_name] = {"captured_at": time.time(), "filters": snapshot}
    data["version"] = 1
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)
    return snapshot


def get_backup(path: Path, source_name: str) -> list[dict[str, object]] | None:
    data = load_backups(path)
    sources = data.get("sources")
    if not isinstance(sources, dict):
        return None
    entry = sources.get(source_name)
    if not isinstance(entry, dict):
        return None
    filters = entry.get("filters")
    if not isinstance(filters, list):
        return None
    return [dict(item) for item in filters if isinstance(item, dict)]


def _remove_custom_bili_filters(service: ObsService, source_name: str) -> None:
    for item in service.get_source_filter_list(source_name):
        name = str(item.get("filterName") or "")
        if name.startswith(PREFIX):
            with suppress(Exception):
                service.remove_source_filter(source_name, name)


def apply_prescription(
    service: ObsService,
    source_name: str,
    rx: Prescription,
    *,
    backup_path: Path | None = None,
) -> ApplyResult:
    result = ApplyResult()
    if not source_name:
        result.warnings.append("未选择 OBS 麦克风音源")
        return result
    supported = set(service.get_source_filter_kinds())
    if not supported:
        result.warnings.append("OBS 未返回可用滤镜类型，未写入")
        return result
    if backup_path is not None:
        existing = service.get_source_filter_list(source_name)
        save_original_backup(backup_path, source_name, existing)
    _remove_custom_bili_filters(service, source_name)
    index = 0
    for spec in build_filter_specs(rx):
        if spec.kind not in supported:
            result.skipped.append(spec.name)
            result.warnings.append(f"当前 OBS 不支持滤镜类型 {spec.kind}，已跳过 {spec.name}")
            continue
        try:
            service.create_source_filter(source_name, spec.name, spec.kind, spec.settings)
            service.set_source_filter_enabled(source_name, spec.name, True)
            service.set_source_filter_index(source_name, spec.name, index)
            index += 1
            result.applied.append(spec.name)
        except Exception as exc:
            result.warnings.append(f"{spec.name} 写入失败：{exc}")
    return result


def restore_prescription(
    service: ObsService,
    source_name: str,
    backup_path: Path,
    *,
    captured_filters: list[dict[str, object]] | None = None,
) -> ApplyResult:
    result = ApplyResult()
    if not source_name:
        result.warnings.append("未选择 OBS 麦克风音源")
        return result
    _remove_custom_bili_filters(service, source_name)
    snapshot = (
        captured_filters if captured_filters is not None else get_backup(backup_path, source_name)
    )
    if not snapshot:
        result.warnings.append("没有可还原的 BiliOBS 滤镜快照，已移除当前调音滤镜")
        return result
    supported = set(service.get_source_filter_kinds())
    for index, item in enumerate(snapshot):
        name = str(item.get("filterName") or "")
        kind = str(item.get("filterKind") or "")
        if not name.startswith(PREFIX) or not kind or kind not in supported:
            result.skipped.append(name)
            continue
        try:
            service.create_source_filter(
                source_name,
                name,
                kind,
                dict(item.get("filterSettings") or {}),
            )
            service.set_source_filter_enabled(
                source_name, name, bool(item.get("filterEnabled", True))
            )
            service.set_source_filter_index(source_name, name, index)
            result.applied.append(name)
        except Exception as exc:
            result.warnings.append(f"{name} 还原失败：{exc}")
    return result
