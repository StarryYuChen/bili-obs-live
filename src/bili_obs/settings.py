from __future__ import annotations

import json
import logging
from pathlib import Path

from .models import AppSettings
from .paths import settings_path

logger = logging.getLogger(__name__)


class SettingsStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or settings_path()
        self.data = AppSettings()
        self.load()

    def load(self) -> AppSettings:
        if not self.path.exists():
            self.data = AppSettings()
            return self.data
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = AppSettings.from_dict(raw)
        except (OSError, ValueError):
            logger.warning("设置文件读取失败，已使用默认设置")
            self.data = AppSettings()
        return self.data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        payload = json.dumps(self.data.to_dict(), ensure_ascii=False, indent=2)
        try:
            temp.write_text(payload + "\n", encoding="utf-8")
            temp.replace(self.path)
        finally:
            temp.unlink(missing_ok=True)

    def update(self, **values: object) -> AppSettings:
        for key, value in values.items():
            if hasattr(self.data, key):
                setattr(self.data, key, value)
        self.save()
        return self.data
