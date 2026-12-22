"""Multi-agent orchestrator with tool calling & negotiation trace for SwaPangan."""

import os
from typing import Any
from google import genai
from google.genai import types

from . import db, simulation


def _llm_synthesize_brief(
    shock_summary: str,
    policy_dial_pct: float,
    locked_count: int,
    savings_idr: int,
) -> str | None:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_gemini_api_key_here":
        return None
    try:
        client = genai.Client(api_key=api_key)
        prompt = (
            "Anda adalah Agen Eksekusi Kebijakan SwaPangan. Buat ringkasan instruksi operasional "
            "singkat (maksimal 3 kalimat, bahasa Indonesia formal) untuk koordinator ketahanan pangan "
            f"berdasarkan: {shock_summary}. Batas pergeseran beras (Policy Dial): {policy_dial_pct}%, "
            f"petak terkunci kontrak: {locked_count}, estimasi kerugian terselamatkan: Rp {savings_idr:,}."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=180),
        )
        return resp.text.strip() if resp.text else None
    except Exception:
        return None


def run_multi_agent_orchestration(
    rice_dependency: float,
    el_nino_intensity: float,
    land_conversion_rate: float,
    pest_risk_level: float,
    policy_dial_pct: float,
) -> dict[str, Any]:
    """Execute 4-agent workflow with deterministic tools and negotiation trace."""
    trace: list[dict[str, Any]] = []

    # 1. Agen Orkestrator: Baseline balance
    baseline = simulation.run_baseline_balance(
        rice_dependency, el_nino_intensity, land_conversion_rate, pest_risk_level
    )
    trace.append(
        {
            "agent": "Agen Orkestrator",
            "tool": "run_baseline_balance()",
            "status": "completed",
            "detail": (
                f"Terdeteksi {len(baseline['deficit_months'])} bulan rawan defisit kalori "
                f"({', '.join(baseline['deficit_months']) or 'Tidak ada'}). "
                f"Titik terendah: {baseline['min_kcal']}M kcal (target {baseline['target_kcal']}M kcal)."
            ),
        }
    )

    # 2. Agen Iklim & Hama: Spatial risk on current 6x6 grid
    current_plots = db.get_grid_plots()
    before_grid = simulation.calc_adjacency_spread_risk(current_plots, pest_risk_level)
    avg_risk_before = round(sum(p["risk_score"] for p in before_grid) / len(before_grid), 3)
    trace.append(
        {
            "agent": "Agen Iklim & Hama",
            "tool": "calc_adjacency_spread_risk()",
            "status": "completed",
            "detail": (
                f"El Nino {el_nino_intensity}% & risiko wabah {pest_risk_level}% "
                f"menghasilkan rata-rata risiko spasial grid 6x6 sebesar {avg_risk_before:.2f}."
            ),
        }
    )

    # 3. Agen Diversifikasi Gizi & Off-Taker vs Agen Lahan & Ekonomi (Negotiation)
    proposed_shift = min(35.0, max(15.0, len(baseline["deficit_months"]) * 4.5))
    locked_plots = [p for p in before_grid if p.get("is_locked")]

    trace.append(
        {
            "agent": "Agen Diversifikasi Gizi & Off-Taker",
            "tool": "optimize_carb_mix()",
            "status": "proposal",
            "detail": (
                f"Mengusulkan pergeseran porsi beras sebesar {proposed_shift:.0f}% ke "
                "singkong, ubi, jagung, dan sagu untuk menutup celah kalori."
            ),
        }
    )

    final_shift = min(proposed_shift, policy_dial_pct)
    negotiation_reason = (
        f"Koreksi batasan: Policy Dial membatasi pergeseran maksimal {policy_dial_pct:.0f}% "
        f"dan terdapat {len(locked_plots)} petak terkunci kontrak."
        if proposed_shift > policy_dial_pct or locked_plots
        else f"Usulan {proposed_shift:.0f}% disetujui penuh sesuai kapasitas lahan."
    )

    trace.append(
        {
            "agent": "Agen Lahan & Ekonomi",
            "tool": "allocate_reserve_land()",
            "status": "negotiation",
            "detail": negotiation_reason,
        }
    )

    # 4. Agen Orkestrator resolves conflict & optimizes 6x6 polyculture grid
    optimized = simulation.optimize_polyculture_grid(
        before_grid, final_shift, pest_risk_level
    )
    economics = simulation.calc_economic_savings(
        optimized["converted_plots"], pest_risk_level, el_nino_intensity
    )
    trace.append(
        {
            "agent": "Agen Orkestrator",
            "tool": "resolve_agent_conflict()",
            "status": "completed",
            "detail": (
                f"Disepakati bauran baru: Beras {100 - final_shift:.0f}% + Pangan Lokal {final_shift:.0f}%. "
                f"{optimized['converted_plots']} petak diubah menjadi sekat polikultur; "
                f"risiko hama turun dari {avg_risk_before:.2f} menjadi {optimized['avg_risk_after']:.2f}."
            ),
        }
    )

    # Compute recovered 12-month curve after diversification
    new_rice_dep = max(40.0, rice_dependency - final_shift)
    after_balance = simulation.run_baseline_balance(
        new_rice_dep, el_nino_intensity * 0.7, land_conversion_rate, pest_risk_level * 0.45
    )

    offtakers = db.get_offtakers()

    # 3 Transition Strategies
    strategies = [
        {
            "id": "status_quo",
            "name": "Status Quo / Mitigasi Minimal",
            "rice_shift_pct": 0,
            "deficit_months_count": len(baseline["deficit_months"]),
            "estimated_savings_idr": 0,
            "summary": "Mempertahankan pola tanam padi eksisting tanpa sekat polikultur.",
        },
        {
            "id": "gradual",
            "name": "Diversifikasi Bertahap (Rekomendasi)",
            "rice_shift_pct": round(final_shift, 1),
            "deficit_months_count": len(after_balance["deficit_months"]),
            "estimated_savings_idr": economics["estimated_savings_idr"],
            "summary": (
                f"Menggeser {final_shift:.0f}% porsi ke pangan lokal dengan {optimized['converted_plots']} "
                "petak sekat polikultur dan penyerapan oleh koperasi/UMKM."
            ),
        },
        {
            "id": "aggressive",
            "name": "Transisi Agresif Lokal",
            "rice_shift_pct": min(40.0, round(final_shift + 10.0, 1)),
            "deficit_months_count": 0,
            "estimated_savings_idr": int(economics["estimated_savings_idr"] * 1.28),
            "summary": "Perluasan maksimal sekat polikultur (berisiko melampaui batas Policy Dial).",
        },
    ]

    shock_summary = (
        f"Ketergantungan beras {rice_dependency}%, El Nino {el_nino_intensity}%, "
        f"alih fungsi lahan {land_conversion_rate}%/thn, risiko wabah {pest_risk_level}%"
    )
    llm_brief = _llm_synthesize_brief(
        shock_summary, policy_dial_pct, len(locked_plots), economics["estimated_savings_idr"]
    )
    draft_brief = llm_brief or (
        f"Instruksi Terpadu SwaPangan: Terapkan diversifikasi bertahap sebesar {final_shift:.0f}% "
        f"pada {optimized['converted_plots']} petak non-kontrak untuk memutus rantai hama monokultur "
        f"dan mengamankan estimasi nilai panen Rp {economics['estimated_savings_idr']:,} melalui "
        "penyerapan Koperasi Tani & UMKM lokal."
    )

    return {
        "before_months": baseline["months"],
        "after_months": after_balance["months"],
        "before_grid": before_grid,
        "after_grid": optimized["plots"],
        "agent_trace": trace,
        "strategies": strategies,
        "economics": economics,
        "offtakers": offtakers,
        "draft_policy_brief": draft_brief,
    }
