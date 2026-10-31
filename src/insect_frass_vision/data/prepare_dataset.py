from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path

from .common import image_files


def prepare_dataset(source_images: Path, source_labels: Path, output: Path,
                    train: float = 0.8, val: float = 0.15, seed: int = 42,
                    exclude: set[str] | None = None) -> dict[str, int]:
    if train <= 0 or val < 0 or train + val >= 1:
        raise ValueError("Require train > 0, val >= 0, and train + val < 1")
    pairs: list[tuple[Path, Path]] = []
    missing: list[Path] = []
    for image in image_files(source_images):
        if image.stem in (exclude or set()):
            continue
        label = source_labels / f"{image.stem}.txt"
        if label.exists():
            pairs.append((image, label))
        else:
            missing.append(image)
    if missing:
        preview = ", ".join(p.name for p in missing[:5])
        raise FileNotFoundError(f"{len(missing)} images have no label file: {preview}")
    random.Random(seed).shuffle(pairs)
    n = len(pairs)
    train_end, val_end = int(n * train), int(n * (train + val))
    groups = {"train": pairs[:train_end], "val": pairs[train_end:val_end], "test": pairs[val_end:]}
    for split, items in groups.items():
        image_dir, label_dir = output / "images" / split, output / "labels" / split
        image_dir.mkdir(parents=True, exist_ok=True)
        label_dir.mkdir(parents=True, exist_ok=True)
        for image, label in items:
            shutil.copy2(image, image_dir / image.name)
            shutil.copy2(label, label_dir / label.name)
    return {split: len(items) for split, items in groups.items()}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Pair and split YOLO segmentation data")
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/dataset"))
    parser.add_argument("--train", type=float, default=0.8)
    parser.add_argument("--val", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--exclude", nargs="*", default=[], help="Image stems to skip")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    counts = prepare_dataset(
        args.images, args.labels, args.output, args.train, args.val, args.seed, set(args.exclude)
    )
    print("Dataset prepared:", ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
