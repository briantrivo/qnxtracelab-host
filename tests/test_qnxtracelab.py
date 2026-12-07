"""15 deterministic unit & CSV trace profiler tests for QNXTraceLab (QNX Category 4)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.profiler_engine import (
    KernelEvent,
    apply_priority_inheritance,
    compute_percentile,
    load_trace_csv,
    profile_trace,
    render_markdown_report,
)


class TestQNXTraceLab(unittest.TestCase):
    def test_01_compute_percentile_empty_and_single(self) -> None:
        self.assertEqual(compute_percentile([], 99), 0.0)
        self.assertEqual(compute_percentile([150], 95), 150.0)

    def test_02_compute_percentile_rejects_out_of_range(self) -> None:
        with self.assertRaises(ValueError):
            compute_percentile([10, 20], 105)

    def test_03_compute_percentile_p50_p95_p99_accuracy(self) -> None:
        vals = [10, 20, 30, 40, 100, 500, 1400, 1800]
        self.assertGreaterEqual(compute_percentile(vals, 99), compute_percentile(vals, 50))
        self.assertEqual(compute_percentile(vals, 99), 1800.0)

    def test_04_empty_events_safe_zero_profile(self) -> None:
        out = profile_trace([])
        self.assertEqual(out["event_count"], 0)
        self.assertEqual(out["inversion_count"], 0)
        self.assertIsNone(out["critical_hotspot_resource"])

    def test_05_load_trace_csv_sorts_by_timestamp_and_parses_14_events(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        self.assertEqual(len(events), 14)
        self.assertEqual(events[0].timestamp_us, 1000)
        self.assertEqual(events[-1].timestamp_us, 5030)

    def test_06_detects_unbounded_priority_inversion_on_mtx_imu_bus(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        prof = profile_trace(events)
        self.assertEqual(prof["inversion_count"], 2)
        self.assertEqual(prof["critical_hotspot_resource"], "mtx_imu_bus")
        first = prof["inversions"][0]
        self.assertEqual(first["blocked_high_thread"], "flight_ctrl")
        self.assertEqual(first["holder_low_thread"], "diag_logger")
        self.assertIn("telemetry_flush", first["preempting_medium_threads"])

    def test_07_non_inverted_high_owner_does_not_flag_inversion(self) -> None:
        events = [
            KernelEvent(100, 0, "high_srv", 65, "MUTEX_LOCK", "mtx_ok", 10),
            KernelEvent(120, 0, "low_cli", 12, "MUTEX_BLOCK", "mtx_ok", 50),
            KernelEvent(170, 0, "high_srv", 65, "MUTEX_UNLOCK", "mtx_ok", 10),
        ]
        prof = profile_trace(events)
        self.assertEqual(prof["inversion_count"], 0)

    def test_08_isr_overhead_accumulates_across_cpus(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        prof = profile_trace(events)
        self.assertEqual(prof["isr_overhead_us"], 105)
        self.assertEqual(prof["cpus_observed"], [0, 1, 2, 3])

    def test_09_apply_priority_inheritance_eliminates_inversions_and_drops_p99(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        before = profile_trace(events)
        fixed = apply_priority_inheritance(events, "mtx_imu_bus")
        after = profile_trace(fixed)
        self.assertEqual(after["inversion_count"], 0)
        self.assertLess(after["mutex_wait_p99_us"], before["mutex_wait_p99_us"])
        self.assertEqual(after["mutex_wait_p99_us"], 95.0)

    def test_10_apply_priority_inheritance_rejects_empty_resource(self) -> None:
        with self.assertRaises(ValueError):
            apply_priority_inheritance([], "")

    def test_11_priority_inheritance_leaves_unrelated_mutex_untouched(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        fixed = apply_priority_inheritance(events, "mtx_imu_bus")
        pointcloud = [e for e in fixed if e.resource == "mtx_pointcloud"]
        self.assertTrue(all(e.protocol == "NONE" for e in pointcloud))

    def test_12_render_markdown_report_contains_before_after_metrics(self) -> None:
        events = load_trace_csv(ROOT / "data" / "qnx8_multicore_trace.csv")
        before = profile_trace(events)
        after = profile_trace(apply_priority_inheritance(events, "mtx_imu_bus"))
        md = render_markdown_report(before, after, "mtx_imu_bus")
        self.assertIn("QNXTraceLab Host Profiler Report", md)
        self.assertIn("1840.0 us", md)
        self.assertIn("95.0 us", md)

    def test_13_mutex_unlock_clears_held_ownership_cleanly(self) -> None:
        events = [
            KernelEvent(100, 0, "low_a", 10, "MUTEX_LOCK", "mtx_x", 5),
            KernelEvent(110, 0, "low_a", 10, "MUTEX_UNLOCK", "mtx_x", 5),
            KernelEvent(120, 0, "high_b", 60, "MUTEX_BLOCK", "mtx_x", 30),
        ]
        self.assertEqual(profile_trace(events)["inversion_count"], 0)

    def test_14_prio_inherit_tagged_lock_prevents_false_inversion(self) -> None:
        events = [
            KernelEvent(100, 0, "low_a", 10, "MUTEX_LOCK", "mtx_x", 5, protocol="PRIO_INHERIT"),
            KernelEvent(110, 1, "med_b", 35, "THREAD_RUN", "cpu", 20),
            KernelEvent(120, 0, "high_c", 60, "MUTEX_BLOCK", "mtx_x", 45, protocol="PRIO_INHERIT"),
        ]
        self.assertEqual(profile_trace(events)["inversion_count"], 0)

    def test_15_c_parser_includes_qnx_trace_header(self) -> None:
        c_text = (ROOT / "src" / "kev_trace_parser.c").read_text(encoding="utf-8")
        self.assertIn("__QNXNTO__", c_text)
        self.assertIn("sys/trace.h", c_text)
        self.assertIn("KevRecord", c_text)


if __name__ == "__main__":
    unittest.main()
