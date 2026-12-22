"""Deterministic simulation module for SwaPangan.

All formulas are deterministic, transparent, and labeled as educational
simulations using synthetic/open data.
"""

from typing import Any

MONTH_LABELS = [
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]

# Synthetic district baseline: 120,000 residents * 2,150 kcal/day * 30 days = ~7.74B kcal/month
TARGET_KCAL_BILLIONS = 7.74
BASE_RICE_CAPACITY_BILLIONS = 8.40  # Safe surplus at 0% shocks


def apply_climate_modifier(
    el_nino_intensity: float,
    month_idx: int,
) -> float:
    """Return yield multiplier (0.55 - 1.0) based on El Nino/La Nina intensity (0-100)."""
    # Peak dry-season impact around months 6-10 (Jul-Nov)
    seasonal_weight = 1.0 + 0.35 * (1.0 if 5 <= month_idx <= 9 else 0.3)
    impact = (el_nino_intensity / 100.0) * 0.32 * seasonal_weight
    return round(max(0.55, 1.0 - impact), 4)


def calc_land_loss_impact(land_conversion_rate: float, month_idx: int) -> float:
    """Return remaining arable land ratio (0.70 - 1.0) for a given annual conversion rate (0-20%)."""
    annual_loss = land_conversion_rate / 100.0
    monthly_loss = annual_loss * ((month_idx + 1) / 12.0)
    return round(max(0.70, 1.0 - monthly_loss), 4)


def calc_adjacency_spread_risk(
    plots: list[dict[str, Any]],
    pest_risk_level: float,
) -> list[dict[str, Any]]:
    """Calculate spatial pest risk on the 6x6 grid.

    Monoculture (padi) adjacent to other padi plots amplifies risk;
    polyculture (singkong, ubi, jagung, sagu) acts as a crop-blocking barrier.
    """
    grid_map = {(p["row_idx"], p["col_idx"]): dict(p) for p in plots}
    base_risk = pest_risk_level / 100.0

    updated: list[dict[str, Any]] = []
    for (r, c), plot in grid_map.items():
        if plot["crop_type"] != "padi":
            plot["risk_score"] = round(min(0.35, base_risk * 0.25), 3)
            updated.append(plot)
            continue

        # Count adjacent padi neighbors (4-directional)
        padi_neighbors = 0
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            neighbor = grid_map.get((r + dr, c + dc))
            if neighbor and neighbor["crop_type"] == "padi":
                padi_neighbors += 1

        monoculture_multiplier = 0.55 + (padi_neighbors * 0.15)
        risk = min(0.98, base_risk * monoculture_multiplier)
        plot["risk_score"] = round(risk, 3)
        updated.append(plot)

    return sorted(updated, key=lambda x: (x["row_idx"], x["col_idx"]))


def run_baseline_balance(
    rice_dependency: float,
    el_nino_intensity: float,
    land_conversion_rate: float,
    pest_risk_level: float,
) -> dict[str, Any]:
    """Compute 12-month carbohydrate & calorie balance under multi-shock."""
    months = []
    deficit_months = []

    for idx, label in enumerate(MONTH_LABELS):
        climate_mult = apply_climate_modifier(el_nino_intensity, idx)
        land_mult = calc_land_loss_impact(land_conversion_rate, idx)
        pest_loss = (pest_risk_level / 100.0) * 0.22 * (rice_dependency / 100.0)

        rice_kcal = BASE_RICE_CAPACITY_BILLIONS * (rice_dependency / 100.0) * climate_mult * land_mult * (1.0 - pest_loss)
        local_kcal = BASE_RICE_CAPACITY_BILLIONS * (1.0 - rice_dependency / 100.0) * 0.92 * land_mult
        total_kcal = round(rice_kcal + local_kcal, 2)

        if total_kcal < TARGET_KCAL_BILLIONS:
            deficit_months.append(label)

        months.append(
            {
                "month_idx": idx,
                "month_label": label,
                "rice_kcal": round(rice_kcal, 2),
                "local_kcal": round(local_kcal, 2),
                "projected_kcal_billions": total_kcal,
                "target_kcal_billions": TARGET_KCAL_BILLIONS,
                "rice_share": round(rice_dependency, 1),
                "local_share": round(100.0 - rice_dependency, 1),
            }
        )

    return {
        "months": months,
        "deficit_months": deficit_months,
        "min_kcal": min(m["projected_kcal_billions"] for m in months),
        "target_kcal": TARGET_KCAL_BILLIONS,
    }


def optimize_polyculture_grid(
    plots: list[dict[str, Any]],
    max_rice_shift_pct: float,
    pest_risk_level: float,
) -> dict[str, Any]:
    """Redesign 6x6 grid with polyculture crop-blocking while respecting locked plots."""
    local_crops = ["singkong", "ubi", "jagung", "sagu"]
    max_convert = max(1, int(round(36 * (max_rice_shift_pct / 100.0))))

    new_plots = [dict(p) for p in plots]
    converted_count = 0

    # Checkerboard-style crop blocking on unlocked padi plots
    for p in new_plots:
        if converted_count >= max_convert:
            break
        if p.get("is_locked"):
            continue
        if p["crop_type"] == "padi" and (p["row_idx"] + p["col_idx"]) % 2 == 1:
            p["crop_type"] = local_crops[converted_count % len(local_crops)]
            converted_count += 1

    evaluated_plots = calc_adjacency_spread_risk(new_plots, pest_risk_level)
    avg_risk = round(sum(p["risk_score"] for p in evaluated_plots) / len(evaluated_plots), 3)

    return {
        "plots": evaluated_plots,
        "converted_plots": converted_count,
        "avg_risk_after": avg_risk,
    }


def calc_economic_savings(
    converted_plots: int,
    pest_risk_level: float,
    el_nino_intensity: float,
) -> dict[str, Any]:
    """Estimate Rupiah harvest loss saved via polyculture crop-blocking & local diversification."""
    # Each plot represents ~15 hectares; avg harvest value Rp 28M/ha
    hectares_protected = converted_plots * 15
    shock_factor = (pest_risk_level + el_nino_intensity) / 200.0
    saved_idr = int(hectares_protected * 28_000_000 * (0.35 + 0.45 * shock_factor))
    return {
        "hectares_protected": hectares_protected,
        "estimated_savings_idr": saved_idr,
    }
