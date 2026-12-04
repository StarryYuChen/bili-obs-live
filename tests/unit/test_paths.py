from __future__ import annotations

import sys
from pathlib import Path

from bili_obs import paths


def test_frozen_paths_use_appdata(monkeypatch, tmp_path) -> None:
    exe_dir = tmp_path / "Program Files" / "BiliOBSLive"
    exe_dir.mkdir(parents=True)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    appdata = tmp_path / "Roaming"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(exe_dir / "BiliOBSLive.exe"))
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setenv("APPDATA", str(appdata))

    assert paths.app_root() == exe_dir
    assert paths.data_root() == appdata / "BiliOBSLive"
    assert paths.config_dir() == appdata / "BiliOBSLive" / "config"
    assert paths.logs_dir() == appdata / "BiliOBSLive" / "logs"
    assert paths.data_dir() == appdata / "BiliOBSLive" / "data"
    assert paths.reports_dir() == appdata / "BiliOBSLive" / "reports"
    assert paths.stats_db_path() == appdata / "BiliOBSLive" / "data" / "stats.db"
    assert paths.settings_path() == appdata / "BiliOBSLive" / "config" / "settings.json"
    assert paths.secrets_path() == appdata / "BiliOBSLive" / "config" / "secrets.json"
    assert paths.log_path() == appdata / "BiliOBSLive" / "logs" / "app.log"
    assert paths.assets_dir() == bundle / "assets"
    assert paths.config_dir().is_dir()
    assert paths.logs_dir().is_dir()


def test_development_paths_stay_in_project(monkeypatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setenv("APPDATA", r"C:\should-not-be-used")
    root = Path(__file__).resolve().parents[2]
    assert paths.app_root() == root
    assert paths.data_root() == root
    assert paths.config_dir() == root / "config"
    assert paths.logs_dir() == root / "logs"
    assert paths.data_dir() == root / "data"
    assert paths.reports_dir() == root / "reports"
    assert paths.asset_path("app.ico").is_file()
