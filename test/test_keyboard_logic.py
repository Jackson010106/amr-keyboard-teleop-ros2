# Copyright 2026 AMR Keyboard Teleop Project Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for KeyboardStateTracker."""

from amr_keyboard_teleop.keyboard_logic import KeyboardStateTracker
import pytest


def test_terminal_timeout_auto_stops():
    """Keys auto-release after key_release_timeout_sec in terminal mode."""
    tracker = KeyboardStateTracker(key_release_timeout_sec=0.5)
    tracker.register_key_tap('w', 1.0)

    s1 = tracker.snapshot(1.2, use_evdev_held=False)
    assert s1.linear_dir == pytest.approx(1.0)
    assert s1.active_keys == ('w',)

    s2 = tracker.snapshot(1.6, use_evdev_held=False)
    assert s2.linear_dir == 0.0
    assert s2.active_keys == ()


def test_evdev_simultaneous_keys_and_instant_release():
    """Holding W+D yields simultaneous forward-right; KEY_UP stops immediately."""
    tracker = KeyboardStateTracker()
    tracker.register_key_edge('w', True)
    tracker.register_key_edge('d', True)

    s1 = tracker.snapshot(1.0, use_evdev_held=True)
    assert s1.linear_dir == pytest.approx(1.0)
    assert s1.angular_dir == pytest.approx(-1.0)
    assert s1.active_keys == ('d', 'w')

    tracker.register_key_edge('w', False)
    s2 = tracker.snapshot(1.01, use_evdev_held=True)
    assert s2.linear_dir == 0.0
    assert s2.angular_dir == pytest.approx(-1.0)

    tracker.register_key_edge('d', False)
    s3 = tracker.snapshot(1.02, use_evdev_held=True)
    assert s3.linear_dir == 0.0
    assert s3.angular_dir == 0.0


def test_conflicting_keys_zero_output():
    """Simultaneous W+S zeros linear (and angular when configured)."""
    tracker = KeyboardStateTracker(zero_angular_on_linear_conflict=True)
    tracker.register_key_edge('w', True)
    tracker.register_key_edge('s', True)
    tracker.register_key_edge('a', True)

    s = tracker.snapshot(1.0, use_evdev_held=True)
    assert s.linear_conflict is True
    assert s.linear_dir == 0.0
    assert s.angular_dir == 0.0

    tracker_ang = KeyboardStateTracker()
    tracker_ang.register_key_edge('a', True)
    tracker_ang.register_key_edge('d', True)
    s_ang = tracker_ang.snapshot(1.0, use_evdev_held=True)
    assert s_ang.angular_conflict is True
    assert s_ang.angular_dir == 0.0


def test_space_clears_motion_and_speed_scaling_clamps():
    """Space clears all motion keys and +/- scale speed within bounds."""
    tracker = KeyboardStateTracker(
        initial_speed_scale=0.6,
        min_speed_scale=0.2,
        max_speed_scale=1.0,
        speed_step=0.2,
    )
    tracker.register_key_edge('w', True)
    tracker.register_key_edge('+', True)
    tracker.register_key_edge('+', True)
    tracker.register_key_edge('+', True)
    assert tracker.speed_scale == pytest.approx(1.0)

    tracker.register_key_edge('-', True)
    assert tracker.speed_scale == pytest.approx(0.8)

    tracker.register_key_edge('space', True)
    s = tracker.snapshot(1.0, use_evdev_held=True)
    assert s.emergency_stop_pressed is True
    assert s.linear_dir == 0.0
    assert s.active_keys == ()

    # One-shot stop edge consumed on next snapshot.
    s_next = tracker.snapshot(1.1, use_evdev_held=True)
    assert s_next.emergency_stop_pressed is False
