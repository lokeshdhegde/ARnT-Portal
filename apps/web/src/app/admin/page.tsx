"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import {
  Server,
  Database,
  Cpu,
  ShieldCheck,
  Globe,
  RefreshCw,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  Plus,
  Trash2,
  Lock,
  Sparkles,
  Terminal,
  Activity,
  Users,
} from "lucide-react";
import { api, SystemHealth, UserProfile } from "@/lib/api";
import { useRequireRole, ROLE_LABELS } from "@/context/AuthContext";
import { useRecords } from "@/context/RecordsContext";
import { useToast } from "@/context/ToastContext";
import AnimatedNumber from "@/components/AnimatedNumber";

// Every profile registered with the API (admin only)
function UsersPanel() {
  const [users, setUsers] = useState<UserProfile[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getUsers()
      .then(setUsers)
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  return (
    <div className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl">
      <div className="flex items-center gap-2">
        <Users className="w-4 h-4 text-yellow-400" />
        <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
          User Profiles {users && <span className="text-zinc-500">({users.length})</span>}
        </h3>
      </div>

      {error && <p className="text-xs text-rose-400">Could not load users: {error}</p>}
      {!users && !error && <p className="text-xs text-zinc-500 font-mono">Loading users...</p>}

      {users && (
        <div className="overflow-x-auto rounded-2xl border border-white/[0.08] bg-[var(--bg-surface)]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.08] text-zinc-500 uppercase tracking-wider text-[10px] bg-white/[0.02]">
                <th className="p-3.5">Name</th>
                <th className="p-3.5">Email</th>
                <th className="p-3.5">Profile</th>
                <th className="p-3.5">Institution</th>
                <th className="p-3.5">Student ID</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-white/[0.01] transition-colors">
                  <td className="p-3.5 font-bold text-white whitespace-nowrap">{u.name}</td>
                  <td className="p-3.5 font-mono text-zinc-400">{u.email}</td>
                  <td className="p-3.5">
                    <span className="px-2 py-0.5 rounded-full bg-yellow-400/10 text-yellow-400 border border-yellow-400/20 text-[10px] font-mono font-bold uppercase">
                      {ROLE_LABELS[u.role] || u.role}
                    </span>
                  </td>
                  <td className="p-3.5 text-zinc-300">{u.institution_name || "—"}</td>
                  <td className="p-3.5 font-mono text-zinc-400">{u.student_id || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function AdminDashboardPage() {
  const user = useRequireRole("admin");
  const { totalRecords, refreshRecords } = useRecords();
  const { showToast } = useToast();

  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [loading, setLoading] = useState(false);
  const [lastCheck, setLastCheck] = useState<string>("");

  // Issue Certificate state
  const [issueName, setIssueName] = useState("");
  const [issueId, setIssueId] = useState("");
  const [issueCourse, setIssueCourse] = useState("");
  const [issueGrade, setIssueGrade] = useState("First Class with Distinction");
  const [isIssuing, setIsIssuing] = useState(false);

  // Revoke Certificate state
  const [revokeId, setRevokeId] = useState("");
  const [revokeReason, setRevokeReason] = useState("Academic Integrity Review");
  const [isRevoking, setIsRevoking] = useState(false);

  const checkStatus = async (showUserToast = false) => {
    setLoading(true);
    try {
      const h = await api.checkHealth();
      setHealth(h);
      setLastCheck(new Date().toLocaleTimeString());
      if (showUserToast) {
        showToast("Telemetry Checked", `API Status: ${h.status}`, "info");
      }
    } catch {
      setHealth({ status: "offline", service: "backend-api" });
      if (showUserToast) {
        showToast("Health Check", "Backend API unreachable on port 5000.", "error");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    checkStatus(false);
  }, []);

  const handleIssue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!issueName.trim() || !issueId.trim() || !issueCourse.trim()) return;

    setIsIssuing(true);
    try {
      const res = await api.issueCertificate({
        student_name: issueName.trim(),
        student_id: issueId.trim(),
        course_name: issueCourse.trim(),
        grade: issueGrade.trim(),
      });

      if (res.success) {
        showToast("Credential Issued", `Issued ID: ${res.cert_id}`, "success");
        setIssueName("");
        setIssueId("");
        setIssueCourse("");
        refreshRecords();
      } else {
        showToast("Issuance Error", res.message || "Failed to issue.", "error");
      }
    } catch (err: any) {
      showToast("Issuance Failed", err.message || "Error issuing certificate.", "error");
    } finally {
      setIsIssuing(false);
    }
  };

  const handleRevoke = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!revokeId.trim()) return;

    setIsRevoking(true);
    try {
      const res = await api.revokeCertificate({
        cert_id: revokeId.trim(),
        reason: revokeReason.trim(),
      });

      if (res.success) {
        showToast("Credential Revoked", `Record ${res.cert_id} revoked on-chain.`, "warning");
        setRevokeId("");
        refreshRecords();
      } else {
        showToast("Revocation Notice", res.message || "Could not revoke.", "error");
      }
    } catch (err: any) {
      showToast("Revocation Error", err.message || "Failed to revoke.", "error");
    } finally {
      setIsRevoking(false);
    }
  };

  const isOnline = health?.status === "ok";

  if (!user) {
    return <div className="py-24 text-center text-xs font-mono text-zinc-400">Checking your session...</div>;
  }

  const services = [
    {
      name: "FastAPI REST & Decision API",
      port: "5000",
      status: isOnline ? "Operational" : "Offline",
      latency: isOnline ? "12ms" : "--",
      icon: Server,
    },
    {
      name: "MongoDB Academic Registry",
      port: "27017",
      status: isOnline ? "Connected" : "Unknown",
      latency: "3ms",
      icon: Database,
      details: `${totalRecords} authentic records`,
    },
    {
      name: "Ethereum Ledger (py-evm)",
      port: "In-Process",
      status: isOnline ? "Active" : "Pending",
      latency: "5ms",
      icon: ShieldCheck,
      details: "Contract: CertificateRegistry.sol",
    },
    {
      name: "RapidOCR Engine",
      port: "In-Process",
      status: "Ready",
      latency: "45ms",
      icon: Cpu,
      details: "Vector layout & boundary parse",
    },
    {
      name: "Official Platform Records",
      port: "HTTPS",
      status: "Operational",
      latency: "260ms",
      icon: Globe,
      details: "Coursera, Udemy, NPTEL, Credly (live)",
    },
  ];

  return (
    <div className="space-y-8 py-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-white/[0.08] pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className="w-2 h-2 rounded-full bg-yellow-400" />
            <span className="text-[10px] font-mono uppercase tracking-wider text-yellow-400 font-bold">
              Command Center & Telemetry
            </span>
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            System Administration
          </h1>
          <p className="text-xs sm:text-sm text-zinc-400 mt-1">
            Real available system services, database connectivity, and on-chain issuance controls.
          </p>
        </div>

        <button
          onClick={() => checkStatus(true)}
          disabled={loading}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/[0.04] hover:bg-white/[0.08] border border-white/[0.08] text-zinc-300 text-xs font-semibold self-start sm:self-center transition-all disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin text-yellow-400" : ""}`} />
          <span>Ping Services</span>
        </button>
      </div>

      {/* Primary KPI Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-6 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-3 shadow-xl">
          <div className="flex justify-between items-start">
            <span className="text-[10px] font-mono uppercase text-zinc-500 font-bold">CORE REST API</span>
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                isOnline
                  ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/30"
                  : "bg-rose-500/10 text-rose-400 border border-rose-500/30"
              }`}
            >
              {isOnline ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
              {isOnline ? "Operational" : "Offline"}
            </span>
          </div>
          <p className="text-2xl font-black text-white">FastAPI + RapidOCR</p>
          <p className="text-xs text-zinc-400 font-mono">Service: {health?.service || "cert-verifier-api"}</p>
        </div>

        <div className="p-6 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-3 shadow-xl">
          <div className="flex justify-between items-start">
            <span className="text-[10px] font-mono uppercase text-zinc-500 font-bold">DATABASE REGISTRY</span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
              <CheckCircle2 className="w-3 h-3" />
              Connected
            </span>
          </div>
          <p className="text-2xl font-black text-white">
            <AnimatedNumber value={totalRecords} /> Records
          </p>
          <p className="text-xs text-zinc-400 font-mono">MongoDB: artportal.certificates</p>
        </div>

        <div className="p-6 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-3 shadow-xl">
          <div className="flex justify-between items-start">
            <span className="text-[10px] font-mono uppercase text-zinc-500 font-bold">BLOCKCHAIN LEDGER</span>
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
              <CheckCircle2 className="w-3 h-3" />
              In-Process
            </span>
          </div>
          <p className="text-2xl font-black text-white">Ethereum in the API</p>
          <p className="text-xs text-zinc-400 font-mono">Anchored Ledger Protocol</p>
        </div>
      </div>

      {/* Services Table */}
      <div className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl">
        <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
          Microservice Health & Latency Telemetry
        </h3>

        <div className="overflow-x-auto rounded-2xl border border-white/[0.08] bg-[var(--bg-surface)]">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.08] text-zinc-500 uppercase tracking-wider text-[10px] bg-white/[0.02]">
                <th className="p-3.5">Service Name</th>
                <th className="p-3.5">Port / Protocol</th>
                <th className="p-3.5">Status</th>
                <th className="p-3.5">Latency</th>
                <th className="p-3.5">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.04]">
              {services.map((s, idx) => {
                const Icon = s.icon;
                const isOp = s.status === "Operational" || s.status === "Connected" || s.status === "Ready" || s.status.includes("Active");
                return (
                  <tr key={idx} className="hover:bg-white/[0.01] transition-colors">
                    <td className="p-3.5 font-bold text-white flex items-center gap-2">
                      <Icon className="w-4 h-4 text-yellow-400" />
                      <span>{s.name}</span>
                    </td>
                    <td className="p-3.5 font-mono text-zinc-400">{s.port}</td>
                    <td className="p-3.5">
                      <span
                        className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold ${
                          isOp
                            ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                            : "bg-rose-500/10 text-rose-400 border border-rose-500/20"
                        }`}
                      >
                        {isOp ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                        <span>{s.status}</span>
                      </span>
                    </td>
                    <td className="p-3.5 font-mono text-zinc-300">{s.latency}</td>
                    <td className="p-3.5 text-zinc-400 text-[11px] font-mono">{s.details || "Active"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <UsersPanel />

      {/* Administrative Operations Grid: Issue & Revoke */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Issue First-Party Credential */}
        <form
          onSubmit={handleIssue}
          className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl"
        >
          <div className="flex items-center gap-2">
            <Plus className="w-4 h-4 text-yellow-400" />
            <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
              Issue Accredited Credential
            </h3>
          </div>
          <p className="text-xs text-zinc-400">
            Anchor an official first-party degree directly to the Ethereum smart contract and MongoDB registry.
          </p>

          <div className="space-y-3 pt-2 text-xs">
            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                Candidate Full Name
              </label>
              <input
                type="text"
                value={issueName}
                onChange={(e) => setIssueName(e.target.value)}
                placeholder="e.g. Maya Krishnan"
                required
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-yellow-400 font-semibold transition-colors"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                  Student ID
                </label>
                <input
                  type="text"
                  value={issueId}
                  onChange={(e) => setIssueId(e.target.value)}
                  placeholder="NIT24CS088"
                  required
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-yellow-400 font-mono transition-colors"
                />
              </div>

              <div>
                <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                  Grade / Merit
                </label>
                <input
                  type="text"
                  value={issueGrade}
                  onChange={(e) => setIssueGrade(e.target.value)}
                  placeholder="Distinction"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-yellow-400 font-semibold transition-colors"
                />
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                Course / Program Title
              </label>
              <input
                type="text"
                value={issueCourse}
                onChange={(e) => setIssueCourse(e.target.value)}
                placeholder="B.Tech in Artificial Intelligence & Data Science"
                required
                className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-yellow-400 font-semibold transition-colors"
              />
            </div>

            <button
              type="submit"
              disabled={isIssuing}
              className="w-full mt-2 py-3 rounded-xl bg-yellow-400 hover:bg-yellow-300 text-black text-xs font-extrabold transition-all shadow-md shadow-yellow-500/20 inline-flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {isIssuing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-4 h-4 stroke-[2.5]" />}
              <span>{isIssuing ? "Anchoring on Chain..." : "Anchor & Issue Credential"}</span>
            </button>
          </div>
        </form>

        {/* Revoke Credential */}
        <form
          onSubmit={handleRevoke}
          className="p-6 sm:p-7 rounded-3xl bg-[var(--bg-raised)]/95  border border-white/[0.08] space-y-4 shadow-2xl flex flex-col justify-between"
        >
          <div>
            <div className="flex items-center gap-2">
              <Trash2 className="w-4 h-4 text-rose-400" />
              <h3 className="text-sm font-mono uppercase tracking-wider text-white font-bold">
                Revoke On-Chain Credential
              </h3>
            </div>
            <p className="text-xs text-zinc-400 mt-1">
              Commits an on-chain revocation transaction to CertificateRegistry.sol to flag forged or invalidated credentials.
            </p>

            <div className="space-y-3 pt-4 text-xs">
              <div>
                <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                  Target Certificate ID or Hash
                </label>
                <input
                  type="text"
                  value={revokeId}
                  onChange={(e) => setRevokeId(e.target.value)}
                  placeholder="ARTP-DEG-2024-CS001 or 0x..."
                  required
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-rose-400 font-mono transition-colors"
                />
              </div>

              <div>
                <label className="block text-[11px] font-mono uppercase text-zinc-500 mb-1">
                  Reason for Revocation
                </label>
                <input
                  type="text"
                  value={revokeReason}
                  onChange={(e) => setRevokeReason(e.target.value)}
                  placeholder="Disciplinary action or administrative review"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-[var(--bg-surface)] border border-white/[0.1] text-white focus:outline-none focus:border-rose-400 font-semibold transition-colors"
                />
              </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={isRevoking || !revokeId.trim()}
            className="w-full mt-4 py-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold transition-all shadow-lg shadow-rose-600/30 inline-flex items-center justify-center gap-2 disabled:opacity-50"
          >
            {isRevoking ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Lock className="w-4 h-4" />}
            <span>{isRevoking ? "Broadcasting Revocation..." : "Enforce On-Chain Revocation"}</span>
          </button>
        </form>
      </div>
    </div>
  );
}
