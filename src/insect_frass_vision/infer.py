from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from ultralytics import YOLO

from .plc import PlcPoint, S7BlockWriter, S7CoordinateWriter

COLORS = {0: (40, 60, 240), 1: (30, 190, 80)}  # BGR: insect red, frass green
WINDOW_NAME = "Insect-Frass Segmentation (q to quit)"
PANEL_WIDTH = 390
VISION_SETTLE_SECONDS = 0.3
VISION_SAMPLE_SECONDS = 0.5


@dataclass
class PointWindow:
    """Average valid detections and emit at most one PLC point per interval."""

    started_at: float
    samples: list[tuple[float, float, float]] = field(default_factory=list)

    def add(self, detection: dict[str, Any] | None) -> None:
        if detection is None or detection["center_px"] is None:
            return
        x, y = detection["center_px"]
        self.samples.append((float(x), float(y), float(detection["confidence"])))

    def ready(self, now: float, interval_seconds: float) -> bool:
        return now - self.started_at >= interval_seconds

    def take(self, now: float) -> tuple[float, float, float, int] | None:
        if not self.samples:
            averaged = None
        else:
            values = np.asarray(self.samples, dtype=np.float64)
            averaged = (float(values[:, 0].mean()), float(values[:, 1].mean()),
                        float(values[:, 2].mean()), len(self.samples))
        self.started_at = now
        self.samples.clear()
        return averaged


def analyze_result(result: Any) -> tuple[np.ndarray, dict[str, Any]]:
    height, width = result.orig_shape
    class_mask = np.zeros((height, width), dtype=np.uint8)
    detections: list[dict[str, Any]] = []
    confidences: dict[int, list[float]] = {0: [], 1: []}
    unions: dict[int, np.ndarray] = {
        0: np.zeros((height, width), dtype=bool),
        1: np.zeros((height, width), dtype=bool),
    }
    if result.masks is not None and result.boxes is not None:
        masks = result.masks.data.cpu().numpy()
        classes = result.boxes.cls.int().cpu().tolist()
        scores = result.boxes.conf.cpu().tolist()
        for index, (mask, class_id, confidence) in enumerate(zip(masks, classes, scores)):
            binary = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST) > 0.5
            area = int(binary.sum())
            if class_id in unions:
                unions[class_id] |= binary
                confidences[class_id].append(float(confidence))
                class_mask[binary] = class_id + 1
            detections.append({
                "index": index,
                "class_id": class_id,
                "class": result.names.get(class_id, str(class_id)),
                "confidence": round(float(confidence), 4),
                "area_px": area,
                "area_ratio": round(area / (height * width), 6),
                "center_px": [round(float(np.nonzero(binary)[1].mean()), 2),
                              round(float(np.nonzero(binary)[0].mean()), 2)] if area else None,
            })
    classes_summary = {}
    for class_id, name in ((0, "insect"), (1, "frass")):
        area = int(unions[class_id].sum())
        scores = confidences[class_id]
        classes_summary[name] = {
            "area_px": area,
            "area_ratio": round(area / (height * width), 6),
            "confidence_mean": round(float(np.mean(scores)), 4) if scores else 0.0,
            "instances": len(scores),
        }
    # The acquisition view contains only insect and frass. Make visible classes
    # mutually exclusive: insect takes priority over the underlying frass mask.
    visible_frass = unions[1] & ~unions[0]
    class_mask[unions[1]] = 2
    class_mask[unions[0]] = 1
    frass_area = int(visible_frass.sum())
    classes_summary["frass"]["area_px"] = frass_area
    classes_summary["frass"]["area_ratio"] = round(frass_area / (height * width), 6)
    return class_mask, {
        "image_width": width,
        "image_height": height,
        "classes": classes_summary,
        "detections": detections,
    }


def overlay_mask(image: np.ndarray, class_mask: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    color_layer = np.zeros_like(image)
    active = class_mask > 0
    for class_id, color in COLORS.items():
        color_layer[class_mask == class_id + 1] = color
    output = image.copy()
    output[active] = cv2.addWeighted(image, 1 - alpha, color_layer, alpha, 0)[active]
    return output


def draw_summary(frame: np.ndarray, stats: dict[str, Any]) -> None:
    for row, (name, values) in enumerate(stats["classes"].items()):
        text = f"{name}: {values['area_ratio'] * 100:.2f}% conf={values['confidence_mean']:.2f}"
        cv2.putText(frame, text, (12, 28 + row * 28), cv2.FONT_HERSHEY_SIMPLEX,
                    0.65, COLORS[row], 2, cv2.LINE_AA)


def draw_insect_centers(frame: np.ndarray, detections: list[dict[str, Any]],
                        target: dict[str, Any] | None) -> None:
    for detection in detections:
        if detection["class"] != "insect" or detection["center_px"] is None:
            continue
        x_float, y_float = detection["center_px"]
        x, y = round(x_float), round(y_float)
        selected = detection is target
        color = (0, 255, 255) if selected else (255, 255, 255)
        radius = 8 if selected else 5
        cv2.drawMarker(frame, (x, y), color, cv2.MARKER_CROSS,
                       radius * 2, 2, cv2.LINE_AA)
        cv2.circle(frame, (x, y), radius, color, 2, cv2.LINE_AA)


def draw_average_target(frame: np.ndarray,
                        average: tuple[float, float, float, int] | None,
                        interval_ms: int, pending_samples: int) -> None:
    """Mark the stable average position without covering the camera image with text."""
    if average is not None:
        x, y, confidence, sample_count = average
        point = (round(x), round(y))
        cv2.drawMarker(frame, point, (255, 255, 0), cv2.MARKER_DIAMOND,
                       22, 2, cv2.LINE_AA)


def add_status_panel(frame: np.ndarray, stats: dict[str, Any],
                     target: dict[str, Any] | None,
                     average: tuple[float, float, float, int] | None,
                     interval_ms: int, pending_samples: int,
                     plc_monitor: dict[str, Any], recording: bool) -> np.ndarray:
    """Append status text beside the camera image, never over the detection area."""
    vision_panel = np.full((frame.shape[0], PANEL_WIDTH, 3), 24, dtype=np.uint8)
    plc_panel = np.full((frame.shape[0], PANEL_WIDTH, 3), 24, dtype=np.uint8)
    vision_lines: list[tuple[str, tuple[int, int, int]]] = [
        ("VISION STATUS", (240, 240, 240))]
    for class_id, name in enumerate(("insect", "frass")):
        values = stats["classes"][name]
        vision_lines.append((f"{name}: {values['area_ratio'] * 100:.2f}%", COLORS[class_id]))
        vision_lines.append((f"  conf={values['confidence_mean']:.2f}  n={values['instances']}",
                             COLORS[class_id]))
    if target is None:
        vision_lines.append(("TARGET: NONE", (60, 60, 240)))
    else:
        x, y = target["center_px"]
        vision_lines.append((f"TARGET X={x:.1f} Y={y:.1f}", (0, 255, 255)))
    if average is None:
        vision_lines.append((f"AVG: COLLECTING ({pending_samples})", (255, 255, 0)))
    else:
        x, y, confidence, sample_count = average
        vision_lines.extend([
            (f"AVG X={x:.1f} Y={y:.1f}", (255, 255, 0)),
            (f"  conf={confidence:.2f}  samples={sample_count}", (255, 255, 0)),
        ])
    vision_lines.append(("Vision wait: 300ms + sample: 500ms", (230, 230, 230)))

    plc_lines: list[tuple[str, tuple[int, int, int]]] = [
        ("PLC SEND DATA", (120, 210, 255))]
    if not plc_monitor["enabled"]:
        plc_lines.append(("PREVIEW / NOT CONNECTED", (130, 130, 130)))
    else:
        plc_lines.extend([
            (f"Sequence = {plc_monitor['sequence']}", (230, 230, 230)),
            (f"PointCount = {plc_monitor['point_count']}", (230, 230, 230)),
            (f"BlockValid = {int(plc_monitor['point_valid'])}", (80, 220, 255)),
            (f"BlockDone = {plc_monitor['point_done']}", (80, 220, 255)),
            (f"State: {plc_monitor['state']}", (120, 210, 255)),
            ("POINT ARRAY", (180, 220, 240)),
        ])
        plc_lines.extend([
            (f"P{index:02d}  X={x:7.1f}  Y={y:7.1f}", (215, 215, 215))
            for index, (x, y) in enumerate(plc_monitor["points"])
        ])
    for row, (text, color) in enumerate(vision_lines):
        cv2.putText(vision_panel, text, (18, 35 + row * 31),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.58, color, 2, cv2.LINE_AA)
    for row, (text, color) in enumerate(plc_lines):
        cv2.putText(plc_panel, text, (14, 30 + row * 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.46, color, 1, cv2.LINE_AA)
    button_top = max(10, frame.shape[0] - 52)
    button_left = PANEL_WIDTH - 175
    button_color = (35, 165, 55) if recording else (70, 70, 70)
    cv2.rectangle(vision_panel, (button_left, button_top),
                  (PANEL_WIDTH - 15, frame.shape[0] - 14),
                  button_color, -1)
    cv2.rectangle(vision_panel, (button_left, button_top),
                  (PANEL_WIDTH - 15, frame.shape[0] - 14),
                  (235, 235, 235), 2)
    cv2.putText(vision_panel, f"SAVE {'ON' if recording else 'OFF'}",
                (button_left + 28, button_top + 26), cv2.FONT_HERSHEY_SIMPLEX,
                0.52, (255, 255, 255), 2, cv2.LINE_AA)
    return np.hstack((plc_panel, frame, vision_panel))


def plan_coverage_path(mask: np.ndarray, spacing: int = 24,
                       min_area: int = 80) -> list[tuple[int, int]]:
    """Create a serpentine coverage path inside connected mask regions."""
    if spacing < 2:
        raise ValueError("spacing must be at least 2 pixels")
    binary = (mask > 0).astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(binary, 8)
    components = [index for index in range(1, count)
                  if int(stats[index, cv2.CC_STAT_AREA]) >= min_area]
    components.sort(key=lambda index: (centroids[index][1], centroids[index][0]))
    path: list[tuple[int, int]] = []
    for component in components:
        left = int(stats[component, cv2.CC_STAT_LEFT])
        top = int(stats[component, cv2.CC_STAT_TOP])
        width = int(stats[component, cv2.CC_STAT_WIDTH])
        height = int(stats[component, cv2.CC_STAT_HEIGHT])
        rows = list(range(top, top + height, spacing))
        bottom = top + height - 1
        if not rows or rows[-1] != bottom:
            rows.append(bottom)
        reverse = False
        for y in rows:
            xs = np.flatnonzero(labels[y, left:left + width] == component) + left
            if not xs.size:
                continue
            splits = np.flatnonzero(np.diff(xs) > 1) + 1
            runs = np.split(xs, splits)
            row_points: list[tuple[int, int]] = []
            for run in runs:
                sampled = list(range(int(run[0]), int(run[-1]) + 1, spacing))
                if sampled[-1] != int(run[-1]):
                    sampled.append(int(run[-1]))
                row_points.extend((x, y) for x in sampled)
            if reverse:
                row_points.reverse()
            path.extend(row_points)
            reverse = not reverse
    return path


def nearest_path_index(path: list[tuple[int, int]],
                       reference: tuple[float, float] | None) -> int:
    """Return the waypoint nearest the current target or previous suction point."""
    if not path or reference is None:
        return 0
    rx, ry = reference
    return min(range(len(path)),
               key=lambda index: ((path[index][0] - rx) ** 2
                                  + (path[index][1] - ry) ** 2))


def resample_path(path: list[tuple[int, int]], max_points: int) -> list[tuple[int, int]]:
    """Keep the original route order while selecting evenly spaced waypoints."""
    if max_points < 1:
        raise ValueError("max_points must be positive")
    if len(path) <= max_points:
        return path
    indices = np.linspace(0, len(path) - 1, max_points, dtype=int)
    return [path[int(index)] for index in indices]


def plan_coverage_blocks(mask: np.ndarray, spacing: int = 24,
                         min_area: int = 80) -> list[list[tuple[int, int]]]:
    """Return one independent coverage path for each connected target region."""
    binary = (mask > 0).astype(np.uint8)
    count, labels, stats, centroids = cv2.connectedComponentsWithStats(binary, 8)
    components = [index for index in range(1, count)
                  if int(stats[index, cv2.CC_STAT_AREA]) >= min_area]
    components.sort(key=lambda index: (centroids[index][1], centroids[index][0]))
    blocks = []
    for component in components:
        component_mask = (labels == component).astype(np.uint8)
        path = plan_coverage_path(component_mask, spacing, min_area)
        if path:
            blocks.append(path)
    return blocks


def choose_and_orient_block(blocks: list[list[tuple[int, int]]],
                            reference: tuple[float, float] | None) -> list[tuple[int, int]]:
    """Choose the nearest region and start from its nearer path endpoint."""
    if not blocks:
        return []
    if reference is None:
        return blocks[0]
    rx, ry = reference
    block = min(blocks, key=lambda points: min(
        (x - rx) ** 2 + (y - ry) ** 2 for x, y in points))
    first_distance = (block[0][0] - rx) ** 2 + (block[0][1] - ry) ** 2
    last_distance = (block[-1][0] - rx) ** 2 + (block[-1][1] - ry) ** 2
    return list(reversed(block)) if last_distance < first_distance else block


def draw_coverage_path(frame: np.ndarray, path: list[tuple[int, int]],
                       active_index: int,
                       color: tuple[int, int, int] = (0, 220, 255),
                       thickness: int = 2) -> None:
    if not path:
        return
    points = np.asarray(path, dtype=np.int32).reshape((-1, 1, 2))
    if len(path) > 1:
        cv2.polylines(frame, [points], False, color, thickness, cv2.LINE_AA)
    for index, point in enumerate(path):
        cv2.circle(frame, point, 2, color, -1, cv2.LINE_AA)


def exclude_forbidden_area(target_mask: np.ndarray, forbidden_mask: np.ndarray,
                           clearance: int) -> np.ndarray:
    """Remove forbidden pixels and a nozzle safety margin from a target mask."""
    target = target_mask.astype(bool)
    forbidden = forbidden_mask.astype(np.uint8)
    if clearance > 0:
        size = clearance * 2 + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        forbidden = cv2.dilate(forbidden, kernel)
    return target & (forbidden == 0)


class Segmenter:
    def __init__(self, model: str | Path, conf: float = 0.25, device: str | None = None):
        self.model = YOLO(str(model))
        self.conf = conf
        self.device = device

    def predict(self, frame: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
        kwargs = {"source": frame, "conf": self.conf, "verbose": False}
        if self.device is not None:
            kwargs["device"] = self.device
        result = self.model.predict(**kwargs)[0]
        mask, stats = analyze_result(result)
        rendered = overlay_mask(frame, mask)
        return rendered, mask, stats


def infer_image(segmenter: Segmenter, source: Path, output: Path) -> None:
    image = cv2.imread(str(source))
    if image is None:
        raise RuntimeError(f"Cannot read image: {source}")
    rendered, mask, stats = segmenter.predict(image)
    draw_summary(rendered, stats)
    output.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output / f"{source.stem}_result.jpg"), rendered)
    cv2.imwrite(str(output / f"{source.stem}_mask.png"), mask)
    (output / f"{source.stem}.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def infer_stream(segmenter: Segmenter, source: str | int, output: Path | None,
                 show: bool = True, plc: S7CoordinateWriter | None = None,
                 plc_class: str = "insect", plc_path: bool = False,
                 path_spacing: int = 24, green_clearance: int = 8,
                 block_max_points: int = 8, initial_save: bool = False) -> None:
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        raise RuntimeError(f"Cannot open source: {source}")
    writer = None
    json_file = None
    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    record_state = {"enabled": initial_save}

    def toggle_save(event: int, x: int, y: int, _flags: int, _param: Any) -> None:
        right_panel_x = PANEL_WIDTH + width
        button_left = right_panel_x + PANEL_WIDTH - 175
        if (event == cv2.EVENT_LBUTTONUP
                and button_left <= x <= right_panel_x + PANEL_WIDTH - 15
                and max(10, height - 52) <= y <= height - 14):
            record_state["enabled"] = not record_state["enabled"]

    def open_recording() -> tuple[Any, Any]:
        base = output or Path("outputs/camera_result.mp4")
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        suffix = base.suffix or ".mp4"
        actual = base.with_name(f"{base.stem}_{timestamp}{suffix}")
        actual.parent.mkdir(parents=True, exist_ok=True)
        video = cv2.VideoWriter(str(actual), cv2.VideoWriter_fourcc(*"mp4v"), fps,
                                (width + PANEL_WIDTH * 2, height))
        metadata = actual.with_suffix(".jsonl").open("w", encoding="utf-8")
        print(f"Recording started: {actual}")
        return video, metadata
    frame_id = 0
    path_cursor = 0
    path_sequence = 0
    next_path_send_at = 0.0
    waiting_for_done = False
    # Before the first command, also confirm that PLC's PointDone is low so a
    # stale completion from a previous run cannot be mistaken for this point.
    waiting_for_done_reset = bool(plc_path and plc is not None)
    stable_path: list[tuple[int, int]] = []
    stable_display_path: list[tuple[int, int]] = []
    stable_candidate_paths: list[list[tuple[int, int]]] = []
    last_sent_point: tuple[float, float] | None = None
    path_mask_samples: list[np.ndarray] = []
    path_window_started = time.monotonic()
    point_sequence = 0
    point_window = PointWindow(time.monotonic())
    displayed_average: tuple[float, float, float, int] | None = None
    plc_monitor: dict[str, Any] = {
        "enabled": plc is not None, "x": "--", "y": "--",
        "confidence": "--", "sequence": "--", "point_count": "--",
        "points": [], "point_valid": False,
        "point_done": "--", "state": "preview" if plc is None else "initializing",
    }
    send_interval_ms = round((VISION_SETTLE_SECONDS + VISION_SAMPLE_SECONDS) * 1000)
    if show:
        # Keep the camera image at its native pixel size. The status panel adds
        # width outside it instead of scaling the combined frame into an old window.
        cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(WINDOW_NAME, toggle_save)
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            rendered, class_mask, stats = segmenter.predict(frame)
            stats.update({"frame": frame_id, "timestamp": time.time()})
            if record_state["enabled"] and writer is None:
                writer, json_file = open_recording()
            elif not record_state["enabled"] and writer is not None:
                writer.release()
                json_file.close()
                writer = None
                json_file = None
                print("Recording stopped")
            candidates = [d for d in stats["detections"]
                          if d["class"] == plc_class and d["center_px"] is not None]
            target = max(candidates, key=lambda d: d["confidence"], default=None)
            send_interval_seconds = send_interval_ms / 1000.0
            average_updated = False
            if not plc_path:
                now = time.monotonic()
                point_window.add(target)
                if point_window.ready(now, send_interval_seconds):
                    displayed_average = point_window.take(now)
                    average_updated = True
            path: list[tuple[int, int]] = []
            active_path_index = path_cursor
            if plc_path:
                class_value = 1 if plc_class == "insect" else 2
                target_mask = class_mask == class_value
                if plc_class == "insect":
                    target_mask = exclude_forbidden_area(
                        target_mask, class_mask == 2, green_clearance)
                now = time.monotonic()
                # While PLC is executing a path, keep that path immutable. With no
                # PLC attached, refresh the preview only once per T window.
                elapsed_since_refresh = now - path_window_started
                if (plc is None or not stable_path) and \
                        elapsed_since_refresh >= VISION_SETTLE_SECONDS:
                    path_mask_samples.append(target_mask.astype(np.uint8))
                window_ready = elapsed_since_refresh >= send_interval_seconds
                if window_ready and path_mask_samples and (plc is None or not stable_path):
                    consensus_mask = np.mean(path_mask_samples, axis=0) >= 0.5
                    reference = last_sent_point
                    if reference is None and target is not None:
                        reference = tuple(target["center_px"])
                    blocks = plan_coverage_blocks(consensus_mask, path_spacing)
                    stable_candidate_paths = blocks
                    stable_display_path = choose_and_orient_block(blocks, reference)
                    stable_path = resample_path(
                        stable_display_path,
                        min(block_max_points, S7BlockWriter.MAX_POINTS)) \
                        if stable_display_path else []
                    path_cursor = 0
                    path_mask_samples.clear()
                    path_window_started = now
                path = stable_path
                active_path_index = min(path_cursor, len(path) - 1) if path else 0
                for candidate_path in stable_candidate_paths:
                    draw_coverage_path(rendered, candidate_path, 0,
                                       color=(20, 20, 20), thickness=4)
                    draw_coverage_path(rendered, candidate_path, 0,
                                       color=(245, 245, 245), thickness=2)
                draw_coverage_path(rendered, stable_display_path, 0,
                                   color=(0, 220, 255), thickness=2)
            else:
                draw_insect_centers(rendered, stats["detections"],
                                    target if plc_class == "insect" else None)
                draw_average_target(rendered, displayed_average, send_interval_ms,
                                    len(point_window.samples))
            if plc is not None:
                if plc_path and waiting_for_done:
                    done = plc.read_done()
                    stats["plc_handshake"] = "waiting_point_done"
                    plc_monitor.update(point_valid=True, point_done=done,
                                       state="waiting PointDone=1")
                    if done is True and plc.set_point_valid(False):
                        waiting_for_done = False
                        waiting_for_done_reset = True
                        path_sequence += 1
                        stats["plc_handshake"] = "point_valid_cleared"
                        plc_monitor.update(point_valid=False,
                                           state="PointValid cleared")
                elif plc_path and waiting_for_done_reset:
                    done = plc.read_done()
                    stats["plc_handshake"] = "waiting_point_done_reset"
                    plc_monitor.update(point_valid=False, point_done=done,
                                       state="waiting PointDone=0")
                    if done is False:
                        waiting_for_done_reset = False
                        # Suction can move nearby insects. Discard every remaining
                        # waypoint and observe the scene again before choosing the
                        # next point instead of continuing an obsolete path.
                        stable_path = []
                        stable_display_path = []
                        stable_candidate_paths = []
                        path_cursor = 0
                        path_mask_samples.clear()
                        path_window_started = time.monotonic()
                        stats["plc_handshake"] = "refreshing_path"
                        plc_monitor["state"] = "refreshing path"
                elif path:
                    x, y = path[0]
                    confidence = stats["classes"][plc_class]["confidence_mean"]
                    if isinstance(plc, S7BlockWriter):
                        stats["plc_sent"] = plc.write_block(path, path_sequence)
                    else:
                        stats["plc_sent"] = plc.write(PlcPoint(
                            x=float(x), y=float(y), confidence=confidence,
                            sequence=path_sequence))
                    if stats["plc_sent"]:
                        waiting_for_done = True
                        end_x, end_y = path[-1]
                        last_sent_point = (float(end_x), float(end_y))
                        stats["plc_handshake"] = "point_valid_set"
                        plc_monitor.update(
                            x=round(float(x), 2), y=round(float(y), 2),
                            confidence=round(float(confidence), 4),
                            sequence=path_sequence, point_count=len(path), point_valid=True,
                            point_done=False, state="waiting PointDone=1",
                            points=[(float(px), float(py)) for px, py in path])
                    stats["vacuum_path"] = {"points": path, "point_count": len(path)}
                elif not plc_path:
                    stats["plc_sent"] = False
                    stats["plc_window"] = {
                        "t_ms": send_interval_ms, "samples": len(point_window.samples)}
                    if average_updated:
                        if displayed_average is None:
                            point = PlcPoint(0.0, 0.0, 0.0, point_sequence, valid=False)
                        else:
                            x, y, confidence, sample_count = displayed_average
                            point = PlcPoint(x, y, confidence, point_sequence)
                            stats["plc_average"] = {
                                "x": round(x, 2), "y": round(y, 2),
                                "confidence": round(confidence, 4),
                                "samples": sample_count}
                        stats["plc_sent"] = plc.write(point)
                        if stats["plc_sent"]:
                            point_sequence += 1
                            plc_monitor.update(
                                x=round(point.x, 2), y=round(point.y, 2),
                                confidence=round(point.confidence, 4),
                                sequence=point.sequence, point_valid=point.valid,
                                point_done=False, state="point sent")
            rendered = add_status_panel(rendered, stats, target, displayed_average,
                                        send_interval_ms, len(point_window.samples),
                                        plc_monitor, record_state["enabled"])
            if writer:
                writer.write(rendered)
                json_file.write(json.dumps(stats, ensure_ascii=False) + "\n")
            if show:
                cv2.imshow(WINDOW_NAME, rendered)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            frame_id += 1
    finally:
        capture.release()
        if writer:
            writer.release()
        if json_file:
            json_file.close()
        if show:
            cv2.destroyAllWindows()
        if plc is not None:
            plc.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Image/video/camera segmentation inference")
    parser.add_argument("--model", required=True, help="Path to best.pt")
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--image", type=Path)
    sources.add_argument("--video", type=Path)
    sources.add_argument("--camera", type=int)
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    parser.add_argument("--save", action="store_true",
                        help="Save stream video and per-frame JSONL (off by default)")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--device")
    parser.add_argument("--no-show", action="store_true")
    parser.add_argument("--plc", action="store_true", help="Send best target center to Siemens PLC")
    parser.add_argument("--plc-ip", default="192.0.2.31")
    parser.add_argument("--plc-db", type=int, default=11)
    parser.add_argument("--plc-start", type=int, default=0)
    parser.add_argument("--plc-rack", type=int, default=0)
    parser.add_argument("--plc-slot", type=int, default=1)
    parser.add_argument("--plc-class", default="insect", choices=("insect", "frass"))
    parser.add_argument("--plc-path", action="store_true",
                        help="Send a serpentine coverage path through the selected class mask")
    parser.add_argument("--path-spacing", type=int, default=24,
                        help="Coverage path spacing in image pixels")
    parser.add_argument("--green-clearance", type=int, default=8,
                        help="Safety margin around green frass regions in pixels")
    parser.add_argument("--block-max-points", type=int, default=8,
                        help="Maximum evenly sampled waypoints sent for one block")
    args = parser.parse_args()
    segmenter = Segmenter(args.model, args.conf, args.device)
    plc_writer = S7BlockWriter if args.plc_path else S7CoordinateWriter
    plc = plc_writer(args.plc_ip, args.plc_db, args.plc_rack,
                     args.plc_slot, args.plc_start) if args.plc else None
    if args.plc and args.image:
        parser.error("--plc is only supported with --video or --camera")
    if args.image:
        infer_image(segmenter, args.image, args.output)
    elif args.video:
        target = (args.output if args.output.suffix
                  else args.output / f"{args.video.stem}_result.mp4")
        infer_stream(segmenter, str(args.video), target, not args.no_show, plc,
                     args.plc_class, args.plc_path, args.path_spacing,
                     args.green_clearance, args.block_max_points, args.save)
    else:
        target = (args.output if args.output.suffix
                  else args.output / "camera_result.mp4")
        infer_stream(segmenter, args.camera, target, not args.no_show, plc,
                     args.plc_class, args.plc_path, args.path_spacing,
                     args.green_clearance, args.block_max_points, args.save)


if __name__ == "__main__":
    main()
