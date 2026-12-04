from __future__ import annotations

import json

from bili_obs.audio.dsp import AcousticReport, prescribe
from bili_obs.audio.llm import suggest_with_llm


def test_llm_result_is_clamped_and_contains_no_audio(monkeypatch) -> None:
    captured: dict = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "diagnosis": "ok",
                                    "eq": {"low_gain": 999, "mid_gain": -999, "high_gain": 2},
                                    "compressor": {"ratio": 999, "threshold": -999},
                                    "gate": {"close_threshold": -999, "open_threshold": -999},
                                    "limiter": {"threshold": -999},
                                }
                            )
                        }
                    }
                ]
            }

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["json"] = kwargs["json"]
        return FakeResponse()

    monkeypatch.setattr("bili_obs.audio.llm.httpx.post", fake_post)
    report = AcousticReport(-50, -20, -3, 17, 0.1, 0.2, 0.3, 0.1, 15)
    result = suggest_with_llm(
        report,
        prescribe(report, "电台磁性"),
        base_url="https://example.test/v1",
        model="test",
        api_key="sk-test",
    )
    assert result.eq["low_gain"] <= 12
    assert result.eq["mid_gain"] >= -12
    assert result.compressor["ratio"] <= 10
    assert result.limiter["threshold"] >= -6
    assert captured["url"].endswith("/chat/completions")
    serialized = json.dumps(captured["json"], ensure_ascii=False)
    assert "samples" not in serialized.lower()
    assert "sk-test" not in serialized
