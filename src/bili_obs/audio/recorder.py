from __future__ import annotations

import math
import threading
import time
from contextlib import suppress
from dataclasses import dataclass

import numpy as np
import sounddevice as sd


class AudioError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class AudioDevice:
    index: int
    name: str
    channels: int
    samplerate: float


def list_input_devices() -> list[AudioDevice]:
    devices: list[AudioDevice] = []
    try:
        raw = sd.query_devices()
    except Exception as exc:
        raise AudioError(f"无法读取录音设备：{exc}") from exc
    for index, item in enumerate(raw):
        try:
            channels = int(item["max_input_channels"])
        except (KeyError, TypeError, ValueError):
            channels = 0
        if channels <= 0:
            continue
        devices.append(
            AudioDevice(
                index=index,
                name=str(item.get("name") or f"输入设备 {index}"),
                channels=channels,
                samplerate=float(item.get("default_samplerate") or 48000),
            )
        )
    return devices


class AudioRecorder:
    """In-memory 15-second recorder.

    No temporary WAV/MP3 files are created, which keeps mic audio out of the
    data directories and out of privacy scans.
    """

    def __init__(self) -> None:
        self._stream: sd.InputStream | None = None
        self._chunks: list[np.ndarray] = []
        self._lock = threading.Lock()
        self._level = 0.0
        self._started = 0.0
        self._sample_rate = 48000

    @property
    def level(self) -> float:
        return self._level

    @property
    def elapsed(self) -> float:
        return max(0.0, time.monotonic() - self._started) if self._started else 0.0

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def start(self, device_index: int, *, duration: float = 15.0) -> None:
        self.stop()
        device = sd.query_devices(device_index)
        samplerate = int(float(device.get("default_samplerate") or 48000))
        try:
            stream = sd.InputStream(
                device=device_index,
                channels=1,
                samplerate=samplerate,
                dtype="float32",
                blocksize=1024,
                callback=self._callback,
            )
            stream.start()
        except Exception as exc:
            raise AudioError(f"无法开始录音：{exc}") from exc
        with self._lock:
            self._chunks = []
        self._stream = stream
        self._sample_rate = samplerate
        self._started = time.monotonic()
        self._duration = duration

    def _callback(self, indata, _frames, _time_info, status) -> None:  # noqa: ANN001
        chunk = np.asarray(indata[:, 0], dtype=np.float32).copy()
        with self._lock:
            self._chunks.append(chunk)
            rms = float(np.sqrt(np.mean(np.square(chunk))) if chunk.size else 0.0)
            self._level = min(1.0, rms * 8.0)

    def stop(self) -> np.ndarray:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        with self._lock:
            chunks = self._chunks
            self._chunks = []
        self._level = 0.0
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32, copy=False)

    def close(self) -> None:
        self.stop()


class AudioPlayer:
    def __init__(self) -> None:
        self._playing = False

    @property
    def playing(self) -> bool:
        return self._playing

    def play(self, samples: np.ndarray, sample_rate: int) -> None:
        self.stop()
        data = np.asarray(samples, dtype=np.float32).reshape(-1)
        if data.size == 0:
            return
        try:
            sd.play(data, int(sample_rate))
            self._playing = True
        except Exception as exc:
            raise AudioError(f"无法播放试听：{exc}") from exc

    def stop(self) -> None:
        with suppress(Exception):
            sd.stop()
        self._playing = False


def level_to_db(level: float) -> float:
    return 20.0 * math.log10(max(1e-6, level))
