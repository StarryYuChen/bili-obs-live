from __future__ import annotations

import json

import httpx

from .dsp import AcousticReport, Prescription


def _clamp(value: object, low: float, high: float, default: float) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def suggest_with_llm(
    report: AcousticReport,
    base: Prescription,
    *,
    base_url: str,
    model: str,
    api_key: str,
    timeout: float = 12.0,
) -> Prescription:
    """Send only a tiny acoustic JSON summary, never raw audio."""
    if not base_url.strip() or not model.strip() or not api_key:
        raise ValueError("大模型配置不完整")
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    payload = {
        "model": model.strip(),
        "temperature": 0.2,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a broadcast audio tuning assistant. Return only JSON with keys "
                    "diagnosis, gate, eq, compressor, limiter, gain_db. Keep values safe."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "style": base.style,
                        "report": report.to_dict(),
                        "offline_prescription": {
                            "gate": base.gate,
                            "eq": base.eq,
                            "compressor": base.compressor,
                            "limiter": base.limiter,
                        },
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    response = httpx.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    content = data["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = "".join(str(item.get("text", "")) for item in content if isinstance(item, dict))
    raw = json.loads(str(content))
    if not isinstance(raw, dict):
        raise ValueError("大模型返回格式错误")
    result = Prescription(
        style=base.style,
        diagnosis=str(raw.get("diagnosis") or base.diagnosis)[:300],
        gate={
            "close_threshold": _clamp(
                (raw.get("gate") or {}).get("close_threshold"),
                -60,
                -20,
                base.gate["close_threshold"],
            ),
            "open_threshold": _clamp(
                (raw.get("gate") or {}).get("open_threshold"), -50, -10, base.gate["open_threshold"]
            ),
            "attack_time": 10.0,
            "release_time": 220.0,
            "hold_time": 120.0,
        },
        eq={
            "low_gain": _clamp((raw.get("eq") or {}).get("low_gain"), -12, 12, base.eq["low_gain"]),
            "mid_gain": _clamp((raw.get("eq") or {}).get("mid_gain"), -12, 12, base.eq["mid_gain"]),
            "high_gain": _clamp(
                (raw.get("eq") or {}).get("high_gain"), -12, 12, base.eq["high_gain"]
            ),
        },
        compressor={
            "ratio": _clamp(
                (raw.get("compressor") or {}).get("ratio"), 1, 10, base.compressor["ratio"]
            ),
            "threshold": _clamp(
                (raw.get("compressor") or {}).get("threshold"),
                -40,
                -6,
                base.compressor["threshold"],
            ),
            "attack_time": 12.0,
            "release_time": 180.0,
            "output_gain": _clamp((raw.get("compressor") or {}).get("output_gain"), 0, 12, 4.0),
        },
        limiter={"threshold": _clamp((raw.get("limiter") or {}).get("threshold"), -6, -0.1, -1.0)},
        noise_suppress=dict(base.noise_suppress),
        gain_db=_clamp(raw.get("gain_db"), -12, 12, base.gain_db),
    )
    if result.gate["open_threshold"] <= result.gate["close_threshold"]:
        result.gate["open_threshold"] = result.gate["close_threshold"] + 6
    return result
