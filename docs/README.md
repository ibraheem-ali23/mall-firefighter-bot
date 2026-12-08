# docs/ — Contracts, Reports & Presentation

**Merging Member 2's repository tomorrow? Follow [`MERGE_WITH_MEMBER2.md`](MERGE_WITH_MEMBER2.md)** (3 steps, cmd).

Put shared documentation here: architecture diagrams, the final report PDF, presentation slides and demo videos (link large videos instead of committing them).

## Integration contract (source of truth: `shared/schemas.py`)
| Producer | Message | Written to | Consumer |
|---|---|---|---|
| Member 1 — Vision | `VisionState` | `shared/live_state.json` → `vision` | Navigation, Dashboard |
| Member 1 — Vision | annotated JPEG | `shared/latest_frame.jpg` | Dashboard camera panel |
| Member 1 — Vision | `get_vision_state(frame)` dict | Python call (`vision/detector.py`) | Member 2 controller |
| Member 2 — Navigation | schema_v1 state (mission, clusters, telemetry) | `shared/state.json` (preferred) | Dashboard |
| Member 2 — Navigation | `NavigationDecision` (legacy) | `shared/live_state.json` → `navigation` | Dashboard |
| Member 2 — Navigation | 1 char `F/L/R/S/W/X` | HC-05 serial (`COM5`, 9600) | Robot firmware |
| Member 3 — RAG co-pilot | `EmergencyPlan` | computed in the dashboard (optionally `live_state.json` → `emergency_plan`) | Dashboard |

- **Grid:** 6×6, cells are `[row, col]` with row 0 at the top.
- **Config:** `shared/config.json` uses Member 2's schema: `grid.size`, `grid.cell_cm`, `grid.walls`, and `zones` (`electrical_room`, `food_court`, `main_exit`, `default`, each with `cells`, `weight`, `water_allowed`). Our optional `exits` / `robot_start` / `bluetooth` keys come after them. Everything loads through `shared/config_loader.py`, which also accepts the legacy flat layout.
- **Headings:** `N` (row−1), `E` (col+1), `S` (row+1), `W` (col−1).
- **Writing files:** only via `write_live_state()` / `write_latest_frame()` (atomic, Windows-safe).
- **Validation:** `validate_vision_state()` and `validate_navigation_decision()` return a list of problems (empty = valid).
- **Example payload:** `shared/live_state.example.json`.

## Suggested layout
```
docs/
  architecture.png
  report.pdf
  slides.pdf
  demo-script.md
```
