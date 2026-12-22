import json
import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "swapangan.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_connection()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS grid_plots (
            plot_id TEXT PRIMARY KEY,
            row_idx INTEGER NOT NULL,
            col_idx INTEGER NOT NULL,
            crop_type TEXT NOT NULL,
            is_locked INTEGER NOT NULL DEFAULT 0,
            lock_reason TEXT DEFAULT '',
            risk_score REAL NOT NULL DEFAULT 0.1
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS planting_calendar (
            month_idx INTEGER PRIMARY KEY,
            month_label TEXT NOT NULL,
            rice_share REAL NOT NULL,
            local_share REAL NOT NULL,
            projected_kcal_billions REAL NOT NULL,
            target_kcal_billions REAL NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS offtakers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            commodity TEXT NOT NULL,
            demand_tons REAL NOT NULL,
            price_per_kg INTEGER NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS webhook_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Seed 6x6 grid if empty
    cur.execute("SELECT COUNT(*) FROM grid_plots")
    if cur.fetchone()[0] == 0:
        rows = ["A", "B", "C", "D", "E", "F"]
        plots = []
        for r_idx, r_label in enumerate(rows):
            for c_idx in range(1, 7):
                plot_id = f"{r_label}{c_idx}"
                # Baseline: ~80% padi (monoculture) with a few local plots
                crop = "padi" if (r_idx * 6 + c_idx) % 5 != 0 else "singkong"
                plots.append((plot_id, r_idx, c_idx - 1, crop, 0, "", 0.15))
        cur.executemany(
            "INSERT INTO grid_plots (plot_id, row_idx, col_idx, crop_type, is_locked, lock_reason, risk_score) VALUES (?, ?, ?, ?, ?, ?, ?)",
            plots,
        )

    # Seed mock offtakers if empty
    cur.execute("SELECT COUNT(*) FROM offtakers")
    if cur.fetchone()[0] == 0:
        offtakers = [
            ("Koperasi Tani Makmur", "Koperasi Pangan", "singkong", 120.0, 4500),
            ("Kantin Sehat SD/SMP Kecamatan", "Kantin Sekolah", "ubi", 65.0, 5200),
            ("UMKM Tepung Mocaf Sejahtera", "UMKM Olahan", "singkong", 95.0, 4800),
            ("Koperasi Pangan Nusantara", "Koperasi Pangan", "jagung", 110.0, 5500),
            ("UMKM Sagu Lestari", "UMKM Olahan", "sagu", 50.0, 6200),
        ]
        cur.executemany(
            "INSERT INTO offtakers (name, category, commodity, demand_tons, price_per_kg) VALUES (?, ?, ?, ?, ?)",
            offtakers,
        )

    conn.commit()
    conn.close()


def get_grid_plots() -> list[dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM grid_plots ORDER BY row_idx, col_idx").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_grid_plots(plots: list[dict[str, Any]]) -> None:
    conn = get_connection()
    cur = conn.cursor()
    for p in plots:
        cur.execute(
            """
            UPDATE grid_plots
            SET crop_type = ?, is_locked = ?, lock_reason = ?, risk_score = ?
            WHERE plot_id = ?
            """,
            (
                p["crop_type"],
                1 if p.get("is_locked") else 0,
                p.get("lock_reason", ""),
                p["risk_score"],
                p["plot_id"],
            ),
        )
    conn.commit()
    conn.close()


def save_planting_calendar(months: list[dict[str, Any]]) -> None:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM planting_calendar")
    for m in months:
        cur.execute(
            """
            INSERT INTO planting_calendar (
                month_idx, month_label, rice_share, local_share,
                projected_kcal_billions, target_kcal_billions
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                m["month_idx"],
                m["month_label"],
                m["rice_share"],
                m["local_share"],
                m["projected_kcal_billions"],
                m["target_kcal_billions"],
            ),
        )
    conn.commit()
    conn.close()


def get_offtakers() -> list[dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM offtakers").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def log_webhook(channel: str, payload: dict[str, Any], status: str = "SENT") -> dict[str, Any]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO webhook_logs (channel, payload_json, status) VALUES (?, ?, ?)",
        (channel, json.dumps(payload), status),
    )
    log_id = cur.lastrowid
    conn.commit()
    row = conn.execute("SELECT * FROM webhook_logs WHERE id = ?", (log_id,)).fetchone()
    conn.close()
    return dict(row)


def get_webhook_logs() -> list[dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM webhook_logs ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    return [dict(r) for r in rows]
