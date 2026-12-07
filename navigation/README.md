# navigation/ — Member 2: Path Planning, Priority & Bluetooth

Reads Member 1's `VisionState`, decides what the robot does next, writes a `NavigationDecision`, and sends one command character to the robot over the HC-05.

## Don't start from zero
The full planner already exists and is tested in `dashboard/simulator.py` → `MallMap.decide()`:
- 4-connected **fire clustering**
- **Priority** = `2.0 × zone_weight + 1.0 × cluster_size − 0.3 × bfs_distance`
- **BFS** shortest path that never enters a burning cell, to the closest safe **standoff** cell
- **Safety gate**: a fire in a `water_allowed: false` zone (electrical room) → `SAFETY_HOLD`, command `S`, never `W`

Import it, then refine or replace it as needed. Keep the output contract identical.

## Output contract (`shared/schemas.py` → `NavigationDecision`)
| field | values |
|---|---|
| `action_state` | `IDLE` · `NAVIGATING` · `EXTINGUISHING` · `SAFETY_HOLD` · `BLOCKED` |
| `next_command` | `F` `L` `R` `S` `W` `X` (see `hardware/README.md`) |
| `path` | list of `[row, col]` from the robot to the standoff cell |
| others | `selected_fire_zone`, `fire_cluster_cells`, `target_standoff_cell`, `priority_score`, `water_allowed`, `reason` |

`validate_navigation_decision()` rejects a `SAFETY_HOLD` that sends `W`. An invalid decision is ignored by the dashboard, which falls back to its own planner and shows a warning.

## Control loop
```python
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "dashboard"))
import serial                                          # pip install pyserial
from shared.schemas import (read_live_state, validate_navigation_decision,
                            validate_vision_state, write_live_state)
from simulator import MallMap, load_config

LIVE = ROOT / "shared" / "live_state.json"
cfg = load_config()
mall = MallMap(cfg)
bt = serial.Serial(cfg["bluetooth"]["port"], cfg["bluetooth"]["baud_rate"], timeout=0.1)
pump_on = False

while True:
    state = read_live_state(str(LIVE)) or {}
    v = state.get("vision")
    if v and not validate_vision_state(v) and v["robot"]["detected"]:
        fires = {(f["row"], f["col"]) for f in v["fire_cells"] if mall.is_free((f["row"], f["col"]))}
        robot = (v["robot"]["row"], v["robot"]["col"])
        decision = mall.decide(fires, robot, v["robot"]["heading"], pump_on)
        if not validate_navigation_decision(decision):
            state["navigation"] = decision             # update ONLY your key
            write_live_state(str(LIVE), state)
            cmd = decision["next_command"]
            bt.write(cmd.encode("ascii"))
            pump_on = {"W": True, "X": False}.get(cmd, pump_on)
    time.sleep(0.5)                                    # one command per cycle; wait for the move to finish
```
Tune the cycle time to how long one `F` or `L`/`R` move physically takes, or wait for an acknowledgement from the robot.

## Notes
- The port and baud rate come from `shared/config.json` → `bluetooth` (`COM5`, 9600). Change it there, not in code.
- On Windows, pair the HC-05 first (default PIN `1234`), then check *Device Manager → Ports* for the outgoing COM port.
- Member 1 and Member 2 each update only their own key in `live_state.json`. If both write at the same moment, one write can be lost for a cycle, which is harmless at ≥ 2 Hz. For the final demo, running vision and navigation in one process (one writer) is the most robust setup.
- Extra package: `pyserial` (add it to `requirements.txt` when you commit).
