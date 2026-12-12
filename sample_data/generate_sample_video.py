"""Generate a multi-phase realistic crowd dynamics sample MP4 video for CrowdShield AI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.ingestion.stream_reader import SyntheticCrowdGenerator


def generate_demo_video(
    output_path: Path,
    duration_sec: int = 36,
    fps: int = 18,
    width: int = 960,
    height: int = 540,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fourcc = cv2.VideoWriter.fourcc("m", "p", "4", "v")
    writer = cv2.VideoWriter(str(output_path), fourcc, float(fps), (width, height))
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter for {output_path}")

    gen = SyntheticCrowdGenerator(width=width, height=height, seed=101, mode="station_concourse")
    total_frames = duration_sec * fps

    # Deterministic phase schedule inside the video:
    # 0-25% Normal -> 25-55% Surge -> 55-82% Crush/Counterflow -> 82-100% Dispersal
    for i in range(total_frames):
        ratio = i / max(1, total_frames)
        if ratio < 0.25:
            gen.scenario = "normal"
        elif ratio < 0.55:
            gen.scenario = "surge"
        elif ratio < 0.82:
            gen.scenario = "crush"
        else:
            gen.scenario = "normal"

        frame, _ = gen.next_frame()
        writer.write(frame)

    writer.release()
    print(f"[CrowdShield Sample] Generated {total_frames} frames ({duration_sec}s @ {fps} FPS) -> {output_path}")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic multi-phase crowd MP4 video")
    parser.add_argument("--output", default="sample_data/demo_crowd.mp4", help="Destination MP4 file")
    parser.add_argument("--duration", type=int, default=36, help="Video duration in seconds")
    parser.add_argument("--fps", type=int, default=18, help="Frames per second")
    args = parser.parse_args()

    out = Path(args.output)
    if not out.is_absolute():
        out = ROOT / out
    generate_demo_video(out, duration_sec=args.duration, fps=args.fps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
