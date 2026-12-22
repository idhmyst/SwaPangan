"use client";

import React, { useEffect, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ResponsiveContainer,
  Legend,
} from "recharts";
import {
  ShieldCheck,
  AlertTriangle,
  Lock,
  Unlock,
  Play,
  Send,
  Info,
  CheckCircle2,
  Cpu,
  Sprout,
} from "lucide-react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

interface GridPlot {
  plot_id: string;
  row_idx: number;
  col_idx: number;
  crop_type: string;
  is_locked: number;
  lock_reason: string;
  risk_score: number;
}

interface MonthData {
  month_idx: number;
  month_label: string;
  rice_kcal: number;
  local_kcal: number;
  projected_kcal_billions: number;
  target_kcal_billions: number;
  rice_share: number;
  local_share: number;
}

interface TraceItem {
  agent: string;
  tool: string;
  status: string;
  detail: string;
}

interface Strategy {
  id: string;
  name: string;
  rice_shift_pct: number;
  deficit_months_count: number;
  estimated_savings_idr: number;
  summary: string;
}

interface Offtaker {
  id: number;
  name: string;
  category: string;
  commodity: string;
  demand_tons: number;
  price_per_kg: number;
}

interface WebhookLog {
  id: number;
  channel: string;
  payload_json: string;
  status: string;
  created_at: string;
}

const CROP_COLORS: Record<string, string> = {
  padi: "bg-emerald-100 border-emerald-400 text-emerald-900",
  singkong: "bg-amber-100 border-amber-400 text-amber-900",
  ubi: "bg-purple-100 border-purple-400 text-purple-900",
  jagung: "bg-yellow-100 border-yellow-400 text-yellow-900",
  sagu: "bg-teal-100 border-teal-400 text-teal-900",
};

export default function SwaPanganWarRoom() {
  // Multi-shock sliders
  const [riceDep, setRiceDep] = useState(80);
  const [elNino, setElNino] = useState(65);
  const [landLoss, setLandLoss] = useState(8);
  const [pestRisk, setPestRisk] = useState(70);
  const [policyDial, setPolicyDial] = useState(20);

  // State from backend
  const [grid, setGrid] = useState<GridPlot[]>([]);
  const [afterGrid, setAfterGrid] = useState<GridPlot[] | null>(null);
  const [gridView, setGridView] = useState<"before" | "after">("before");

  const [beforeMonths, setBeforeMonths] = useState<MonthData[]>([]);
  const [afterMonths, setAfterMonths] = useState<MonthData[] | null>(null);

  const [trace, setTrace] = useState<TraceItem[]>([]);
  const [strategies, setStrategies] = useState<Strategy[]>([]);
  const [savingsIdr, setSavingsIdr] = useState<number>(0);
  const [offtakers, setOfftakers] = useState<Offtaker[]>([]);
  const [policyBrief, setPolicyBrief] = useState<string>("");
  const [webhookLogs, setWebhookLogs] = useState<WebhookLog[]>([]);

  const [loadingOrch, setLoadingOrch] = useState(false);
  const [approving, setApproving] = useState(false);
  const [approvedBanner, setApprovedBanner] = useState(false);
  const [showAssumptions, setShowAssumptions] = useState(false);

  // Initial load
  useEffect(() => {
    fetch(`${API_URL}/api/state`)
      .then((r) => r.json())
      .then((data) => {
        setGrid(data.grid || []);
        setBeforeMonths(data.baseline_months || []);
        setOfftakers(data.offtakers || []);
        setWebhookLogs(data.webhook_logs || []);
      })
      .catch((err) => console.error("Failed to load initial state:", err));
  }, []);

  // Live simulation when sliders change
  useEffect(() => {
    const timer = setTimeout(() => {
      fetch(`${API_URL}/api/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          rice_dependency: riceDep,
          el_nino_intensity: elNino,
          land_conversion_rate: landLoss,
          pest_risk_level: pestRisk,
          policy_dial_pct: policyDial,
        }),
      })
        .then((r) => r.json())
        .then((data) => {
          if (data.baseline?.months) setBeforeMonths(data.baseline.months);
          if (data.grid) setGrid(data.grid);
        })
        .catch(() => {});
    }, 200);
    return () => clearTimeout(timer);
  }, [riceDep, elNino, landLoss, pestRisk, policyDial]);

  const handleOrchestrate = async () => {
    setLoadingOrch(true);
    setApprovedBanner(false);
    try {
      const res = await fetch(`${API_URL}/api/orchestrate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          rice_dependency: riceDep,
          el_nino_intensity: elNino,
          land_conversion_rate: landLoss,
          pest_risk_level: pestRisk,
          policy_dial_pct: policyDial,
        }),
      });
      const data = await res.json();
      setBeforeMonths(data.before_months || []);
      setAfterMonths(data.after_months || []);
      setGrid(data.before_grid || []);
      setAfterGrid(data.after_grid || []);
      setGridView("after");
      setTrace(data.agent_trace || []);
      setStrategies(data.strategies || []);
      setSavingsIdr(data.economics?.estimated_savings_idr || 0);
      setOfftakers(data.offtakers || []);
      setPolicyBrief(data.draft_policy_brief || "");
    } finally {
      setLoadingOrch(false);
    }
  };

  const handleToggleLock = async (plot: GridPlot) => {
    const nextLock = !plot.is_locked;
    const res = await fetch(`${API_URL}/api/grid/lock`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        plot_id: plot.plot_id,
        is_locked: nextLock,
        lock_reason: nextLock ? "Tetap Padi (Kontrak)" : "",
      }),
    });
    const data = await res.json();
    if (data.grid) {
      setGrid(data.grid);
      if (afterGrid) {
        await handleOrchestrate();
      }
    }
  };

  const handleApprove = async () => {
    if (!afterGrid || !afterMonths) return;
    setApproving(true);
    try {
      const res = await fetch(`${API_URL}/api/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          after_grid: afterGrid,
          after_months: afterMonths,
          policy_brief: policyBrief,
          estimated_savings_idr: savingsIdr,
        }),
      });
      const data = await res.json();
      setWebhookLogs(data.webhook_logs || []);
      setApprovedBanner(true);
    } finally {
      setApproving(false);
    }
  };

  const chartData = beforeMonths.map((m, idx) => ({
    month: m.month_label,
    Baseline: m.projected_kcal_billions,
    SetelahOrkestrasi: afterMonths?.[idx]?.projected_kcal_billions ?? null,
    TargetAman: m.target_kcal_billions,
  }));

  const displayedGrid = gridView === "after" && afterGrid ? afterGrid : grid;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-4 md:p-6">
      {/* Header */}
      <header className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center md:justify-between gap-3 pb-5 border-b border-slate-800">
        <div>
          <div className="flex items-center gap-2">
            <Sprout className="w-6 h-6 text-emerald-400" />
            <h1 className="text-2xl font-bold tracking-tight">SwaPangan War Room</h1>
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-950 text-emerald-300 border border-emerald-700">
              Multi-Agent Orchestrator
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-1">
            Simulasi edukatif berbasis data sintetis/open data • Tech League 2026
          </p>
        </div>
        <button
          onClick={() => setShowAssumptions(true)}
          className="inline-flex items-center gap-1.5 text-xs px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200"
        >
          <Info className="w-4 h-4 text-sky-400" />
          Lihat Asumsi Model
        </button>
      </header>

      <main className="max-w-7xl mx-auto mt-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Multi-Shock Sliders & Policy Dial */}
        <section className="lg:col-span-4 space-y-4">
          <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-4">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-amber-400" />
              Panel Multi-Shock Trigger
            </h2>

            {[
              { label: "Ketergantungan Beras", val: riceDep, set: setRiceDep, min: 40, max: 95, unit: "%" },
              { label: "Intensitas El Niño / La Niña", val: elNino, set: setElNino, min: 0, max: 100, unit: "%" },
              { label: "Laju Alih Fungsi Lahan / Thn", val: landLoss, set: setLandLoss, min: 0, max: 20, unit: "%" },
              { label: "Risiko Wabah Monokultur", val: pestRisk, set: setPestRisk, min: 0, max: 100, unit: "%" },
            ].map((s) => (
              <div key={s.label} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="text-slate-300">{s.label}</span>
                  <span className="font-mono font-semibold text-emerald-400">
                    {s.val}
                    {s.unit}
                  </span>
                </div>
                <input
                  type="range"
                  min={s.min}
                  max={s.max}
                  value={s.val}
                  onChange={(e) => s.set(Number(e.target.value))}
                  className="w-full accent-emerald-500"
                />
              </div>
            ))}

            <div className="pt-3 border-t border-slate-800 space-y-1">
              <div className="flex justify-between text-xs">
                <span className="text-sky-300 font-medium">Policy Dial (Maks. Pergeseran Beras)</span>
                <span className="font-mono font-semibold text-sky-400">{policyDial}%</span>
              </div>
              <input
                type="range"
                min={5}
                max={40}
                value={policyDial}
                onChange={(e) => setPolicyDial(Number(e.target.value))}
                className="w-full accent-sky-500"
              />
            </div>

            <button
              onClick={handleOrchestrate}
              disabled={loadingOrch}
              className="w-full mt-2 py-2.5 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 font-semibold text-sm flex items-center justify-center gap-2 transition"
            >
              <Play className="w-4 h-4" />
              {loadingOrch ? "Agen Sedang Bernegosiasi..." : "Jalankan Orkestrasi Solusi"}
            </button>
          </div>

          {/* Economic Savings & Off-takers */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
              Estimasi Ekonomi & Off-Taker
            </h2>
            <div className="p-3 rounded-lg bg-emerald-950/60 border border-emerald-800">
              <div className="text-xs text-emerald-300">Potensi Kerugian Panen Terselamatkan</div>
              <div className="text-xl font-bold text-emerald-400 font-mono mt-0.5">
                Rp {savingsIdr.toLocaleString("id-ID")}
              </div>
            </div>
            <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
              {offtakers.map((o) => (
                <div
                  key={o.id}
                  className="text-xs p-2 rounded bg-slate-950 border border-slate-800 flex justify-between items-center"
                >
                  <div>
                    <div className="font-medium text-slate-200">{o.name}</div>
                    <div className="text-slate-400">
                      {o.category} • {o.commodity.toUpperCase()}
                    </div>
                  </div>
                  <div className="text-right font-mono text-emerald-400">
                    {o.demand_tons}t
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Right Column: Digital Twin Chart, 6x6 Grid, Agent Trace, Approval Gate */}
        <section className="lg:col-span-8 space-y-6">
          {/* 12-Month Calorie Chart */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                Digital Twin Neraca Kalori (12 Bulan, Miliar kcal)
              </h2>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="month" stroke="#94a3b8" fontSize={12} />
                  <YAxis stroke="#94a3b8" fontSize={12} domain={[4, 9.5]} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155" }}
                  />
                  <Legend />
                  <ReferenceLine
                    y={7.74}
                    stroke="#f59e0b"
                    strokeDasharray="4 4"
                    label={{ value: "Batas Aman (7.74M)", fill: "#f59e0b", fontSize: 11 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="Baseline"
                    stroke="#ef4444"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                  />
                  {afterMonths && (
                    <Line
                      type="monotone"
                      dataKey="SetelahOrkestrasi"
                      stroke="#10b981"
                      strokeWidth={3}
                      dot={{ r: 4 }}
                    />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 6x6 Polyculture Grid + Agent Trace */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* 6x6 Grid */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300">
                  Peta Petak 6×6 (Klik untuk Lock)
                </h2>
                {afterGrid && (
                  <div className="flex rounded-lg overflow-hidden border border-slate-700 text-xs">
                    <button
                      onClick={() => setGridView("before")}
                      className={`px-2.5 py-1 ${gridView === "before" ? "bg-slate-700 text-white" : "bg-slate-900 text-slate-400"}`}
                    >
                      Before
                    </button>
                    <button
                      onClick={() => setGridView("after")}
                      className={`px-2.5 py-1 ${gridView === "after" ? "bg-emerald-700 text-white" : "bg-slate-900 text-slate-400"}`}
                    >
                      After
                    </button>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-6 gap-1.5">
                {displayedGrid.map((p) => {
                  const highRisk = p.risk_score >= 0.55;
                  return (
                    <button
                      key={p.plot_id}
                      onClick={() => handleToggleLock(p)}
                      title={`${p.plot_id}: ${p.crop_type} | Risiko: ${p.risk_score}`}
                      className={`relative p-1.5 rounded border text-[10px] font-medium flex flex-col items-center justify-center transition ${
                        highRisk
                          ? "bg-red-950/80 border-red-500 text-red-200"
                          : CROP_COLORS[p.crop_type] || "bg-slate-800 border-slate-600"
                      }`}
                    >
                      <span className="font-bold">{p.plot_id}</span>
                      <span className="capitalize truncate w-full text-center">
                        {p.crop_type}
                      </span>
                      {p.is_locked ? (
                        <Lock className="w-2.5 h-2.5 absolute top-0.5 right-0.5 text-amber-400" />
                      ) : (
                        <Unlock className="w-2.5 h-2.5 absolute top-0.5 right-0.5 opacity-25" />
                      )}
                    </button>
                  );
                })}
              </div>
              <p className="text-[11px] text-slate-400">
                Merah = risiko wabah tinggi. Klik petak untuk mengunci kontrak padi sebelum disahkan.
              </p>
            </div>

            {/* Agent Trace Panel */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                <Cpu className="w-4 h-4 text-sky-400" />
                Agent Trace & Negosiasi
              </h2>
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {trace.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">
                    Klik &quot;Jalankan Orkestrasi Solusi&quot; untuk melihat tool calling & negosiasi agen.
                  </p>
                ) : (
                  trace.map((t, i) => (
                    <div
                      key={i}
                      className={`p-2.5 rounded-lg border text-xs ${
                        t.status === "negotiation"
                          ? "bg-amber-950/40 border-amber-700/70"
                          : "bg-slate-950 border-slate-800"
                      }`}
                    >
                      <div className="flex justify-between font-semibold">
                        <span className="text-sky-300">{t.agent}</span>
                        <span className="font-mono text-[10px] text-emerald-400">{t.tool}</span>
                      </div>
                      <p className="text-slate-300 mt-1">{t.detail}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* 3 Transition Strategies */}
          {strategies.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {strategies.map((s) => (
                <div
                  key={s.id}
                  className={`p-3 rounded-xl border text-xs ${
                    s.id === "gradual"
                      ? "bg-emerald-950/40 border-emerald-600"
                      : "bg-slate-900/80 border-slate-800"
                  }`}
                >
                  <div className="font-semibold text-slate-100">{s.name}</div>
                  <div className="text-emerald-400 font-mono mt-1">
                    Hemat Rp {s.estimated_savings_idr.toLocaleString("id-ID")}
                  </div>
                  <p className="text-slate-400 mt-1">{s.summary}</p>
                </div>
              ))}
            </div>
          )}

          {/* Approval Gate & Mock Webhook Dashboard */}
          <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-400" />
                Approval Gate (Human-in-the-Loop) & Mock Webhook
              </h2>
              {approvedBanner && (
                <span className="inline-flex items-center gap-1 text-xs text-emerald-400 font-medium">
                  <CheckCircle2 className="w-4 h-4" /> Disahkan & Terkirim ke 3 Kanal
                </span>
              )}
            </div>

            <textarea
              rows={3}
              value={policyBrief}
              onChange={(e) => setPolicyBrief(e.target.value)}
              placeholder="Draf instruksi kebijakan akan muncul setelah orkestrasi..."
              className="w-full rounded-lg bg-slate-950 border border-slate-800 p-2.5 text-xs text-slate-200 focus:outline-none focus:border-emerald-500"
            />

            <div className="flex justify-end">
              <button
                onClick={handleApprove}
                disabled={!afterGrid || approving}
                className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-40 text-xs font-semibold flex items-center gap-2"
              >
                <Send className="w-3.5 h-3.5" />
                {approving ? "Mengirim..." : "Sahkan & Kirim Paket Instruksi"}
              </button>
            </div>

            {webhookLogs.length > 0 && (
              <div className="pt-2 border-t border-slate-800 space-y-1.5">
                <div className="text-xs font-medium text-slate-400">Log Webhook Terkirim:</div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                  {webhookLogs.slice(0, 3).map((w) => (
                    <div
                      key={w.id}
                      className="p-2 rounded bg-slate-950 border border-emerald-800/60 text-[11px]"
                    >
                      <div className="font-semibold text-emerald-400">{w.channel}</div>
                      <div className="text-slate-400">Status: {w.status}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      </main>

      {/* Modal Asumsi Model */}
      {showAssumptions && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center p-4 z-50">
          <div className="bg-slate-900 border border-slate-700 rounded-xl max-w-lg w-full p-5 space-y-3">
            <h3 className="text-base font-bold text-slate-100">Asumsi Model Deterministik SwaPangan</h3>
            <ul className="text-xs text-slate-300 space-y-2 list-disc pl-4">
              <li>Wilayah sintetis: 120.000 penduduk × 2.150 kcal/hari ≈ 7,74 miliar kcal/bulan.</li>
              <li>El Niño/La Niña menurunkan hasil padi hingga 32% pada puncak musim kering (Jul–Nov).</li>
              <li>Propagasi hama grid 6×6 meningkat seiring jumlah tetangga padi monokultur; sekat polikultur memutus rantai risiko.</li>
              <li>Estimasi ekonomi: 1 petak ≈ 15 ha dengan nilai panen rata-rata Rp 28 juta/ha.</li>
            </ul>
            <div className="flex justify-end pt-2">
              <button
                onClick={() => setShowAssumptions(false)}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs"
              >
                Tutup
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
