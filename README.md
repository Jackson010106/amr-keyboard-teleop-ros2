# AMR Wireless Keyboard Teleoperation (`amr_keyboard_teleop`)

Standalone **ROS 2 Jazzy** wireless keyboard teleoperation package for an AMR running on **Raspberry Pi 5 · Ubuntu 24.04 · ROS 2 Jazzy** (`ros2gobot` / DDSM115 via `ros2_control`).

> **Hardware Safety Warning:** There is currently **no physical emergency stop (E-stop)** button on this robot. Software safety protections (`DISARMED` startup, `E` arm/disarm toggle, `Space` instant stop & disarm, auto-stop on key release, zero-on-exit) **do not replace a physical E-stop** that cuts motor power. Always keep drive wheels lifted off the ground for initial tests.

---

## Key Controls

| Key | Action |
|---|---|
| **`E`** | Toggle **Arm / Disarm** *(refuses to arm if a movement key is active)* |
| **`W`** / **`↑`** | Forward |
| **`S`** / **`↓`** | Reverse |
| **`A`** / **`←`** | Turn Left (`+angular.z`, REP-103) |
| **`D`** / **`→`** | Turn Right (`-angular.z`, REP-103) |
| **`Space`** | **Instant zero velocity + DISARM** |
| **`+` / `=`** and **`-`** | Increase / decrease speed scale (`20%`–`100%`, starts at **`60%`**) |
| **`X`** or **`Ctrl+C`** | Clean exit (restores terminal, sends zero velocity) |

### Two Input Backends
1. **`terminal` (default):** Zero extra dependencies; works locally on the Pi **and** over SSH. Auto-stops after `key_release_timeout_sec` (`0.60 s`) once you release a key. Run directly with `ros2 run` so stdin is interactive.
2. **`evdev` (optional):** True Linux hardware `KEY_DOWN` / `KEY_UP` events for **instant multi-key driving (`W+D`, `W+A`, `S+D`, `S+A`)** and instant stop on release. Requires `python3-evdev` and membership in the `input` group on the Pi.

---

## Verified AMR Interface (`ros2gobot` / DDSM115)

| Setting | Verified Value |
|---|---|
| Command topic | `/cmd_vel_stamped` |
| Message type | `geometry_msgs/msg/TwistStamped` (`command_frame_id: "base_footprint"`) |
| RMW middleware | `rmw_cyclonedds_cpp` (must match the running robot stack) |
| Controller limits | Linear `±1.0 m/s` (`±0.4 m/s²`), Angular `±2.0 rad/s` (`±1.0 rad/s²`) |
| Default safe caps | Forward `0.25 m/s`, Reverse `0.15 m/s`, Angular `0.60 rad/s` (starts at `60%`) |
| IMU required? | **No** — BNO086 is not needed for basic manual teleop |
| Extra ROS apt deps | **None** — uses standard ROS 2 Jazzy packages already installed on Pi 5 |

---

## Raspberry Pi 5 Isolated Deployment

> Never clone or build inside `~/ros2gobot`, `~/bno086_ws`, or `~/rplidar_ws`, and never modify existing configs, `.bashrc`, `.profile`, or `systemd` services.

```bash
# 1. Check target path does not already exist
ls -la ~/amr_keyboard_teleop_ws 2>&1

# 2. Create isolated workspace and clone
source /opt/ros/jazzy/setup.bash
mkdir -p ~/amr_keyboard_teleop_ws/src
cd ~/amr_keyboard_teleop_ws/src
git clone https://github.com/Jackson010106/amr-keyboard-teleop-ros2.git

# 3. Build in the isolated workspace (no extra ROS packages required)
cd ~/amr_keyboard_teleop_ws
colcon build --symlink-install
source ~/amr_keyboard_teleop_ws/install/setup.bash
```

### Run Dry-Run First (`test_mode:=true` — publishes ONLY to `/teleop/cmd_vel_test`)
```bash
source /opt/ros/jazzy/setup.bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
source ~/amr_keyboard_teleop_ws/install/setup.bash
ros2 run amr_keyboard_teleop keyboard_teleop_node --ros-args --params-file ~/amr_keyboard_teleop_ws/install/amr_keyboard_teleop/share/amr_keyboard_teleop/config/keyboard_teleop.yaml
```
In another terminal:
```bash
source /opt/ros/jazzy/setup.bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
ros2 topic echo /teleop/cmd_vel_test
```

### Controlled Hardware Test (`test_mode:=false` — Wheels Lifted Off Ground!)
With your existing `ros2gobot` DDSM115 stack running in its own terminal/service:
```bash
source /opt/ros/jazzy/setup.bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
source ~/amr_keyboard_teleop_ws/install/setup.bash
ros2 run amr_keyboard_teleop keyboard_teleop_node --ros-args --params-file ~/amr_keyboard_teleop_ws/install/amr_keyboard_teleop/share/amr_keyboard_teleop/config/keyboard_teleop.yaml -p test_mode:=false
```

### Optional: True Simultaneous Multi-Key Hold (`evdev` Backend)
Only if you want simultaneous `W+D` / `S+A` hardware key tracking on the Pi:
```bash
sudo apt install python3-evdev
# Ensure your user can read /dev/input/event* (input group), then:
ros2 launch amr_keyboard_teleop keyboard_teleop.launch.py test_mode:=true input_backend:=evdev
```

---

## Git Updates & Rollback
```bash
cd ~/amr_keyboard_teleop_ws/src/amr-keyboard-teleop-ros2
git status
git pull --ff-only
cd ~/amr_keyboard_teleop_ws && colcon build --symlink-install
```
Rollback (when `git status` is clean): `git checkout <commit-or-tag>` and rebuild.

---

## Troubleshooting
- **`stdin is not an interactive TTY`:** Run with `ros2 run amr_keyboard_teleop keyboard_teleop_node ...` instead of `ros2 launch` when using `terminal` mode, or switch to `input_backend:=evdev`.
- **Motors don't respond when `test_mode:=false`:** Verify `ros2 topic list -t | grep cmd_vel` shows `/cmd_vel_stamped [geometry_msgs/msg/TwistStamped]`, confirm `export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` is set, and confirm you pressed **`E`** to arm (`[ARMED]`).
- **Stays `[DISARMED]` when pressing `E`:** Release all movement keys first (anti-runaway interlock).
