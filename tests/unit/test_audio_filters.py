from __future__ import annotations

import json

from bili_obs.audio.dsp import AcousticReport, prescribe
from bili_obs.audio.filters import PREFIX, apply_prescription, restore_prescription


class FakeFilterService:
    def __init__(self, kinds: tuple[str, ...]) -> None:
        self.kinds = kinds
        self.filters: dict[str, dict[str, object]] = {}
        self.calls: list[tuple] = []

    def get_source_filter_kinds(self):
        return self.kinds

    def get_source_filter_list(self, source_name):
        return list(self.filters.values())

    def create_source_filter(self, source, name, kind, settings):
        self.calls.append(("create", name, kind))
        self.filters[name] = {"filterName": name, "filterKind": kind, "filterSettings": settings}

    def set_source_filter_settings(self, source, name, settings):
        self.calls.append(("settings", name))
        self.filters[name]["filterSettings"] = settings

    def set_source_filter_enabled(self, source, name, enabled):
        self.calls.append(("enabled", name, enabled))

    def set_source_filter_index(self, source, name, index):
        self.calls.append(("index", name, index))

    def remove_source_filter(self, source, name):
        self.calls.append(("remove", name))
        self.filters.pop(name, None)


def report() -> AcousticReport:
    return AcousticReport(-48, -20, -3, 17, 0.1, 0.2, 0.3, 0.1, 15)


def test_apply_creates_ordered_prefixed_filters() -> None:
    service = FakeFilterService(
        (
            "noise_suppress_filter_v2",
            "noise_gate_filter",
            "basic_eq_filter",
            "compressor_filter",
            "limiter_filter",
        )
    )
    result = apply_prescription(service, "麦克风", prescribe(report(), "电台磁性"))
    assert result.warnings == []
    assert len(result.applied) == 5
    assert all(name.startswith(PREFIX) for name in result.applied)
    assert all(
        filter_item["filterKind"] in service.kinds for filter_item in service.filters.values()
    )
    assert ("index", f"{PREFIX} 降噪", 0) in service.calls
    assert ("index", f"{PREFIX} 噪声门", 1) in service.calls


def test_apply_skips_unsupported_kind_and_removes_stale_bili_filter() -> None:
    service = FakeFilterService(("noise_gate_filter",))
    service.filters[f"{PREFIX} 旧滤镜"] = {
        "filterName": f"{PREFIX} 旧滤镜",
        "filterKind": "gain_filter",
    }
    result = apply_prescription(service, "麦克风", prescribe(report(), "清晰解说"))
    assert result.applied == [f"{PREFIX} 噪声门"]
    assert result.skipped
    assert any("不支持" in warning for warning in result.warnings)
    assert f"{PREFIX} 旧滤镜" not in service.filters


def test_apply_backs_up_and_restore_keeps_custom_filters(tmp_path) -> None:
    backup = tmp_path / "obs_filter_backups.json"
    service = FakeFilterService(
        (
            "noise_suppress_filter_v2",
            "noise_gate_filter",
            "basic_eq_filter",
            "compressor_filter",
            "limiter_filter",
        )
    )
    service.filters["用户自定义"] = {
        "filterName": "用户自定义",
        "filterKind": "gain_filter",
        "filterEnabled": True,
        "filterSettings": {"gain": 3},
    }
    service.filters["[BiliOBS] 旧降噪"] = {
        "filterName": "[BiliOBS] 旧降噪",
        "filterKind": "noise_suppress_filter_v2",
        "filterEnabled": False,
        "filterSettings": {"method": "speex", "suppress_level": -25},
    }
    rx = prescribe(report(), "温和聊天")
    result = apply_prescription(service, "麦克风", rx, backup_path=backup)
    assert len(result.applied) == 5
    assert "用户自定义" in service.filters
    payload = json.loads(backup.read_text(encoding="utf-8"))
    assert payload["sources"]["麦克风"]["filters"][0]["filterName"] == "[BiliOBS] 旧降噪"
    restored = restore_prescription(service, "麦克风", backup)
    assert restored.applied == ["[BiliOBS] 旧降噪"]
    assert "用户自定义" in service.filters
    assert "[BiliOBS] 旧降噪" in service.filters
