from __future__ import annotations

from tools.check_dist import scan


def test_check_dist_rejects_personal_data_and_db(tmp_path) -> None:
    root = tmp_path / "dist"
    root.mkdir()
    (root / "data").mkdir()
    (root / "data" / "stats.db").write_bytes(b"sqlite")
    (root / "reports").mkdir()
    (root / "reports" / "summary.html").write_text("ok", encoding="utf-8")
    (root / "temp.wav").write_bytes(b"RIFF")
    problems = scan(root)
    assert any("data" in item for item in problems)
    assert any("reports" in item for item in problems)
    assert any("temp.wav" in item for item in problems)


def test_check_dist_allows_only_the_packaged_achievement_sound(tmp_path) -> None:
    root = tmp_path / "dist"
    assets = root / "assets"
    assets.mkdir(parents=True)
    (assets / "achievement_unlock.wav").write_bytes(b"RIFF")
    assert scan(root) == []
