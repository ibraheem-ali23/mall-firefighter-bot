# vision/ — Member 1: Fire & Robot Detection

Turns the overhead camera into a `VisionState` every frame and hands it to the rest of the system.

## Your job
1. **Fire / smoke detection** — YOLO model (e.g. Ultralytics) with classes `fire` and `smoke`.
2. **Grid mapping** — 4 ArUco markers on the mall model's corners give a homography from camera pixels to the 6×6 grid. Convert each detection's center to `[row, col]` (row 0 = top).
3. **Robot pose** — one ArUco marker on the robot gives its cell, and the marker's orientation gives the heading (`N`/`E`/`S`/`W`, snapped to the nearest 90°).
4. **Publish** — write the state and the annotated frame with the shared helpers (below).

## Output contract (`shared/schemas.py` → `VisionState`)
```json
{
  "timestamp": 1796662800.0,
  "status": "FIRE",
  "confidence": 0.91,
  "fire_cells": [{"row": 4, "col": 3, "conf": 0.91}],
  "robot": {"detected": true, "row": 2, "col": 2, "heading": "S"}
}
```
- `status`: `SAFE` | `SMOKE` | `FIRE` (FIRE wins if both are seen).
- `fire_cells`: only cells you're confident about. Cells inside walls or off the grid are dropped by the dashboard, with a warning.
- `timestamp`: `time.time()`. The dashboard shows **STALE DATA** if it's more than 3 s old, so keep publishing even when nothing changes.

## Publishing (call once per processed frame)
```python
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]            # project root
sys.path.insert(0, str(ROOT))
import cv2
from shared.schemas import read_live_state, validate_vision_state, write_latest_frame, write_live_state

LIVE = ROOT / "shared" / "live_state.json"
FRAME = ROOT / "shared" / "latest_frame.jpg"

def publish(vision: dict, annotated_frame) -> None:
    errors = validate_vision_state(vision)
    if errors:
        print("VisionState invalid:", errors)
        return
    state = read_live_state(str(LIVE)) or {}
    state["vision"] = vision                          # update ONLY your key
    write_live_state(str(LIVE), state)                # atomic + Windows-safe
    ok, jpg = cv2.imencode(".jpg", annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if ok:
        write_latest_frame(str(FRAME), jpg.tobytes())
```
Never write these files with `open(...).write(...)`: the dashboard could read a half-written file.

## Suggested files
```
vision/
  detector.py      # YOLO inference
  aruco_grid.py    # homography + pixel->cell + robot pose
  main.py          # camera loop -> publish()
  models/          # .pt weights (consider Git LFS or a download link if > 50 MB)
```
Extra packages (add to `requirements.txt` when you commit): `ultralytics`, `opencv-contrib-python`.

## Test without the robot
Run the dashboard in **Live Mode** and start `main.py`. The fire cells, robot marker and camera feed should appear within about 0.5 s. Check the **LIVE DATA WARNINGS** strip under the status bar for contract problems.
