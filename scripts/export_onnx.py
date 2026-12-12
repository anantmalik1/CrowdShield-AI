"""Export YOLOv11 PyTorch weights to ONNX and benchmark ONNX Runtime inference latency."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np


def export_yolo_to_onnx(
    weights: str,
    output: str,
    imgsz: int = 640,
    opset: int = 12,
    simplify: bool = True,
    dynamic: bool = False,
    half: bool = False,
    benchmark: bool = True,
) -> Path:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError(
            "Ultralytics is required for exporting YOLOv11 weights. Install via: pip install ultralytics onnx"
        ) from exc

    weights_path = Path(weights)
    weights_path.parent.mkdir(parents=True, exist_ok=True)
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    load_target = str(weights_path) if weights_path.exists() else weights_path.name
    print(f"[CrowdShield ONNX] Loading YOLOv11 weights: {load_target}")
    model = YOLO(load_target)
    cwd_copy = Path(weights_path.name)
    if not weights_path.exists() and cwd_copy.exists():
        weights_path.write_bytes(cwd_copy.read_bytes())
        cwd_copy.unlink()

    exported_file = model.export(
        format="onnx",
        imgsz=imgsz,
        opset=opset,
        simplify=simplify,
        dynamic=dynamic,
        half=half,
    )
    exported_path = Path(exported_file)
    if exported_path.resolve() != output_path.resolve():
        output_path.write_bytes(exported_path.read_bytes())

    print(f"[CrowdShield ONNX] Export complete -> {output_path} ({output_path.stat().st_size / 1e6:.2f} MB)")

    if benchmark:
        _benchmark_onnx(output_path, imgsz=imgsz)

    return output_path


def _benchmark_onnx(onnx_path: Path, imgsz: int = 640, runs: int = 25) -> None:
    import onnxruntime as ort

    providers = ort.get_available_providers()
    preferred = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in providers]
    session = ort.InferenceSession(str(onnx_path), providers=preferred or ["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    dummy = np.random.rand(1, 3, imgsz, imgsz).astype(np.float32)

    # Warmup
    for _ in range(5):
        session.run(None, {input_name: dummy})

    latencies_ms = []
    for _ in range(runs):
        t0 = time.perf_counter()
        session.run(None, {input_name: dummy})
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

    arr = np.asarray(latencies_ms, dtype=np.float64)
    mean_ms = float(np.mean(arr))
    p95_ms = float(np.percentile(arr, 95))
    print(
        f"[CrowdShield ONNX Benchmark] Provider={session.get_providers()[0]} | "
        f"Mean={mean_ms:.2f} ms ({1000.0 / mean_ms:.1f} FPS) | P95={p95_ms:.2f} ms"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Export YOLOv11 model to ONNX for CrowdShield AI")
    parser.add_argument("--weights", default="models/yolo11n.pt", help="Input YOLOv11 .pt weights path or model name")
    parser.add_argument("--output", default="models/yolo11n.onnx", help="Destination .onnx model path")
    parser.add_argument("--imgsz", type=int, default=640, help="Square inference input size")
    parser.add_argument("--opset", type=int, default=12, help="ONNX opset version")
    parser.add_argument("--no-simplify", action="store_true", help="Disable onnxsim graph simplification")
    parser.add_argument("--dynamic", action="store_true", help="Enable dynamic input axes")
    parser.add_argument("--half", action="store_true", help="Export FP16 weights (GPU only)")
    parser.add_argument("--no-benchmark", action="store_true", help="Skip post-export ONNX Runtime benchmark")
    args = parser.parse_args()

    try:
        export_yolo_to_onnx(
            weights=args.weights,
            output=args.output,
            imgsz=args.imgsz,
            opset=args.opset,
            simplify=not args.no_simplify,
            dynamic=args.dynamic,
            half=args.half,
            benchmark=not args.no_benchmark,
        )
        return 0
    except Exception as exc:
        print(f"[CrowdShield ONNX] Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
