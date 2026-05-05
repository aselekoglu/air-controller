# Air Controller — phased roadmap

**Purpose:** Single checklist for the gesture → MIDI machine-vision controller (macOS, Apple Silicon first). **Every agent and human contributor** should read this file at the start of work and **update it** when phase status, scope, or verification reality changes.

**Last updated:** 2026-05-04

**Current focus:** Phase 2 — **implemented in repo**; user verification (profiles, relative mode + neutral, MIDI rate limit feel) still encouraged.

---

## How to use this file (agents)

1. **Start:** Read the **Current phase** section and open linked code paths when they exist.
2. **During work:** Add bullets under **Notes** for discoveries, blockers, or deferred items; do not hide scope creep.
3. **End (same session or before merge):** Check/uncheck boxes to match reality; bump **Last updated**; add **Session notes** if helpful.
4. **Completing a phase:** Only check **Phase complete** when **all** that phase’s verification bullets are satisfied (or explicitly waived in **Notes** with reason).

---

## Product goals (summary)

- **Gestures:** up/down, left/right, open hand vs closed hand → MIDI (Logic + AU/VSTs).
- **Platform:** macOS, **optimized for M1 and newer** (arm64); latency and jitter are first-class.
- **v1 visuals:** OpenCV **bbox + labels** (debug + confidence + **latency p50/p95** + FPS).
- **Future:** Floating **3D** visual layer (Airwave Player–style feel), separate from v1 overlay.
- **Honest scope:** Webcam cannot match dedicated IR @ 90 fps + ROLI hardware stack; maximize **measured** in-app pipeline latency and document Logic buffer path.

---

## Phase 1 — Playable core + overlay + latency telemetry

**Goal:** Prove the musical loop: camera → hand landmarks → axes + open/closed → virtual MIDI port → Logic/plugin, with **visible** latency stats and **latest-frame-only** capture policy.

### Deliverables

- [x] Python project scaffold (`pyproject.toml` or `requirements.txt`), runnable entrypoint
- [x] Webcam capture (OpenCV initially; AVFoundation only if profiling demands)
- [x] Hand tracking (MediaPipe Hands w/ Apple Silicon–friendly delegate **or** Apple Vision — **benchmark** on target Mac)
- [x] Gesture mapping: 2 continuous axes + open/closed (hysteresis)
- [x] Virtual MIDI port (`python-rtmidi` / `mido`) visible in Logic
- [x] `src/latency.py`: `monotonic_ns` boundaries, rolling p50/p95, frame age when API allows
- [x] `src/overlay.py`: bbox, labels (axes, CCs, state, confidence, FPS, **latency**)
- [x] README: Logic routing, **low-latency** host settings, virtual port name, exposure tips

### Verification

- [ ] Logic MIDI monitor shows stable CCs; overlay CC labels match host within smoothing delay
- [ ] In-app **capture→MIDI p95** baselined and recorded in README; no runaway **frame age** (queue backlog)
- [ ] 120 BPM musical sanity check (subjective + optional metronome)
- [ ] Open/closed false toggle count acceptable in 60 s test

### Phase complete

- [ ] **Phase 1 complete** (all above checked)

### Notes

- Phase 1 app entrypoint: `air-controller` (see `README.md`). Uses **MediaPipe Hands** (`model_complexity` from YAML, default `0`), **CPU inference** on macOS (no GPU delegate in Python stack). **OpenCV** capture with bounded grab-drain, **CC16/17/18** defaults. Default **`max_frame_side` 384** for FPS (tune 320–640 in YAML).
- **TODO:** benchmark **MediaPipe vs Apple Vision** on your M-series Mac; optional GPU delegate once the baseline path is stable.
- **Python:** `pyproject.toml` allows **3.8+** for portability; use **3.10+** on Apple Silicon for day-to-day.

---

## Phase 2 — Controller depth

**Goal:** Musician-grade mapping and stability without hiding latency cost.

### Deliverables

- [x] Calibration (neutral pose, range limits)
- [x] Curves, dead zones, axis invert, relative vs absolute
- [x] MIDI rate limiting; profiles (save/load)
- [x] Smoothing presets (**responsive vs steady**) with **documented added group delay**
- [ ] Optional: MPE-style routing helper *(deferred)*
- [x] Optional: session latency export (e.g. CSV summary) via `--log-csv`

### Verification

- [ ] Profiles restore identical behavior across restarts
- [ ] Documented smoothing preset ↔ measured latency tradeoff validated

### Phase complete

- [ ] **Phase 2 complete**

### Notes

- **Phase 2 code:** `mapping.py` (absolute/relative, invert, contrast, output dead zone); **`n`** / **`o`** hotkeys; **`--profile`** merge; **`--log-csv`**; `midi.min_interval_ms`; `gestures.smoothing_preset` (**responsive** / **steady** / **custom**). **MPE helper** deferred.
- **`_pump_preview_window`:** accepts **`t_cap_ns`** and **`frame_monotonic_ns`** (alias) to avoid `TypeError` on older call sites.

---

## Phase 3 — Floating 3D visuals (future)

**Goal:** Separate window/overlay with reactive 3D art driven by control streams (OSC/WebSocket/shared state); **not** required for core MIDI shipping.

### Deliverables

- [ ] Stable control stream API from core app
- [ ] Viewer app (Metal / Unity / Bevy / Three.js + Electron — TBD)
- [ ] Performance: does not starve Phase 1–2 latency budget

### Phase complete

- [ ] **Phase 3 complete**

### Notes

- _Defer until Phase 1–2 stable._

---

## Phase 4 — Deeper host integration (optional)

**Goal:** Evaluate **JUCE** AU MIDI-effect vs standalone for in-Logic placement.

### Deliverables

- [ ] Spike / decision doc in repo
- [ ] If go: minimal AU that forwards or generates from shared spec

### Phase complete

- [ ] **Phase 4 complete** or **explicitly cancelled** with reason

### Notes

- _Add session notes here._

---

## Session log (optional, most recent first)

| Date       | Agent / author | Summary |
|------------|------------------|---------|
| 2026-05-04 | Agent            | Phase 2: mapping + calibration (`n`/`o`), `--profile`, smoothing presets, MIDI `min_interval_ms`, `--log-csv`. |
| 2026-05-04 | Agent            | Overlay: color CC legend + bars; README FPS/CPU + Analog Lab MIDI learn; default `max_frame_side` 384 + `tracking` YAML for MediaPipe complexity. |
| 2026-05-04 | Agent            | Fix UI freeze: `read_latest()` used unbounded `grab()` loop, which never returns on a live camera and starves `waitKey`; cap drains + set `CAP_PROP_BUFFERSIZE` when supported. |
| 2026-05-04 | Agent            | macOS preview still hidden (Dock only): open HighGUI **before** `HandTracker`/camera; stronger `imshow`/`waitKey` pump, `moveWindow`, TOPMOST pulse; optional `osascript` frontmost for Python PID. |
| 2026-05-04 | Agent            | macOS preview invisible: Cocoa HighGUI needs first `imshow`+`waitKey` before `resizeWindow`; added `_open_preview_window` + optional `startWindowThread`; README notes `opencv-python` vs headless. |
| 2026-05-04 | Agent            | Fix preview crash: main loop passed `frame_monotonic_ns` to `_pump_preview_window` but the helper expects `t_cap_ns` (TypeError on first good frame). |
| 2026-05-04 | Agent            | Phase 1 scaffold: `air_controller` package, MIDI virtual port, MediaPipe, overlay, latency stats. |

---

## References

- Detailed technical plan in Cursor: search saved plans for **Airwave-style gesture MIDI** (filename may look like `airwave-style_gesture_midi_*.plan.md` under your Cursor plans directory).
- ROLI Airwave product context: [Airwave Create](https://roli.com/uk/product/airwave-create) (hardware reference only).
