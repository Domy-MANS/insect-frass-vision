from __future__ import annotations

import argparse
import socket
from pathlib import Path
from typing import Any

import cv2
import yaml

from .infer import Segmenter, infer_stream
from .plc import S7BlockWriter


def project_root(config_path: Path) -> Path:
    config_path = config_path.resolve()
    return config_path.parent.parent if config_path.parent.name == "configs" else Path.cwd()


def resolve_project_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def load_config(path: Path) -> tuple[Path, dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Config file not found / 配置文件不存在: {path}")
    config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return project_root(path), config


def find_camera(camera: Any, candidates: list[int]) -> int:
    indexes = candidates if str(camera).lower() == "auto" else [int(camera)]
    for index in indexes:
        for backend in (cv2.CAP_DSHOW, cv2.CAP_ANY):
            capture = cv2.VideoCapture(index, backend)
            try:
                ok, frame = capture.read() if capture.isOpened() else (False, None)
                if ok and frame is not None:
                    print(f"[PASS/通过] Camera/摄像头 {index}: {frame.shape[1]}x{frame.shape[0]}")
                    return index
            finally:
                capture.release()
    raise RuntimeError(f"No working camera found / 找不到可用摄像头. Checked/已检查: {indexes}")


def check_model(model: Path) -> None:
    if not model.is_file():
        raise FileNotFoundError(f"Model not found / 模型不存在: {model}")
    if model.stat().st_size < 1024 * 1024:
        raise RuntimeError(f"Model file is too small and may be incomplete / 模型文件过小，可能复制不完整: {model}")
    print(f"[PASS/通过] Model/模型: {model} ({model.stat().st_size / 1024 / 1024:.2f} MB)")


def check_plc(config: dict[str, Any]) -> S7BlockWriter:
    ip = str(config.get("ip", "192.0.2.31"))
    port = int(config.get("port", 102))
    with socket.create_connection((ip, port), timeout=3):
        print(f"[PASS/通过] PLC network/PLC网络: {ip}:{port}")

    writer = S7BlockWriter(
        ip=ip,
        db_number=int(config.get("db", 11)),
        rack=int(config.get("rack", 0)),
        slot=int(config.get("slot", 1)),
        start=int(config.get("start", 0)),
    )
    if not writer.connect():
        raise RuntimeError("Snap7 connection failed / Snap7连接失败")
    try:
        data = bytes(writer._client.db_read(writer.db_number, writer.start, writer.SIZE))
        control = data[writer.CONTROL_OFFSET]
        valid = bool(control & writer.POINT_VALID_MASK)
        done = bool(control & writer.POINT_DONE_MASK)
        print(f"[PASS/通过] DB{writer.db_number}: {len(data)} bytes/字节")
        print(f"[STATUS/状态] BlockValid={int(valid)}, BlockDone={int(done)}")
        if valid or done:
            raise RuntimeError("PLC handshake bits are not in the initial 0 state; reset them safely on the PLC first / PLC握手位不是初始0状态，请先在PLC侧安全复位")
        return writer
    except Exception:
        writer.close()
        raise


def run(config_path: Path, check_only: bool = False, camera_only: bool = False) -> None:
    root, config = load_config(config_path)
    print(f"Project directory / 项目目录: {root}")
    model = resolve_project_path(root, config.get("model", "models/best.pt"))
    check_model(model)
    camera = find_camera(config.get("camera", "auto"),
                         [int(x) for x in config.get("camera_scan", [0, 1, 2, 3, 4])])
    if camera_only:
        print("Camera check complete. / 摄像头检查完成。")
        return

    plc_config = config.get("plc", {})
    plc = check_plc(plc_config) if plc_config.get("enabled", True) else None
    if check_only:
        if plc is not None:
            plc.close()
        print("All startup checks passed. / 全部启动前检查通过。")
        return

    path_config = config.get("path", {})
    plc_class = str(path_config.get("class", "insect"))
    if plc_class not in {"insect", "frass"}:
        raise ValueError("path.class must be insect or frass / path.class只能是insect或frass")
    block_max_points = int(path_config.get("block_max_points", 8))
    if not 1 <= block_max_points <= S7BlockWriter.MAX_POINTS:
        raise ValueError(f"block_max_points must be between 1 and {S7BlockWriter.MAX_POINTS} / block_max_points必须在1到{S7BlockWriter.MAX_POINTS}之间")
    path_spacing = int(path_config.get("spacing", 24))
    if path_spacing < 2:
        raise ValueError("path.spacing must be at least 2 / path.spacing必须至少为2")
    confidence = float(config.get("confidence", 0.25))
    if not 0.0 < confidence <= 1.0:
        raise ValueError("confidence must be greater than 0 and at most 1 / confidence必须大于0且不超过1")
    output = resolve_project_path(root, config.get("output", "outputs/camera_result.mp4"))
    print("Checks passed. Loading the model and starting the UI... / 检查通过，正在加载模型并启动界面……")
    try:
        segmenter = Segmenter(model, confidence, config.get("device"))
        infer_stream(
            segmenter=segmenter,
            source=camera,
            output=output,
            show=True,
            plc=plc,
            plc_class=plc_class,
            plc_path=True,
            path_spacing=path_spacing,
            green_clearance=int(path_config.get("green_clearance", 8)),
            block_max_points=block_max_points,
            initial_save=bool(config.get("initial_save", False)),
        )
    except Exception:
        if plc is not None:
            plc.close()
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Factory vision system startup and checks / 工厂视觉系统启动与自动检查")
    parser.add_argument("--config", type=Path, default=Path("configs/factory.yaml"))
    parser.add_argument("--check-only", action="store_true", help="Run checks only; do not start or write to the PLC / 只检查，不启动和写PLC")
    parser.add_argument("--camera-only", action="store_true", help="Check the model and camera only / 只检查模型和摄像头")
    args = parser.parse_args()
    try:
        run(args.config, args.check_only, args.camera_only)
    except Exception as exc:
        print(f"\n[FAILED/失败] {exc}")
        print("See the Troubleshooting section of the README or contact maintenance. / 请根据README的常见故障章节检查，或联系维护人员。")
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
