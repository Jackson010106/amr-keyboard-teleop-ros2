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

"""Unit tests for terminal escape-sequence decoding."""

from amr_keyboard_teleop.terminal_reader import decode_terminal_bytes


def test_decode_wasd_arrows_and_special_keys():
    """Decode arrow escape sequences, WASD, space, and Ctrl+C cleanly."""
    assert decode_terminal_bytes('W\x1b[A\x1b[B\x1b[C\x1b[D \x03') == [
        'w',
        'up',
        'down',
        'right',
        'left',
        'space',
        'ctrl_c',
    ]
    assert decode_terminal_bytes('e+-x') == ['e', '+', '-', 'x']
