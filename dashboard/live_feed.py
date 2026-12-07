"""
Live Mode input hardening (pure Python, no Streamlit - unit-testable).

normalize_live_state() turns whatever is in shared/live_state.json - missing,
empty, half-written, or produced by work-in-progress code - into safe values
the dashboard can always render. Invalid parts are dropped and reported as
human-readable `issues` instead of crashing the live demo.
"""

from __future__ import annotations

import copy
import time
from typing import List, Optional

from shared.schemas import (
    EmergencyPlan,
    empty_vision_state,
    validate_navigation_decision,
    validate_vision_state,
)

STALE_AFTER_S = 3.0


def normalize_live_state(raw, mall, now: Optional[float] = None) -> dict:
    """
    raw  : result of read_live_state() (anything: None, list, dict ...)
    mall : MallMap (used to reject cells outside the grid or inside walls)

    Returns {vision, navigation, emergency_plan, has_vision, stale, issues}
      vision         always a valid VisionState (empty SAFE state if none was usable)
      navigation     valid NavigationDecision or None (dashboard then plans locally)
      emergency_plan valid EmergencyPlan or None (co-pilot then builds one locally)
      has_vision     False -> show "AWAITING LIVE DATA", never a green "nominal" state
    """
    now = time.time() if now is None else now
    issues: List[str] = []

    if raw is None:
        raw = {}
        issues.append("shared/live_state.json missing, empty or not valid JSON")
    elif not isinstance(raw, dict):
        raw = {}
        issues.append("live_state.json must be a JSON object {vision, navigation, emergency_plan}")

    # ---------------- vision (Member 1)
    vision = empty_vision_state()
    vision["timestamp"] = 0.0
    has_vision = False
    v = raw.get("vision")
    if v is None:
        if raw:
            issues.append("live_state.json has no 'vision' object")
    else:
        errs = validate_vision_state(v)
        if errs:
            issues += [f"vision: {e}" for e in errs[:4]]
        else:
            vision, has_vision = copy.deepcopy(v), True
            kept = [f for f in vision["fire_cells"] if mall.is_free((f["row"], f["col"]))]
            if len(kept) != len(vision["fire_cells"]):
                issues.append(f"vision: dropped {len(vision['fire_cells']) - len(kept)} fire cell(s) "
                              "outside the grid or inside a wall")
                vision["fire_cells"] = kept
            rb = vision["robot"]
            if rb["detected"] and not mall.is_free((rb["row"], rb["col"])):
                issues.append(f"vision: robot cell [{rb['row']},{rb['col']}] is outside the grid or a wall - ignored")
                vision["robot"] = {"detected": False, "row": None, "col": None, "heading": None}

    # ---------------- navigation (Member 2)
    nav = raw.get("navigation")
    if nav is not None:
        errs = validate_navigation_decision(nav)
        if errs:
            issues += [f"navigation: {e}" for e in errs[:3]]
            nav = None

    # ---------------- emergency plan (optional)
    plan = raw.get("emergency_plan")
    if plan is not None:
        ok = (isinstance(plan, dict) and all(k in plan for k in EmergencyPlan.__annotations__)
              and isinstance(plan.get("evacuation_steps"), list)
              and isinstance(plan.get("nearest_exits"), list))
        if not ok:
            issues.append("emergency_plan ignored: missing EmergencyPlan fields")
            plan = None
        else:
            plan = copy.deepcopy(plan)
            plan["evacuation_steps"] = [str(s) for s in plan["evacuation_steps"]]
            plan["nearest_exits"] = [str(s) for s in plan["nearest_exits"]]
            plan["retrieved_sources"] = [str(s) for s in plan.get("retrieved_sources") or []]
            for k in ("zone", "severity", "safety_warning"):
                plan[k] = str(plan[k])

    stale = has_vision and (now - float(vision["timestamp"])) > STALE_AFTER_S
    return {"vision": vision, "navigation": nav, "emergency_plan": plan,
            "has_vision": has_vision, "stale": stale, "issues": issues}
