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

"""Unit tests for SafetyMonitor."""

from amr_keyboard_teleop.keyboard_logic import KeyboardCommandState
from amr_keyboard_teleop.safety_monitor import (
    SafetyConfig,
    SafetyMonitor,
    SafetyState,
)


def test_starts_disarmed_and_toggles_cleanly():
    """Node starts DISARMED, arms with E, and disarms with E or Space."""
    mon = SafetyMonitor()
    s0 = mon.update(KeyboardCommandState())
    assert s0.state == SafetyState.DISARMED
    assert s0.allow_motion is False

    s1 = mon.update(KeyboardCommandState(arm_toggle_pressed=True))
    assert s1.state == SafetyState.ARMED
    assert s1.allow_motion is True

    s2 = mon.update(KeyboardCommandState(emergency_stop_pressed=True))
    assert s2.state == SafetyState.DISARMED
    assert s2.allow_motion is False


def test_cannot_arm_with_keys_held():
    """Anti-runaway rejects arming while any movement key is active."""
    mon = SafetyMonitor()
    s = mon.update(
        KeyboardCommandState(arm_toggle_pressed=True, active_keys=('w',))
    )
    assert s.state == SafetyState.DISARMED
    assert s.allow_motion is False
    assert s.reason == 'arm_rejected_keys_active'


def test_fault_clears_to_disarmed_no_auto_resume():
    """After FAULT_STOP, next update returns DISARMED rather than ARMED."""
    mon = SafetyMonitor()
    mon.update(KeyboardCommandState(arm_toggle_pressed=True))
    f = mon.trigger_fault('keyboard_unavailable')
    assert f.state == SafetyState.FAULT_STOP
    assert f.allow_motion is False

    rec = mon.update(KeyboardCommandState())
    assert rec.state == SafetyState.DISARMED
    assert rec.allow_motion is False


def test_software_disabled_locks_zero():
    """software_enabled=False never allows motion."""
    mon = SafetyMonitor(SafetyConfig(software_enabled=False))
    s = mon.update(KeyboardCommandState(arm_toggle_pressed=True))
    assert s.state == SafetyState.DISARMED
    assert s.allow_motion is False
    assert s.reason == 'software_disabled'
