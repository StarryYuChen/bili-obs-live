from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "BiliOBSLive"
ORGANIZATION = "BiliOBSLive"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """Return the application bundle/executable root.

    In development this is the repository root. In a PyInstaller onedir build
    this is the folder containing BiliOBSLive.exe.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def data_root() -> Path:
    """Return the writable per-user data root.

    Installed builds must never write beside the executable because the app is
    installed under Program Files. Development keeps the project-local layout.
    """
    if is_frozen():
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / APP_NAME
    return app_root()


def config_dir() -> Path:
    path = data_root() / "config"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def data_dir() -> Path:
    path = data_root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def reports_dir() -> Path:
    path = data_root() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def stats_db_path() -> Path:
    return data_dir() / "stats.db"


def assets_dir() -> Path:
    if is_frozen():
        bundle = getattr(sys, "_MEIPASS", None)
        base = Path(bundle) if bundle else app_root()
        return base / "assets"
    return app_root() / "assets"


def asset_path(name: str) -> Path:
    return assets_dir() / name


def settings_path() -> Path:
    return config_dir() / "settings.json"


def secrets_path() -> Path:
    return config_dir() / "secrets.json"


def log_path() -> Path:
    return logs_dir() / "app.log"
