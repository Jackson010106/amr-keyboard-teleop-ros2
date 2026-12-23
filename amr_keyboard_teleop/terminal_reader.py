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

"""Non-blocking terminal keyboard reader supporting WASD and arrow keys."""

import os
import select
import sys
import termios
import tty
from typing import List, Optional


_ESCAPE_MAP = {
    '\x1b[A': 'up',
    '\x1b[B': 'down',
    '\x1b[C': 'right',
    '\x1b[D': 'left',
    '\x1bOA': 'up',
    '\x1bOB': 'down',
    '\x1bOC': 'right',
    '\x1bOD': 'left',
}


def decode_terminal_bytes(data: str) -> List[str]:
    """Decode raw terminal input characters into normalized key names."""
    keys: List[str] = []
    i = 0
    length = len(data)
    while i < length:
        ch = data[i]
        if ch == '\x1b' and i + 2 < length:
            seq = data[i:i + 3]
            mapped = _ESCAPE_MAP.get(seq)
            if mapped is not None:
                keys.append(mapped)
                i += 3
                continue
        if ch == ' ':
            keys.append('space')
        elif ch == '\x03':
            keys.append('ctrl_c')
        elif ch in ('\r', '\n'):
            keys.append('enter')
        else:
            keys.append(ch.lower())
        i += 1
    return keys


class TerminalKeyboardReader:
    """Put stdin into cbreak mode and poll keys without blocking."""

    def __init__(self) -> None:
        """Initialize reader without modifying terminal state until start()."""
        self._fd: Optional[int] = None
        self._orig_attrs = None
        self.is_tty = sys.stdin.isatty()

    def start(self) -> bool:
        """Configure terminal for immediate single-key reads."""
        if not self.is_tty:
            return False
        try:
            self._fd = sys.stdin.fileno()
            self._orig_attrs = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
            return True
        except (OSError, termios.error):
            self._fd = None
            self._orig_attrs = None
            return False

    def read_keys(self, timeout_sec: float = 0.0) -> List[str]:
        """Read and decode all currently available terminal key events."""
        if self._fd is None:
            return []
        try:
            ready, _, _ = select.select([self._fd], [], [], timeout_sec)
            if not ready:
                return []
            raw = os.read(self._fd, 64)
            if not raw:
                return []
            return decode_terminal_bytes(raw.decode('utf-8', errors='ignore'))
        except (OSError, ValueError):
            return []

    def close(self) -> None:
        """Restore original terminal attributes safely."""
        if self._fd is not None and self._orig_attrs is not None:
            try:
                termios.tcsetattr(self._fd, termios.TCSADRAIN, self._orig_attrs)
            except (OSError, termios.error):
                pass
        self._fd = None
        self._orig_attrs = None
