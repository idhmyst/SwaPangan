import os
from typing import Any
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from dotenv import load_dotenv

from . import agents, db, simulation

load_dotenv()

app = FastAPI(
    title="SwaPangan API",
    description="Orkestrator Ketahanan & Diversifikasi Pangan Berbasis Multi-Agen (Simulasi Edukatif)",
    version="0.1.0",
)

frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_origin, "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


class ShockInput(BaseModel):
    rice_dependency: float = Field(default=80.0, ge=30, le=100)
    el_nino_intensity: float = Field(default=65.0, ge=0, le=100)
    land_conversion_rate: float = Field(default=8.0, ge=0, le=20)
    pest_risk_level: float = Field(default=70.0, ge=0, le=100)
    policy_dial_pct: float = Field(default=20.0, ge=5, le=40)


class PlotLockInput(BaseModel):
    plot_id: str
    is_locked: bool
    lock_reason: str = "Terikat kontrak padi"


class ApproveActionInput(BaseModel):
    after_grid: list[dict[str, Any]]
    after_months: list[dict[str, Any]]
    policy_brief: str
    estimated_savings_idr: int


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "swapangan-backend"}


@app.get("/api/state")
def get_initial_state() -> dict[str, Any]:
    plots = db.get_grid_plots()
    baseline = simulation.run_baseline_balance(80.0, 20.0, 2.0, 15.0)
    return {
        "grid": plots,
        "baseline_months": baseline["months"],
        "offtakers": db.get_offtakers(),
        "webhook_logs": db.get_webhook_logs(),
    }


@app.post("/api/simulate")
def simulate_shocks(payload: ShockInput) -> dict[str, Any]:
    baseline = simulation.run_baseline_balance(
        payload.rice_dependency,
        payload.el_nino_intensity,
        payload.land_conversion_rate,
        payload.pest_risk_level,
    )
    plots = simulation.calc_adjacency_spread_risk(
        db.get_grid_plots(), payload.pest_risk_level
    )
    return {
        "baseline": baseline,
        "grid": plots,
    }


@app.post("/api/orchestrate")
def orchestrate(payload: ShockInput) -> dict[str, Any]:
    return agents.run_multi_agent_orchestration(
        rice_dependency=payload.rice_dependency,
        el_nino_intensity=payload.el_nino_intensity,
        land_conversion_rate=payload.land_conversion_rate,
        pest_risk_level=payload.pest_risk_level,
        policy_dial_pct=payload.policy_dial_pct,
    )


@app.post("/api/grid/lock")
def toggle_plot_lock(payload: PlotLockInput) -> dict[str, Any]:
    plots = db.get_grid_plots()
    for p in plots:
        if p["plot_id"] == payload.plot_id:
            p["is_locked"] = 1 if payload.is_locked else 0
            p["lock_reason"] = payload.lock_reason if payload.is_locked else ""
    db.update_grid_plots(plots)
    return {"status": "ok", "grid": db.get_grid_plots()}


@app.post("/api/approve")
def approve_and_dispatch(payload: ApproveActionInput) -> dict[str, Any]:
    """Human-in-the-loop Approval Gate: persist DB & fire 3 mock webhooks."""
    db.update_grid_plots(payload.after_grid)
    db.save_planting_calendar(payload.after_months)

    channels = [
        "Portal Penyuluh Pertanian",
        "Koperasi Pangan Induk",
        "UMKM Off-Taker Lokal",
    ]
    dispatched = []
    for ch in channels:
        log = db.log_webhook(
            channel=ch,
            payload={
                "brief": payload.policy_brief,
                "estimated_savings_idr": payload.estimated_savings_idr,
            },
            status="SENT",
        )
        dispatched.append(log)

    return {
        "status": "approved",
        "dispatched_webhooks": dispatched,
        "webhook_logs": db.get_webhook_logs(),
    }
