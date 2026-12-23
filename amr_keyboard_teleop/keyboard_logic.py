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

"""Key-state tracking, conflict rejection, and speed-step control."""

from dataclasses import dataclass
from typing import Dict, Optional, Set


FORWARD_KEYS = frozenset({'w', 'up'})
REVERSE_KEYS = frozenset({'s', 'down'})
LEFT_KEYS = frozenset({'a', 'left'})
RIGHT_KEYS = frozenset({'d', 'right'})


@dataclass(frozen=True)
class KeyboardCommandState:
    """Normalized directional intent extracted from active keyboard keys."""

    forward: bool = False
    reverse: bool = False
    turn_left: bool = False
    turn_right: bool = False
    linear_conflict: bool = False
    angular_conflict: bool = False
    linear_dir: float = 0.0
    angular_dir: float = 0.0
    speed_scale: float = 1.0
    arm_toggle_pressed: bool = False
    emergency_stop_pressed: bool = False
    quit_requested: bool = False
    active_keys: tuple = ()


class KeyboardStateTracker:
    """Track held or recently-repeated keys with conflict and timeout safety."""

    def __init__(
        self,
        arm_toggle_key: str = 'e',
        stop_key: str = 'space',
        quit_key: str = 'x',
        speed_up_keys: Optional[Set[str]] = None,
        speed_down_keys: Optional[Set[str]] = None,
        initial_speed_scale: float = 0.6,
        min_speed_scale: float = 0.2,
        max_speed_scale: float = 1.0,
        speed_step: float = 0.1,
        key_release_timeout_sec: float = 0.60,
        zero_angular_on_linear_conflict: bool = True,
    ) -> None:
        """Initialize the key tracker with configurable bindings and scaling."""
        self.arm_toggle_key = arm_toggle_key.lower()
        self.stop_key = stop_key.lower()
        self.quit_key = quit_key.lower()
        self.speed_up_keys = {k.lower() for k in (speed_up_keys or {'+', '='})}
        self.speed_down_keys = {k.lower() for k in (speed_down_keys or {'-', '_'})}
        self.min_speed_scale = max(0.05, min(1.0, float(min_speed_scale)))
        self.max_speed_scale = max(self.min_speed_scale, min(1.0, float(max_speed_scale)))
        self.speed_step = max(0.01, float(speed_step))
        self.speed_scale = self._clamp(
            float(initial_speed_scale),
            self.min_speed_scale,
            self.max_speed_scale,
        )
        self.key_release_timeout_sec = max(0.05, float(key_release_timeout_sec))
        self.zero_angular_on_linear_conflict = bool(zero_angular_on_linear_conflict)

        # Used by terminal backend (timestamped auto-release on silence).
        self._last_seen: Dict[str, float] = {}
        # Used by evdev backend (exact hardware press/release set).
        self._held_keys: Set[str] = set()
        # One-shot event latches consumed once per control tick.
        self._pending_arm_toggle = False
        self._pending_stop = False
        self._pending_quit = False

    def clear_motion_keys(self) -> None:
        """Clear all active directional key states immediately."""
        self._last_seen.clear()
        self._held_keys.clear()

    def clear_pending_events(self) -> None:
        """Clear latched arm/stop edge events (e.g., on fault)."""
        self._pending_arm_toggle = False
        self._pending_stop = False

    def register_key_tap(self, key: str, now_sec: float) -> None:
        """Handle a key event from a terminal backend (press/repeat stream)."""
        k = key.lower()
        if self._handle_control_key(k):
            return
        if k in FORWARD_KEYS | REVERSE_KEYS | LEFT_KEYS | RIGHT_KEYS:
            self._last_seen[k] = now_sec

    def register_key_edge(self, key: str, pressed: bool) -> None:
        """Handle an exact press (True) or release (False) event from evdev."""
        k = key.lower()
        if pressed:
            if self._handle_control_key(k):
                return
            if k in FORWARD_KEYS | REVERSE_KEYS | LEFT_KEYS | RIGHT_KEYS:
                self._held_keys.add(k)
        else:
            self._held_keys.discard(k)

    def snapshot(self, now_sec: float, use_evdev_held: bool = False) -> KeyboardCommandState:
        """Compute current directional intent and consume one-shot control edges."""
        if use_evdev_held:
            active = set(self._held_keys)
        else:
            expired = [
                k for k, ts in self._last_seen.items()
                if (now_sec - ts) > self.key_release_timeout_sec or (now_sec - ts) < 0.0
            ]
            for k in expired:
                del self._last_seen[k]
            active = set(self._last_seen.keys())

        fwd = bool(active & FORWARD_KEYS)
        rev = bool(active & REVERSE_KEYS)
        left = bool(active & LEFT_KEYS)
        right = bool(active & RIGHT_KEYS)

        linear_conflict = fwd and rev
        angular_conflict = left and right

        if linear_conflict:
            linear_dir = 0.0
        elif fwd:
            linear_dir = 1.0
        elif rev:
            linear_dir = -1.0
        else:
            linear_dir = 0.0

        if angular_conflict or (linear_conflict and self.zero_angular_on_linear_conflict):
            angular_dir = 0.0
        elif left:
            angular_dir = 1.0  # ROS REP-103: +angular.z = CCW / turn left
        elif right:
            angular_dir = -1.0  # ROS REP-103: -angular.z = CW / turn right
        else:
            angular_dir = 0.0

        arm_pressed = self._pending_arm_toggle
        stop_pressed = self._pending_stop
        quit_req = self._pending_quit
        self._pending_arm_toggle = False
        self._pending_stop = False

        if stop_pressed or quit_req:
            self.clear_motion_keys()
            linear_dir = 0.0
            angular_dir = 0.0

        return KeyboardCommandState(
            forward=fwd,
            reverse=rev,
            turn_left=left,
            turn_right=right,
            linear_conflict=linear_conflict,
            angular_conflict=angular_conflict,
            linear_dir=linear_dir,
            angular_dir=angular_dir,
            speed_scale=self.speed_scale,
            arm_toggle_pressed=arm_pressed,
            emergency_stop_pressed=stop_pressed,
            quit_requested=quit_req,
            active_keys=tuple(sorted(active)),
        )

    def _handle_control_key(self, key: str) -> bool:
        """Consume one-shot control keys; return True if key was handled."""
        if key == self.stop_key:
            self._pending_stop = True
            self.clear_motion_keys()
            return True
        if key == self.arm_toggle_key:
            self._pending_arm_toggle = True
            return True
        if key == self.quit_key:
            self._pending_quit = True
            self.clear_motion_keys()
            return True
        if key in self.speed_up_keys:
            self.speed_scale = self._clamp(
                round(self.speed_scale + self.speed_step, 4),
                self.min_speed_scale,
                self.max_speed_scale,
            )
            return True
        if key in self.speed_down_keys:
            self.speed_scale = self._clamp(
                round(self.speed_scale - self.speed_step, 4),
                self.min_speed_scale,
                self.max_speed_scale,
            )
            return True
        return False

    @staticmethod
    def _clamp(val: float, low: float, high: float) -> float:
        """Clamp val to [low, high]."""
        return max(low, min(high, val))
