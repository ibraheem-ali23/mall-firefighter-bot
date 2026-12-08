# Autonomous Fire-Fighting Robot for Malls

A camera-guided robot that detects fires in a mall model, ranks them by danger, drives to a safe standoff point and extinguishes them. It **refuses to spray water on electrical fires**. A command-center dashboard shows everything live, and an offline-safe AI co-pilot gives SOP-grounded emergency plans.

## Architecture
```
 Overhead camera
       |
       v
 +--------------+   VisionState    +--------------------+  1 char F/L/R/S/W/X  +-----------------+
 |  vision/     | ---------------> |  navigation/       | -------------------> |  hardware/      |
 |  Member 1    |                  |  Member 2          |   HC-05 Bluetooth    |  Members 4 & 5  |
 |  YOLO+ArUco  |                  |  BFS + priority    |   (COM5 @ 9600)      |  Arduino/ESP32  |
 +------+-------+                  |  + safety gate     |                      |  motors + pump  |
        |                          +---------+----------+                      +-----------------+
        |  latest_frame.jpg                  | NavigationDecision
        v                                    v
 +-----------------------------------------------------------------------+
 |  shared/state.json (Member 2, schema_v1)  +  shared/latest_frame.jpg  |
 |  (contract: shared/schemas.py  ·  map & zones: shared/config.json)    |
 +-----------------------------------+-----------------------------------+
                                     | polled every 0.5 s
                                     v
 +-----------------------------------------------------------------------+
 |  dashboard/  Member 3 — Streamlit command console                     |
 |  floor plan · KPIs · camera · command log · Simulation Mode           |
 |  rag/  AI Emergency Co-pilot (TF-IDF RAG over the mall SOP, LLM opt.) |
 +-----------------------------------------------------------------------+
```

## Repository layout
```
shared/       config.json (Member 2 schema: grid.size/cell_cm/walls, zones) · config_loader.py · schemas.py (contract + atomic writers)
dashboard/    app.py (Streamlit console) · simulator.py (planner + virtual robot) · live_feed.py (Live Mode hardening)
rag/          mall_safety_sop.md (knowledge base) · copilot.py (RAG pipeline) · test_copilot.py
tests/        verify_rag_e2e.py (end-to-end suite) · test_vision_detector.py (vision contract tests)
vision/       detector.py (get_vision_state) · run_demo.py · synthetic.py      navigation/  Member 2 workspace
hardware/     Members 4 & 5 workspace docs/        contracts, report, slides
```

## Team roles
| Member | Area | Folder | Produces |
|---|---|---|---|
| 1 | Vision: fire/smoke detection (YOLO), grid mapping and robot pose (ArUco) | `vision/` | `VisionState`, `latest_frame.jpg` |
| 2 | Navigation: clustering, priority, BFS, safety gate, Bluetooth | `navigation/` | `NavigationDecision`, serial commands |
| 3 | Dashboard, simulator, shared contract, RAG co-pilot | `dashboard/` `rag/` `shared/` | Command console, `EmergencyPlan` |
| 4 & 5 | Robot hardware: chassis, motors, pump, HC-05, firmware | `hardware/` | Robot that executes `F/L/R/S/W/X` |

## Quickstart (Python 3.10+, run from the repo root)
```bash
# 1) install
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# 2) run the dashboard  ->  http://localhost:8501
streamlit run dashboard/app.py

# 3) run the tests (exit code 0 = everything passes)
python tests/verify_rag_e2e.py
python tests/test_vision_detector.py
python tests/benchmark.py           # latency table (ms / FPS) for every real-time path
```
Camera-free vision demo: `python vision/run_demo.py --synthetic --frames 20` (see [`vision/README.md`](vision/README.md)).
In the sidebar, **Simulation Mode** lets you demo everything without hardware. Try the *Electrical Room Fire - Safety Gate* scenario.

## Pushing live data (Members 1 & 2)
**Integrated pipeline:** Member 2's controller calls `vision.detector.get_vision_state(frame)` and writes
`shared/state.json` (schema_v1). The dashboard reads that file first and shows its telemetry, so no extra code is needed.

**Standalone / legacy:** without the controller, each producer updates **only its own key** in `shared/live_state.json`,
always through the atomic helpers:
```python
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]          # repo root (this file lives in vision/ or navigation/)
sys.path.insert(0, str(ROOT))
from shared.schemas import read_live_state, validate_vision_state, write_live_state

LIVE = str(ROOT / "shared" / "live_state.json")

vision = {                                          # Member 1 -> "vision"
    "timestamp": time.time(),
    "status": "FIRE",                               # SAFE | SMOKE | FIRE
    "confidence": 0.91,
    "fire_cells": [{"row": 4, "col": 3, "conf": 0.91}],
    "robot": {"detected": True, "row": 2, "col": 2, "heading": "S"},   # N | E | S | W
}
assert not validate_vision_state(vision), validate_vision_state(vision)

state = read_live_state(LIVE) or {}                 # keep the other member's key
state["vision"] = vision                            # Member 2 sets state["navigation"] instead
write_live_state(LIVE, state)                       # atomic + Windows-safe; never use open().write()
```
Member 1 also publishes the camera frame with `write_latest_frame(path, jpeg_bytes)`. Member 2's decision format and a ready-made control loop are in [`navigation/README.md`](navigation/README.md). A full valid example is in `shared/live_state.example.json`.

The dashboard's **Live Mode** never crashes on bad input. While no valid vision state exists it shows **AWAITING LIVE DATA**, it flags data older than 3 s as **STALE**, and it lists malformed fields under **LIVE DATA WARNINGS**.

## Safety rules built in
- Fires in `water_allowed: false` zones (electrical room) → `SAFETY_HOLD`, command `S`. The robot never sends `W` there.
- The robot never drives into a burning cell; it sprays from an adjacent standoff cell.
- The co-pilot's water / severity / exit fields are rule-based. An LLM can only reword the guidance, and an LLM answer that drops a no-water warning is rejected.

## AI co-pilot keys (optional)
The co-pilot works fully offline. For LLM-enhanced wording, set `GEMINI_API_KEY` or `GROQ_API_KEY` as an environment variable, or paste a key into *AI Co-pilot Settings* in the sidebar. **Never commit keys.** `.env` is git-ignored.

More detail: [`dashboard/README.md`](dashboard/README.md) · [`docs/README.md`](docs/README.md) · [`docs/MERGE_WITH_MEMBER2.md`](docs/MERGE_WITH_MEMBER2.md)
