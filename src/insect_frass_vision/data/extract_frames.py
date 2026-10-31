from __future__ import annotations

import argparse
from pathlib import Path

import cv2


def extract_frames(video: Path, output: Path, interval: int = 10, prefix: str | None = None) -> int:
    if interval < 1:
        raise ValueError("interval must be >= 1")
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise RuntimeError(f"Cannot open video: {video}")
    output.mkdir(parents=True, exist_ok=True)
    name = prefix or video.stem
    frame_index = saved = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if frame_index % interval == 0:
            target = output / f"{name}_{frame_index:08d}.jpg"
            if not cv2.imwrite(str(target), frame):
                raise RuntimeError(f"Cannot write image: {target}")
            saved += 1
        frame_index += 1
    capture.release()
    return saved


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Extract frames from a video")
    parser.add_argument("video", type=Path)
    parser.add_argument("--output", "-o", type=Path, default=Path("data/frames"))
    parser.add_argument("--interval", type=int, default=10, help="Save every Nth frame")
    parser.add_argument("--prefix")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    count = extract_frames(args.video, args.output, args.interval, args.prefix)
    print(f"Saved {count} frames to {args.output}")


if __name__ == "__main__":
    main()

