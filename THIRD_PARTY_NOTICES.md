# Third-Party Notices and Attributions

**ROADGUARD AI** builds upon the following open-source software, datasets, and pretrained models. Their respective licenses and copyright notices are preserved in full.

## 1. Original Starting Codebase
- **Project:** `VivekVagale/road-hazard`
- **Author:** Vivek Vagale (https://github.com/VivekVagale)
- **License:** MIT License (preserved verbatim in [LICENSE](LICENSE))
- **Copyright:** Copyright (c) 2026 Vivek Vagale
- **Scope reused:** Core RDD2022 data preparation (`src/prepare.py`, `src/download.py`), YOLO11 training pipeline (`src/train.py`), ONNX export helper (`src/export_web.py`), evaluation JSON benchmarks (`results/*.json`), and bundled sample images (`web/samples/`).

## 2. Dataset
- **RDD2022:** Arya, D., Maeda, H., Ghosh, S. K., Toshniwal, D., & Sekimoto, Y. (2022). *RDD2022: A multi-national image dataset for automatic road damage detection.* figshare.
- **License:** Creative Commons Attribution 4.0 International (CC BY 4.0).
- **Note:** The full dataset is downloaded by code and is not redistributed inside this repository.

## 3. Models & Libraries
- **YOLO11 / Ultralytics** — Object detection architecture and training/inference library (AGPL-3.0 / Ultralytics license terms).
- **OpenCV, FastAPI, ReportLab, PyTorch, ONNX Runtime, React, Vite, Tailwind CSS, Leaflet, Recharts, Lucide Icons** — Used under their respective open-source licenses.
- **Map Tiles:** © OpenStreetMap contributors, © CARTO.
