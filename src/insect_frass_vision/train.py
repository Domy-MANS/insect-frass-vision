from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import yaml
from ultralytics import YOLO


def train(config_path: Path, overrides: dict | None = None) -> Path:
    config_path = config_path.resolve()
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    config.update({k: v for k, v in (overrides or {}).items() if v is not None})
    model_name = config.pop("model", "yolo11n-seg.pt")
    data = Path(config.pop("data", "configs/dataset.yaml"))
    if not data.is_absolute():
        data = (config_path.parent.parent / data).resolve()
    model = YOLO(model_name)
    result = model.train(data=str(data), task="segment", **config)
    best = Path(result.save_dir) / "weights" / "best.pt"
    if not best.exists():
        raise RuntimeError(f"Training finished but best.pt was not found at {best}")
    destination = config_path.parent.parent / "models" / "best.pt"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, destination)
    print(f"Best model: {destination}")
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description="Train insect/frass YOLO segmentation")
    parser.add_argument("--config", type=Path, default=Path("configs/train.yaml"))
    parser.add_argument("--epochs", type=int)
    parser.add_argument("--batch", type=int)
    parser.add_argument("--imgsz", type=int)
    parser.add_argument("--device")
    parser.add_argument("--model")
    args = parser.parse_args()
    train(args.config, {k: getattr(args, k) for k in ("epochs", "batch", "imgsz", "device", "model")})


if __name__ == "__main__":
    main()

