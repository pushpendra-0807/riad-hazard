"""Tests for ROADGUARD AI backend modules and API endpoints."""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from backend.database import init_db
from backend.measurement import estimate_dimensions
from backend.risk_engine import estimate_vehicle_damage_risk, evaluate_terrain_summary
from backend.tracker import HazardTracker, haversine_m


def test_dimension_estimation_uncalibrated_is_honest():
    dims = estimate_dimensions([100, 100, 300, 220], 1280, 720, calibration=None)
    assert dims["is_calibrated"] is False
    assert dims["est_width_cm"] is None
    assert dims["est_length_cm"] is None
    assert dims["measurement_confidence"] == 0.0
    assert dims["pixel_width"] == 200.0


def test_dimension_estimation_reference_scale():
    dims = estimate_dimensions(
        [0, 0, 100, 50],
        1280,
        720,
        calibration={"ref_object_width_cm": 40.0, "ref_pixel_width": 100.0},
    )
    assert dims["is_calibrated"] is True
    assert dims["est_width_cm"] == 40.0
    assert dims["est_length_cm"] == 20.0
    assert dims["is_estimate"] is True


def test_vehicle_damage_risk_is_labeled_experimental():
    res = estimate_vehicle_damage_risk(
        severity="Critical",
        class_name="pothole",
        vehicle_category="scooter",
        speed_kmh=60,
        est_width_cm=75,
        est_length_cm=50,
    )
    assert res["is_probability"] is False
    assert res["method"] == "experimental_rule_based"
    assert res["risk_classification"] == "Critical Risk"
    assert 0 <= res["risk_score"] <= 100
    assert any(c["name"] == "Tyres" for c in res["affected_components"])


def test_terrain_summary_never_claims_safe_when_empty():
    s = evaluate_terrain_summary([], distance_m=1500, mode="mountain")
    assert s["total_unique_hazards"] == 0
    assert "Undetermined" in s["route_risk_classification"]
    assert len(s["warnings"]) >= 1


def test_tracker_prevents_duplicate_counts():
    tr = HazardTracker()
    f1 = tr.update([{"class_name": "pothole", "confidence": 0.7, "bbox": [100, 100, 200, 200]}])
    assert f1[0]["is_new_track"] is True
    f2 = tr.update([{"class_name": "pothole", "confidence": 0.75, "bbox": [105, 102, 205, 202]}])
    assert f2[0]["is_new_track"] is False
    assert f2[0]["track_id"] == f1[0]["track_id"]
    assert tr.unique_tracks_count == 1


def test_haversine_distance():
    d = haversine_m(23.7271, 92.7176, 23.7271, 92.7176)
    assert d == 0.0
    d2 = haversine_m(23.7271, 92.7176, 23.7281, 92.7176)
    assert 100 < d2 < 120


def test_api_end_to_end():
    tmp_db = Path(tempfile.mkdtemp()) / "test_rg.db"
    init_db(tmp_db)

    import backend.database as db_mod
    orig_db = db_mod.DB_PATH
    db_mod.DB_PATH = tmp_db
    try:
        from backend.main import app
        with TestClient(app) as client:
            h = client.get("/api/v1/system/health")
            assert h.status_code == 200
            assert h.json()["app"] == "ROADGUARD AI"

            ov = client.get("/api/v1/overview")
            assert ov.status_code == 200
            assert "kpis" in ov.json()

            mi = client.get("/api/v1/model/info")
            assert mi.status_code == 200
            assert len(mi.json()["benchmarks"]) >= 1

            s = client.post(
                "/api/v1/sessions",
                json={"name": "Mizoram Hill Test", "mode": "remote", "vehicle_profile": "military_transport"},
            )
            assert s.status_code == 201
            sid = s.json()["session"]["id"]

            rp = client.post(
                f"/api/v1/sessions/{sid}/route-points",
                json={"latitude": 23.7271, "longitude": 92.7176, "accuracy_m": 5.0},
            )
            assert rp.status_code == 200

            pdf = client.get(f"/api/v1/reports/session/{sid}/pdf")
            assert pdf.status_code == 200
            assert pdf.headers["content-type"] == "application/pdf"
            assert pdf.content[:4] == b"%PDF"

            csv_r = client.get(f"/api/v1/reports/session/{sid}/csv")
            assert csv_r.status_code == 200
            assert "hazard_code" in csv_r.text

            sync = client.post(
                "/api/v1/sync/batch",
                json={
                    "sessions": [{"offline_client_id": "off-test-1", "name": "Offline Run", "mode": "remote"}],
                    "hazards": [{
                        "offline_client_id": "off-haz-1",
                        "session_offline_id": "off-test-1",
                        "class_name": "pothole",
                        "confidence": 0.81,
                        "bbox": [50, 50, 200, 180],
                        "latitude": 23.73,
                        "longitude": 92.72,
                    }],
                },
            )
            assert sync.status_code == 200
            assert sync.json()["synced_hazards"] == 1
            # Re-sync must be idempotent
            sync2 = client.post(
                "/api/v1/sync/batch",
                json={
                    "sessions": [{"offline_client_id": "off-test-1", "name": "Offline Run", "mode": "remote"}],
                    "hazards": [{
                        "offline_client_id": "off-haz-1",
                        "session_offline_id": "off-test-1",
                        "class_name": "pothole",
                        "confidence": 0.81,
                        "bbox": [50, 50, 200, 180],
                    }],
                },
            )
            assert sync2.status_code == 200
            assert sync2.json()["skipped_duplicates"] == 1
    finally:
        db_mod.DB_PATH = orig_db
