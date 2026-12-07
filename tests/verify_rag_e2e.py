"""
End-to-end verification of the RAG co-pilot + dashboard UI.

    python tests/verify_rag_e2e.py

a) Retrieval & emergency plans for every zone + SMOKE
b) Q&A grounding (4 distinct questions) + incident report Markdown
c) No raw-HTML leak: every HTML block in dashboard/app.py renders as one line
d) Real Streamlit UI test (streamlit.testing.v1.AppTest): type + Ask, Quick Question,
   empty-Ask default, persistence across robot steps, all zones render, no exceptions
e) Contract consistency (config <-> schemas <-> simulator <-> co-pilot) and
   Live Mode hardening (malformed live_state.json never crashes; atomic writers)
"""

import ast
import re
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag import copilot  # noqa: E402

APP = ROOT / "dashboard" / "app.py"
SOP_RE = re.compile(r"^SOP-\d{2}$")
results = {}


def header(title):
    print("\n" + "=" * 78 + f"\n{title}\n" + "=" * 78)


def check(name, fn):
    try:
        fn()
        results[name] = "PASS"
    except Exception:
        results[name] = "FAIL"
        traceback.print_exc()


# ------------------------------------------------------------------ (a)
def check_a():
    header("(a) Retrieval & Emergency Plans")
    kb_ids = set(copilot.get_kb().by_id)
    cases = [
        # zone, status, water, cells, must-cite, warning keyword, severity
        ("electrical_room", "FIRE", False, [[0, 4], [0, 5]], "SOP-02", "no water", "CRITICAL"),
        ("food_court", "FIRE", True, [[4, 3], [4, 4]], "SOP-03", "cooking oil", "HIGH"),
        ("main_exit", "FIRE", True, [[5, 0], [5, 1]], "SOP-04", "escape route", "CRITICAL"),
        ("retail_corridor", "FIRE", True, [[2, 0]], "SOP-05", "contain", "HIGH"),
        ("retail_corridor", "SMOKE", True, None, "SOP-01", "smoke", "MEDIUM"),
    ]
    warnings = []
    for zone, status, water, cells, sop, kw, sev in cases:
        p = copilot.get_emergency_plan(zone, status, water, cells)
        print(f"\n--- {zone} / {status} / water_allowed={water}")
        print(f"severity : {p['severity']}   engine: {p['engine_mode']}")
        print(f"warning  : {p['safety_warning']}")
        print(f"exits    : {p['nearest_exits']}")
        print(f"sources  : {p['retrieved_sources']}")
        for i, s in enumerate(p["evacuation_steps"], 1):
            print(f"  {i}. {s}")
        assert p["evacuation_steps"] and all(s.strip() for s in p["evacuation_steps"]), "empty steps"
        assert p["nearest_exits"], "no exits"
        assert sop in p["retrieved_sources"], f"{sop} not cited"
        assert all(SOP_RE.match(s) and s in kb_ids for s in p["retrieved_sources"]), "bad citation"
        assert kw in p["safety_warning"].lower(), f"warning lacks '{kw}'"
        assert p["severity"] == sev, f"severity {p['severity']} != {sev}"
        assert p["water_allowed"] is water
        if status == "SMOKE":
            assert p["retrieved_sources"][0] == "SOP-01"
        warnings.append(p["safety_warning"])
    assert len(set(warnings)) == len(warnings), "zone warnings are not distinct"


# ------------------------------------------------------------------ (b)
def check_b():
    header("(b) Q&A Grounding + Incident Report")
    questions = [
        ("Can we spray water in the electrical room?", {"SOP-02", "SOP-06"}, "water"),
        ("Which gas valve do we cut and how do we evacuate the food court?", {"SOP-03"}, "g-2"),
        ("What do we do if the main exit is blocked?", {"SOP-04"}, "n-1"),
        ("What is the smoke pre-alert procedure?", {"SOP-01"}, "smoke"),
    ]
    answers = []
    for q, expected, kw in questions:
        r = copilot.ask_sop_copilot(q)
        print(f"\nQ: {q}\n{r['answer']}\nsources={r['sources']}  engine={r['engine_mode']}")
        assert r["answer"].strip() and r["sources"], "empty answer/sources"
        assert r["sources"][0] in expected, f"top source {r['sources'][0]} not in {expected}"
        assert kw in r["answer"].lower(), f"answer lacks '{kw}'"
        assert f"[{r['sources'][0]}]" in r["answer"], "answer has no inline citation"
        answers.append(r["answer"])
    assert len(set(answers)) == 4, "answers are not distinct"
    off = copilot.ask_sop_copilot("How do I bake a chocolate cake?")
    print(f"\nQ (off-topic): {off['answer']}  sources={off['sources']}")
    assert off["sources"] == [], "off-topic question was not rejected"

    plan = copilot.get_emergency_plan("electrical_room", "FIRE", False, [[0, 4]])
    vision = {"timestamp": time.time(), "status": "FIRE", "confidence": 0.93,
              "fire_cells": [{"row": 0, "col": 4, "conf": 0.91}],
              "robot": {"detected": True, "row": 2, "col": 2, "heading": "S"}}
    nav = {"action_state": "SAFETY_HOLD", "selected_fire_zone": "electrical_room", "next_command": "S",
           "water_allowed": False, "priority_score": 7.1, "target_standoff_cell": [1, 4],
           "reason": "SAFETY GATE"}
    md = copilot.generate_incident_report(vision, nav, plan)
    print("\n--- incident report (first 18 lines) ---")
    print("\n".join(md.splitlines()[:18]))
    lines = md.splitlines()
    assert lines[0].startswith("# Fire Incident Report")
    assert re.search(r"\*\*Generated:\*\* \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", md), "no timestamp"
    for sec in ("## 1. Situation", "## 2. Robot Response", "## 3. Emergency Plan", "## 4. SOP-07 Checklist"):
        assert sec in md, f"missing {sec}"
    table_rows = [ln for ln in lines if ln.startswith("|")]
    assert table_rows and all(ln.count("|") == 3 for ln in table_rows), "malformed table row"
    assert sum(ln.startswith("- [ ]") for ln in lines) == 10, "checklist incomplete"
    assert "NO — Safety Gate engaged" in md


# ------------------------------------------------------------------ (c)
def check_c():
    header("(c) No Raw HTML Leak")
    src = APP.read_text(encoding="utf-8")
    tree = ast.parse(src)
    helper = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "html_md")
    offenders = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "markdown"
                and any(k.arg == "unsafe_allow_html" for k in node.keywords)
                and not (helper.lineno <= node.lineno <= helper.end_lineno)):
            offenders.append(node.lineno)
    # Any markdown call outside html_md() whose text contains an HTML tag is also a leak
    # (it would render as literal "<span ...>" text).
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "markdown" and node.args
                and not (helper.lineno <= node.lineno <= helper.end_lineno)):
            seg = ast.get_source_segment(src, node.args[0]) or ""
            if re.search(r"<[a-zA-Z/]", seg) and node.lineno not in offenders:
                offenders.append(node.lineno)
    print(f"HTML markdown calls bypassing html_md(): {offenders or 'none'}")
    assert not offenders, f"HTML bypasses html_md at lines {offenders}"
    n_calls = src.count("html_md(") - 1
    print(f"HTML blocks routed through html_md(): {n_calls}")

    captured = []

    class FakeSt:
        @staticmethod
        def markdown(text, unsafe_allow_html=False):
            captured.append(text)

    ns = {"st": FakeSt}
    exec(compile(ast.Module([helper], []), "html_md", "exec"), ns)
    ns["html_md"]('<div class="plan">\n\n        <b>x</b>\n            <ol><li>a</li></ol>\n    </div>')
    out = captured[-1]
    print(f"sample render -> {out!r}")
    assert "\n" not in out and not out.startswith(" "), "html_md output not single-line"


# ------------------------------------------------------------------ (d)
def check_d():
    header("(d) Streamlit UI End-to-End (AppTest)")
    try:
        from streamlit.testing.v1 import AppTest
    except ImportError:
        raise AssertionError("streamlit is not installed - run: pip install -r requirements.txt")

    def page_html(at):
        return "\n".join(m.value for m in at.markdown)

    def no_leak(at, label):
        assert not at.exception, f"{label}: exception {at.exception}"
        for m in at.markdown:
            v = m.value
            if "<" in v and ">" in v:
                assert not re.search(r"\n {4,}\S", v) and "\n\n" not in v, f"{label}: indented HTML"
        assert len(at.code) == 0, f"{label}: a code block was rendered"

    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    no_leak(at, "initial load")
    assert "Standby" in page_html(at) and "SOP Knowledge Base Indexed" in page_html(at)
    print("[ok] page loads, co-pilot in Standby")

    # 1) type a question + click Ask
    at.text_input(key="sop_question").input("Which gas valve do we cut in the food court?")
    next(b for b in at.button if b.label == "Ask").click()
    at.run()
    no_leak(at, "ask typed")
    qa = at.session_state["copilot_last_qa"]
    print(f"[ok] typed question -> sources={qa['sources']}\n     {qa['answer'].splitlines()[1]}")
    assert qa["sources"][0] == "SOP-03" and "G-2" in qa["answer"]
    assert "[SOP-03]" in page_html(at) and "Cut gas line valve G-2" in page_html(at)

    # 2) empty box + Ask -> default question
    at.text_input(key="sop_question").input("")
    next(b for b in at.button if b.label == "Ask").click()
    at.run()
    qa = at.session_state["copilot_last_qa"]
    print(f"[ok] empty Ask -> '{qa['question']}' sources={qa['sources']}")
    assert qa["question"] == "Can we spray water in the electrical room?" and "SOP-02" in qa["sources"]
    assert "never spray water into the electrical room" in page_html(at)

    # 3) Quick Question button
    at.button(key="qq_2").click()
    at.run()
    no_leak(at, "quick question")
    qa = at.session_state["copilot_last_qa"]
    print(f"[ok] quick question -> sources={qa['sources']}")
    assert qa["sources"][0] == "SOP-04" and "[SOP-04]" in page_html(at)

    # 4) every zone renders cleanly + answer survives robot steps
    sim = at.session_state["sim"]
    zone_cases = [("Food Court Fire", "Food Court"), ("Electrical Room Fire - Safety Gate", "NO WATER"),
                  ("Dual Fire Priority Test", "Food Court")]
    for scenario, must_show in zone_cases:
        next(b for b in at.button if b.label == scenario).click()
        at.run()
        no_leak(at, scenario)
        assert must_show in page_html(at), f"{scenario}: '{must_show}' not rendered"
        print(f"[ok] {scenario}: plan rendered, no raw HTML")
    for kind, cells, label, must_show in [("FIRE", [(0, 0)], "Retail Corridor", "SOP-05"),
                                          ("FIRE", [(5, 0)], "Main Exit", "SOP-04"),
                                          ("SMOKE", [(3, 3)], "Smoke", "SOP-01")]:
        sim.reset()
        sim.set_hazard(cells, kind)
        at.run()
        no_leak(at, label)
        assert f"[{must_show}]" in page_html(at), f"{label}: {must_show} tag not rendered"
        print(f"[ok] {label}: plan rendered with [{must_show}], no raw HTML")

    before = at.session_state["copilot_last_qa"]["question"]
    for _ in range(3):
        next(b for b in at.button if b.label == "Step").click()
        at.run()
    assert at.session_state["copilot_last_qa"]["question"] == before
    assert "[SOP-04]" in page_html(at)
    print("[ok] Q&A answer persisted across 3 robot steps")


# ------------------------------------------------------------------ (e)
def check_e():
    header("(e) Contract Consistency & Live Mode Hardening")
    import json
    import tempfile
    sys.path.insert(0, str(ROOT / "dashboard"))
    from live_feed import normalize_live_state
    from shared import schemas
    from simulator import MallMap, MallSimulator, load_config

    cfg = load_config()
    mall = MallMap(cfg)
    rows, cols = cfg["grid_rows"], cfg["grid_cols"]
    assert len(cfg["walls"]) == rows and all(len(r) == cols for r in cfg["walls"]), "walls shape != grid"
    for name, z in cfg["zones"].items():
        assert {"cells", "weight", "water_allowed"} <= set(z), f"zone {name} incomplete"
        if z["cells"] != "default":
            assert all(mall.is_free(tuple(c)) for c in z["cells"]), f"zone {name} has a wall/out-of-grid cell"
        assert name in copilot.ZONE_SECTION, f"zone {name} has no SOP section in rag/copilot.py"
        assert copilot.ZONE_SECTION[name] in copilot.get_kb().by_id, f"{name}: SOP section missing in SOP file"
    assert all(mall.is_free(tuple(c)) for c in cfg["exits"].values()), "exit on a wall"
    rs = cfg["robot_start"]
    assert mall.is_free((rs["row"], rs["col"])) and rs["heading"] in schemas.HEADING_VALUES
    free = list(mall.zone_of)
    assert len(mall.bfs(free[0], set())) == len(free), "not all corridors reachable"
    print(f"[ok] config: {rows}x{cols} grid, {len(cfg['zones'])} zones mapped to SOP sections, "
          f"{len(cfg['exits'])} exits, all {len(free)} free cells reachable")

    sim = MallSimulator(cfg)
    n = 0
    for scen in sim.SCENARIOS:
        sim.load_scenario(scen)
        for _ in range(60):
            assert not schemas.validate_navigation_decision(sim.decision), scen
            assert not schemas.validate_vision_state(sim.vision_state()), scen
            n += 1
            if sim.is_settled():
                break
            sim.step()
    print(f"[ok] simulator: {n} decisions/vision states across all scenarios match shared/schemas.py")

    good = sim.vision_state()
    malformed = [None, [], [1, 2], "x", {}, {"vision": None}, {"vision": {"status": "FIRE"}},
                 {"vision": {**good, "timestamp": "soon"}}, {"vision": {**good, "timestamp": True}},
                 {"vision": {**good, "status": "BURNING"}},
                 {"vision": {**good, "robot": {"detected": True, "row": None, "col": None, "heading": None}}},
                 {"vision": {**good, "robot": {"detected": True, "row": 2, "col": 2, "heading": "NE"}}},
                 {"vision": {**good, "fire_cells": [{"row": 9, "col": 9, "conf": 1.0}, {"row": 0, "col": 3, "conf": 1.0}]}},
                 {"vision": good, "navigation": {"next_command": "Z"}}, {"vision": good, "emergency_plan": ["x"]}]
    for raw in malformed:
        out = normalize_live_state(raw, mall)
        assert not schemas.validate_vision_state(out["vision"]), raw
        assert all(mall.is_free((f["row"], f["col"])) for f in out["vision"]["fire_cells"])
        assert out["navigation"] is None or not schemas.validate_navigation_decision(out["navigation"])
    assert normalize_live_state(None, mall)["has_vision"] is False
    ok = normalize_live_state({"vision": good}, mall)
    assert ok["has_vision"] and not ok["issues"] and not ok["stale"]
    print(f"[ok] live_feed: {len(malformed)} malformed live_state payloads normalized safely")

    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "live_state.json"
        schemas.write_live_state(str(p), {"vision": good, "navigation": sim.decision})
        assert schemas.read_live_state(str(p))["vision"]["status"] == good["status"]
        schemas.write_latest_frame(str(Path(d) / "latest_frame.jpg"), b"\xff\xd8\xff\xd9")
        assert sorted(f.name for f in Path(d).iterdir()) == ["latest_frame.jpg", "live_state.json"], "temp file leaked"
    assert schemas.read_live_state(str(ROOT / "shared" / "__no_such_file__.json")) is None
    print("[ok] write_live_state / write_latest_frame are atomic and leave no temp files")
    json.dumps(good)


if __name__ == "__main__":
    for name, fn in [("a) Retrieval & plans", check_a), ("b) Q&A + report", check_b),
                     ("c) No raw HTML", check_c), ("e) Contract & Live hardening", check_e),
                     ("d) Streamlit UI (AppTest)", check_d)]:
        check(name, fn)
    header("SUMMARY")
    for k, v in results.items():
        print(f"{v:5}  {k}")
    sys.exit(0 if all(v == "PASS" for v in results.values()) else 1)
