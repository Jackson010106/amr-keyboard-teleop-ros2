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

"""Software safety state machine for keyboard teleoperation (no E-stop)."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from amr_keyboard_teleop.keyboard_logic import KeyboardCommandState


class SafetyState(Enum):
    """Operational safety states."""

    DISARMED = 'DISARMED'
    ARMED = 'ARMED'
    FAULT_STOP = 'FAULT_STOP'


@dataclass(frozen=True)
class SafetyConfig:
    """Master enable and arming interlock configuration."""

    software_enabled: bool = True
    require_keys_released_to_arm: bool = True


@dataclass(frozen=True)
class SafetyStatus:
    """Output of one safety monitor evaluation."""

    state: SafetyState
    allow_motion: bool
    reason: str


class SafetyMonitor:
    """Enforce startup disarm, Space instant kill, and anti-runaway arming."""

    def __init__(self, config: Optional[SafetyConfig] = None) -> None:
        """Start safely in DISARMED state."""
        self.config = config or SafetyConfig()
        self.state = SafetyState.DISARMED

    def force_disarm(self, reason: str = 'forced_disarm') -> SafetyStatus:
        """Immediately transition into DISARMED."""
        self.state = SafetyState.DISARMED
        return SafetyStatus(state=self.state, allow_motion=False, reason=reason)

    def trigger_fault(self, reason: str = 'input_fault') -> SafetyStatus:
        """Transition into FAULT_STOP until deliberate recovery."""
        self.state = SafetyState.FAULT_STOP
        return SafetyStatus(state=self.state, allow_motion=False, reason=reason)

    def update(self, cmd_state: KeyboardCommandState) -> SafetyStatus:
        """Evaluate current keyboard command state and transition safety FSM."""
        cfg = self.config
        if not cfg.software_enabled:
            self.state = SafetyState.DISARMED
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='software_disabled',
            )

        if cmd_state.quit_requested:
            self.state = SafetyState.DISARMED
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='quit_requested',
            )

        if cmd_state.emergency_stop_pressed:
            self.state = SafetyState.DISARMED
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='emergency_stop_space',
            )

        if self.state == SafetyState.FAULT_STOP:
            self.state = SafetyState.DISARMED
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='fault_cleared_disarmed',
            )

        if self.state == SafetyState.DISARMED:
            if cmd_state.arm_toggle_pressed:
                if cfg.require_keys_released_to_arm and cmd_state.active_keys:
                    return SafetyStatus(
                        state=self.state,
                        allow_motion=False,
                        reason='arm_rejected_keys_active',
                    )
                self.state = SafetyState.ARMED
                return SafetyStatus(
                    state=self.state,
                    allow_motion=True,
                    reason='armed',
                )
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='disarmed',
            )

        # ARMED state
        if cmd_state.arm_toggle_pressed:
            self.state = SafetyState.DISARMED
            return SafetyStatus(
                state=self.state,
                allow_motion=False,
                reason='disarmed_by_toggle',
            )

        return SafetyStatus(
            state=self.state,
            allow_motion=True,
            reason='armed',
        )
