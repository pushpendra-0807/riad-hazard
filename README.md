# ROADGUARD AI

**Intelligent Road Safety and Hazard Intelligence System**

An independently branded, full-stack road hazard detection, monitoring, geospatial analysis, and reporting platform built on top of YOLO11 and the RDD2022 India dataset.

---

## Key Features

- **Real-Time Live Camera Detection** — Browser `getUserMedia` camera feed supporting laptop webcam, external USB webcam, and mobile front/rear camera with Start, Pause, Resume, Stop, and Record controls.
- **Image & Video Analysis** — Upload road photos or dashcam/helmet-cam clips, or analyze bundled RDD2022 India sample images.
- **Object Tracking & Duplicate Prevention** — Multi-frame IoU + centroid proximity tracker (`backend/tracker.py`) and Haversine GPS spatial proximity deduplication with manual review/merge.
- **Honest Pothole Size Estimation** — Supports camera calibration (height, tilt, FOV) or reference-object scaling (`backend/measurement.py`). When uncalibrated, explicitly reports pixel dimensions only rather than inventing centimetre measurements.
- **GPS Route Tracking & Interactive Map** — Live Browser Geolocation API recording, Leaflet dark maps with severity-colored markers (`Low` green / `Moderate` yellow / `High` orange / `Critical` red), and route polyline monitoring.
- **Vehicle Damage Risk Analyzer** — 9 selectable vehicle profiles (`Scooter`, `Motorcycle`, `Hatchback`, `Sedan`, `SUV`, `Pickup Truck`, `Light Commercial Vehicle`, `Heavy Truck`, `Military Transport Vehicle`) with a transparent **experimental rule-based risk score (0–100)**, affected components breakdown, and real-world inspection feedback logging.
- **Road Terrain Intelligence & Remote Terrain Mode** — Dedicated Mountain Road / Remote Terrain mode (Mizoram & hill corridors) with hazard density, condition score, visibility heuristic, and explicit sensor/dataset gap disclosures.
- **Offline-First Synchronization** — IndexedDB local queue stores offline sessions, GPS route points, and hazards when connectivity drops, syncing idempotently via `POST /api/v1/sync/batch` upon reconnection.
- **PDF & CSV Reporting** — Downloadable ReportLab PDF and CSV reports generated strictly from saved SQLite database records, including annotated evidence thumbnails.
- **Security & RBAC** — PBKDF2-SHA256 salted password hashing, revocable bearer tokens, role-based access control (`admin`, `operator`, `analyst`, `viewer`), upload validation, audit/error logging, and hot SQLite backups.

---

## Architecture

- **Backend:** Python 3.13, FastAPI, Uvicorn, OpenCV, Pillow, ReportLab, SQLite (WAL mode; PostgreSQL/PostGIS-ready schema)
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Leaflet, Recharts, Lucide Icons, IndexedDB
- **AI/CV Pipeline:** YOLO11 (Ultralytics PyTorch or ONNX Runtime) trained on RDD2022 India (4 classes: `D00` longitudinal crack, `D10` transverse crack, `D20` alligator crack, `D40` pothole)

---

## Model Status & Honesty Note

A trained RDD2022 India YOLO11n ONNX model (`models/yolo11n.onnx`, ~10.6 MB) is loaded via ONNX Runtime (`onnxruntime`).
- If weights are removed or missing, the backend reports `model_status: "weights_missing"` and **never fabricates fake detections**.
- To enable live AI inference, either:
  1. Place a trained RDD2022 YOLO11 checkpoint (`best.pt` or `yolo11n.onnx`) in the `models/` folder (or `runs/*/weights/best.pt`), or
  2. Train locally using the included pipeline:
     ```powershell
     python -m src.download
     python -m src.prepare
     python -m src.train --model yolo11n.pt --epochs 50
     python -m src.export_web --model yolo11n
     ```
- Benchmarks displayed in **Settings → Model Information** are loaded verbatim from `results/*.json` (held-out RDD2022 India test split of 775 images).

---

## Setup & Running Locally

### 1. Backend Setup
```powershell
uv venv --python 3.13 .venv
.venv\Scripts\activate
uv pip install -r requirements.txt
# Optional for PyTorch GPU/CPU YOLO11 inference:
# uv pip install torch torchvision ultralytics
# Optional for ONNX Runtime inference:
# uv pip install onnxruntime
```

### 2. Frontend Setup & Build
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3. Run the Application
```powershell
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Open **http://localhost:8000** (serves both the built React dashboard and `/api/v1/*` backend).

For frontend development with hot reload:
```powershell
cd frontend
npm run dev
```

### 4. Environment Variables (Optional)
- `ROADGUARD_SECRET_KEY` — Server signing key (random if unset)
- `ROADGUARD_DB_PATH` — Path to SQLite DB (default: `data/roadguard.db`)
- `ROADGUARD_EVIDENCE_DIR` — Path to captured evidence images (default: `data/evidence`)
- `ROADGUARD_MODEL_PATH` — Explicit path to `.pt` or `.onnx` weights
- `ROADGUARD_ADMIN_USER` / `ROADGUARD_ADMIN_EMAIL` / `ROADGUARD_ADMIN_PASSWORD` — Initial admin account bootstrap (default admin: `admin` / `RoadGuard@2026` — change in production!)

### 5. Running Tests
```powershell
.venv\Scripts\python.exe -m pytest -v
```

---

## Limitations & Roadmap

- The base RDD2022 India model detects **4 classes** (`longitudinal_crack`, `transverse_crack`, `alligator_crack`, `pothole`).
- **Landslide debris, fallen rocks, road-edge deterioration, mud/water accumulation, obstructions, steep gradients, and sharp bends** are explicitly marked as unsupported in the taxonomy matrix until additional annotated datasets and IMU/DEM sensor inputs are integrated.
- **Vehicle Damage Risk** scores are transparent experimental rule-based indicators (0–100), not validated probabilities.

---

## Legal & Open-Source Attribution

See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
- Original starting repository: `VivekVagale/road-hazard` (MIT License, Copyright © 2026 Vivek Vagale).
- Dataset: RDD2022 (Arya et al., 2022, CC BY 4.0).
