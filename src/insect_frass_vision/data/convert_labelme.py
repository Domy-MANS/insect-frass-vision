from __future__ import annotations

import argparse
import json
from pathlib import Path


def _polygon(shape: dict) -> list[list[float]]:
    points = shape.get("points", [])
    if shape.get("shape_type") == "rectangle" and len(points) == 2:
        (x1, y1), (x2, y2) = points
        return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
    if shape.get("shape_type") == "polygon" and len(points) >= 3:
        return points
    raise ValueError(f"Unsupported shape: {shape.get('shape_type')}")


def convert_file(source: Path, destination: Path, add_frass: bool = True) -> int:
    data = json.loads(source.read_text(encoding="utf-8"))
    width, height = float(data["imageWidth"]), float(data["imageHeight"])
    lines: list[str] = []
    for shape in data.get("shapes", []):
        if shape.get("label") != "insect":
            continue
        points = _polygon(shape)
        coords = " ".join(
            f"{max(0.0, min(1.0, x / width)):.6f} {max(0.0, min(1.0, y / height)):.6f}"
            for x, y in points
        )
        lines.append(f"0 {coords}")
    # The acquisition view contains only insects and frass. Frass is the underlying
    # material layer; inference subtracts the insect mask to get visible frass.
    # 当前采集画面定义为仅含虫子和虫沙。frass 作为底层物料区域，
    # 推理时再用 insect mask 做差，得到互斥的可见虫沙区域。
    if add_frass:
        lines.append("1 0.000000 0.000000 1.000000 0.000000 1.000000 1.000000 0.000000 1.000000")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert Labelme polygons to YOLO segmentation")
    parser.add_argument("--input", type=Path, default=Path("data/raw/images"))
    parser.add_argument("--output", type=Path, default=Path("data/raw/labels"))
    parser.add_argument("--exclude", nargs="*", default=[])
    args = parser.parse_args()
    excluded = set(args.exclude)
    converted = 0
    for source in sorted(args.input.glob("*.json")):
        if source.stem in excluded:
            continue
        convert_file(source, args.output / f"{source.stem}.txt")
        converted += 1
    print(f"Converted {converted} Labelme files to {args.output}")


if __name__ == "__main__":
    main()
