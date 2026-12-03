from __future__ import annotations

from bili_obs.models import StreamCredentials
from bili_obs.session.state import SessionState


def test_live_state_transitions() -> None:
    state = SessionState()
    state.logged_in()
    assert state.phase.value == "idle"
    assert state.can_start()
    state.starting()
    assert not state.can_start()
    state.live(StreamCredentials("rtmp://x", "?key=y"), obs_managed=True)
    assert state.can_stop()
    assert state.should_handle_obs_stop(now=1000.0)
    state.stopping()
    assert not state.should_handle_obs_stop(now=2000.0)
    state.idle_after_stop()
    assert state.phase.value == "idle"
    assert not state.bili_live


def test_obs_stop_is_debounced() -> None:
    state = SessionState()
    state.logged_in()
    state.live(StreamCredentials("rtmp://x", "key"))
    assert state.should_handle_obs_stop(now=1000.0)
    assert not state.should_handle_obs_stop(now=1001.0)
    assert state.should_handle_obs_stop(now=1003.0)


def test_suppressed_obs_stop_is_ignored() -> None:
    state = SessionState()
    state.logged_in()
    state.live(StreamCredentials("rtmp://x", "key"))
    state.suppress_obs_stop(10)
    assert not state.should_handle_obs_stop()


def test_obs_stop_requires_live() -> None:
    state = SessionState()
    state.logged_in()
    assert not state.should_handle_obs_stop(now=1000.0)
