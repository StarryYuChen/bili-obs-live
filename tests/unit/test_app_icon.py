from __future__ import annotations

from bili_obs.app import _make_icon


def test_application_icon_loads(qapp) -> None:
    icon = _make_icon()
    assert not icon.isNull()
    assert icon.availableSizes()
