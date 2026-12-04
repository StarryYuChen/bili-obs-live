from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

STYLES = ("电台磁性", "清晰解说", "温和聊天", "游戏防爆麦")


@dataclass(slots=True)
class AcousticReport:
    noise_dbfs: float
    rms_dbfs: float
    peak_dbfs: float
    crest_db: float
    sub_bass_ratio: float
    mud_ratio: float
    clarity_ratio: float
    sibilance_ratio: float
    duration_seconds: float

    def to_dict(self) -> dict[str, float]:
        return {
            "noise_dbfs": round(self.noise_dbfs, 2),
            "rms_dbfs": round(self.rms_dbfs, 2),
            "peak_dbfs": round(self.peak_dbfs, 2),
            "crest_db": round(self.crest_db, 2),
            "sub_bass_ratio": round(self.sub_bass_ratio, 4),
            "mud_ratio": round(self.mud_ratio, 4),
            "clarity_ratio": round(self.clarity_ratio, 4),
            "sibilance_ratio": round(self.sibilance_ratio, 4),
            "duration_seconds": round(self.duration_seconds, 2),
        }


@dataclass(slots=True)
class Prescription:
    style: str
    diagnosis: str
    gate: dict[str, float] = field(default_factory=dict)
    eq: dict[str, float] = field(default_factory=dict)
    compressor: dict[str, float] = field(default_factory=dict)
    limiter: dict[str, float] = field(default_factory=dict)
    noise_suppress: dict[str, object] = field(default_factory=dict)
    gain_db: float = 0.0


def _dbfs(value: float) -> float:
    return 20.0 * math.log10(max(1e-9, value))


def _rms(samples: np.ndarray) -> float:
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))


def _band_ratio(freqs: np.ndarray, power: np.ndarray, low: float, high: float) -> float:
    total = float(np.sum(power))
    if total <= 0:
        return 0.0
    selected = (freqs >= low) & (freqs < high)
    return float(np.sum(power[selected]) / total)


def analyze(samples: np.ndarray, sample_rate: int, *, noise_seconds: float = 3.0) -> AcousticReport:
    audio = np.asarray(samples, dtype=np.float64).reshape(-1)
    if audio.size == 0:
        raise ValueError("empty audio")
    peak = float(np.max(np.abs(audio)))
    noise_count = min(audio.size, max(1, int(sample_rate * noise_seconds)))
    noise = audio[:noise_count]
    speech = audio[noise_count:] if audio.size > noise_count else noise
    window = np.hanning(speech.size)
    spectrum = np.abs(np.fft.rfft(speech * window)) ** 2
    freqs = np.fft.rfftfreq(speech.size, 1.0 / sample_rate)
    return AcousticReport(
        noise_dbfs=_dbfs(_rms(noise)),
        rms_dbfs=_dbfs(_rms(speech)),
        peak_dbfs=_dbfs(peak),
        crest_db=_dbfs(peak) - _dbfs(_rms(speech)),
        sub_bass_ratio=_band_ratio(freqs, spectrum, 0, 80),
        mud_ratio=_band_ratio(freqs, spectrum, 200, 400),
        clarity_ratio=_band_ratio(freqs, spectrum, 2000, 5000),
        sibilance_ratio=_band_ratio(freqs, spectrum, 5000, 8000),
        duration_seconds=audio.size / sample_rate,
    )


def _base_prescription(style: str) -> Prescription:
    if style == "清晰解说":
        return Prescription(
            style=style,
            diagnosis="",
            eq={"low_gain": -1.5, "mid_gain": 2.0, "high_gain": 2.0},
            compressor={"ratio": 2.5, "threshold": -20.0},
            gate={"close_threshold": -42.0, "open_threshold": -34.0},
            limiter={"threshold": -1.0},
        )
    if style == "温和聊天":
        return Prescription(
            style=style,
            diagnosis="",
            eq={"low_gain": 1.0, "mid_gain": 1.0, "high_gain": 0.0},
            compressor={"ratio": 2.0, "threshold": -22.0},
            gate={"close_threshold": -45.0, "open_threshold": -37.0},
            limiter={"threshold": -1.0},
        )
    if style == "游戏防爆麦":
        return Prescription(
            style=style,
            diagnosis="",
            eq={"low_gain": -2.0, "mid_gain": 1.0, "high_gain": -1.0},
            compressor={"ratio": 4.0, "threshold": -18.0},
            gate={"close_threshold": -38.0, "open_threshold": -30.0},
            limiter={"threshold": -1.5},
        )
    return Prescription(
        style="电台磁性",
        diagnosis="",
        eq={"low_gain": 2.0, "mid_gain": -0.5, "high_gain": 1.0},
        compressor={"ratio": 3.0, "threshold": -20.0},
        gate={"close_threshold": -45.0, "open_threshold": -37.0},
        limiter={"threshold": -1.0},
    )


def prescribe(report: AcousticReport, style: str) -> Prescription:
    if style not in STYLES:
        style = STYLES[0]
    rx = _base_prescription(style)
    notes: list[str] = []
    if report.noise_dbfs > -45:
        rx.gate["close_threshold"] = max(-50.0, report.noise_dbfs + 4.0)
        rx.gate["open_threshold"] = min(-20.0, rx.gate["close_threshold"] + 8.0)
        notes.append(f"底噪 {report.noise_dbfs:.0f}dB 偏高，已提高噪声门阈值")
    if report.noise_dbfs <= -55:
        rx.noise_suppress = {"method": "rnnoise"}
    else:
        rx.noise_suppress = {
            "method": "speex",
            "suppress_level": int(max(-45, min(-20, report.noise_dbfs + 20))),
        }
    if report.sub_bass_ratio > 0.18:
        rx.eq["low_gain"] = min(rx.eq["low_gain"], -2.0)
        notes.append("超低频轰鸣偏多，低频做了适度衰减")
    if report.mud_ratio > 0.28:
        rx.eq["mid_gain"] = min(rx.eq["mid_gain"], -1.0)
        notes.append("200–400Hz 略显闷糊，已压低中低频")
    if report.clarity_ratio < 0.20:
        rx.eq["high_gain"] = max(rx.eq["high_gain"], 1.5)
        notes.append("清晰度偏弱，已提亮 2–5kHz")
    if report.sibilance_ratio > 0.16:
        rx.eq["high_gain"] = min(rx.eq["high_gain"], -1.0)
        notes.append("齿音偏尖，已收敛高频并建议靠近麦克风")
    if report.crest_db > 18:
        rx.compressor["ratio"] = max(rx.compressor["ratio"], 3.5)
        notes.append("动态范围较大，已增强压缩防止爆麦")
    if not notes:
        notes.append("声学状态良好，已按目标风格生成轻量滤镜链")
    rx.diagnosis = "；".join(notes)
    rx.gate.update(
        {
            "attack_time": 10.0,
            "release_time": 220.0,
            "hold_time": 120.0,
        }
    )
    rx.compressor.update(
        {
            "attack_time": 12.0,
            "release_time": 180.0,
            "output_gain": 4.0,
        }
    )
    return rx


def _biquad(
    audio: np.ndarray, b: tuple[float, float, float], a: tuple[float, float, float]
) -> np.ndarray:
    x1 = x2 = y1 = y2 = 0.0
    out = np.empty_like(audio)
    for index, value in enumerate(audio):
        y = b[0] * value + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1 = x1, value
        y2, y1 = y1, y
        out[index] = y
    return out


def _peaking(sample_rate: int, freq: float, gain_db: float, q: float = 1.0) -> tuple:
    a = 10 ** (gain_db / 40)
    omega = 2 * math.pi * freq / sample_rate
    alpha = math.sin(omega) / (2 * q)
    cos = math.cos(omega)
    b0 = 1 + alpha * a
    b1 = -2 * cos
    b2 = 1 - alpha * a
    a0 = 1 + alpha / a
    a1 = -2 * cos
    a2 = 1 - alpha / a
    return (b0 / a0, b1 / a0, b2 / a0), (1.0, a1 / a0, a2 / a0)


def _low_shelf(sample_rate: int, freq: float, gain_db: float) -> tuple:
    a = 10 ** (gain_db / 40)
    omega = 2 * math.pi * freq / sample_rate
    cos = math.cos(omega)
    alpha = math.sin(omega) / math.sqrt(2)
    beta = 2 * math.sqrt(a) * alpha
    b0 = a * ((a + 1) - (a - 1) * cos + beta)
    b1 = 2 * a * ((a - 1) - (a + 1) * cos)
    b2 = a * ((a + 1) - (a - 1) * cos - beta)
    a0 = (a + 1) + (a - 1) * cos + beta
    a1 = -2 * ((a - 1) + (a + 1) * cos)
    a2 = (a + 1) + (a - 1) * cos - beta
    return (b0 / a0, b1 / a0, b2 / a0), (1.0, a1 / a0, a2 / a0)


def _high_shelf(sample_rate: int, freq: float, gain_db: float) -> tuple:
    a = 10 ** (gain_db / 40)
    omega = 2 * math.pi * freq / sample_rate
    cos = math.cos(omega)
    alpha = math.sin(omega) / math.sqrt(2)
    beta = 2 * math.sqrt(a) * alpha
    b0 = a * ((a + 1) + (a - 1) * cos + beta)
    b1 = -2 * a * ((a - 1) + (a + 1) * cos)
    b2 = a * ((a + 1) + (a - 1) * cos - beta)
    a0 = (a + 1) - (a - 1) * cos + beta
    a1 = 2 * ((a - 1) - (a + 1) * cos)
    a2 = (a + 1) - (a - 1) * cos - beta
    return (b0 / a0, b1 / a0, b2 / a0), (1.0, a1 / a0, a2 / a0)


def _gate(audio: np.ndarray, sample_rate: int, close_db: float, open_db: float) -> np.ndarray:
    close = 10 ** (close_db / 20)
    open_level = 10 ** (open_db / 20)
    gain = 0.0
    attack = 1.0 / max(1, int(sample_rate * 0.01))
    release = 1.0 / max(1, int(sample_rate * 0.12))
    out = np.empty_like(audio)
    for index, value in enumerate(audio):
        target = 1.0 if abs(value) >= open_level else 0.0
        if target > gain:
            gain = min(1.0, gain + attack)
        elif abs(value) < close:
            gain = max(0.0, gain - release)
        out[index] = value * gain
    return out


def _compress(audio: np.ndarray, sample_rate: int, threshold_db: float, ratio: float) -> np.ndarray:
    threshold = 10 ** (threshold_db / 20)
    out = np.empty_like(audio)
    envelope = 0.0
    attack = 1.0 / max(1, int(sample_rate * 0.012))
    release = 1.0 / max(1, int(sample_rate * 0.18))
    for index, value in enumerate(audio):
        level = abs(value)
        envelope = level if level > envelope else envelope + (level - envelope) * release
        if envelope > threshold:
            target = threshold + (envelope - threshold) / max(1.0, ratio)
            gain = target / max(envelope, 1e-9)
            envelope *= 1.0 - attack * 0.002
        else:
            gain = 1.0
        out[index] = value * gain
    return out


def render_preview(
    samples: np.ndarray,
    sample_rate: int,
    rx: Prescription,
    *,
    warmth: int = 0,
    brightness: int = 0,
    compression: int = 0,
) -> np.ndarray:
    audio = np.asarray(samples, dtype=np.float64).reshape(-1).copy()
    audio = _gate(audio, sample_rate, rx.gate["close_threshold"], rx.gate["open_threshold"])
    low_gain = rx.eq.get("low_gain", 0.0) + warmth * 0.5
    high_gain = rx.eq.get("high_gain", 0.0) + brightness * 0.5
    b, a = _low_shelf(sample_rate, 180.0, low_gain)
    audio = _biquad(audio, b, a)
    b, a = _peaking(sample_rate, 350.0, rx.eq.get("mid_gain", 0.0), 1.0)
    audio = _biquad(audio, b, a)
    b, a = _high_shelf(sample_rate, min(5000.0, sample_rate * 0.4), high_gain)
    audio = _biquad(audio, b, a)
    audio = _compress(
        audio,
        sample_rate,
        rx.compressor["threshold"],
        max(1.0, rx.compressor["ratio"] + compression * 0.2),
    )
    audio *= 10 ** (rx.compressor.get("output_gain", 0.0) / 20)
    limit = 10 ** (rx.limiter.get("threshold", -1.0) / 20)
    np.clip(audio, -limit, limit, out=audio)
    return audio.astype(np.float32)
