from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "assets" / "achievement_unlock.wav"


def main() -> int:
    rate = 16_000
    duration = 0.7
    count = int(rate * duration)
    frames = bytearray()
    for index in range(count):
        t = index / rate
        envelope = min(1.0, t / 0.03) * min(1.0, (duration - t) / 0.18)
        freq = 880.0 if t < 0.30 else 1320.0
        sample = math.sin(2 * math.pi * freq * t) * 0.35
        sample += math.sin(2 * math.pi * freq * 2 * t) * 0.10
        value = int(max(-1.0, min(1.0, sample * envelope)) * 32767)
        frames += struct.pack("<h", value)
    with wave.open(str(TARGET), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(bytes(frames))
    print(f"wrote {TARGET} ({TARGET.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
