from __future__ import annotations

import argparse
from pathlib import Path

from .common import image_files


def validate_label(path: Path, class_count: int = 2) -> list[str]:
    errors: list[str] = []
    for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        parts = raw.split()
        try:
            values = [float(x) for x in parts]
        except ValueError:
            errors.append(f"{path}:{line_no}: non-numeric value")
            continue
        if len(values) < 7 or (len(values) - 1) % 2:
            errors.append(f"{path}:{line_no}: polygon needs class + at least 3 xy points")
            continue
        class_id = values[0]
        if not class_id.is_integer() or not 0 <= int(class_id) < class_count:
            errors.append(f"{path}:{line_no}: invalid class id {class_id}")
        if any(not 0 <= coordinate <= 1 for coordinate in values[1:]):
            errors.append(f"{path}:{line_no}: coordinates must be normalized to [0, 1]")
    return errors


def validate_dataset(root: Path) -> tuple[int, list[str]]:
    checked, errors = 0, []
    for split in ("train", "val", "test"):
        image_dir, label_dir = root / "images" / split, root / "labels" / split
        if not image_dir.exists():
            continue
        for image in image_files(image_dir, recursive=False):
            checked += 1
            label = label_dir / f"{image.stem}.txt"
            if not label.exists():
                errors.append(f"Missing label for {image}")
            else:
                errors.extend(validate_label(label))
    return checked, errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a YOLO segmentation dataset")
    parser.add_argument("root", type=Path, nargs="?", default=Path("data/dataset"))
    args = parser.parse_args()
    checked, errors = validate_dataset(args.root)
    print(f"Checked {checked} images; found {len(errors)} errors")
    if errors:
        print("\n".join(errors))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
