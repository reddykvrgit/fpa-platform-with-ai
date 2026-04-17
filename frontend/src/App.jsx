import React, { useState, useEffect, useRef, useCallback } from "react";
import {
  AreaChart, Area, BarChart, Bar, LineChart, Line,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  ReferenceLine, Cell, ComposedChart
} from "recharts";
import html2canvas from "html2canvas";
import { jsPDF } from "jspdf";

// ─────────────────────────────────────────────
// MOCK DATA (replaces API calls in demo)
// ─────────────────────────────────────────────
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];

const mockMetrics = {
  revenue: { value: 4_820_000, budget: 4_600_000, prior: 4_100_000 },
  grossProfit: { value: 2_410_000, budget: 2_300_000, prior: 2_000_000 },
  ebitda: { value: 960_000, budget: 1_150_000, prior: 820_000 },
  cash: { value: 6_400_000, runwayMonths: 18 },
  headcount: { value: 127, budget: 132 },
};

const mockRevenueTrend = MONTHS.map((m, i) => ({
  month: m,
  actuals: i < 9 ? 380000 + Math.sin(i * 0.8) * 80000 + i * 15000 : null,
  forecast: i >= 8 ? 480000 + i * 18000 : null,
  budget: 380000 + i * 16000,
}));

const mockPLData = [
  { account: "Revenue", actuals: 4_820_000, budget: 4_600_000, prior: 4_100_000, type: "revenue" },
  { account: "Cost of Revenue", actuals: 2_410_000, budget: 2_300_000, prior: 2_100_000, type: "cogs" },
  { account: "Gross Profit", actuals: 2_410_000, budget: 2_300_000, prior: 2_000_000, type: "subtotal" },
  { account: "Sales & Marketing", actuals: 680_000, budget: 600_000, prior: 580_000, type: "opex" },
  { account: "R&D", actuals: 420_000, budget: 450_000, prior: 380_000, type: "opex" },
  { account: "General & Admin", actuals: 350_000, budget: 300_000, prior: 220_000, type: "opex" },
  { account: "Total OpEx", actuals: 1_450_000, budget: 1_350_000, prior: 1_180_000, type: "subtotal" },
  { account: "EBITDA", actuals: 960_000, budget: 1_150_000, prior: 820_000, type: "total" },
];

const getScenarioPLRows = (scenario) => {
  // Start from baseline mock P&L, then adjust per scenario.
  return mockPLData.map((row) => {
    const base = { ...row };
    if (scenario === "budget") {
      // Show budget as both actuals & budget (no variance).
      return { ...base, actuals: base.budget };
    }
    if (scenario === "forecast") {
      // Slightly more optimistic revenue & EBITDA vs budget, higher OpEx.
      if (base.type === "revenue") {
        return { ...base, actuals: base.budget * 1.05 };
      }
      if (base.type === "opex") {
        return { ...base, actuals: base.budget * 1.08 };
      }
      if (base.type === "total") {
        return { ...base, actuals: base.budget * 1.02 };
      }
      return { ...base, actuals: base.budget };
    }
    if (scenario === "ai_base") {
      // AI scenario: hold revenue, improve EBITDA by cost optimizations.
      if (base.type === "opex") {
        return { ...base, actuals: base.actuals * 0.94 };
      }
      if (base.type === "total") {
        return { ...base, actuals: base.actuals * 1.08 };
      }
      return base;
    }
    // "actuals" scenario - baseline.
    return base;
  });
};

const mockAnomalies = [
  { id: "1", account: "Software & Licenses", severity: "critical", description: "246% spike vs. 3-month avg. $82K above expected.", period: "Sep 2024", status: "open" },
  { id: "2", account: "Travel & Entertainment", severity: "warning", description: "T&E spend 58% above budget. Q3 team offsites not in plan.", period: "Sep 2024", status: "open" },
  { id: "3", account: "Payroll - Engineering", severity: "info", description: "2 new hires in Oct not yet reflected in budget.", period: "Oct 2024", status: "reviewed" },
];

const mockPlanVersions = [
  { id: "v1", name: "FY2025 Budget", type: "budget", status: "locked", fiscalYear: 2025 },
  { id: "v2", name: "Q4 Forecast", type: "forecast", status: "draft", fiscalYear: 2024 },
  { id: "v3", name: "AI Scenario — Upside", type: "ai_upside", status: "approved", fiscalYear: 2025, ai: true },
  { id: "v4", name: "AI Scenario — Downside", type: "ai_downside", status: "approved", fiscalYear: 2025, ai: true },
];

const mockIntegrations = [
  { id: "i1", name: "QuickBooks Online", type: "quickbooks", status: "success", lastSync: "2 min ago", quality: 97 },
  { id: "i2", name: "BambooHR", type: "bamboohr", status: "success", lastSync: "1 hr ago", quality: 100 },
  { id: "i3", name: "Stripe", type: "stripe", status: "pending", lastSync: "Never", quality: null },
];

const mockChatHistory = [
  { role: "assistant", content: "👋 I'm your FP&A AI assistant. I have full context of your financial data. Ask me anything — variance analysis, forecasting, anomalies, or I can run bulk updates to your plan.", sources: [] },
];

const mockSuggestedQuestions = [
  "What drove the EBITDA miss vs. budget this month?",
  "Which department is most over budget in Q3?",
  "Generate downside scenario if churn increases 15%",
];

// ─────────────────────────────────────────────
// UTILITIES
// ─────────────────────────────────────────────
const fmt = (n, decimals = 0) => {
  if (n == null) return "—";
  const abs = Math.abs(n);
  if (abs >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `$${(n / 1_000).toFixed(0)}K`;
  return `$${n.toFixed(decimals)}`;
};
const fmtPct = (n) => (n == null ? "—" : `${n > 0 ? "+" : ""}${n.toFixed(1)}%`);
const variance = (a, b) => ((a - b) / Math.abs(b)) * 100;
const cn = (...classes) => classes.filter(Boolean).join(" ");

const API_BASE = (import.meta?.env?.VITE_API_URL || "http://localhost:8000/api/v1").replace(/\/$/, "");
const ACCESS_TOKEN_KEY = "fpa_access_token";

async function apiJson(path, { method = "GET", body, token } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const msg = (data && (data.detail || data.message)) || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

// ─────────────────────────────────────────────
// UI PRIMITIVES
// ─────────────────────────────────────────────
const Badge = ({ children, variant = "default", size = "sm" }) => {
  const vars = {
    default: "bg-surface-100 text-surface-700",
    positive: "bg-emerald-50 text-emerald-700",
    negative: "bg-red-50 text-red-600",
    warning: "bg-amber-50 text-amber-700",
    info: "bg-blue-50 text-blue-700",
    ai: "bg-violet-50 text-violet-700",
    locked: "bg-surface-200 text-surface-600",
  };
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full font-medium", size === "sm" ? "px-2 py-0.5 text-xs" : "px-3 py-1 text-sm", vars[variant])}>
      {children}
    </span>
  );
};

const KPICard = ({ label, value, budget, prior, suffix = "", icon, trend }) => {
  const v = variance(value, budget);
  const isPositive = v > 0;
  return (
    <div className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100 hover:shadow-glass-lg transition-all duration-200 group cursor-pointer">
      <div className="flex items-start justify-between mb-3">
        <span className="text-xs font-medium text-surface-700/70 uppercase tracking-wider">{label}</span>
        <span className={cn("text-xs font-semibold px-2 py-0.5 rounded-full", isPositive ? "bg-emerald-50 text-emerald-600" : "bg-red-50 text-red-600")}>
          {fmtPct(v)}
        </span>
      </div>
      <div className="text-2xl font-display font-700 text-surface-900 mb-1">{fmt(value)}{suffix}</div>
      <div className="text-xs text-surface-700/60 flex gap-3">
        <span>Budget {fmt(budget)}</span>
        <span>·</span>
        <span>Prior {fmt(prior || 0)}</span>
      </div>
      {trend && (
        <div className="mt-3 h-10">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={trend}>
              <Area type="monotone" dataKey="v" stroke="#0ea5e9" fill="#0ea5e9" fillOpacity={0.1} strokeWidth={1.5} dot={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
};

const SeverityDot = ({ severity }) => {
  const colors = { critical: "bg-red-500", warning: "bg-amber-400", info: "bg-blue-400" };
  return <span className={cn("inline-block w-2 h-2 rounded-full", colors[severity] || colors.info)} />;
};

// ─────────────────────────────────────────────
// SIDEBAR NAV
// ─────────────────────────────────────────────
const navItems = [
  { id: "home", label: "Home", icon: "🏠" },
  { id: "dashboards", label: "Dashboards", icon: "📊" },
  { id: "planning", label: "Planning", icon: "📋" },
  { id: "data", label: "Data Sources", icon: "🔌" },
  { id: "anomalies", label: "Anomalies", icon: "⚠️" },
  { id: "reports", label: "Reports", icon: "📄" },
];

const Sidebar = ({ active, onChange, collapsed, onToggle }) => (
  <aside className={cn("h-screen bg-surface-950 flex flex-col transition-all duration-300 ease-in-out shrink-0", collapsed ? "w-16" : "w-60")}>
    {/* Logo */}
    <div className="flex items-center gap-3 px-4 py-5 border-b border-white/5">
      <div className="w-8 h-8 bg-brand-500 rounded-lg flex items-center justify-center shrink-0">
        <span className="text-white font-display font-bold text-sm">F</span>
      </div>
      {!collapsed && <span className="font-display font-bold text-white text-lg">FP&A</span>}
    </div>

    {/* Nav */}
    <nav className="flex-1 px-2 py-4 space-y-0.5 overflow-y-auto">
      {navItems.map(item => (
        <button
          key={item.id}
          onClick={() => onChange(item.id)}
          className={cn(
            "w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all duration-150",
            active === item.id
              ? "bg-brand-600 text-white shadow-sm"
              : "text-white/50 hover:text-white hover:bg-white/5"
          )}
        >
          <span className="text-base shrink-0">{item.icon}</span>
          {!collapsed && <span>{item.label}</span>}
        </button>
      ))}
    </nav>

    {/* Collapse toggle */}
    <div className="p-3 border-t border-white/5">
      <button onClick={onToggle} className="w-full flex items-center justify-center gap-2 py-2 text-white/30 hover:text-white/70 text-xs transition-colors">
        {collapsed ? "→" : "← Collapse"}
      </button>
    </div>

    {/* User */}
    {!collapsed && (
      <div className="p-3 border-t border-white/5">
        <div className="flex items-center gap-3 px-2 py-2">
          <div className="w-7 h-7 rounded-full bg-brand-600 flex items-center justify-center text-white text-xs font-bold">A</div>
          <div className="flex-1 min-w-0">
            <div className="text-xs font-medium text-white/80 truncate">Alex Chen</div>
            <div className="text-xs text-white/40">FP&A Analyst</div>
          </div>
        </div>
      </div>
    )}
  </aside>
);

// ─────────────────────────────────────────────
// TOP BAR
// ─────────────────────────────────────────────
const TopBar = ({ page, onOpenAI }) => (
  <header className="h-14 bg-white border-b border-surface-100 flex items-center justify-between px-6 shrink-0">
    <div className="flex items-center gap-3">
      <h1 className="font-display font-semibold text-surface-900 text-base capitalize">{page.replace("_", " ")}</h1>
      <Badge variant="info">FY2024 · Period 9</Badge>
    </div>
    <div className="flex items-center gap-3">
      <button className="flex items-center gap-2 px-3 py-1.5 text-sm text-surface-700 hover:bg-surface-50 rounded-lg transition-colors border border-surface-100">
        🔄 Sync Now
      </button>
      <button
        onClick={onOpenAI}
        className="flex items-center gap-2 px-4 py-1.5 bg-brand-500 hover:bg-brand-600 text-white text-sm font-medium rounded-xl transition-colors shadow-sm"
      >
        ✨ AI Assistant
      </button>
      <div className="w-8 h-8 rounded-full bg-surface-100 flex items-center justify-center cursor-pointer hover:bg-surface-200 transition-colors">
        <span className="text-sm">🔔</span>
      </div>
    </div>
  </header>
);

// ─────────────────────────────────────────────
// HOME PAGE
// ─────────────────────────────────────────────
const HomePage = ({ onNavigate }) => (
  <div className="p-6 space-y-6 animate-fade-in">
    {/* Greeting banner */}
    <div className="bg-gradient-to-r from-brand-600 to-brand-700 rounded-2xl p-6 text-white relative overflow-hidden">
      <div className="absolute right-0 top-0 w-64 h-full opacity-10">
        <div className="absolute inset-0 bg-gradient-to-l from-white" />
      </div>
      <div className="relative">
        <div className="text-sm font-medium opacity-80 mb-1">Good morning, Alex 👋</div>
        <div className="text-2xl font-display font-bold mb-3">FY2024 · September Close</div>
        <div className="flex flex-wrap gap-4 text-sm opacity-90">
          <span className="flex items-center gap-2">✅ Revenue +4.8% vs budget</span>
          <span className="flex items-center gap-2">⚠️ EBITDA -16.5% vs budget</span>
          <span className="flex items-center gap-2">🔴 2 critical anomalies open</span>
        </div>
      </div>
    </div>

    {/* KPI grid */}
    <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
      <KPICard label="Revenue" value={mockMetrics.revenue.value} budget={mockMetrics.revenue.budget} prior={mockMetrics.revenue.prior} trend={mockRevenueTrend.slice(-6).map((d, i) => ({ v: d.actuals || d.forecast || 0 }))} />
      <KPICard label="Gross Profit" value={mockMetrics.grossProfit.value} budget={mockMetrics.grossProfit.budget} prior={mockMetrics.grossProfit.prior} />
      <KPICard label="EBITDA" value={mockMetrics.ebitda.value} budget={mockMetrics.ebitda.budget} prior={mockMetrics.ebitda.prior} />
      <div className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100">
        <div className="text-xs font-medium text-surface-700/70 uppercase tracking-wider mb-3">Cash Runway</div>
        <div className="text-2xl font-display font-bold text-surface-900 mb-1">{fmt(mockMetrics.cash.value)}</div>
        <div className="flex items-center gap-2">
          <div className="flex-1 bg-surface-100 rounded-full h-2">
            <div className="bg-emerald-500 h-2 rounded-full" style={{ width: "72%" }} />
          </div>
          <span className="text-xs text-surface-700 font-medium">{mockMetrics.cash.runwayMonths}mo</span>
        </div>
        <div className="text-xs text-surface-700/60 mt-2">Cash runway at current burn</div>
      </div>
    </div>

    <div className="grid grid-cols-3 gap-4">
      {/* Revenue trend */}
      <div className="col-span-2 bg-white rounded-2xl p-5 shadow-glass border border-surface-100">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-semibold text-surface-900">Revenue Trend</h3>
            <p className="text-xs text-surface-700/60">Actuals, Forecast & Budget overlay</p>
          </div>
          <div className="flex gap-4 text-xs">
            <span className="flex items-center gap-1.5"><span className="w-3 h-0.5 bg-brand-500 inline-block rounded" /> Actuals</span>
            <span className="flex items-center gap-1.5"><span className="w-3 h-0.5 bg-brand-300 inline-block rounded border-dashed" /> Forecast</span>
            <span className="flex items-center gap-1.5"><span className="w-3 h-0.5 bg-surface-200 inline-block rounded" /> Budget</span>
          </div>
        </div>
        <ResponsiveContainer width="100%" height={200}>
          <ComposedChart data={mockRevenueTrend}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#64748b" }} />
            <YAxis tick={{ fontSize: 11, fill: "#64748b" }} tickFormatter={v => `$${(v/1000).toFixed(0)}K`} />
            <Tooltip formatter={(v) => fmt(v)} />
            <ReferenceLine x="Sep" stroke="#ef4444" strokeDasharray="4 4" strokeWidth={1} />
            <Bar dataKey="budget" fill="#f1f5f9" radius={[3,3,0,0]} />
            <Line type="monotone" dataKey="actuals" stroke="#0ea5e9" strokeWidth={2.5} dot={{ r: 3, fill: "#0ea5e9" }} connectNulls={false} />
            <Line type="monotone" dataKey="forecast" stroke="#7dd3fc" strokeWidth={2} strokeDasharray="6 3" dot={false} connectNulls={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {/* Anomaly feed */}
      <div className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100">
        <div className="flex items-center justify-between mb-4">
          <h3 className="font-semibold text-surface-900">Anomalies</h3>
          <button onClick={() => onNavigate("anomalies")} className="text-xs text-brand-600 hover:underline">View all</button>
        </div>
        <div className="space-y-3">
          {mockAnomalies.map(a => (
            <div key={a.id} className="flex gap-3 p-3 rounded-xl bg-surface-50 hover:bg-surface-100 transition-colors cursor-pointer">
              <SeverityDot severity={a.severity} />
              <div className="flex-1 min-w-0">
                <div className="text-xs font-semibold text-surface-900 truncate">{a.account}</div>
                <div className="text-xs text-surface-700/70 line-clamp-2 mt-0.5">{a.description}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  </div>
);

// ─────────────────────────────────────────────
// DASHBOARD PAGE
// ─────────────────────────────────────────────
const DashboardPage = () => {
  const [activeScenario, setActiveScenario] = useState("actuals");

  const rows = getScenarioPLRows(activeScenario);

  return (
    <div className="p-6 space-y-6 animate-fade-in">
      {/* Scenario toggle */}
      <div className="flex items-center gap-2">
        <span className="text-sm text-surface-700 font-medium">Scenario:</span>
        {["actuals", "budget", "forecast", "ai_base"].map(s => (
          <button
            key={s}
            onClick={() => setActiveScenario(s)}
            className={cn("px-3 py-1.5 text-xs font-medium rounded-lg transition-colors", activeScenario === s ? "bg-brand-500 text-white" : "bg-white border border-surface-200 text-surface-700 hover:border-brand-300")}
          >
            {s.replace("_", " ").replace(/\b\w/g, c => c.toUpperCase())}
          </button>
        ))}
        <Badge variant="ai">✨ AI Scenarios Available</Badge>
      </div>

      {/* P&L Table */}
      <div className="bg-white rounded-2xl shadow-glass border border-surface-100 overflow-hidden">
        <div className="px-6 py-4 border-b border-surface-100 flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-surface-900">Income Statement</h3>
            <p className="text-xs text-surface-700/60">YTD Sep 2024 · All Entities</p>
          </div>
          <button className="text-xs text-brand-600 hover:underline flex items-center gap-1">📥 Export CSV</button>
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-surface-50">
              <th className="text-left px-6 py-3 text-xs font-semibold text-surface-700/60 uppercase tracking-wider w-1/3">Account</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-surface-700/60 uppercase tracking-wider">Actuals</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-surface-700/60 uppercase tracking-wider">Budget</th>
              <th className="text-right px-4 py-3 text-xs font-semibold text-surface-700/60 uppercase tracking-wider">Var $</th>
              <th className="text-right px-6 py-3 text-xs font-semibold text-surface-700/60 uppercase tracking-wider">Var %</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-surface-50">
            {rows.map((row, i) => {
              const varD = row.actuals - row.budget;
              const varP = variance(row.actuals, row.budget);
              const isSubtotal = row.type === "subtotal" || row.type === "total";
              const isFav = (row.type === "revenue" && varD > 0) || (row.type !== "revenue" && varD < 0);
              return (
                <tr key={i} className={cn("hover:bg-surface-50/50 transition-colors cursor-pointer", isSubtotal ? "bg-surface-50" : "")}>
                  <td className={cn("px-6 py-3", isSubtotal ? "font-semibold text-surface-900" : "text-surface-700 pl-10")}>{row.account}</td>
                  <td className={cn("text-right px-4 py-3 font-mono text-sm", isSubtotal ? "font-semibold text-surface-900" : "text-surface-700")}>{fmt(row.actuals)}</td>
                  <td className="text-right px-4 py-3 font-mono text-sm text-surface-500">{fmt(row.budget)}</td>
                  <td className={cn("text-right px-4 py-3 font-mono text-sm font-medium", isFav ? "text-emerald-600" : "text-red-500")}>{fmt(varD)}</td>
                  <td className="text-right px-6 py-3">
                    <span className={cn("text-xs font-semibold px-2 py-0.5 rounded-full", isFav ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-600")}>{fmtPct(varP)}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Dept Spend Heatmap */}
      <div className="bg-white rounded-2xl p-6 shadow-glass border border-surface-100">
        <h3 className="font-semibold text-surface-900 mb-4">Department Budget Consumption</h3>
        <div className="space-y-3">
          {[
            { dept: "Engineering", spent: 78, budget: 100 },
            { dept: "Sales & Marketing", spent: 103, budget: 100 },
            { dept: "G&A", spent: 92, budget: 100 },
            { dept: "Product", spent: 65, budget: 100 },
            { dept: "Customer Success", spent: 88, budget: 100 },
          ].map(d => (
            <div key={d.dept} className="flex items-center gap-4">
              <div className="w-36 text-sm text-surface-700 shrink-0">{d.dept}</div>
              <div className="flex-1 bg-surface-100 rounded-full h-2.5 relative overflow-hidden">
                <div
                  className={cn("h-full rounded-full transition-all", d.spent > 100 ? "bg-red-500" : d.spent > 85 ? "bg-amber-400" : "bg-emerald-500")}
                  style={{ width: `${Math.min(d.spent, 100)}%` }}
                />
              </div>
              <div className={cn("text-sm font-semibold w-12 text-right", d.spent > 100 ? "text-red-500" : "text-surface-700")}>{d.spent}%</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// PLANNING PAGE
// ─────────────────────────────────────────────
const PlanningPage = () => {
  const [activeVersion, setActiveVersion] = useState("v2");
  const [showCreateModal, setShowCreateModal] = useState(false);

  return (
    <div className="p-6 space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h2 className="font-display font-bold text-xl text-surface-900">Planning & Budgeting</h2>
        <button onClick={() => setShowCreateModal(true)} className="flex items-center gap-2 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-xl hover:bg-brand-600 transition-colors">
          + New Version
        </button>
      </div>

      {/* Version cards */}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
        {mockPlanVersions.map(v => (
          <div
            key={v.id}
            onClick={() => setActiveVersion(v.id)}
            className={cn("bg-white rounded-2xl p-4 shadow-glass border-2 transition-all cursor-pointer hover:shadow-glass-lg", activeVersion === v.id ? "border-brand-500" : "border-transparent border border-surface-100")}
          >
            <div className="flex items-start justify-between mb-2">
              <span className="text-xs text-surface-500">{v.fiscalYear}</span>
              {v.ai && <Badge variant="ai">✨ AI</Badge>}
            </div>
            <div className="font-semibold text-surface-900 text-sm mb-2">{v.name}</div>
            <div className="flex items-center gap-2">
              <Badge variant={v.status === "locked" ? "locked" : v.status === "approved" ? "positive" : "default"}>
                {v.status}
              </Badge>
            </div>
          </div>
        ))}
      </div>

      {/* Planning grid placeholder */}
      <div className="bg-white rounded-2xl shadow-glass border border-surface-100 overflow-hidden">
        <div className="px-6 py-4 border-b border-surface-100 flex items-center justify-between">
          <div>
            <h3 className="font-semibold text-surface-900">Budget Grid — Q4 Forecast</h3>
            <p className="text-xs text-surface-700/60">Spreadsheet-style editor with driver-based calculation</p>
          </div>
          <div className="flex gap-2">
            <button className="text-xs px-3 py-1.5 border border-surface-200 rounded-lg text-surface-700 hover:bg-surface-50">Seed from Budget</button>
            <button className="text-xs px-3 py-1.5 bg-brand-500 text-white rounded-lg hover:bg-brand-600">Save Changes</button>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm font-mono">
            <thead>
              <tr className="bg-surface-50 border-b border-surface-100">
                <th className="text-left px-6 py-3 text-xs font-semibold text-surface-700/70 font-sans w-52 sticky left-0 bg-surface-50">Account</th>
                {MONTHS.map(m => (
                  <th key={m} className="text-right px-3 py-3 text-xs font-semibold text-surface-700/70 font-sans w-24">{m}</th>
                ))}
                <th className="text-right px-6 py-3 text-xs font-semibold text-surface-700/70 font-sans">FY Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-50">
              {[
                { name: "SaaS Revenue", values: [380,395,410,425,440,460,475,490,510,0,0,0], isEditable: false },
                { name: "Professional Services", values: [45,50,48,52,55,60,58,62,65,0,0,0], isEditable: true },
                { name: "Total Revenue", values: [425,445,458,477,495,520,533,552,575,0,0,0], isSubtotal: true },
                { name: "S&M Headcount", values: [180,180,200,200,200,220,220,220,240,0,0,0], isEditable: true },
                { name: "R&D Headcount", values: [95,95,95,110,110,110,125,125,125,0,0,0], isEditable: true },
              ].map((row, i) => (
                <tr key={i} className={cn(row.isSubtotal ? "bg-surface-50 font-semibold" : "hover:bg-surface-50/40 transition-colors")}>
                  <td className={cn("px-6 py-2.5 font-sans sticky left-0 text-sm", row.isSubtotal ? "bg-surface-50 text-surface-900 font-semibold" : "bg-white text-surface-700 pl-9")}>{row.name}</td>
                  {row.values.map((v, j) => (
                    <td key={j} className="text-right px-3 py-2.5">
                      {row.isEditable && j >= 9 ? (
                        <input
                          defaultValue={v || ""}
                          placeholder="—"
                          className="w-20 text-right text-sm bg-brand-50 border border-brand-200 rounded px-2 py-1 focus:outline-none focus:ring-2 focus:ring-brand-300"
                        />
                      ) : (
                        <span className={cn("text-sm", row.isSubtotal ? "text-surface-900 font-semibold" : v === 0 ? "text-surface-300" : "text-surface-700")}>
                          {v === 0 ? "—" : `${v}K`}
                        </span>
                      )}
                    </td>
                  ))}
                  <td className="text-right px-6 py-2.5 font-semibold text-surface-900">
                    {fmt(row.values.reduce((a, b) => a + b, 0) * 1000)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="px-6 py-3 bg-surface-50 border-t border-surface-100 flex items-center justify-between text-xs text-surface-500">
          <span>✨ AI budget suggestions available for open periods — <button className="text-brand-600 hover:underline">Load suggestions</button></span>
          <span>Last saved: 2 min ago</span>
        </div>
      </div>

      {/* Approval workflow */}
      <div className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100">
        <h3 className="font-semibold text-surface-900 mb-4">Approval Workflow</h3>
        <div className="flex items-center gap-0">
          {[
            { label: "Engineering", status: "approved", owner: "Sarah K." },
            { label: "Marketing", status: "submitted", owner: "Mike R." },
            { label: "G&A", status: "draft", owner: "Tom L." },
            { label: "Product", status: "approved", owner: "Lisa M." },
            { label: "CFO Review", status: "pending", owner: "CFO" },
          ].map((step, i) => (
            <React.Fragment key={i}>
              <div className="flex flex-col items-center gap-2 min-w-0">
                <div className={cn("w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold border-2", step.status === "approved" ? "bg-emerald-500 border-emerald-500 text-white" : step.status === "submitted" ? "bg-amber-400 border-amber-400 text-white" : step.status === "pending" ? "bg-brand-500 border-brand-500 text-white" : "bg-white border-surface-200 text-surface-400")}>
                  {step.status === "approved" ? "✓" : step.status === "submitted" ? "→" : i + 1}
                </div>
                <div className="text-center">
                  <div className="text-xs font-semibold text-surface-900">{step.label}</div>
                  <div className="text-xs text-surface-500">{step.owner}</div>
                  <Badge variant={step.status === "approved" ? "positive" : step.status === "submitted" ? "warning" : "default"} size="xs">{step.status}</Badge>
                </div>
              </div>
              {i < 4 && <div className={cn("flex-1 h-0.5 mb-8 mx-1", step.status === "approved" ? "bg-emerald-300" : "bg-surface-200")} />}
            </React.Fragment>
          ))}
        </div>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// DATA SOURCES PAGE
// ─────────────────────────────────────────────
const DataPage = () => (
  <div className="p-6 space-y-6 animate-fade-in">
    <div className="flex items-center justify-between">
      <h2 className="font-display font-bold text-xl text-surface-900">Data Sources</h2>
      <button className="flex items-center gap-2 px-4 py-2 bg-brand-500 text-white text-sm font-medium rounded-xl hover:bg-brand-600 transition-colors">
        + Add Connection
      </button>
    </div>

    {/* Data quality score */}
    <div className="grid grid-cols-3 gap-4">
      {[
        { label: "Accounts Mapped", value: "94%", color: "emerald" },
        { label: "Sync Success (30d)", value: "99.2%", color: "emerald" },
        { label: "Data Quality Score", value: "97", color: "emerald" },
      ].map(m => (
        <div key={m.label} className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100 text-center">
          <div className={`text-3xl font-display font-bold text-${m.color}-600 mb-1`}>{m.value}</div>
          <div className="text-sm text-surface-700/70">{m.label}</div>
        </div>
      ))}
    </div>

    {/* Integrations */}
    <div className="bg-white rounded-2xl shadow-glass border border-surface-100 overflow-hidden">
      <div className="px-6 py-4 border-b border-surface-100">
        <h3 className="font-semibold text-surface-900">Connected Sources</h3>
      </div>
      <div className="divide-y divide-surface-50">
        {mockIntegrations.map(i => (
          <div key={i.id} className="flex items-center gap-4 px-6 py-4 hover:bg-surface-50 transition-colors">
            <div className="w-10 h-10 rounded-xl bg-surface-100 flex items-center justify-center text-lg shrink-0">
              {i.type === "quickbooks" ? "📚" : i.type === "bamboohr" ? "👥" : "💳"}
            </div>
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-surface-900 text-sm">{i.name}</span>
                <Badge variant={i.status === "success" ? "positive" : "warning"}>{i.status}</Badge>
              </div>
              <div className="text-xs text-surface-500 mt-0.5">Last sync: {i.lastSync}</div>
            </div>
            {i.quality && (
              <div className="text-sm font-semibold text-emerald-600">{i.quality}% quality</div>
            )}
            <div className="flex gap-2">
              <button className="text-xs px-3 py-1.5 border border-surface-200 rounded-lg text-surface-700 hover:bg-surface-50">Sync</button>
              <button className="text-xs px-3 py-1.5 border border-surface-200 rounded-lg text-surface-700 hover:bg-surface-50">Configure</button>
            </div>
          </div>
        ))}
        {/* Add more connectors */}
        {[
          { name: "Xero", type: "xero", desc: "GL, bank transactions, contacts" },
          { name: "NetSuite", type: "netsuite", desc: "GL, subsidiaries, budgets" },
          { name: "Sage Intacct", type: "sage", desc: "GL, dimensions, statistical accounts" },
        ].map(c => (
          <div key={c.name} className="flex items-center gap-4 px-6 py-4 hover:bg-surface-50 transition-colors opacity-60">
            <div className="w-10 h-10 rounded-xl bg-surface-100 flex items-center justify-center text-lg shrink-0">🔌</div>
            <div className="flex-1">
              <div className="font-semibold text-surface-900 text-sm">{c.name}</div>
              <div className="text-xs text-surface-500">{c.desc}</div>
            </div>
            <button className="text-xs px-4 py-1.5 bg-brand-50 text-brand-600 border border-brand-200 rounded-lg font-medium hover:bg-brand-100 transition-colors">Connect</button>
          </div>
        ))}
      </div>
    </div>

    {/* COA Mapping hint */}
    <div className="bg-amber-50 border border-amber-200 rounded-2xl p-5 flex items-start gap-3">
      <span className="text-2xl">🗺️</span>
      <div>
        <div className="font-semibold text-amber-900">COA Mapping Required</div>
        <div className="text-sm text-amber-700 mt-1">12 accounts from QuickBooks are unmapped to your Unified Chart of Accounts. AI has suggested mappings for 10 of them.</div>
        <button className="mt-2 text-sm font-medium text-amber-800 underline hover:no-underline">Review AI Suggestions →</button>
      </div>
    </div>
  </div>
);

// ─────────────────────────────────────────────
// ANOMALIES PAGE
// ─────────────────────────────────────────────
const AnomaliesPage = () => {
  const [filter, setFilter] = useState("open");
  const anomalies = mockAnomalies.filter(a => filter === "all" || a.status === filter);

  return (
    <div className="p-6 space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <h2 className="font-display font-bold text-xl text-surface-900">Anomaly Detection</h2>
        <div className="flex gap-2">
          {["open", "reviewed", "all"].map(f => (
            <button key={f} onClick={() => setFilter(f)} className={cn("text-xs px-3 py-1.5 rounded-lg font-medium capitalize transition-colors", filter === f ? "bg-brand-500 text-white" : "border border-surface-200 text-surface-700 hover:bg-surface-50")}>
              {f}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        {anomalies.map(a => (
          <div key={a.id} className="bg-white rounded-2xl p-5 shadow-glass border border-surface-100 hover:shadow-glass-lg transition-all">
            <div className="flex items-start gap-4">
              <div className={cn("mt-1 w-3 h-3 rounded-full shrink-0", a.severity === "critical" ? "bg-red-500" : a.severity === "warning" ? "bg-amber-400" : "bg-blue-400")} />
              <div className="flex-1">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-semibold text-surface-900">{a.account}</span>
                      <Badge variant={a.severity === "critical" ? "negative" : a.severity === "warning" ? "warning" : "info"}>{a.severity}</Badge>
                      <span className="text-xs text-surface-500">{a.period}</span>
                    </div>
                    <p className="text-sm text-surface-700">{a.description}</p>
                  </div>
                  <div className="flex gap-2 shrink-0">
                    <button className="text-xs px-3 py-1.5 bg-surface-100 text-surface-700 rounded-lg hover:bg-surface-200 transition-colors">Mark Reviewed</button>
                    <button className="text-xs px-3 py-1.5 bg-brand-50 text-brand-600 rounded-lg hover:bg-brand-100 transition-colors">✨ Explain with AI</button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        ))}
        {anomalies.length === 0 && (
          <div className="text-center py-12 text-surface-500">
            <div className="text-4xl mb-3">✅</div>
            <div className="font-medium">No anomalies in this filter</div>
          </div>
        )}
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// AI ASSISTANT PANEL
// ─────────────────────────────────────────────
const AIPanel = ({ isOpen, onClose }) => {
  const [messages, setMessages] = useState(mockChatHistory);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [actionProposal, setActionProposal] = useState(null);
  const endRef = useRef(null);

  const scrollToBottom = useCallback(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

  useEffect(() => { if (isOpen) scrollToBottom(); }, [messages, isOpen]);

  const mockAIResponse = (query) => {
    const q = query.toLowerCase();
    if (q.includes("ebitda") || q.includes("miss")) {
      return {
        content: `**EBITDA Miss Analysis — Sep 2024**\n\nEBITDA came in at **$960K**, vs budget of **$1.15M** — a **$190K unfavorable variance (-16.5%)**.\n\n**Top drivers:**\n1. **S&M Overspend** — $80K above budget driven by 2 unplanned trade shows and accelerated LinkedIn ad spend\n2. **Software & Licenses** — $82K above budget (⚠️ anomaly flagged) — likely renewal timing mismatch\n3. **Gross Profit** was *favorable* (+$110K vs budget), partially offsetting the opex overrun\n\n*Source: Gold metrics layer · Actuals · Sep 2024*`,
        sources: [{ account: "S&M", period: "Sep 2024" }, { account: "Software", period: "Sep 2024" }],
      };
    }
    if (q.includes("scenario") || q.includes("churn")) {
      setActionProposal({
        type: "scenario_generation",
        description: "Generate 3 forecast variants with 15% churn increase assumption",
        impact: "Estimated revenue impact: -$420K ARR",
        affectedPeriods: "Q4 2024 — Q4 2025",
      });
      return {
        content: "I've drafted a scenario proposal based on 15% churn increase. This would reduce ARR by an estimated **$420K** and impact Net Revenue Retention from 108% → 93%.\n\n**Proposed scenarios:**\n- **Base**: 15% churn increase, flat expansion\n- **Upside**: Expansion offsets churn (NRR stays at 100%)\n- **Downside**: Churn + reduced new bookings (-20%)\n\nReview the proposal below and confirm to save these as plan versions.",
        sources: [],
      };
    }
    if (q.includes("over budget") || q.includes("department")) {
      return {
        content: "**Department Budget Overage Ranking (YTD Sep 2024):**\n\n| Dept | Budget | Actual | Variance |\n|------|--------|--------|----------|\n| Sales & Marketing | $600K | $680K | +$80K (**+13.3%**) |\n| G&A | $300K | $350K | +$50K (+16.7%) |\n| Engineering | $450K | $420K | -$30K **favorable** |\n\n🔴 S&M is most over budget. Key drivers: team offsites ($35K), ad spend acceleration ($45K).\n\n*Source: Silver GL entries · Sep 2024 · All entities*",
        sources: [],
      };
    }
    return {
      content: "I analyzed your financial data. Here's what I found:\n\nBased on the current actuals through Sep 2024, your business is showing strong revenue growth (+17% YoY) but margin compression due to planned sales investments. Would you like me to drill into a specific metric or department?",
      sources: [],
    };
  };

  const handleSend = async (text = input) => {
    if (!text.trim() || loading) return;
    setInput("");
    const userMsg = { role: "user", content: text };
    setMessages(prev => [...prev, userMsg]);
    setLoading(true);
    setActionProposal(null);

    await new Promise(r => setTimeout(r, 1200));
    const response = mockAIResponse(text);
    setMessages(prev => [...prev, { role: "assistant", ...response }]);
    setLoading(false);
  };

  const renderContent = (content) => {
    // Simple markdown-ish rendering
    const lines = content.split("\n");
    return lines.map((line, i) => {
      if (line.startsWith("**") && line.endsWith("**")) {
        return <p key={i} className="font-semibold text-surface-900">{line.slice(2, -2)}</p>;
      }
      if (line.startsWith("| ")) {
        return <div key={i} className="font-mono text-xs bg-surface-50 rounded px-3 py-1">{line}</div>;
      }
      if (line.startsWith("- ") || line.startsWith("1.") || line.startsWith("2.") || line.startsWith("3.")) {
        return <div key={i} className="text-sm text-surface-700 pl-3">{line}</div>;
      }
      if (line.startsWith("#")) {
        return <p key={i} className="font-semibold text-surface-900">{line.replace(/^#+\s/, "")}</p>;
      }
      const formatted = line.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/\*(.+?)\*/g, '<em>$1</em>');
      return line ? <p key={i} className="text-sm text-surface-700" dangerouslySetInnerHTML={{ __html: formatted }} /> : <div key={i} className="h-1" />;
    });
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-y-0 right-0 w-[420px] bg-white shadow-glass-lg border-l border-surface-100 flex flex-col z-40 animate-slide-up">
      {/* Header */}
      <div className="flex items-center justify-between px-5 py-4 border-b border-surface-100 bg-gradient-to-r from-brand-600 to-brand-700">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-white/20 rounded-xl flex items-center justify-center">
            <span className="text-white">✨</span>
          </div>
          <div>
            <div className="font-semibold text-white text-sm">AI Financial Assistant</div>
            <div className="text-xs text-white/70">Powered by GPT-4o</div>
          </div>
        </div>
        <button onClick={onClose} className="text-white/70 hover:text-white text-xl transition-colors">×</button>
      </div>

      {/* Suggested questions */}
      {messages.length <= 1 && (
        <div className="px-4 py-3 border-b border-surface-100 bg-surface-50">
          <div className="text-xs font-medium text-surface-500 mb-2">Suggested questions</div>
          <div className="space-y-1.5">
            {mockSuggestedQuestions.map((q, i) => (
              <button
                key={i}
                onClick={() => handleSend(q)}
                className="w-full text-left text-xs px-3 py-2 bg-white border border-surface-200 rounded-lg text-surface-700 hover:border-brand-300 hover:text-brand-700 transition-colors"
              >
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4 space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={cn("flex gap-3", msg.role === "user" ? "flex-row-reverse" : "")}>
            {msg.role === "assistant" && (
              <div className="w-7 h-7 rounded-full bg-brand-500 flex items-center justify-center text-white text-xs shrink-0 mt-0.5">✨</div>
            )}
            <div className={cn("max-w-[85%] rounded-2xl px-4 py-3 space-y-1", msg.role === "user" ? "bg-brand-500 text-white ml-auto" : "bg-surface-50 border border-surface-100")}>
              {msg.role === "user" ? (
                <p className="text-sm text-white">{msg.content}</p>
              ) : (
                <div className="space-y-1">{renderContent(msg.content)}</div>
              )}
              {msg.sources && msg.sources.length > 0 && (
                <div className="mt-2 pt-2 border-t border-surface-200 flex flex-wrap gap-1">
                  {msg.sources.map((s, j) => (
                    <Badge key={j} variant="info">{s.account} · {s.period}</Badge>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex gap-3">
            <div className="w-7 h-7 rounded-full bg-brand-500 flex items-center justify-center text-white text-xs shrink-0">✨</div>
            <div className="bg-surface-50 border border-surface-100 rounded-2xl px-4 py-3">
              <div className="flex gap-1">
                {[0, 0.15, 0.3].map((d, i) => (
                  <div key={i} className="w-2 h-2 bg-brand-400 rounded-full animate-bounce" style={{ animationDelay: `${d}s` }} />
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Action proposal */}
        {actionProposal && (
          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4">
            <div className="text-xs font-bold text-amber-800 uppercase tracking-wider mb-2">⚡ Proposed Action</div>
            <div className="text-sm font-semibold text-amber-900 mb-1">{actionProposal.description}</div>
            <div className="text-xs text-amber-700 mb-1">Impact: {actionProposal.impact}</div>
            <div className="text-xs text-amber-700 mb-3">Periods: {actionProposal.affectedPeriods}</div>
            <div className="flex gap-2">
              <button className="flex-1 py-2 bg-amber-600 text-white text-xs font-medium rounded-lg hover:bg-amber-700 transition-colors" onClick={() => setActionProposal(null)}>
                ✓ Confirm & Execute
              </button>
              <button className="px-4 py-2 border border-amber-300 text-amber-700 text-xs rounded-lg hover:bg-amber-100 transition-colors" onClick={() => setActionProposal(null)}>
                Cancel
              </button>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Input */}
      <div className="p-4 border-t border-surface-100 bg-white">
        <div className="flex gap-2">
          <input
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === "Enter" && !e.shiftKey && handleSend()}
            placeholder="Ask a financial question..."
            className="flex-1 text-sm border border-surface-200 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all"
          />
          <button
            onClick={() => handleSend()}
            disabled={!input.trim() || loading}
            className="px-4 py-2.5 bg-brand-500 text-white rounded-xl hover:bg-brand-600 transition-colors disabled:opacity-40 disabled:cursor-not-allowed font-medium text-sm"
          >
            Send
          </button>
        </div>
        <div className="text-xs text-surface-400 mt-2 text-center">
          All AI responses cite source data · tracing enabled
        </div>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// REPORTS (P&L)
// ─────────────────────────────────────────────
const ReportsPage = () => {
  const [token, setToken] = useState(() => localStorage.getItem(ACCESS_TOKEN_KEY) || "");
  const [me, setMe] = useState(null);
  const [authMode, setAuthMode] = useState("login"); // login | register
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [fiscalYear, setFiscalYear] = useState(new Date().getFullYear());
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const reportRef = useRef(null);

  useEffect(() => {
    if (!token) {
      setMe(null);
      return;
    }
    apiJson("/auth/me", { token })
      .then(setMe)
      .catch(() => {
        localStorage.removeItem(ACCESS_TOKEN_KEY);
        setToken("");
      });
  }, [token]);

  const loadReport = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const data = await apiJson(`/reports/pl?fiscal_year=${encodeURIComponent(fiscalYear)}&start_period=1&end_period=12`, { token });
      setReport(data);
    } catch (e) {
      setError(e?.message || "Failed to load report");
      setReport(null);
    } finally {
      setLoading(false);
    }
  }, [token, fiscalYear]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const signOut = () => {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    setToken("");
    setMe(null);
    setReport(null);
  };

  const handleAuth = async () => {
    setLoading(true);
    setError("");
    try {
      const payload =
        authMode === "login"
          ? { email, password }
          : { email, password, full_name: fullName || "User", company_name: companyName || "Company", fiscal_year_start_month: 1 };
      const data = await apiJson(`/auth/${authMode}`, { method: "POST", body: payload });
      localStorage.setItem(ACCESS_TOKEN_KEY, data.access_token);
      setToken(data.access_token);
      setPassword("");
    } catch (e) {
      setError(e?.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const exportCSV = () => {
    if (!report?.periods?.length) return;
    const headers = ["Period", "Revenue", "COGS", "Gross Profit", "OpEx", "EBITDA"];
    const lines = [
      headers.join(","),
      ...report.periods.map((p) => {
        const label = MONTHS[p.period - 1] || `P${p.period}`;
        const row = [label, p.revenue, p.cogs, p.gross_profit, p.opex, p.ebitda].map((v) =>
          typeof v === "number" ? v.toFixed(2) : v
        );
        return row.join(",");
      }),
      ["Total", report.totals.revenue, report.totals.cogs, report.totals.gross_profit, report.totals.opex, report.totals.ebitda]
        .map((v) => (typeof v === "number" ? v.toFixed(2) : v))
        .join(","),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `pl_${fiscalYear}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportPDF = async () => {
    if (!reportRef.current) return;
    const canvas = await html2canvas(reportRef.current, { scale: 2, backgroundColor: "#ffffff" });
    const imgData = canvas.toDataURL("image/png");
    const pdf = new jsPDF({ orientation: "landscape", unit: "pt", format: "a4" });
    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();
    const imgWidth = pageWidth - 48;
    const imgHeight = (canvas.height * imgWidth) / canvas.width;
    let y = 24;
    if (imgHeight <= pageHeight - 48) {
      pdf.addImage(imgData, "PNG", 24, y, imgWidth, imgHeight);
    } else {
      // Simple multi-page: slice the canvas height into page-sized chunks.
      let offsetY = 0;
      const sliceHeight = Math.floor((canvas.width * (pageHeight - 48)) / imgWidth);
      while (offsetY < canvas.height) {
        const slice = document.createElement("canvas");
        slice.width = canvas.width;
        slice.height = Math.min(sliceHeight, canvas.height - offsetY);
        const ctx = slice.getContext("2d");
        ctx.drawImage(canvas, 0, offsetY, canvas.width, slice.height, 0, 0, canvas.width, slice.height);
        const sliceData = slice.toDataURL("image/png");
        if (offsetY > 0) pdf.addPage();
        pdf.addImage(sliceData, "PNG", 24, y, imgWidth, (slice.height * imgWidth) / slice.width);
        offsetY += sliceHeight;
      }
    }
    pdf.save(`pl_${fiscalYear}.pdf`);
  };

  if (!token) {
    return (
      <div className="p-6 max-w-xl">
        <div className="bg-white border border-surface-100 rounded-2xl p-6 shadow-glass">
          <div className="flex items-center justify-between mb-4">
            <div>
              <div className="font-display font-bold text-surface-900 text-lg">Reports</div>
              <div className="text-sm text-surface-500">Sign in to view P&L reports</div>
            </div>
            <Badge variant="info">Auth required</Badge>
          </div>

          <div className="flex gap-2 mb-4">
            <button
              className={cn("px-3 py-1.5 rounded-lg text-sm border", authMode === "login" ? "bg-surface-950 text-white border-surface-950" : "bg-white text-surface-700 border-surface-200")}
              onClick={() => setAuthMode("login")}
            >
              Sign in
            </button>
            <button
              className={cn("px-3 py-1.5 rounded-lg text-sm border", authMode === "register" ? "bg-surface-950 text-white border-surface-950" : "bg-white text-surface-700 border-surface-200")}
              onClick={() => setAuthMode("register")}
            >
              Create account
            </button>
          </div>

          {authMode === "register" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-3">
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Full name"
                className="text-sm border border-surface-200 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all"
              />
              <input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="Company name"
                className="text-sm border border-surface-200 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all"
              />
            </div>
          )}

          <div className="space-y-3">
            <input
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email"
              className="w-full text-sm border border-surface-200 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all"
            />
            <input
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Password"
              type="password"
              className="w-full text-sm border border-surface-200 rounded-xl px-4 py-2.5 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all"
              onKeyDown={(e) => e.key === "Enter" && handleAuth()}
            />
            {error && <div className="text-sm text-red-600">{error}</div>}
            <button
              onClick={handleAuth}
              disabled={!email || !password || loading}
              className="w-full px-4 py-2.5 bg-brand-500 text-white rounded-xl hover:bg-brand-600 transition-colors disabled:opacity-40 disabled:cursor-not-allowed font-medium text-sm"
            >
              {loading ? "Working..." : authMode === "login" ? "Sign in" : "Create account"}
            </button>
          </div>

          <div className="text-xs text-surface-500 mt-4">
            Backend API: <span className="font-mono">{API_BASE}</span>
          </div>
        </div>
      </div>
    );
  }

  const chartData = (report?.periods || []).map((p) => ({
    period: MONTHS[p.period - 1] || `P${p.period}`,
    revenue: p.revenue,
    ebitda: p.ebitda,
    opex: p.opex,
  }));

  return (
    <div className="p-6 space-y-5">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <div className="font-display font-bold text-surface-900 text-lg">Reports · Profit & Loss</div>
            <Badge variant="ai">Live</Badge>
          </div>
          <div className="text-sm text-surface-500">
            {me ? `Signed in as ${me.email}` : "Signed in"} · Monthly · FY {fiscalYear}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={fiscalYear}
            onChange={(e) => setFiscalYear(Number(e.target.value || new Date().getFullYear()))}
            type="number"
            className="w-28 text-sm border border-surface-200 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-brand-300 focus:border-brand-300 transition-all bg-white"
          />
          <button
            onClick={loadReport}
            className="px-3 py-2 text-sm border border-surface-200 rounded-xl bg-white hover:bg-surface-50 transition-colors"
          >
            Refresh
          </button>
          <button
            onClick={exportCSV}
            disabled={!report?.periods?.length}
            className="px-3 py-2 text-sm border border-surface-200 rounded-xl bg-white hover:bg-surface-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Export CSV
          </button>
          <button
            onClick={exportPDF}
            disabled={!report?.periods?.length}
            className="px-3 py-2 text-sm border border-surface-200 rounded-xl bg-white hover:bg-surface-50 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Export PDF
          </button>
          <button
            onClick={signOut}
            className="px-3 py-2 text-sm border border-surface-200 rounded-xl bg-white hover:bg-surface-50 transition-colors"
          >
            Sign out
          </button>
        </div>
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-2xl p-4 text-sm text-red-700">
          {error}
        </div>
      )}
      {report?.data_note && (
        <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 text-sm text-amber-800">
          {report.data_note}
        </div>
      )}

      <div className="bg-white rounded-2xl border border-surface-100 shadow-glass p-5">
        <div className="flex items-center justify-between mb-4">
          <div className="text-sm font-semibold text-surface-900">Revenue vs EBITDA</div>
          {loading && <div className="text-xs text-surface-400">Loading…</div>}
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
              <XAxis dataKey="period" tick={{ fontSize: 12, fill: "#64748B" }} />
              <YAxis tick={{ fontSize: 12, fill: "#64748B" }} />
              <Tooltip />
              <Bar dataKey="revenue" fill="#0ea5e9" radius={[6, 6, 0, 0]} />
              <Line type="monotone" dataKey="ebitda" stroke="#10b981" strokeWidth={2.5} dot={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div ref={reportRef} className="bg-white rounded-2xl border border-surface-100 shadow-glass overflow-hidden">
        <div className="p-5 border-b border-surface-100 flex items-center justify-between">
          <div>
            <div className="text-sm font-semibold text-surface-900">P&L (Monthly)</div>
            <div className="text-xs text-surface-500">Source: Postgres `silver_gl_entries` joined with `chart_of_accounts`</div>
          </div>
          <Badge variant="info">FY {fiscalYear}</Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-50 text-surface-600">
              <tr>
                <th className="text-left px-5 py-3 font-semibold">Period</th>
                <th className="text-right px-5 py-3 font-semibold">Revenue</th>
                <th className="text-right px-5 py-3 font-semibold">COGS</th>
                <th className="text-right px-5 py-3 font-semibold">Gross Profit</th>
                <th className="text-right px-5 py-3 font-semibold">OpEx</th>
                <th className="text-right px-5 py-3 font-semibold">EBITDA</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-surface-100">
              {(report?.periods || []).map((p) => (
                <tr key={p.period} className="hover:bg-surface-50/50">
                  <td className="px-5 py-3 font-medium text-surface-800">{MONTHS[p.period - 1] || `P${p.period}`}</td>
                  <td className="px-5 py-3 text-right">{fmt(p.revenue)}</td>
                  <td className="px-5 py-3 text-right">{fmt(p.cogs)}</td>
                  <td className="px-5 py-3 text-right font-medium">{fmt(p.gross_profit)}</td>
                  <td className="px-5 py-3 text-right">{fmt(p.opex)}</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(p.ebitda)}</td>
                </tr>
              ))}
              {report?.totals && (
                <tr className="bg-surface-50">
                  <td className="px-5 py-3 font-semibold text-surface-900">Total</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(report.totals.revenue)}</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(report.totals.cogs)}</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(report.totals.gross_profit)}</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(report.totals.opex)}</td>
                  <td className="px-5 py-3 text-right font-semibold">{fmt(report.totals.ebitda)}</td>
                </tr>
              )}
              {!loading && (!report?.periods || report.periods.length === 0) && (
                <tr>
                  <td className="px-5 py-6 text-center text-surface-400" colSpan={6}>
                    No data for this selection.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

// ─────────────────────────────────────────────
// MAIN APP
// ─────────────────────────────────────────────
export default function FPAPlatform() {
  const [activePage, setActivePage] = useState("home");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [aiOpen, setAiOpen] = useState(false);
  const [darkMode] = useState(false);

  const pages = {
    home: <HomePage onNavigate={setActivePage} />,
    dashboards: <DashboardPage />,
    planning: <PlanningPage />,
    data: <DataPage />,
    anomalies: <AnomaliesPage />,
    reports: <ReportsPage />,
  };

  return (
    <div className={cn("flex h-screen bg-surface-50 overflow-hidden", darkMode ? "dark" : "")}>
      <Sidebar
        active={activePage}
        onChange={setActivePage}
        collapsed={sidebarCollapsed}
        onToggle={() => setSidebarCollapsed(p => !p)}
      />
      <div className="flex-1 flex flex-col min-w-0">
        <TopBar page={activePage} onOpenAI={() => setAiOpen(true)} />
        <main className="flex-1 overflow-y-auto">
          {pages[activePage]}
        </main>
      </div>
      <AIPanel isOpen={aiOpen} onClose={() => setAiOpen(false)} />
    </div>
  );
}
