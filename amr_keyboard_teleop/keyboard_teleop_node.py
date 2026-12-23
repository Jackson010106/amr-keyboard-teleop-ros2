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

"""Main ROS 2 Jazzy node for wireless keyboard AMR teleoperation."""

import signal
import sys
import time
from typing import Optional

from amr_keyboard_teleop.evdev_reader import EvdevKeyboardReader
from amr_keyboard_teleop.keyboard_logic import (
    KeyboardCommandState,
    KeyboardStateTracker,
)
from amr_keyboard_teleop.motor_interface import MotorInterface
from amr_keyboard_teleop.safety_monitor import (
    SafetyConfig,
    SafetyMonitor,
    SafetyState,
)
from amr_keyboard_teleop.terminal_reader import TerminalKeyboardReader
from amr_keyboard_teleop.velocity_mapper import (
    VelocityCommand,
    VelocityMapper,
    VelocityMapperConfig,
)
import rclpy
from rclpy.node import Node


class AmrKeyboardTeleopNode(Node):
    """Read wireless keyboard input and publish safe TwistStamped commands."""

    def __init__(self) -> None:
        """Declare parameters, open input backend, and start control loop."""
        super().__init__('amr_keyboard_teleop_node')
        self._declare_parameters()

        test_mode = bool(self.get_parameter('test_mode').value)
        command_topic = str(self.get_parameter('command_topic').value)
        test_command_topic = str(self.get_parameter('test_command_topic').value)
        command_msg_type = str(self.get_parameter('command_msg_type').value)
        command_frame_id = str(self.get_parameter('command_frame_id').value)
        publish_rate_hz = max(1.0, float(self.get_parameter('publish_rate_hz').value))
        self._immediate_zero_on_disable = bool(
            self.get_parameter('immediate_zero_on_disable').value
        )
        self._backend_name = str(self.get_parameter('input_backend').value).strip().lower()
        evdev_path = str(self.get_parameter('evdev_device_path').value)

        self._tracker = KeyboardStateTracker(
            arm_toggle_key=str(self.get_parameter('keys.arm_toggle').value),
            stop_key=str(self.get_parameter('keys.stop').value),
            quit_key=str(self.get_parameter('keys.quit').value),
            initial_speed_scale=float(self.get_parameter('initial_speed_scale').value),
            min_speed_scale=float(self.get_parameter('min_speed_scale').value),
            max_speed_scale=float(self.get_parameter('max_speed_scale').value),
            speed_step=float(self.get_parameter('speed_step').value),
            key_release_timeout_sec=float(
                self.get_parameter('key_release_timeout_sec').value
            ),
            zero_angular_on_linear_conflict=bool(
                self.get_parameter('zero_angular_on_conflict').value
            ),
        )

        self._mapper = VelocityMapper(
            VelocityMapperConfig(
                max_forward_speed=float(self.get_parameter('max_forward_speed').value),
                max_reverse_speed=float(self.get_parameter('max_reverse_speed').value),
                max_angular_velocity=float(
                    self.get_parameter('max_angular_velocity').value
                ),
                linear_accel_limit=float(self.get_parameter('linear_accel_limit').value),
                linear_decel_limit=float(self.get_parameter('linear_decel_limit').value),
                angular_accel_limit=float(self.get_parameter('angular_accel_limit').value),
                angular_decel_limit=float(self.get_parameter('angular_decel_limit').value),
                reverse_enabled=bool(self.get_parameter('reverse_enabled').value),
                invert_steering_in_reverse=bool(
                    self.get_parameter('invert_steering_in_reverse').value
                ),
            )
        )

        self._safety = SafetyMonitor(
            SafetyConfig(
                software_enabled=bool(self.get_parameter('software_enabled').value),
                require_keys_released_to_arm=bool(
                    self.get_parameter('require_keys_released_to_arm').value
                ),
            )
        )

        self._motor = MotorInterface(
            node=self,
            command_topic=command_topic,
            test_command_topic=test_command_topic,
            test_mode=test_mode,
            command_msg_type=command_msg_type,
            command_frame_id=command_frame_id,
        )

        self._terminal_reader: Optional[TerminalKeyboardReader] = None
        self._evdev_reader: Optional[EvdevKeyboardReader] = None
        self._use_evdev = self._backend_name == 'evdev'
        self._input_ready = False
        self.quit_requested = False

        self._setup_input_backend(evdev_path)

        self._last_tick_time = time.monotonic()
        self._last_state: Optional[SafetyState] = None
        self._last_reason = ''
        self._last_status_print = 0.0
        self._interactive_status = sys.stdout.isatty() and not self._use_evdev

        self._motor.publish_zero()
        self._timer = self.create_timer(1.0 / publish_rate_hz, self._control_tick)

        mode_label = 'TEST_MODE (isolated)' if test_mode else 'HARDWARE_MODE'
        self.get_logger().info(
            f'amr_keyboard_teleop_node started in {mode_label} | '
            f'backend={self._backend_name} | '
            f'output_topic={self._motor.active_topic} ({command_msg_type}) | '
            f'state={self._safety.state.value}'
        )
        if self._input_ready:
            self.get_logger().info(
                'Controls: E=Arm/Disarm | W/S or Up/Down=Fwd/Rev | '
                'A/D or Left/Right=Turn | Space=STOP+Disarm | '
                '+/-=Speed | X or Ctrl+C=Quit'
            )

    def _setup_input_backend(self, evdev_path: str) -> None:
        """Open either terminal or optional evdev keyboard reader."""
        if self._use_evdev:
            reader = EvdevKeyboardReader(device_path=evdev_path)
            ok, msg = reader.start()
            if ok:
                self._evdev_reader = reader
                self._input_ready = True
                self.get_logger().info(msg)
            else:
                self.get_logger().error(msg)
            return

        reader = TerminalKeyboardReader()
        if reader.start():
            self._terminal_reader = reader
            self._input_ready = True
        else:
            self.get_logger().warning(
                'stdin is not an interactive TTY; staying safely DISARMED. '
                'Run directly with `ros2 run amr_keyboard_teleop keyboard_teleop_node` '
                'or configure input_backend:=evdev.'
            )

    def _declare_parameters(self) -> None:
        """Declare all YAML-configurable parameters with safe defaults."""
        defaults = {
            'test_mode': True,
            'command_topic': '/cmd_vel_stamped',
            'test_command_topic': '/teleop/cmd_vel_test',
            'command_msg_type': 'twist_stamped',
            'command_frame_id': 'base_footprint',
            'publish_rate_hz': 20.0,
            'input_backend': 'terminal',
            'evdev_device_path': '',
            'keys.arm_toggle': 'e',
            'keys.stop': 'space',
            'keys.quit': 'x',
            'max_forward_speed': 0.25,
            'max_reverse_speed': 0.15,
            'max_angular_velocity': 0.60,
            'initial_speed_scale': 0.6,
            'min_speed_scale': 0.2,
            'max_speed_scale': 1.0,
            'speed_step': 0.1,
            'key_release_timeout_sec': 0.60,
            'linear_accel_limit': 0.40,
            'linear_decel_limit': 0.80,
            'angular_accel_limit': 1.00,
            'angular_decel_limit': 2.00,
            'software_enabled': True,
            'reverse_enabled': True,
            'invert_steering_in_reverse': False,
            'zero_angular_on_conflict': True,
            'immediate_zero_on_disable': True,
            'require_keys_released_to_arm': True,
        }
        for name, value in defaults.items():
            self.declare_parameter(name, value)

    def _poll_inputs(self, now: float) -> bool:
        """Poll active keyboard backend; return False on device disconnect."""
        if not self._input_ready:
            return False

        if self._use_evdev and self._evdev_reader is not None:
            edges, disconnected = self._evdev_reader.read_edges()
            if disconnected:
                self._input_ready = False
                self._tracker.clear_motion_keys()
                self._tracker.clear_pending_events()
                return False
            for key, pressed in edges:
                self._tracker.register_key_edge(key, pressed)
            return True

        if self._terminal_reader is not None:
            for key in self._terminal_reader.read_keys(0.0):
                if key == 'ctrl_c':
                    self.quit_requested = True
                    self._tracker.clear_motion_keys()
                    return True
                self._tracker.register_key_tap(key, now)
            return True

        return False

    def _control_tick(self) -> None:
        """Poll keys, run safety FSM, and publish velocity or safe zero."""
        now = time.monotonic()
        dt = max(0.0, min(0.5, now - self._last_tick_time))
        self._last_tick_time = now

        input_ok = self._poll_inputs(now)
        if not input_ok:
            status = self._safety.trigger_fault('keyboard_unavailable')
            cmd_state = KeyboardCommandState(speed_scale=self._tracker.speed_scale)
        else:
            cmd_state = self._tracker.snapshot(now, use_evdev_held=self._use_evdev)
            if cmd_state.quit_requested:
                self.quit_requested = True
            status = self._safety.update(cmd_state)

        if status.state != self._last_state or (
            status.reason == 'arm_rejected_keys_active'
            and status.reason != self._last_reason
        ):
            msg = f'Safety state: {status.state.value} ({status.reason})'
            if (
                status.state == SafetyState.FAULT_STOP
                or status.reason == 'arm_rejected_keys_active'
            ):
                self.get_logger().warning(msg)
            else:
                self.get_logger().info(msg)
            self._last_state = status.state
            self._last_reason = status.reason

        if status.allow_motion and input_ok and not self.quit_requested:
            cmd = self._mapper.update(cmd_state, dt)
        elif self._immediate_zero_on_disable or status.state == SafetyState.FAULT_STOP:
            self._mapper.reset()
            cmd = VelocityCommand(0.0, 0.0)
        else:
            idle_state = KeyboardCommandState(speed_scale=cmd_state.speed_scale)
            cmd = self._mapper.update(idle_state, dt)

        self._motor.publish(cmd)

        if self._interactive_status and (now - self._last_status_print) >= 0.2:
            self._last_status_print = now
            keys_str = '+'.join(cmd_state.active_keys) if cmd_state.active_keys else 'none'
            sys.stdout.write(
                f'\r[{status.state.value:8s}] '
                f'vx={cmd.linear_x:+.3f} m/s  wz={cmd.angular_z:+.3f} rad/s  '
                f'scale={int(round(cmd_state.speed_scale * 100)):3d}%  '
                f'keys={keys_str:<12s}'
            )
            sys.stdout.flush()

    def safe_shutdown(self) -> None:
        """Restore input device, disarm, and publish repeated zero commands."""
        self._safety.force_disarm('node_shutdown')
        self._tracker.clear_motion_keys()
        self._mapper.reset()
        for _ in range(3):
            try:
                self._motor.publish_zero()
            except Exception:
                break
        if self._terminal_reader is not None:
            self._terminal_reader.close()
            self._terminal_reader = None
        if self._evdev_reader is not None:
            self._evdev_reader.close()
            self._evdev_reader = None
        if self._interactive_status:
            sys.stdout.write('\n')
            sys.stdout.flush()


def main(args=None) -> None:
    """Entry point for the keyboard_teleop_node ROS 2 executable."""
    rclpy.init(args=args)
    node = AmrKeyboardTeleopNode()

    stop_requested = False

    def _signal_handler(_signum, _frame) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        while rclpy.ok() and not stop_requested and not node.quit_requested:
            rclpy.spin_once(node, timeout_sec=0.05)
    except KeyboardInterrupt:
        pass
    finally:
        node.safe_shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
