from __future__ import annotations

import numpy as np

from bili_obs.audio.dsp import STYLES, AcousticReport, analyze, prescribe, render_preview
from bili_obs.audio.filters import build_filter_specs


def test_analyze_and_prescribe_are_deterministic() -> None:
    rate = 8000
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.003, rate * 2).astype(np.float64)
    speech = 0.15 * np.sin(2 * np.pi * 220 * np.arange(rate * 2) / rate) + 0.04 * np.sin(
        2 * np.pi * 3000 * np.arange(rate * 2) / rate
    )
    report = analyze(np.concatenate([noise, speech]), rate, noise_seconds=2)
    assert report.noise_dbfs < report.rms_dbfs
    assert report.crest_db >= 0
    assert 0 <= report.sub_bass_ratio <= 1
    rx = prescribe(report, "清晰解说")
    assert rx.style == "清晰解说"
    assert -12 <= rx.eq["mid_gain"] <= 12
    assert rx.gate["open_threshold"] > rx.gate["close_threshold"]
    assert all(item.kind for item in build_filter_specs(rx))


def test_render_preview_is_finite_and_length_preserved() -> None:
    rate = 8000
    audio = np.sin(2 * np.pi * 220 * np.arange(1600) / rate).astype(np.float32) * 0.2
    rx = prescribe(analyze(audio, rate), "游戏防爆麦")
    rendered = render_preview(audio, rate, rx, warmth=2, brightness=2, compression=4)
    assert rendered.shape == audio.shape
    assert np.isfinite(rendered).all()
    assert float(np.max(np.abs(rendered))) <= 1.0


def test_noise_suppression_method_follows_noise_floor() -> None:
    quiet = AcousticReport(-60, -20, -3, 17, 0.1, 0.2, 0.3, 0.1, 15)
    noisy = AcousticReport(-40, -20, -3, 17, 0.1, 0.2, 0.3, 0.1, 15)
    assert prescribe(quiet, "电台磁性").noise_suppress["method"] == "rnnoise"
    assert prescribe(noisy, "电台磁性").noise_suppress["method"] == "speex"
    assert -45 <= prescribe(noisy, "电台磁性").noise_suppress["suppress_level"] <= -20


def test_prescription_clamps_style_and_values() -> None:
    rate = 8000
    audio = np.zeros(rate, dtype=np.float32)
    report = analyze(audio, rate)
    for style in STYLES:
        rx = prescribe(report, style)
        assert rx.gate["open_threshold"] > rx.gate["close_threshold"]
        assert -12 <= rx.eq["low_gain"] <= 12
        assert 1 <= rx.compressor["ratio"] <= 10
