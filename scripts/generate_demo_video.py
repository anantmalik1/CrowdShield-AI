"""Generate a multi-phase synthetic crowd dynamics demo MP4 video for CrowdShield AI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sample_data.generate_sample_video import generate_demo_video


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate demo crowd MP4 video in sample_data/")
    parser.add_argument("--output", default="sample_data/demo_crowd.mp4", help="Destination MP4 file")
    parser.add_argument("--duration", type=int, default=18, help="Video duration in seconds")
    parser.add_argument("--fps", type=int, default=18, help="Frames per second")
    args = parser.parse_args(argv)

    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = ROOT / out_path
    generate_demo_video(out_path, duration_sec=args.duration, fps=args.fps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
