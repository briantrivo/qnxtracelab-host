# QNXTraceLab — Multi-Core QNX 8.0 Kernel Trace & Priority-Inversion Host Profiler

Built for **QNX Global Hackathon** (`https://qnx.devpost.com/`, **$50,000 USD**, Category: **Developer Tooling & Host Tools**, completely distinct from `QNXGuard` *Automotive & Mobility* and `PulseRTOS-Med` *Robotics & Medical*).

- **Live Browser Host Profiler (GitHub Pages):** https://briantrivo.github.io/qnxtracelab-host/
- **Public 1080p Demo Video (YouTube):** https://youtu.be/y4nxPvpZqmA
- **GitHub Repository:** https://github.com/briantrivo/qnxtracelab-host
- **License:** MIT

## Capabilities (Developer Tooling & Host Tools)
1. **Unbounded Priority Inversion Detector (`src/profiler_engine.py`):** Scans QNX 8.0 `tracelogger` event timelines (`THREAD_RUN`, `MUTEX_LOCK`, `MUTEX_BLOCK`, `ISR_ENTER`), pinpointing exact intervals where low-priority mutex holders (`diag_logger`) stall high-priority threads (`flight_ctrl`, `actuator_pid`) while medium-priority threads preempt.
2. **One-Click `PTHREAD_PRIO_INHERIT` Fix Simulation:** Models migrating the hotspot mutex (`mtx_imu_bus`) from `PTHREAD_PRIO_NONE` to `PTHREAD_PRIO_INHERIT`, reducing Mutex Wait P99 from **`1,840.0 us`** -> **`95.0 us`** (`-94.8%`) with zero inversions remaining.
3. **Zero-Heap C11 `.kev` Event Scanner (`src/kev_trace_parser.c` + `Makefile`):** Built with `#ifdef __QNXNTO__` (`<sys/trace.h>`) alongside a portable C11 host CLI target.
4. **Interactive Multi-Core Gantt UI (`web/index.html` / `docs/index.html`):** Visualizes CPU 0–3 kernel lanes and lets developers toggle `PTHREAD_PRIO_INHERIT` before/after comparison live.

## Verification
```bash
python -m unittest discover -s tests -v   # 15/15 unit & trace tests PASS
python src/cli_profiler.py                # Generates before/after JSON + Markdown dossier
```
