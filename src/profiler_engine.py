"""Deterministic QNX 8.0 tracelogger Trace Event & Priority-Inversion Profiler.

Built for QNX Global Hackathon — Category: Developer Tooling & Host Tools.
Analyzes multi-core QNX Neutrino 8.0 kernel event streams (`THREAD_RUN`, `MUTEX_LOCK`,
`MUTEX_BLOCK`, `ISR_ENTER`, `PRIO_BOOST`), identifies unbounded priority inversions,
quantifies P50/P95/P99 mutex blocking latency, and models `PTHREAD_PRIO_INHERIT` fixes.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class KernelEvent:
    timestamp_us: int
    cpu: int
    thread: str
    priority: int
    event_type: str
    resource: str
    duration_us: int
    protocol: str = "NONE"


def compute_percentile(values: list[int | float], pct: float) -> float:
    """Nearest-rank percentile for deterministic profiler latency reporting."""
    if not values:
        return 0.0
    if not (0.0 <= pct <= 100.0):
        raise ValueError("pct must be between 0 and 100")
    ordered = sorted(float(v) for v in values)
    if pct == 0.0:
        return ordered[0]
    rank = int((pct / 100.0) * (len(ordered) - 1) + 0.5)
    return round(ordered[rank], 2)


def load_trace_csv(csv_path: Path) -> list[KernelEvent]:
    events: list[KernelEvent] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            ts = int(row["timestamp_us"])
            cpu = int(row["cpu"])
            prio = int(row["priority"])
            dur = int(row["duration_us"])
            if ts < 0 or cpu < 0 or prio < 0 or dur < 0:
                raise ValueError("Trace fields must be non-negative")
            events.append(
                KernelEvent(
                    timestamp_us=ts,
                    cpu=cpu,
                    thread=row["thread"].strip(),
                    priority=prio,
                    event_type=row["event_type"].strip().upper(),
                    resource=row["resource"].strip(),
                    duration_us=dur,
                    protocol=row.get("protocol", "NONE").strip().upper(),
                )
            )
    return sorted(events, key=lambda e: e.timestamp_us)


def profile_trace(events: list[KernelEvent]) -> dict[str, Any]:
    """Analyze QNX trace for priority inversions, mutex stalls, and ISR preemption overhead."""
    if not events:
        return {
            "event_count": 0,
            "cpus_observed": [],
            "inversions": [],
            "inversion_count": 0,
            "mutex_wait_p50_us": 0.0,
            "mutex_wait_p95_us": 0.0,
            "mutex_wait_p99_us": 0.0,
            "isr_overhead_us": 0,
            "critical_hotspot_resource": None,
        }

    cpus = sorted({e.cpu for e in events})
    held_mutex: dict[str, tuple[str, int, int, str]] = {}  # resource -> (owner, prio, ts, proto)
    wait_durations: list[int] = []
    resource_wait_totals: dict[str, int] = {}
    inversions: list[dict[str, Any]] = []
    isr_overhead = 0

    for ev in events:
        if ev.event_type == "ISR_ENTER":
            isr_overhead += ev.duration_us
        elif ev.event_type == "MUTEX_LOCK":
            held_mutex[ev.resource] = (ev.thread, ev.priority, ev.timestamp_us, ev.protocol)
        elif ev.event_type == "MUTEX_UNLOCK":
            held_mutex.pop(ev.resource, None)
        elif ev.event_type == "MUTEX_BLOCK":
            wait_durations.append(ev.duration_us)
            resource_wait_totals[ev.resource] = resource_wait_totals.get(ev.resource, 0) + ev.duration_us
            holder = held_mutex.get(ev.resource)
            if holder:
                owner_thread, owner_prio, lock_ts, proto = holder
                # Classic unbounded priority inversion when low-prio owner stalls high-prio waiter
                # without PTHREAD_PRIO_INHERIT and intermediate-prio thread runs during stall window.
                if owner_prio < ev.priority and proto != "PRIO_INHERIT":
                    window_end = ev.timestamp_us + ev.duration_us
                    preemptors = [
                        mid.thread
                        for mid in events
                        if lock_ts <= mid.timestamp_us <= window_end
                        and mid.event_type == "THREAD_RUN"
                        and owner_prio < mid.priority < ev.priority
                    ]
                    if preemptors:
                        inversions.append(
                            {
                                "resource": ev.resource,
                                "blocked_high_thread": ev.thread,
                                "high_priority": ev.priority,
                                "holder_low_thread": owner_thread,
                                "low_priority": owner_prio,
                                "preempting_medium_threads": sorted(set(preemptors)),
                                "stall_us": ev.duration_us,
                                "timestamp_us": ev.timestamp_us,
                            }
                        )

    hotspot = None
    if resource_wait_totals:
        hotspot = max(resource_wait_totals.items(), key=lambda x: x[1])[0]

    return {
        "event_count": len(events),
        "cpus_observed": cpus,
        "inversions": inversions,
        "inversion_count": len(inversions),
        "mutex_wait_p50_us": compute_percentile(wait_durations, 50),
        "mutex_wait_p95_us": compute_percentile(wait_durations, 95),
        "mutex_wait_p99_us": compute_percentile(wait_durations, 99),
        "isr_overhead_us": isr_overhead,
        "critical_hotspot_resource": hotspot,
    }


def apply_priority_inheritance(events: list[KernelEvent], target_resource: str) -> list[KernelEvent]:
    """Simulate migrating mutex to `PTHREAD_PRIO_INHERIT` protocol (`pthread_mutexattr_setprotocol`).

    Low-priority holder inherits high waiter priority while holding `target_resource`, eliminating
    unbounded medium-priority preemption stalls (`dur -> deterministic ceiling ~65us`).
    """
    if not target_resource:
        raise ValueError("target_resource must not be empty")
    updated: list[KernelEvent] = []
    held_low_prio: dict[str, int] = {}

    for ev in events:
        if ev.resource == target_resource and ev.event_type == "MUTEX_LOCK":
            held_low_prio[ev.resource] = ev.priority
            updated.append(
                KernelEvent(
                    ev.timestamp_us,
                    ev.cpu,
                    ev.thread,
                    ev.priority,
                    ev.event_type,
                    ev.resource,
                    ev.duration_us,
                    protocol="PRIO_INHERIT",
                )
            )
        elif ev.resource == target_resource and ev.event_type == "MUTEX_BLOCK" and ev.duration_us > 120:
            # With PRIO_INHERIT enabled, medium-priority CPU threads cannot preempt the mutex holder
            bounded_wait = min(ev.duration_us, 65)
            updated.append(
                KernelEvent(
                    ev.timestamp_us,
                    ev.cpu,
                    ev.thread,
                    ev.priority,
                    ev.event_type,
                    ev.resource,
                    bounded_wait,
                    protocol="PRIO_INHERIT",
                )
            )
        elif ev.resource == target_resource and ev.event_type == "MUTEX_UNLOCK":
            held_low_prio.pop(ev.resource, None)
            updated.append(
                KernelEvent(
                    ev.timestamp_us,
                    ev.cpu,
                    ev.thread,
                    ev.priority,
                    ev.event_type,
                    ev.resource,
                    ev.duration_us,
                    protocol="PRIO_INHERIT",
                )
            )
        else:
            updated.append(ev)
    return updated


def render_markdown_report(before: dict[str, Any], after: dict[str, Any], resource: str) -> str:
    """Export QNX 8.0 host profiler comparison report as Markdown."""
    p99_before = before["mutex_wait_p99_us"]
    p99_after = after["mutex_wait_p99_us"]
    reduction = round(((p99_before - p99_after) / p99_before) * 100.0, 1) if p99_before > 0 else 0.0
    return "\n".join(
        [
            f"# QNXTraceLab Host Profiler Report (`{resource}`)",
            f"- **Events Analyzed:** `{before['event_count']}` across CPUs `{before['cpus_observed']}`",
            f"- **Detected Unbounded Priority Inversions (Before):** `{before['inversion_count']}`",
            f"- **Mutex Wait P99 (Before `PTHREAD_PRIO_NONE`):** `{p99_before} us`",
            f"- **Mutex Wait P99 (After `PTHREAD_PRIO_INHERIT`):** `{p99_after} us` (`-{reduction}%` reduction)",
            f"- **ISR Preemption Overhead:** `{before['isr_overhead_us']} us`",
        ]
    )
