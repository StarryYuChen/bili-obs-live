from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN_NAMES = {
    "secrets.json",
    "settings.json",
    "app.log",
    "stats.db",
    "refs",
    ".venv",
    "tests",
    "tools",
    "config",
    "logs",
    "data",
    "reports",
}
FORBIDDEN_PARTS = {"refs", ".venv", "tests", "tools", "data", "reports"}
FORBIDDEN_SUFFIXES = {".db", ".db-wal", ".db-shm", ".wav"}
ALLOWED_WAVS = {"assets/achievement_unlock.wav"}
SECRET_PATTERNS = [
    re.compile(rb"SESSDATA=[A-Za-z0-9%_\-]{6,}"),
    re.compile(rb"bili_jct=[A-Za-z0-9%_\-]{6,}"),
    re.compile(rb"buvid3=[A-Za-z0-9%_\-]{6,}"),
    re.compile(rb"streamname=live_[0-9]{4,}"),
    re.compile(rb"obs_password\s*[\"']?\s*[:=]\s*[\"'][^\"']{4,}"),
    re.compile(rb"\"cookies\"\s*:\s*\{[^}]{10,}\}"),
    re.compile(rb"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(rb"\"api_key\"\s*:\s*\"[^\"]{8,}\""),
]


def scan(root: Path) -> list[str]:
    problems: list[str] = []
    if not root.is_dir():
        return [f"distribution directory not found: {root}"]

    for path in root.rglob("*"):
        relative = path.relative_to(root)
        if any(part.lower() in FORBIDDEN_NAMES for part in relative.parts):
            problems.append(f"forbidden path: {relative}")
            continue
        if path.is_dir():
            continue
        if any(part.lower() in FORBIDDEN_PARTS for part in relative.parts):
            problems.append(f"forbidden directory in path: {relative}")
            continue
        normalized = relative.as_posix()
        allowed_wav = any(
            normalized == allowed or normalized.endswith("/" + allowed) for allowed in ALLOWED_WAVS
        )
        if path.suffix.lower() in FORBIDDEN_SUFFIXES and not allowed_wav:
            problems.append(f"forbidden data/audio file: {relative}")
            continue
        try:
            data = path.read_bytes()
        except OSError as exc:
            problems.append(f"cannot read {relative}: {exc}")
            continue
        for pattern in SECRET_PATTERNS:
            match = pattern.search(data)
            if match:
                problems.append(
                    f"secret-like content in {relative} (pattern: {pattern.pattern.decode(errors='replace')})"
                )
                break
    return problems


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("dist") / "BiliOBSLive"
    problems = scan(root)
    if problems:
        print("PRIVACY CHECK FAILED")
        for problem in problems:
            print(" -", problem)
        return 1
    count = sum(1 for path in root.rglob("*") if path.is_file())
    print(f"PRIVACY CHECK PASSED: {root} ({count} files, no forbidden names or secret patterns)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
