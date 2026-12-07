# docs/ — Contracts, Reports & Presentation

Put shared documentation here: architecture diagrams, the final report PDF, presentation slides and demo videos (link large videos instead of committing them).

## Integration contract (source of truth: `shared/schemas.py`)
| Producer | Message | Written to | Consumer |
|---|---|---|---|
| Member 1 — Vision | `VisionState` | `shared/live_state.json` → `vision` | Navigation, Dashboard |
| Member 1 — Vision | annotated JPEG | `shared/latest_frame.jpg` | Dashboard camera panel |
| Member 2 — Navigation | `NavigationDecision` | `shared/live_state.json` → `navigation` | Dashboard |
| Member 2 — Navigation | 1 char `F/L/R/S/W/X` | HC-05 serial (`COM5`, 9600) | Robot firmware |
| Member 3 — RAG co-pilot | `EmergencyPlan` | computed in the dashboard (optionally `live_state.json` → `emergency_plan`) | Dashboard |

- **Grid:** 6×6, cells are `[row, col]` with row 0 at the top. Walls, zones, exits and Bluetooth settings live in `shared/config.json`.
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
