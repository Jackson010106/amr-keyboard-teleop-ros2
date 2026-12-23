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

"""Optional Linux evdev keyboard reader for true simultaneous multi-key hold."""

import select
from typing import List, Tuple


_EVDEV_KEY_MAP = {
    'KEY_W': 'w',
    'KEY_S': 's',
    'KEY_A': 'a',
    'KEY_D': 'd',
    'KEY_UP': 'up',
    'KEY_DOWN': 'down',
    'KEY_LEFT': 'left',
    'KEY_RIGHT': 'right',
    'KEY_E': 'e',
    'KEY_X': 'x',
    'KEY_SPACE': 'space',
    'KEY_EQUAL': '=',
    'KEY_KPPLUS': '+',
    'KEY_MINUS': '-',
    'KEY_KPMINUS': '-',
    'KEY_ENTER': 'enter',
}


class EvdevKeyboardReader:
    """Read exact KEY_DOWN / KEY_UP events via optional python3-evdev."""

    def __init__(self, device_path: str = '') -> None:
        """Store optional explicit /dev/input/event* path."""
        self._requested_path = device_path.strip()
        self._device = None
        self._evdev = None

    def start(self) -> Tuple[bool, str]:
        """Import evdev lazily and open the first matching keyboard device."""
        try:
            import evdev  # type: ignore[import-not-found]
        except ImportError:
            return (
                False,
                'python3-evdev is not installed. Use input_backend:=terminal '
                'or install python3-evdev.',
            )

        self._evdev = evdev
        if self._requested_path:
            try:
                self._device = evdev.InputDevice(self._requested_path)
                return (True, f'Opened evdev keyboard: {self._device.name} ({self._device.path})')
            except OSError as exc:
                return (False, f'Failed to open {self._requested_path}: {exc}')

        try:
            candidates = [evdev.InputDevice(path) for path in evdev.list_devices()]
        except OSError as exc:
            return (False, f'Failed to list /dev/input devices: {exc}')

        for dev in candidates:
            caps = dev.capabilities()
            keys = caps.get(evdev.ecodes.EV_KEY, [])
            if (
                evdev.ecodes.KEY_W in keys
                and evdev.ecodes.KEY_A in keys
                and evdev.ecodes.KEY_S in keys
                and evdev.ecodes.KEY_D in keys
                and evdev.ecodes.KEY_SPACE in keys
            ):
                self._device = dev
                return (True, f'Opened evdev keyboard: {dev.name} ({dev.path})')
            dev.close()

        return (
            False,
            'No readable keyboard device found under /dev/input/event*. '
            'Verify the keyboard receiver is attached and user is in the input group.',
        )

    def read_edges(self) -> Tuple[List[Tuple[str, bool]], bool]:
        """Return ([(key_name, pressed), ...], disconnected)."""
        if self._device is None or self._evdev is None:
            return ([], True)

        events: List[Tuple[str, bool]] = []
        try:
            ready, _, _ = select.select([self._device.fd], [], [], 0.0)
            if not ready:
                return ([], False)
            for ev in self._device.read():
                if ev.type != self._evdev.ecodes.EV_KEY:
                    continue
                if ev.value not in (0, 1):
                    # Ignore repeat (2); pressed state stays latched until release (0).
                    continue
                code_name = self._evdev.ecodes.KEY.get(ev.code)
                if isinstance(code_name, list):
                    code_name = code_name[0]
                mapped = _EVDEV_KEY_MAP.get(str(code_name))
                if mapped is not None:
                    events.append((mapped, ev.value == 1))
            return (events, False)
        except OSError:
            return ([], True)

    def close(self) -> None:
        """Close the evdev device safely."""
        if self._device is not None:
            try:
                self._device.close()
            except OSError:
                pass
            self._device = None
