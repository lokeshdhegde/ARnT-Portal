"use client";

import React, { useMemo } from "react";
import Link from "next/link";
import {
  BarChart3,
  TrendingUp,
  Globe,
  Award,
  Clock,
  ArrowUpRight,
  RefreshCw,
  Database,
  Building2,
  ShieldCheck,
  CheckCircle2,
  XCircle,
  AlertTriangle,
} from "lucide-react";
import { useRecords } from "@/context/RecordsContext";
import AnimatedNumber from "@/components/AnimatedNumber";
import StatusBadge from "@/components/StatusBadge";

export default function AnalyticsPage() {
  const { stats, records, totalRecords, refreshRecords, refreshing } = useRecords();

  // Totals come from the registry's own counts, so the success rate compares like with like
  const total = stats?.total_records ?? totalRecords;

  const { verified, revoked, suspicious, successRate } = useMemo(() => {
    const v = stats?.verified_count ?? records.filter((r) => !r.is_revoked && r.status !== "REVOKED").length;
    const rev = stats?.revoked_count ?? records.filter((r) => r.is_revoked || r.status === "REVOKED").length;
    const susp = records.filter((r) => r.status === "SUSPICIOUS").length;
    const rate = total > 0 ? Math.round((v / total) * 100) : 100;
    return { verified: v, revoked: rev, suspicious: susp, successRate: rate };
  }, [stats, records, total]);

  // Section 5: Platform distribution memoized to prevent recalculation on unrelated re-renders
  const platformCounts = useMemo(() => {
    const counts: { [plat: string]: number } = {};
    records.forEach((r) => {
      const p = r.platform || (r.certificate_type === "FirstParty" ? "University" : "Other");
      counts[p] = (counts[p] || 0) + 1;
    });

    if (stats?.platforms) {
      Object.entries(stats.platforms).forEach(([k, v]) => {
        if (v > 0) counts[k] = Math.max(counts[k] || 0, v);
      });
    }
    return counts;
  }, [records, stats]);

  // Section 5: Institution distribution memoized
  const institutionCounts = useMemo(() => {
    const counts: { [inst: string]: number } = {};
    records.forEach((r) => {
      const inst = r.institution_name || "National Institute of Technology";
      counts[inst] = (counts[inst] || 0) + 1;
    });
    return counts;
  }, [records]);

  // Recent activity slice memoized
  const recentActivity = useMemo(() => records.slice(0, 6), [records]);

  return (
    <div className="space-y-8 py-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-yellow-400" />
            <span className="text-[10px] font-mono uppercase tracking-wider text-yellow-400 font-bold">
              Telemetry & Verification Intelligence
            </span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Platform Analytics
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400 mt-1">
            Real-time audit volume, issuer breakdown, and cryptographic security metrics.
          </p>
        </div>

        <button
          onClick={() => refreshRecords()}
          disabled={refreshing}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 text-xs font-semibold self-start sm:self-center transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-yellow-400" : ""}`} />
          <span>Refresh Telemetry</span>
        </button>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-1.5 shadow-xl">
          <span className="text-[10px] font-mono uppercase tracking-wider text-zinc-500 block font-semibold">
            Total Ingested Credentials
          </span>
          <span className="text-3xl font-black text-white font-mono block">
            <AnimatedNumber value={total} />
          </span>
          <span className="text-[11px] text-zinc-500 font-medium">Credential records</span>
        </div>

        <div className="p-5 rounded-3xl bg-[var(--bg-raised)]/95  border border-emerald-500/20 space-y-1.5 shadow-xl">
          <span className="text-[10px] font-mono uppercase tracking-wider text-emerald-400/80 block font-semibold">
            Verification Success Rate
          </span>
          <span className="text-3xl font-black text-emerald-400 font-mono block">
            <AnimatedNumber value={successRate} suffix="%" />
          </span>
          <span className="text-[11px] text-emerald-500/80 font-medium">{verified} confirmed authentic</span>
        </div>

        <div className="p-5 rounded-3xl bg-[var(--bg-raised)]/95  border border-amber-500/20 space-y-1.5 shadow-xl">
          <span className="text-[10px] font-mono uppercase tracking-wider text-amber-400/80 block font-semibold">
            Suspicious / Under Review
          </span>
          <span className="text-3xl font-black text-amber-400 font-mono block">
            <AnimatedNumber value={suspicious} />
          </span>
          <span className="text-[11px] text-zinc-500 font-medium">Visual anomaly flags</span>
        </div>

        <div className="p-5 rounded-3xl bg-[var(--bg-raised)]/95  border border-rose-500/20 space-y-1.5 shadow-xl">
          <span className="text-[10px] font-mono uppercase tracking-wider text-rose-400/80 block font-semibold">
            Revoked / Invalid
          </span>
          <span className="text-3xl font-black text-rose-400 font-mono block">
            <AnimatedNumber value={revoked} />
          </span>
          <span className="text-[11px] text-rose-500/80 font-medium">On-chain revocation enforced</span>
        </div>
      </div>

      {/* Main Breakdown Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Platform Distribution */}
        <div className="lg:col-span-6 p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-6 shadow-2xl">
          <div>
            <div className="flex items-center gap-2">
              <Globe className="w-4 h-4 text-yellow-400" />
              <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
                Platform Distribution
              </h3>
            </div>
            <p className="text-xs text-zinc-400 mt-1">
              Relative distribution of verified credentials by issuing network.
            </p>
          </div>

          <div className="space-y-4">
            {Object.keys(platformCounts).length === 0 ? (
              <p className="text-xs text-zinc-500 py-4 text-center">No platform data recorded yet.</p>
            ) : (
              Object.entries(platformCounts).map(([plat, count]) => {
                const pct = total > 0 ? Math.round((count / total) * 100) : 0;
                return (
                  <div key={plat} className="space-y-1.5">
                    <div className="flex justify-between text-xs font-mono">
                      <span className="font-bold text-zinc-200">{plat}</span>
                      <span className="text-zinc-400">
                        {count} records ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-white/[0.04] overflow-hidden border border-white/[0.06]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-yellow-400 to-amber-500 transition-all duration-700"
                        style={{ width: `${Math.max(pct, count > 0 ? 6 : 0)}%` }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Institution Breakdown */}
        <div className="lg:col-span-6 p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-6 shadow-2xl">
          <div>
            <div className="flex items-center gap-2">
              <Building2 className="w-4 h-4 text-yellow-400" />
              <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
                Institution Distribution
              </h3>
            </div>
            <p className="text-xs text-zinc-400 mt-1">
              Top universities and issuing bodies present in the ledger.
            </p>
          </div>

          <div className="space-y-4">
            {Object.keys(institutionCounts).length === 0 ? (
              <p className="text-xs text-zinc-500 py-4 text-center">No institutions registered yet.</p>
            ) : (
              Object.entries(institutionCounts).map(([inst, count]) => {
                const pct = total > 0 ? Math.round((count / total) * 100) : 0;
                return (
                  <div key={inst} className="space-y-1.5">
                    <div className="flex justify-between text-xs font-mono">
                      <span className="font-bold text-zinc-200 truncate max-w-[240px]">{inst}</span>
                      <span className="text-zinc-400">
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-white/[0.04] overflow-hidden border border-white/[0.06]">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-emerald-400 to-teal-500 transition-all duration-700"
                        style={{ width: `${Math.max(pct, count > 0 ? 6 : 0)}%` }}
                      />
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Recent Activity Feed from Real Records */}
        <div className="col-span-full p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl">
          <div className="flex justify-between items-center">
            <div>
              <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
                Recent Verification Activity
              </h3>
              <p className="text-xs text-zinc-400 mt-0.5">
                Authentic audit events recorded from recent verifications.
              </p>
            </div>
            <Link
              href="/records"
              className="text-xs font-bold text-yellow-400 hover:text-yellow-300 inline-flex items-center gap-1"
            >
              <span>View All Records</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          <div className="divide-y divide-white/[0.04]">
            {recentActivity.length === 0 ? (
              <div className="py-12 text-center text-zinc-500 text-xs">
                No verification activity recorded yet.
              </div>
            ) : (
              recentActivity.map((r, i) => {
                const id = r.cert_id || r.cert_hash || r._id || "";
                const isRev = r.is_revoked || r.status === "REVOKED";
                return (
                  <div
                    key={id || i}
                    className="py-3.5 flex items-center justify-between gap-4 text-xs hover:bg-white/[0.01] transition-colors"
                  >
                    <div className="space-y-0.5 min-w-0">
                      <p className="font-bold text-white truncate text-sm">
                        {r.student_name || "Academic Candidate"}
                      </p>
                      <p className="text-zinc-400 text-xs truncate">
                        {r.course_name} • <span className="text-yellow-400 font-mono">{r.platform || "Platform"}</span>
                      </p>
                    </div>

                    <div className="flex items-center gap-3 flex-shrink-0">
                      <StatusBadge status={isRev ? "REVOKED" : r.status || "VERIFIED"} size="sm" />
                      <Link
                        href={`/verify/${encodeURIComponent(id)}`}
                        className="px-3 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.08] text-zinc-300 hover:text-white border border-white/[0.06] text-xs font-semibold inline-flex items-center gap-1 transition-colors"
                      >
                        <span>Audit</span>
                        <ArrowUpRight className="w-3 h-3 text-zinc-400" />
                      </Link>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
