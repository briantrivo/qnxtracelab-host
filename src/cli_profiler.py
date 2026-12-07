"""CLI entry point for QNXTraceLab host kernel trace profiling & priority-inheritance simulation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.profiler_engine import (
    apply_priority_inheritance,
    load_trace_csv,
    profile_trace,
    render_markdown_report,
)


if __name__ == "__main__":
    events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
    before = profile_trace(events)
    hotspot = before["critical_hotspot_resource"] or "mtx_imu_bus"
    fixed_events = apply_priority_inheritance(events, hotspot)
    after = profile_trace(fixed_events)
    print(json.dumps({"before": before, "after_prio_inherit": after}, indent=2))
    print("\n" + render_markdown_report(before, after, hotspot))
