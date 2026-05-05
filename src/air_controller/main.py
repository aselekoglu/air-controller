"""CLI entry: camera → MediaPipe → gestures → MIDI + overlay."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

# Reduce OpenCV stderr spam when probing non-existent indices (must run before cv2 import).
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")

import cv2
import numpy as np

from air_controller.capture import Camera
from air_controller.gestures import GestureEngine
from air_controller.latency import LatencyStats, now_ns
from air_controller.mapping import AxisMapper, Calibration, MappingConfig, unit_to_midi7
from air_controller.midi_out import MidiEmitter
from air_controller.overlay import draw_overlay
from air_controller.settings import load_config, save_profile
from air_controller.tracking import HandTracker

WINDOW_TITLE = "Air Controller"


def _macos_bring_process_forward() -> None:
    """Best-effort: activate this process so the OpenCV window isn't hidden."""
    if sys.platform != "darwin":
        return
    script = (
        "tell application \"System Events\" to set frontmost of "
        f"first process whose unix id is {os.getpid()} to true"
    )
    try:
        subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True,
            timeout=3,
            check=False,
        )
    except (FileNotFoundError, subprocess.SubprocessError, OSError):
        pass


def _open_preview_window(*, device_index: int, max_side: int) -> None:
    """Create the OpenCV preview window and run one GUI tick.

    On macOS (Cocoa HighGUI), calling ``resizeWindow`` before the first
    ``imshow`` + ``waitKey`` often yields a process that runs (Dock bounce)
    but no visible window. Optionally start the helper thread OpenCV exposes
    for interactive sessions.

    Open this window *before* MediaPipe / camera heavy init when possible:
    initializing GPU/GL elsewhere first can leave HighGUI with no real window.
    """
    if sys.platform == "darwin":
        try:
            cv2.startWindowThread()
        except (AttributeError, cv2.error):
            pass
    cv2.namedWindow(WINDOW_TITLE, cv2.WINDOW_NORMAL)
    idle = _idle_frame(device_index, max_side)
    cv2.imshow(WINDOW_TITLE, idle)
    cv2.waitKey(1)
    cv2.resizeWindow(WINDOW_TITLE, 720, 520)
    try:
        cv2.moveWindow(WINDOW_TITLE, 72, 72)
    except cv2.error:
        pass
    prop = getattr(cv2, "WND_PROP_TOPMOST", None)
    if prop is not None:
        try:
            cv2.setWindowProperty(WINDOW_TITLE, prop, 1)
            cv2.imshow(WINDOW_TITLE, idle)
            cv2.waitKey(50)
            cv2.setWindowProperty(WINDOW_TITLE, prop, 0)
        except cv2.error:
            pass
    for _ in range(8):
        cv2.imshow(WINDOW_TITLE, idle)
        cv2.waitKey(5)
    if sys.platform == "darwin":
        _macos_bring_process_forward()
        for _ in range(4):
            cv2.imshow(WINDOW_TITLE, idle)
            cv2.waitKey(5)


def _resize_longest_side(bgr: np.ndarray, max_side: int) -> np.ndarray:
    h, w = bgr.shape[:2]
    m = max(h, w)
    if m <= max_side:
        return bgr
    scale = max_side / float(m)
    nw, nh = int(w * scale), int(h * scale)
    return cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)


def _list_cameras(probe_max_index: int) -> None:
    print(
        f"OpenCV camera indices 0–{probe_max_index} that open successfully "
        f"(raise camera.probe_max_index in YAML if you have more devices):",
        file=sys.stderr,
    )
    any_ok = False
    for i in range(int(probe_max_index) + 1):
        ok = Camera.probe(i)
        any_ok = any_ok or ok
        print(f"  [{i}] {'open' if ok else 'closed'}", file=sys.stderr)
    if not any_ok:
        print("No indices opened. Check Continuity Camera / permissions.", file=sys.stderr)


def _idle_frame(device_index: int, max_side: int) -> np.ndarray:
    """BGR placeholder when no frame yet (keeps GUI alive)."""
    side = min(640, max_side)
    img = np.zeros((side, side, 3), dtype=np.uint8)
    cv2.putText(
        img,
        f"Camera {device_index}: waiting for frames...",
        (12, side // 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (200, 200, 200),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        img,
        "[ ] cycle device   0-9 select   q quit",
        (12, side // 2 + 28),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        (180, 180, 180),
        1,
        cv2.LINE_AA,
    )
    return img


def _pump_preview_window(
    *,
    vis: np.ndarray,
    hand,
    gesture,
    fps_smooth: float,
    latency: LatencyStats,
    t_cap_ns: int | None = None,
    frame_monotonic_ns: int | None = None,
    cc_x: int,
    cc_y: int,
    cc_open: int,
    midi_x: int,
    midi_y: int,
    midi_open: int,
    device_index: int,
    frame_index: int,
    midi_channel: int,
    mapping_mode: str,
    calibration_saved: bool,
    relative_span: float,
    smoothing_preset: str,
    smoothing_alpha: float,
    filter_lag_hint_ms: float,
    **kwargs: object,
) -> int:
    """imshow + waitKey; briefly request topmost on macOS so the window surfaces."""
    ts = t_cap_ns if t_cap_ns is not None else frame_monotonic_ns
    _ = kwargs  # tolerate legacy callers
    draw_overlay(
        vis,
        hand,
        gesture,
        fps=fps_smooth,
        latency=latency,
        frame_monotonic_ns=ts,
        cc_x=cc_x,
        cc_y=cc_y,
        cc_open=cc_open,
        midi_x=midi_x,
        midi_y=midi_y,
        midi_open=midi_open,
        camera_index=device_index,
        midi_channel=midi_channel,
        mapping_mode=mapping_mode,
        calibration_saved=calibration_saved,
        relative_span=relative_span,
        smoothing_preset=smoothing_preset,
        smoothing_alpha=smoothing_alpha,
        filter_lag_hint_ms=filter_lag_hint_ms,
    )
    cv2.imshow(WINDOW_TITLE, vis)
    prop = getattr(cv2, "WND_PROP_TOPMOST", None)
    if prop is not None and frame_index < 4:
        try:
            cv2.setWindowProperty(WINDOW_TITLE, prop, 1 if frame_index < 2 else 0)
        except cv2.error:
            pass
    return cv2.waitKey(1) & 0xFF


def _process_camera_hotkeys(
    key: int,
    cam: Camera,
    device_index: int,
    gesture_engine: GestureEngine,
    probe_max_index: int,
) -> tuple[Camera, int, bool]:
    """Handle q, [, ], 0–9. Returns (cam, device_index, quit)."""
    if key == ord("q"):
        return cam, device_index, True

    new_idx: int | None = None
    if key == ord("["):
        new_idx = Camera.next_available_index(device_index, -1, probe_max_index=probe_max_index)
    elif key == ord("]"):
        new_idx = Camera.next_available_index(device_index, 1, probe_max_index=probe_max_index)
    elif ord("0") <= key <= ord("9"):
        cand = key - ord("0")
        if Camera.probe(cand):
            new_idx = cand
        else:
            print(f"Camera index {cand} does not open; staying on {device_index}.", file=sys.stderr)

    if new_idx is not None and new_idx != device_index:
        print(f"Switching camera {device_index} -> {new_idx}", file=sys.stderr)
        cam.release()
        gesture_engine.reset()
        return Camera(device_index=new_idx), new_idx, False

    return cam, device_index, False


def _filter_lag_hint_ms(alpha: float, fps: float) -> float:
    """Rough EMA settling time constant × scale (milliseconds); not exact group delay."""
    a = max(1e-6, float(alpha))
    period_s = 1.0 / max(1.0, float(fps))
    return (1.0 - a) / a * period_s * 1000.0


def _gesture_profile_fields(gesture_engine: GestureEngine, g_cfg: dict) -> dict:
    return {
        "smoothing_preset": gesture_engine.smoothing_preset_name,
        "smoothing_alpha": float(gesture_engine.smoothing_alpha),
        "open_score_high": float(g_cfg.get("open_score_high", 0.42)),
        "open_score_low": float(g_cfg.get("open_score_low", 0.30)),
        "axis_dead_zone": float(g_cfg.get("axis_dead_zone", 0.02)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Air Controller — hand gestures to MIDI")
    parser.add_argument("--config", type=Path, default=None, help="YAML config path")
    parser.add_argument(
        "--profile",
        type=Path,
        default=None,
        help="YAML merged on top of --config (or bundled defaults); use for saved calibration / mapping",
    )
    parser.add_argument("--camera", type=int, default=None, help="Initial camera device index (overrides config)")
    parser.add_argument(
        "--list-cameras",
        action="store_true",
        help="Print which device indices (0..probe_max_index) open, then exit",
    )
    parser.add_argument(
        "--dump-profile",
        type=Path,
        default=None,
        help="Path written when you press o (default: ./air-controller-profile.yaml)",
    )
    parser.add_argument(
        "--log-csv",
        type=Path,
        default=None,
        help="Write coarse latency rows every ~15 frames",
    )
    args = parser.parse_args(argv)

    if args.list_cameras:
        cfg0 = load_config(args.config, profile=args.profile)
        pm = int(cfg0.get("camera", {}).get("probe_max_index", 1))
        _list_cameras(pm)
        return 0

    cfg = load_config(args.config, profile=args.profile)
    cam_cfg = cfg.get("camera", {})
    midi_cfg = cfg.get("midi", {})
    track_cfg = cfg.get("tracking", {})
    g_cfg = cfg.get("gestures", {})
    lat_cfg = cfg.get("latency", {})
    m_cfg = cfg.get("mapping", {})

    device_index = int(args.camera if args.camera is not None else cam_cfg.get("device_index", 0))
    probe_max_index = int(cam_cfg.get("probe_max_index", 1))
    max_side = int(cam_cfg.get("max_frame_side", 640))
    port_name = str(midi_cfg.get("port_name", "Air Controller"))
    channel = int(midi_cfg.get("channel", 0))
    cc_x = int(midi_cfg.get("cc_x", 16))
    cc_y = int(midi_cfg.get("cc_y", 17))
    cc_open = int(midi_cfg.get("cc_open", 18))
    lat_window = int(lat_cfg.get("rolling_window", 120))
    min_cc_ms = float(midi_cfg.get("min_interval_ms", 0.0))

    calib = Calibration.from_dict(cfg.get("calibration"))
    map_cfg = MappingConfig.from_dict(m_cfg)
    mapper = AxisMapper(map_cfg, calib)

    gesture_engine = GestureEngine(
        open_high=float(g_cfg.get("open_score_high", 0.42)),
        open_low=float(g_cfg.get("open_score_low", 0.30)),
        smoothing_alpha=float(g_cfg.get("smoothing_alpha", 0.35)),
        axis_dead_zone=float(g_cfg.get("axis_dead_zone", 0.02)),
        smoothing_preset=str(g_cfg.get("smoothing_preset", "custom")),
    )

    _open_preview_window(device_index=device_index, max_side=max_side)

    cam = Camera(device_index=device_index)
    tracker = HandTracker(model_complexity=int(track_cfg.get("model_complexity", 0)))
    midi = MidiEmitter(port_name=port_name, channel=channel, min_interval_ms=min_cc_ms)
    latency = LatencyStats(window=lat_window)

    log_f = None
    try:
        if args.log_csv is not None:
            log_f = open(args.log_csv, "w", encoding="utf-8")
            log_f.write("t_mono_ns,cap_to_midi_p50_ms,cap_to_midi_p95_ms,fps\n")
    except OSError as e:
        print(f"Could not open --log-csv: {e}", file=sys.stderr)

    print(f"Virtual MIDI output: '{midi.port_name}'", file=sys.stderr)
    print(
        f"Camera index {device_index}. Preview window title: '{WINDOW_TITLE}'. "
        "If you do not see it, use Cmd+` or Mission Control to bring Python/OpenCV forward.",
        file=sys.stderr,
    )
    print(
        "Keys: [ / ] cameras | 0–9 jump | n neutral | o save profile | q quit.",
        file=sys.stderr,
    )
    if args.profile is not None:
        print(f"Active profile overlay: {args.profile}", file=sys.stderr)

    prev = time.perf_counter()
    fps_smooth = 30.0
    frame_index = 0
    lag_hint = 0.0

    try:
        while True:
            ok, frame_bgr, t_cap_ns = cam.read_latest()
            lag_hint = _filter_lag_hint_ms(gesture_engine.smoothing_alpha, fps_smooth)

            if not ok or frame_bgr is None:
                gesture_engine.reset()
                vis = _idle_frame(device_index, max_side)
                key = _pump_preview_window(
                    vis=vis,
                    hand=None,
                    gesture=None,
                    fps_smooth=fps_smooth,
                    latency=latency,
                    t_cap_ns=None,
                    cc_x=cc_x,
                    cc_y=cc_y,
                    cc_open=cc_open,
                    midi_x=0,
                    midi_y=0,
                    midi_open=0,
                    device_index=device_index,
                    frame_index=frame_index,
                    midi_channel=channel,
                    mapping_mode=mapper.cfg.mode,
                    calibration_saved=calib.saved,
                    relative_span=mapper.cfg.relative_span,
                    smoothing_preset=gesture_engine.smoothing_preset_name,
                    smoothing_alpha=gesture_engine.smoothing_alpha,
                    filter_lag_hint_ms=lag_hint,
                )
                frame_index += 1
                cam, device_index, quit_app = _process_camera_hotkeys(
                    key, cam, device_index, gesture_engine, probe_max_index
                )
                if quit_app:
                    break
                if key == ord("o"):
                    outp = args.dump_profile or Path("air-controller-profile.yaml")
                    save_profile(
                        outp,
                        calibration=calib,
                        mapping=mapper.cfg,
                        gestures=_gesture_profile_fields(gesture_engine, g_cfg),
                    )
                    print(f"Wrote profile YAML to {outp.resolve()}", file=sys.stderr)
                time.sleep(0.02)
                continue

            small = _resize_longest_side(frame_bgr, max_side)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)

            hand = tracker.process(rgb)
            t_after_infer = now_ns()

            midi_x = midi_y = midi_open = 0
            gesture = None

            if hand is None:
                gesture_engine.reset()
            else:
                gesture = gesture_engine.update(hand)
                ux, uy = mapper.map_xy(gesture.axis_x, gesture.axis_y)
                midi_x = unit_to_midi7(ux)
                midi_y = unit_to_midi7(uy)
                midi_open = int(gesture.open_cc)
                t_m = now_ns()
                midi.send_cc(cc_x, midi_x, now_ns_val=t_m)
                midi.send_cc(cc_y, midi_y, now_ns_val=t_m)
                midi.send_cc(cc_open, midi_open, now_ns_val=t_m)

            t_after_midi = now_ns()
            latency.record_stages(t_cap_ns, t_after_infer, t_after_midi)

            now = time.perf_counter()
            dt = max(1e-6, now - prev)
            prev = now
            fps_smooth = fps_smooth * 0.9 + (1.0 / dt) * 0.1

            if log_f is not None and frame_index % 15 == 0:
                snap = latency.snapshot()
                p50, p95 = snap["cap_to_midi"]
                log_f.write(f"{now_ns()},{p50:.3f},{p95:.3f},{fps_smooth:.2f}\n")
                log_f.flush()

            vis = small.copy()
            key = _pump_preview_window(
                vis=vis,
                hand=hand,
                gesture=gesture,
                fps_smooth=fps_smooth,
                latency=latency,
                t_cap_ns=t_cap_ns,
                cc_x=cc_x,
                cc_y=cc_y,
                cc_open=cc_open,
                midi_x=midi_x,
                midi_y=midi_y,
                midi_open=midi_open,
                device_index=device_index,
                frame_index=frame_index,
                midi_channel=channel,
                mapping_mode=mapper.cfg.mode,
                calibration_saved=calib.saved,
                relative_span=mapper.cfg.relative_span,
                smoothing_preset=gesture_engine.smoothing_preset_name,
                smoothing_alpha=gesture_engine.smoothing_alpha,
                filter_lag_hint_ms=lag_hint,
            )
            frame_index += 1

            cam, device_index, quit_app = _process_camera_hotkeys(
                key, cam, device_index, gesture_engine, probe_max_index
            )
            if quit_app:
                break

            if key == ord("n") and gesture is not None:
                calib.neutral_x = float(gesture.axis_x)
                calib.neutral_y = float(gesture.axis_y)
                calib.saved = True
                print(
                    f"Neutral capture: x={calib.neutral_x:.3f} y={calib.neutral_y:.3f} (use mapping.mode relative)",
                    file=sys.stderr,
                )
            elif key == ord("o"):
                outp = args.dump_profile or Path("air-controller-profile.yaml")
                save_profile(
                    outp,
                    calibration=calib,
                    mapping=mapper.cfg,
                    gestures=_gesture_profile_fields(gesture_engine, g_cfg),
                )
                print(f"Wrote profile YAML to {outp.resolve()}", file=sys.stderr)

    finally:
        tracker.close()
        midi.close()
        cam.release()
        cv2.destroyAllWindows()
        if log_f is not None:
            log_f.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
