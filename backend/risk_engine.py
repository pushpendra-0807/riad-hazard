"""Vehicle Damage Risk Analyzer and Road Terrain Intelligence engines.

IMPORTANT TRANSPARENCY NOTE:
No validated real-world vehicle-damage probability dataset is bundled with this repo.
Therefore, vehicle damage risk outputs are explicitly labeled as an
**experimental rule-based risk score** (0-100), NOT a statistical probability of damage.
"""

from __future__ import annotations

from typing import Any

VEHICLE_PROFILES: dict[str, dict[str, Any]] = {
    "scooter": {
        "id": "scooter",
        "label": "Scooter",
        "ground_clearance_mm": 150,
        "wheel_diameter_in": 12,
        "suspension_factor": 1.35,
        "vulnerability": "Small 10-12\" wheels and short-travel suspension make scooters highly sensitive to sharp-edged potholes.",
    },
    "motorcycle": {
        "id": "motorcycle",
        "label": "Motorcycle",
        "ground_clearance_mm": 165,
        "wheel_diameter_in": 17,
        "suspension_factor": 1.25,
        "vulnerability": "Two-wheel stability risk increases sharply with deep potholes, longitudinal cracks, or loose debris.",
    },
    "hatchback": {
        "id": "hatchback",
        "label": "Hatchback",
        "ground_clearance_mm": 165,
        "wheel_diameter_in": 15,
        "suspension_factor": 1.10,
        "vulnerability": "Moderate ground clearance; low-profile tyres and compact suspension are vulnerable to rim and strut impacts.",
    },
    "sedan": {
        "id": "sedan",
        "label": "Sedan",
        "ground_clearance_mm": 160,
        "wheel_diameter_in": 16,
        "suspension_factor": 1.05,
        "vulnerability": "Lower underbody clearance increases scraping risk on deep depressions or uneven broken surfaces.",
    },
    "suv": {
        "id": "suv",
        "label": "SUV",
        "ground_clearance_mm": 205,
        "wheel_diameter_in": 17,
        "suspension_factor": 0.85,
        "vulnerability": "Higher clearance reduces underbody contact, though high-speed impacts still stress tyres and ball joints.",
    },
    "pickup_truck": {
        "id": "pickup_truck",
        "label": "Pickup Truck",
        "ground_clearance_mm": 220,
        "wheel_diameter_in": 17,
        "suspension_factor": 0.78,
        "vulnerability": "Body-on-frame chassis tolerates rough surfaces better, but unladen rear axles can bounce on broken roads.",
    },
    "lcv": {
        "id": "lcv",
        "label": "Light Commercial Vehicle",
        "ground_clearance_mm": 195,
        "wheel_diameter_in": 15,
        "suspension_factor": 0.90,
        "vulnerability": "Heavier cargo loads increase tyre sidewall and leaf-spring stress during pothole strikes.",
    },
    "heavy_truck": {
        "id": "heavy_truck",
        "label": "Heavy Truck",
        "ground_clearance_mm": 250,
        "wheel_diameter_in": 22.5,
        "suspension_factor": 0.70,
        "vulnerability": "Large tyres reduce small-pothole risk, but deep ruts and weak road shoulders pose severe rollover/axle hazards.",
    },
    "military_transport": {
        "id": "military_transport",
        "label": "Military Transport Vehicle",
        "ground_clearance_mm": 290,
        "wheel_diameter_in": 20,
        "suspension_factor": 0.62,
        "vulnerability": "High-clearance all-terrain chassis handles moderate surface damage well; primary risks are road-edge collapse, landslides, and narrow mountain passes.",
    },
}

SEVERITY_BASE = {
    "Low": 18.0,
    "Moderate": 40.0,
    "High": 64.0,
    "Critical": 84.0,
}


def get_vehicle_profiles() -> list[dict[str, Any]]:
    return list(VEHICLE_PROFILES.values())


def estimate_vehicle_damage_risk(
    *,
    severity: str = "Moderate",
    class_name: str = "pothole",
    vehicle_category: str = "suv",
    speed_kmh: float | None = None,
    est_width_cm: float | None = None,
    est_length_cm: float | None = None,
    est_depth_cm: float | None = None,
) -> dict[str, Any]:
    """Compute a transparent experimental rule-based vehicle damage risk score (0-100)."""
    profile = VEHICLE_PROFILES.get(vehicle_category, VEHICLE_PROFILES["suv"])
    factors: list[str] = []

    score = SEVERITY_BASE.get(severity, 40.0)
    factors.append(f"Base severity '{severity}' contributes {score:.0f} points.")

    # Hazard type weighting
    class_weights = {
        "pothole": 1.08,
        "alligator_crack": 0.82,
        "longitudinal_crack": 0.75 if vehicle_category in ("motorcycle", "scooter") else 0.58,
        "transverse_crack": 0.68,
        "landslide_debris": 1.18,
        "fallen_rocks": 1.22,
        "road_edge_deterioration": 1.15,
        "road_obstruction": 1.15,
    }
    cw = class_weights.get(class_name, 0.90)
    score *= cw
    factors.append(f"Hazard type '{class_name.replace('_', ' ')}' factor: ×{cw:.2f}.")

    # Vehicle suspension / wheel sensitivity
    sf = float(profile["suspension_factor"])
    score *= sf
    factors.append(
        f"Vehicle '{profile['label']}' (clearance {profile['ground_clearance_mm']} mm, "
        f"{profile['wheel_diameter_in']}\" wheel) factor: ×{sf:.2f}."
    )

    # Speed adjustment (honest default disclosure when unavailable)
    if speed_kmh is not None and speed_kmh > 0:
        if speed_kmh >= 80:
            speed_adj = 22.0
        elif speed_kmh >= 60:
            speed_adj = 14.0
        elif speed_kmh >= 40:
            speed_adj = 6.0
        elif speed_kmh >= 20:
            speed_adj = 0.0
        else:
            speed_adj = -8.0
        score += speed_adj
        factors.append(f"Reported speed {speed_kmh:.0f} km/h adjustment: {speed_adj:+.0f} points.")
    else:
        factors.append("Vehicle speed unavailable; no speed adjustment applied.")

    # Calibrated dimension adjustments (only when actually provided)
    if est_width_cm is not None and est_length_cm is not None:
        max_span = max(est_width_cm, est_length_cm)
        if max_span >= 70:
            score += 14.0
            factors.append(f"Estimated span {max_span:.0f} cm (≥70 cm) adds +14 points.")
        elif max_span >= 40:
            score += 8.0
            factors.append(f"Estimated span {max_span:.0f} cm (40–69 cm) adds +8 points.")
    else:
        factors.append("Physical pothole dimensions uncalibrated; size adjustment skipped.")

    if est_depth_cm is not None and est_depth_cm > 0:
        if est_depth_cm >= 12:
            score += 18.0
            factors.append(f"Measured depth {est_depth_cm:.1f} cm (≥12 cm) adds +18 points.")
        elif est_depth_cm >= 6:
            score += 10.0
            factors.append(f"Measured depth {est_depth_cm:.1f} cm (6–11.9 cm) adds +10 points.")

    final_score = round(max(5.0, min(100.0, score)), 1)

    if final_score >= 75:
        classification = "Critical Risk"
    elif final_score >= 55:
        classification = "High Risk"
    elif final_score >= 32:
        classification = "Moderate Risk"
    else:
        classification = "Low Risk"

    # Affected components mapping
    components: list[dict[str, str]] = []
    if final_score >= 25:
        components.append({"name": "Tyres", "impact": "High" if final_score >= 60 else "Moderate", "reason": "Sidewall pinch, tread cut, or puncture risk on sharp hazard edges."})
    if final_score >= 35 or class_name in ("pothole", "fallen_rocks"):
        components.append({"name": "Wheels and rims", "impact": "High" if final_score >= 70 else "Moderate", "reason": "Rim bending or alloy cracking from sudden vertical impulse."})
    if final_score >= 40:
        components.append({"name": "Suspension", "impact": "High" if final_score >= 75 else "Moderate", "reason": "Elevated load on control arms, bushings, and ball joints."})
    if final_score >= 45:
        components.append({"name": "Shock absorbers", "impact": "Moderate" if final_score < 75 else "High", "reason": "Rapid compression can cause bottoming out or seal wear."})
    if final_score >= 55 and profile["ground_clearance_mm"] <= 185:
        components.append({"name": "Underbody", "impact": "High" if final_score >= 75 else "Moderate", "reason": f"Lower ground clearance ({profile['ground_clearance_mm']} mm) raises scraping risk."})
    if final_score >= 50 or class_name == "longitudinal_crack":
        components.append({"name": "Steering alignment", "impact": "Moderate" if final_score < 75 else "High", "reason": "Uneven wheel impact can disturb toe/camber alignment."})

    return {
        "risk_score": final_score,
        "risk_classification": classification,
        "is_probability": False,
        "method": "experimental_rule_based",
        "disclaimer": (
            "Experimental rule-based risk score (0–100), NOT a validated statistical probability "
            "of vehicle damage. Calibrate with real-world inspection logs to improve accuracy."
        ),
        "vehicle_profile": profile,
        "affected_components": components,
        "explanation": factors,
    }


def evaluate_terrain_summary(
    hazards: list[dict[str, Any]],
    distance_m: float = 0.0,
    mode: str = "standard",
    avg_visibility_score: float | None = None,
) -> dict[str, Any]:
    """Evaluate overall route road condition and terrain hazard risk honestly."""
    unique = [h for h in hazards if not h.get("is_duplicate")]
    total_unique = len(unique)
    potholes = sum(1 for h in unique if h.get("class_name") == "pothole")
    cracks = sum(1 for h in unique if "crack" in (h.get("class_name") or ""))
    obstructions = sum(
        1 for h in unique if h.get("class_name") in ("landslide_debris", "fallen_rocks", "road_obstruction")
    )
    edge_issues = sum(1 for h in unique if h.get("class_name") == "road_edge_deterioration")
    critical = sum(1 for h in unique if h.get("severity") == "Critical")
    high = sum(1 for h in unique if h.get("severity") == "High")

    distance_km = round(distance_m / 1000.0, 3) if distance_m and distance_m > 10 else None
    hazard_density_per_km = round(total_unique / distance_km, 2) if distance_km else None

    # Condition score (100 = no detected issues; penalised by severity/count)
    # Explicitly note that 100 does NOT prove a road is safe!
    penalty = critical * 18.0 + high * 10.0 + (total_unique - critical - high) * 4.0
    if mode in ("mountain", "remote"):
        penalty *= 1.15
    condition_score = round(max(0.0, min(100.0, 100.0 - penalty)), 1)

    if total_unique == 0:
        route_risk = "Undetermined (No Hazards Detected)"
    elif critical >= 2 or condition_score < 35:
        route_risk = "Critical Risk"
    elif critical >= 1 or high >= 3 or condition_score < 55:
        route_risk = "High Risk"
    elif total_unique >= 3 or condition_score < 80:
        route_risk = "Moderate Risk"
    else:
        route_risk = "Low Risk"

    warnings: list[str] = []
    if total_unique == 0:
        warnings.append(
            "No hazards were detected in this session. Do NOT infer that the road is safe — "
            "the base RDD2022 model only detects potholes and 3 crack classes, and poor lighting/occlusion "
            "can cause missed hazards."
        )
    if avg_visibility_score is not None and avg_visibility_score < 45:
        warnings.append(
            f"Low visual contrast/visibility detected (heuristic score {avg_visibility_score:.0f}/100). "
            "Fog, rain, glare, or night conditions reduce camera detection reliability."
        )
    if mode in ("mountain", "remote"):
        warnings.append(
            "Mountain/Remote Terrain Mode active: camera-only YOLO11 (RDD2022) cannot reliably detect "
            "steep gradients, sharp blind bends, landslide probability, weak road shoulders, or load-bearing capacity "
            "without additional IMU/GPS/DEM mapping data and expanded hazard datasets."
        )

    return {
        "mode": mode,
        "road_condition_score": condition_score,
        "route_risk_classification": route_risk,
        "hazard_density_per_km": hazard_density_per_km,
        "distance_km": distance_km,
        "total_unique_hazards": total_unique,
        "pothole_count": potholes,
        "crack_count": cracks,
        "obstruction_count": obstructions,
        "road_edge_issues": edge_issues,
        "critical_count": critical,
        "high_count": high,
        "avg_visibility_score": round(avg_visibility_score, 1) if avg_visibility_score is not None else None,
        "warnings": warnings,
    }
