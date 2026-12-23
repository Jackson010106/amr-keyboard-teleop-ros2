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

"""Unit tests for VelocityMapper."""

from amr_keyboard_teleop.keyboard_logic import KeyboardCommandState
from amr_keyboard_teleop.velocity_mapper import (
    slew_limit,
    VelocityMapper,
    VelocityMapperConfig,
)
import pytest


def test_scaled_forward_and_turn_targets():
    """Targets respect speed_scale and separate forward/reverse caps."""
    mapper = VelocityMapper()
    fwd_right = mapper.compute_targets(
        KeyboardCommandState(linear_dir=1.0, angular_dir=-1.0, speed_scale=0.6)
    )
    assert fwd_right.linear_x == pytest.approx(0.15)
    assert fwd_right.angular_z == pytest.approx(-0.36)

    rev_left = mapper.compute_targets(
        KeyboardCommandState(linear_dir=-1.0, angular_dir=1.0, speed_scale=1.0)
    )
    assert rev_left.linear_x == pytest.approx(-0.15)
    assert rev_left.angular_z == pytest.approx(0.60)


def test_reverse_disabled():
    """reverse_enabled=False blocks negative linear velocity."""
    mapper = VelocityMapper(VelocityMapperConfig(reverse_enabled=False))
    cmd = mapper.compute_targets(KeyboardCommandState(linear_dir=-1.0, speed_scale=1.0))
    assert cmd.linear_x == 0.0


def test_slew_limit_and_reset():
    """Accel and decel respect separate limits; reset zeroes immediately."""
    assert slew_limit(0.0, 1.0, 0.4, 0.8, 0.5) == pytest.approx(0.2)
    assert slew_limit(1.0, 0.0, 0.4, 0.8, 0.5) == pytest.approx(0.6)

    mapper = VelocityMapper()
    cmd = mapper.update(
        KeyboardCommandState(linear_dir=1.0, angular_dir=1.0, speed_scale=1.0),
        dt=0.1,
    )
    assert 0.0 < cmd.linear_x < 0.25
    assert 0.0 < cmd.angular_z < 0.60

    mapper.reset()
    zero = mapper.update(KeyboardCommandState(speed_scale=1.0), dt=0.1)
    assert zero.linear_x == 0.0
    assert zero.angular_z == 0.0
