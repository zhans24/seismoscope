"""Convert pretrained PhaseNet weights from SeisBench to ONNX. Downloads the weights (1-4 MB per model)."""
from __future__ import annotations

import argparse
from pathlib import Path

import seisbench.models as sbm
import torch


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", nargs="*", default=["original"], help="SeisBench names: original, stead, instance, geofon, neic ...")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / ".work" / "onnx")
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    for name in arguments.weights:
        model = sbm.PhaseNet.from_pretrained(name)
        model.eval()
        path = arguments.output / f"phasenet_{name}.onnx"
        torch.onnx.export(
            model, torch.randn(1, 3, model.in_samples), str(path), input_names=["waveform"], output_names=["probability"],
            dynamic_axes={"waveform": {0: "batch"}, "probability": {0: "batch"}}, opset_version=17, dynamo=False,
        )
        print(f"{path}: {path.stat().st_size} bytes, labels {model.labels}, components {model.component_order}, "
              f"normalisation {model.norm}, {model.sampling_rate} Hz, {model.in_samples} samples")


if __name__ == "__main__":
    main()
