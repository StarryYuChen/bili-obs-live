from __future__ import annotations

from bili_obs.models import AppSettings


def test_overlay_settings_defaults_and_clamps() -> None:
    settings = AppSettings.from_dict(
        {
            "overlay_w": 10,
            "overlay_h": 99999,
            "overlay_opacity": 1,
            "overlay_font_size": 99,
            "overlay_x": 12.5,
            "overlay_y": 30,
        }
    )
    assert settings.overlay_w == 280
    assert settings.overlay_h == 1500
    assert settings.overlay_opacity == 30
    assert settings.overlay_font_size == 28
    assert settings.overlay_x is None
    assert settings.overlay_y == 30
    assert settings.overlay_auto_show is True
    assert settings.overlay_hotkey_enabled is True
    assert settings.minimize_to_tray is True
    assert settings.overlay_show_entries is False
    assert settings.achievement_overlay_enabled is True
    assert settings.achievement_overlay_port == 8765
    assert settings.mic_llm_enabled is False


def test_overlay_settings_round_trip() -> None:
    original = AppSettings(
        overlay_x=100,
        overlay_y=200,
        overlay_w=600,
        overlay_h=400,
        overlay_opacity=66,
        overlay_font_size=18,
        overlay_visible=True,
        overlay_locked=True,
        overlay_auto_show=False,
        overlay_hotkey_enabled=False,
        auto_connect_danmaku=False,
        minimize_to_tray=False,
        overlay_show_entries=True,
        achievement_sound_enabled=False,
        achievement_overlay_enabled=False,
        achievement_overlay_port=9876,
        mic_llm_enabled=True,
        mic_llm_base_url="https://example.test/v1",
        mic_llm_model="test-model",
        last_mic_device="麦克风",
        last_obs_mic_source="麦克风源",
    )
    restored = AppSettings.from_dict(original.to_dict())
    assert restored == original
