# Merging Member 2's repository (`Autonomous-Fire-Fighting-Robot`)

This repo (dashboard + simulator + RAG co-pilot + vision) is built to sit next to Member 2's controller
(`main.py`, `navigation/`, `bluetooth/`, `controller/`, `simulation/`) without code changes on either side.

## Integration contract (already verified by the test suite)
| Interface | Producer → Consumer | Guarantee |
|---|---|---|
| `vision.detector.get_vision_state(frame=None)` | Vision → Member 2 | plain `int` row/col, `float` conf in 0..1, heading `N/E/S/W`, no wall cells, never raises |
| `shared/state.json` (schema_v1) | Member 2 → Dashboard | read first; all 10 `action_state` values; every key may be `null`; Windows-safe reads |
| `shared/latest_frame.jpg` | Vision → Dashboard | atomic write (`.tmp` → `os.replace`), JPEG q78, max 5 fps |
| `shared/config.json` | shared | Member 2 schema (`grid.size`, `grid.cell_cm`, `grid.walls`, `zones` incl. `default`). Our extra keys (`exits`, `robot_start`, `bluetooth`) are optional. |

`shared/state.json`, `shared/live_state.json` and `shared/latest_frame.jpg` are git-ignored runtime files.

## Expected merge conflicts and how to resolve them
| File | Resolution |
|---|---|
| `README.md` | Keep both: our overview first, then Member 2's controller section. |
| `.gitignore` | Keep the union of both files. |
| `requirements.txt` | Keep the union. Keep our pins (`streamlit==1.45.1`, `plotly==5.24.1`) and add Member 2's packages (e.g. `pyserial`). |
| `shared/config.json` | Take Member 2's file if its grid or zones differ, then re-add our optional `exits` / `robot_start` / `bluetooth` blocks. Everything still works without them (one exit is derived from `main_exit`). |
| `navigation/README.md` | Take Member 2's version (ours is only a placeholder guide). |
| `shared/schemas.py` (only if Member 2 also has one) | Keep ours as `shared/schemas.py` (the dashboard imports `write_live_state`, `write_latest_frame` and the validators from it) and merge any extra helpers of theirs into it. |

There are no Python package collisions: our code lives in `dashboard/`, `rag/`, `vision/` and `tests/`, and our `navigation/` and `hardware/` folders hold only README guides.

## The 3 steps (Windows cmd)

**1. Merge on a branch**
```bat
cd /d path\to\mall-firefighter-bot
git status
git checkout -b merge-member2
git remote add member2 https://github.com/MEMBER2_GITHUB_USER/Autonomous-Fire-Fighting-Robot.git
git fetch member2
git merge member2/main --allow-unrelated-histories
```
Replace `MEMBER2_GITHUB_USER` with Member 2's GitHub username. `git status` must say `nothing to commit, working tree clean` before you start. Resolve the conflicts with the table above, then:
```bat
git add -A
git commit -m "merge: integrate Member 2 navigation, bluetooth and controller subsystem"
```

**2. Install and verify**
```bat
python -m pip install -r requirements.txt
python tests\test_vision_detector.py
python tests\verify_rag_e2e.py
```
Expected: `16/16 vision tests passed`, and seven `PASS` lines (a)–(g) with exit code 0.

**3. Run the full pipeline (two cmd windows)**

Window 1, the dashboard. Open http://localhost:8501 and select **Live Mode**:
```bat
streamlit run dashboard\app.py
```
Window 2, software-only (no Arduino). The virtual robot pose is only needed if no ArUco robot is on the floor:
```bat
set VISION_VIRTUAL_ROBOT=5,0,N
python main.py --mock-bt
```
Window 2, full hardware. Pair the HC-05 first and set its COM port in `shared/config.json` → `bluetooth.port`:
```bat
set VISION_VIRTUAL_ROBOT=
python main.py --real-bt
```

**What the dashboard should show:**
- The status bar shows **SRC state.json · V1**.
- The **HARDWARE / LINK TELEMETRY** strip reads `MOCK-OFFLINE` with `--mock-bt` and `CONNECTED` with `--real-bt`.
- The camera panel shows the HUD feed from `vision/detector.py`.

When everything works, push the branch and open a pull request into `main`:
```bat
git push -u origin merge-member2
```

## Assumptions to confirm with Member 2
- `main.py` imports `from vision.detector import get_vision_state` and writes `shared/state.json` atomically (temp file + `os.replace`).
- The `--mock-bt` / `--real-bt` flag names match their CLI.
- `selected_fire_zone` uses the zone keys of `shared/config.json` (`default` for the corridor). `retail_corridor` is also accepted.
