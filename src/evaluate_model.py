"""Standalone model evaluation & benchmark reporting helper for ROADGUARD AI.

Run:  python -m src.evaluate_model
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"


def main() -> None:
    files = sorted(RESULTS_DIR.glob("*.json"))
    if not files:
        print("No evaluation benchmark JSON files found in results/.")
        return
    print(f"{'Model':<22} {'Params':<8} {'mAP50':<8} {'mAP50-95':<10} {'Prec':<8} {'Rec':<8} {'Inf(ms)':<8}")
    print("-" * 78)
    for f in files:
        d = json.loads(f.read_text(encoding="utf-8"))
        inf = d.get("ms_per_image", {}).get("inference", "-")
        print(
            f"{d.get('model', f.stem):<22} "
            f"{str(d.get('params_M', '-')) + 'M':<8} "
            f"{d.get('mAP50', '-'):<8} "
            f"{d.get('mAP50_95', '-'):<10} "
            f"{d.get('precision', '-'):<8} "
            f"{d.get('recall', '-'):<8} "
            f"{inf:<8}"
        )


if __name__ == "__main__":
    main()
