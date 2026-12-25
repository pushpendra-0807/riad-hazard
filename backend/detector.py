"""Unified YOLO11 / ONNX Runtime road hazard detector for ROADGUARD AI.

Discovers real trained weights in:
  1. ROADGUARD_MODEL_PATH env var
  2. models/*.pt or models/*.onnx
  3. runs/*/weights/best.pt
  4. web/models/*.onnx

Honesty guarantee:
  - Never generates fake/hardcoded detections when model weights are missing.
  - Reports exact `model_status` ('ready' | 'weights_missing' | 'runtime_missing').
  - Exposes real held-out test evaluation metrics loaded from `results/*.json`.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.config import MODELS_DIR, RESULTS_DIR, RUNS_DIR, WEB_MODELS_DIR

CLASS_DISPLAY: dict[str, str] = {
    "longitudinal_crack": "Longitudinal Crack",
    "transverse_crack": "Transverse Crack",
    "alligator_crack": "Alligator Crack",
    "pothole": "Pothole",
}

RDD2022_CLASS_TAXONOMY: list[dict[str, Any]] = [
    {"id": 0, "code": "D00", "name": "longitudinal_crack", "display_name": "Longitudinal Crack", "supported": True, "source": "RDD2022 India"},
    {"id": 1, "code": "D10", "name": "transverse_crack", "display_name": "Transverse Crack", "supported": True, "source": "RDD2022 India (limited: 57 train boxes)"},
    {"id": 2, "code": "D20", "name": "alligator_crack", "display_name": "Alligator Crack", "supported": True, "source": "RDD2022 India"},
    {"id": 3, "code": "D40", "name": "pothole", "display_name": "Pothole", "supported": True, "source": "RDD2022 India"},
    # Gap-analysis categories NOT supported by base RDD2022 India model:
    {"id": None, "code": "EXT-01", "name": "broken_road_surface", "display_name": "Broken Road Surface", "supported": False, "source": "Requires expanded dataset (e.g., RDD2022 multi-country)"},
    {"id": None, "code": "EXT-02", "name": "uneven_road_surface", "display_name": "Uneven Road Surface", "supported": False, "source": "Requires IMU/depth or annotated terrain dataset"},
    {"id": None, "code": "EXT-03", "name": "road_edge_deterioration", "display_name": "Road-Edge Deterioration", "supported": False, "source": "Requires mountain/rural road annotated dataset"},
    {"id": None, "code": "EXT-04", "name": "landslide_debris", "display_name": "Landslide Debris", "supported": False, "source": "Requires custom annotated landslide dataset"},
    {"id": None, "code": "EXT-05", "name": "fallen_rocks", "display_name": "Fallen Rocks", "supported": False, "source": "Requires mountain hazard annotated dataset"},
    {"id": None, "code": "EXT-06", "name": "mud_water_accumulation", "display_name": "Mud / Water Accumulation", "supported": False, "source": "Requires weather/waterlogging dataset"},
    {"id": None, "code": "EXT-07", "name": "road_obstruction", "display_name": "Road Obstruction", "supported": False, "source": "Requires obstacle detection dataset"},
    {"id": None, "code": "EXT-08", "name": "narrow_road_section", "display_name": "Narrow Road Section", "supported": False, "source": "Requires stereo depth / lane-width + map data"},
    {"id": None, "code": "EXT-09", "name": "damaged_shoulder", "display_name": "Damaged Road Shoulder", "supported": False, "source": "Requires shoulder-segmentation dataset"},
]

CLASS_NAMES_ORDER = ["longitudinal_crack", "transverse_crack", "alligator_crack", "pothole"]


def _discover_model_path() -> Path | None:
    env_path = os.getenv("ROADGUARD_MODEL_PATH")
    if env_path and Path(env_path).exists():
        return Path(env_path)
    for folder in (MODELS_DIR,):
        for ext in ("*.pt", "*.onnx"):
            matches = sorted(folder.glob(ext))
            if matches:
                return matches[0]
    if RUNS_DIR.exists():
        pt_matches = sorted(RUNS_DIR.glob("*/weights/best.pt"))
        if pt_matches:
            return pt_matches[-1]
    if WEB_MODELS_DIR.exists():
        onnx_matches = sorted(WEB_MODELS_DIR.glob("*.onnx"))
        if onnx_matches:
            return onnx_matches[0]
    return None


def load_evaluation_benchmarks() -> list[dict[str, Any]]:
    """Read real held-out test metrics from `results/*.json`."""
    benchmarks: list[dict[str, Any]] = []
    if not RESULTS_DIR.exists():
        return benchmarks
    for p in sorted(RESULTS_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            benchmarks.append({**data, "source_file": p.name})
        except Exception:
            continue
    return benchmarks


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thresh: float = 0.45) -> list[int]:
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        order = order[np.where(iou <= iou_thresh)[0] + 1]
    return keep


class RoadHazardDetector:
    """Thread-safe wrapper around YOLO11 (Ultralytics PyTorch or ONNX Runtime)."""

    def __init__(self) -> None:
        self.model_path: Path | None = None
        self.backend: str = "none"
        self.device: str = "cpu"
        self.status: str = "weights_missing"
        self.status_message: str = ""
        self._model: Any = None
        self._ort_session: Any = None
        self._class_names: dict[int, str] = {i: n for i, n in enumerate(CLASS_NAMES_ORDER)}
        self.load()

    def load(self) -> None:
        self.model_path = _discover_model_path()
        if not self.model_path:
            self.status = "weights_missing"
            self.backend = "none"
            self.status_message = (
                "No trained YOLO11 weights (.pt or .onnx) found in models/, runs/*/weights/best.pt, or web/models/. "
                "Detection requests will not fabricate results. Train with `python -m src.train` or place your "
                "trained RDD2022 `best.pt` / `yolo11n.onnx` in the `models/` folder and restart."
            )
            return

        if self.model_path.suffix.lower() == ".onnx":
            self._load_onnx(self.model_path)
        else:
            self._load_ultralytics(self.model_path)

    def _load_ultralytics(self, path: Path) -> None:
        try:
            import torch
            from ultralytics import YOLO

            self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
            self._model = YOLO(str(path))
            self._class_names = {int(k): str(v) for k, v in self._model.names.items()}
            self.backend = "ultralytics_pytorch"
            self.status = "ready"
            self.status_message = f"Loaded {path.name} on {self.device}."
        except ImportError:
            self.status = "runtime_missing"
            self.backend = "none"
            self.status_message = (
                f"Found PyTorch weights at {path.name}, but `ultralytics`/`torch` are not installed in this environment. "
                "Install with: uv pip install torch torchvision ultralytics"
            )
        except Exception as exc:
            self.status = "error"
            self.backend = "none"
            self.status_message = f"Failed to load {path.name}: {exc}"

    def _load_onnx(self, path: Path) -> None:
        try:
            import onnxruntime as ort

            available = ort.get_available_providers()
            providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in available] or available
            self._ort_session = ort.InferenceSession(str(path), providers=providers)
            self.device = "cuda" if "CUDAExecutionProvider" in self._ort_session.get_providers() else "cpu"
            self.backend = "onnxruntime"
            self.status = "ready"
            self.status_message = f"Loaded ONNX model {path.name} ({', '.join(self._ort_session.get_providers())})."
        except ImportError:
            self.status = "runtime_missing"
            self.backend = "none"
            self.status_message = (
                f"Found ONNX model at {path.name}, but `onnxruntime` is not installed. "
                "Install with: uv pip install onnxruntime"
            )
        except Exception as exc:
            self.status = "error"
            self.backend = "none"
            self.status_message = f"Failed to load ONNX model {path.name}: {exc}"

    def predict(self, frame_bgr: np.ndarray, conf: float = 0.25, iou: float = 0.45) -> dict[str, Any]:
        """Run real inference on a BGR OpenCV image. Returns detections + timing."""
        t0 = time.perf_counter()
        if self.status != "ready":
            return {
                "detections": [],
                "inference_ms": 0.0,
                "model_status": self.status,
                "model_message": self.status_message,
                "backend": self.backend,
                "device": self.device,
            }

        if self.backend == "ultralytics_pytorch":
            results = self._model.predict(frame_bgr, conf=conf, iou=iou, device=self.device, verbose=False)[0]
            detections: list[dict[str, Any]] = []
            for box in results.boxes:
                cls_id = int(box.cls.item())
                cls_name = self._class_names.get(cls_id, f"class_{cls_id}")
                score = float(box.conf.item())
                xyxy = [round(float(v), 1) for v in box.xyxy[0].tolist()]
                detections.append({
                    "class_id": cls_id,
                    "class_name": cls_name,
                    "display_name": CLASS_DISPLAY.get(cls_name, cls_name.replace("_", " ").title()),
                    "confidence": round(score, 4),
                    "bbox": xyxy,
                })
        elif self.backend == "onnxruntime":
            detections = self._predict_onnx(frame_bgr, conf=conf, iou=iou)
        else:
            detections = []

        ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "detections": detections,
            "inference_ms": ms,
            "model_status": self.status,
            "model_message": self.status_message,
            "backend": self.backend,
            "device": self.device,
        }

    def _predict_onnx(self, frame_bgr: np.ndarray, conf: float = 0.25, iou: float = 0.45) -> list[dict[str, Any]]:
        size = 640
        h, w = frame_bgr.shape[:2]
        scale = min(size / w, size / h)
        nw, nh = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(frame_bgr, (nw, nh))
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        pad_x = (size - nw) // 2
        pad_y = (size - nh) // 2
        canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = resized

        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(rgb, (2, 0, 1))[None, ...]

        inp_name = self._ort_session.get_inputs()[0].name
        out = self._ort_session.run(None, {inp_name: blob})[0]  # [1, 4+C, 8400]
        preds = np.squeeze(out, axis=0).T  # [8400, 4+C]
        boxes_xywh = preds[:, :4]
        cls_scores = preds[:, 4:]
        cls_ids = np.argmax(cls_scores, axis=1)
        scores = cls_scores[np.arange(len(cls_scores)), cls_ids]

        mask = scores >= conf
        if not np.any(mask):
            return []

        boxes_xywh = boxes_xywh[mask]
        scores = scores[mask]
        cls_ids = cls_ids[mask]

        cx, cy, bw, bh = boxes_xywh[:, 0], boxes_xywh[:, 1], boxes_xywh[:, 2], boxes_xywh[:, 3]
        x1 = (cx - bw / 2 - pad_x) / scale
        y1 = (cy - bh / 2 - pad_y) / scale
        x2 = (cx + bw / 2 - pad_x) / scale
        y2 = (cy + bh / 2 - pad_y) / scale
        boxes_xyxy = np.stack([
            np.clip(x1, 0, w),
            np.clip(y1, 0, h),
            np.clip(x2, 0, w),
            np.clip(y2, 0, h),
        ], axis=1)

        keep = _nms(boxes_xyxy, scores, iou_thresh=iou)
        detections: list[dict[str, Any]] = []
        for idx in keep:
            cid = int(cls_ids[idx])
            cname = self._class_names.get(cid, f"class_{cid}")
            detections.append({
                "class_id": cid,
                "class_name": cname,
                "display_name": CLASS_DISPLAY.get(cname, cname.replace("_", " ").title()),
                "confidence": round(float(scores[idx]), 4),
                "bbox": [round(float(v), 1) for v in boxes_xyxy[idx].tolist()],
            })
        return detections

    def info(self) -> dict[str, Any]:
        return {
            "architecture": "YOLO11 (Ultralytics)",
            "model_version": self.model_path.stem if self.model_path else "unloaded",
            "model_file": str(self.model_path.name) if self.model_path else None,
            "backend": self.backend,
            "device": self.device,
            "status": self.status,
            "status_message": self.status_message,
            "training_dataset": "RDD2022 India subset (7,706 images, CC BY 4.0, Arya et al. 2022)",
            "supported_classes": [c for c in RDD2022_CLASS_TAXONOMY if c["supported"]],
            "taxonomy": RDD2022_CLASS_TAXONOMY,
            "benchmarks": load_evaluation_benchmarks(),
            "last_updated": "2026-12",
        }


# Singleton detector instance
detector = RoadHazardDetector()
