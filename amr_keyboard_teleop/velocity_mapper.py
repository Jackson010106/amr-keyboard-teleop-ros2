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

"""Velocity scaling and accel/decel slew-rate limiting for keyboard drive."""

from dataclasses import dataclass
import math
from typing import Optional

from amr_keyboard_teleop.keyboard_logic import KeyboardCommandState


@dataclass(frozen=True)
class VelocityMapperConfig:
    """Velocity caps and acceleration limits."""

    max_forward_speed: float = 0.25
    max_reverse_speed: float = 0.15
    max_angular_velocity: float = 0.60
    linear_accel_limit: float = 0.40
    linear_decel_limit: float = 0.80
    angular_accel_limit: float = 1.00
    angular_decel_limit: float = 2.00
    reverse_enabled: bool = True
    invert_steering_in_reverse: bool = False


@dataclass(frozen=True)
class VelocityCommand:
    """Differential-drive velocity command (lateral velocity locked to 0)."""

    linear_x: float = 0.0
    angular_z: float = 0.0


def slew_limit(
    current: float,
    target: float,
    accel_limit: float,
    decel_limit: float,
    dt: float,
) -> float:
    """Limit velocity rate of change using separate accel and decel limits."""
    if dt <= 0.0 or not math.isfinite(dt):
        return current
    if not math.isfinite(target):
        return 0.0

    accelerating = (
        abs(target) > abs(current)
        and (math.isclose(current, 0.0, abs_tol=1e-9) or current * target > 0.0)
    )
    limit = accel_limit if accelerating else decel_limit
    if limit <= 0.0:
        return target

    max_delta = limit * dt
    delta = target - current
    if abs(delta) <= max_delta:
        return target
    return current + math.copysign(max_delta, delta)


class VelocityMapper:
    """Convert keyboard directional state into safe ramped velocity commands."""

    def __init__(self, config: Optional[VelocityMapperConfig] = None) -> None:
        """Initialize mapper with zeroed velocity state."""
        self.config = config or VelocityMapperConfig()
        self._current_linear = 0.0
        self._current_angular = 0.0

    def reset(self) -> None:
        """Immediately zero internal velocity state."""
        self._current_linear = 0.0
        self._current_angular = 0.0

    def compute_targets(self, state: KeyboardCommandState) -> VelocityCommand:
        """Compute non-ramped target velocity from keyboard state."""
        cfg = self.config
        scale = max(0.0, min(1.0, state.speed_scale))

        if state.linear_dir > 0.0:
            target_linear = state.linear_dir * cfg.max_forward_speed * scale
        elif state.linear_dir < 0.0 and cfg.reverse_enabled:
            target_linear = state.linear_dir * cfg.max_reverse_speed * scale
        else:
            target_linear = 0.0

        ang_dir = state.angular_dir
        if cfg.invert_steering_in_reverse and target_linear < 0.0:
            ang_dir = -ang_dir
        target_angular = ang_dir * cfg.max_angular_velocity * scale
        return VelocityCommand(linear_x=target_linear, angular_z=target_angular)

    def update(self, state: KeyboardCommandState, dt: float) -> VelocityCommand:
        """Compute slew-rate-limited velocity command."""
        cfg = self.config
        target = self.compute_targets(state)

        self._current_linear = slew_limit(
            self._current_linear,
            target.linear_x,
            cfg.linear_accel_limit,
            cfg.linear_decel_limit,
            dt,
        )
        self._current_angular = slew_limit(
            self._current_angular,
            target.angular_z,
            cfg.angular_accel_limit,
            cfg.angular_decel_limit,
            dt,
        )

        lin = max(-cfg.max_reverse_speed, min(cfg.max_forward_speed, self._current_linear))
        ang = max(-cfg.max_angular_velocity, min(cfg.max_angular_velocity, self._current_angular))
        return VelocityCommand(linear_x=lin, angular_z=ang)
