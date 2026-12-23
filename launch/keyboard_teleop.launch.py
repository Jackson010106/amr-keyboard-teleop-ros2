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

"""Launch file for amr_keyboard_teleop_node (best used with evdev backend)."""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _build_node(context):
    """Build amr_keyboard_teleop_node with optional launch overrides."""
    config_file = LaunchConfiguration('config_file').perform(context)
    test_mode_raw = LaunchConfiguration('test_mode').perform(context).strip().lower()
    test_mode = test_mode_raw in ('true', '1', 'yes')
    input_backend = LaunchConfiguration('input_backend').perform(context).strip()
    command_topic = LaunchConfiguration('command_topic').perform(context).strip()

    overrides = {'test_mode': test_mode}
    if input_backend:
        overrides['input_backend'] = input_backend
    if command_topic:
        overrides['command_topic'] = command_topic

    return [
        Node(
            package='amr_keyboard_teleop',
            executable='keyboard_teleop_node',
            name='amr_keyboard_teleop_node',
            output='screen',
            emulate_tty=True,
            parameters=[config_file, overrides],
        )
    ]


def generate_launch_description() -> LaunchDescription:
    """Create launch description for wireless keyboard AMR teleoperation."""
    pkg_share = get_package_share_directory('amr_keyboard_teleop')
    default_config = os.path.join(pkg_share, 'config', 'keyboard_teleop.yaml')

    return LaunchDescription([
        DeclareLaunchArgument(
            'config_file',
            default_value=default_config,
            description='Path to keyboard teleoperation YAML config file.',
        ),
        DeclareLaunchArgument(
            'test_mode',
            default_value='true',
            description='Publish only to test_command_topic when true.',
        ),
        DeclareLaunchArgument(
            'input_backend',
            default_value='',
            description='Optional override: "terminal" or "evdev".',
        ),
        DeclareLaunchArgument(
            'command_topic',
            default_value='',
            description='Optional override for command_topic when test_mode=false.',
        ),
        OpaqueFunction(function=_build_node),
    ])
