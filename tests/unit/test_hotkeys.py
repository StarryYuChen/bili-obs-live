from __future__ import annotations

import pytest

from bili_obs.hotkeys import MOD_CONTROL, MOD_NOREPEAT, MOD_SHIFT, _parse_sequence


def test_parse_mic_hotkey_sequence() -> None:
    modifiers, vk, display = _parse_sequence("Ctrl+Shift+M")
    assert modifiers & MOD_CONTROL
    assert modifiers & MOD_SHIFT
    assert modifiers & MOD_NOREPEAT
    assert vk == ord("M")
    assert "Ctrl" in display and "Shift" in display


def test_parse_function_key_and_reject_bare_key() -> None:
    _, vk, _ = _parse_sequence("Ctrl+Alt+F5")
    assert vk == 0x74
    with pytest.raises(ValueError):
        _parse_sequence("M")
    with pytest.raises(ValueError):
        _parse_sequence("")
